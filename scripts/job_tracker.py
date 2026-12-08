#!/usr/bin/env python3
"""Collect and publish relevant material-flow-simulation job listings."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "job_sources.json"
DEFAULT_README = ROOT / "README.md"
DEFAULT_OUTPUT = ROOT / "data" / "jobs.json"
DEFAULT_STATS = ROOT / "data" / "stats.json"
MAX_AGE_DAYS = 30
TARGET_ACTIVE_JOBS = 50
PROFILE_MATCH_THRESHOLD = 70
PROFILE_MATCH_VERSION = 4
MAX_ARBEITNOW_PAGES = 10
USER_AGENT = "material-flow-job-tracker/1.0 (+https://github.com/AkshayChandrola/material-flow-simulation-jobs)"

COUNTRIES: dict[str, tuple[str, ...]] = {
    "Germany": ("germany", "deutschland"),
    "Austria": ("austria", "österreich", "oesterreich"),
    "Switzerland": ("switzerland", "schweiz", "suisse", "svizzera"),
    "Netherlands": ("netherlands", "nederland", "niederlande", "holland"),
    "Belgium": ("belgium", "belgique", "belgië", "belgien"),
    "Luxembourg": ("luxembourg", "luxemburg", "lëtzebuerg", "letzebuerg"),
    "France": ("france", "frankreich"),
    "Poland": ("poland", "polska", "polen"),
    "Czechia": ("czechia", "czech republic", "česko", "cesko", "tschechien"),
    "Denmark": ("denmark", "danmark", "dänemark", "daenemark"),
}
COUNTRY_CODES = {
    "DE": "Germany",
    "AT": "Austria",
    "CH": "Switzerland",
    "NL": "Netherlands",
    "BE": "Belgium",
    "LU": "Luxembourg",
    "FR": "France",
    "PL": "Poland",
    "CZ": "Czechia",
    "DK": "Denmark",
}
CITY_COUNTRIES = {
    "berlin": "Germany", "munich": "Germany", "münchen": "Germany",
    "hamburg": "Germany", "stuttgart": "Germany", "frankfurt": "Germany",
    "düsseldorf": "Germany", "dusseldorf": "Germany", "cologne": "Germany",
    "köln": "Germany", "nuremberg": "Germany", "nürnberg": "Germany",
    "vienna": "Austria", "wien": "Austria", "graz": "Austria", "linz": "Austria",
    "zurich": "Switzerland", "zürich": "Switzerland", "basel": "Switzerland",
    "bern": "Switzerland", "geneva": "Switzerland", "genève": "Switzerland",
    "lausanne": "Switzerland", "amsterdam": "Netherlands", "rotterdam": "Netherlands",
    "utrecht": "Netherlands", "eindhoven": "Netherlands", "brussels": "Belgium",
    "brussel": "Belgium", "bruxelles": "Belgium", "antwerp": "Belgium",
    "antwerpen": "Belgium", "ghent": "Belgium", "gent": "Belgium",
    "paris": "France", "lyon": "France", "lille": "France", "strasbourg": "France",
    "warsaw": "Poland", "warszawa": "Poland", "wrocław": "Poland",
    "wroclaw": "Poland", "kraków": "Poland", "krakow": "Poland",
    "prague": "Czechia", "praha": "Czechia", "brno": "Czechia",
    "copenhagen": "Denmark", "københavn": "Denmark", "aarhus": "Denmark",
    "odense": "Denmark",
}

MATERIAL_TERMS = re.compile(
    r"\bmaterial[\s-]*flow\w*\b|\bmaterialfluss\w*\b|\bintralogistics?\b|\bintralogistik\w*\b",
    re.IGNORECASE,
)
SIMULATION_TERMS = re.compile(
    r"\bsimulations?\w*\b|\bsimulierung\w*\b|\bsimulieren\w*\b|"
    r"\b\w*simulat(?:ion|ing|or)\w*\b|"
    r"\bsimulator\w*\b|\bdiscrete[\s-]*event\b|\bdigital[\s-]*twin\w*\b|"
    r"\bdigital(?:er|e|es)?\s+zwilling\w*\b|"
    r"\b(?:logistik|lager|produktions?|fertigungs?|anlagen|fabrik|werks?)simulat\w*\b",
    re.IGNORECASE,
)
PLANNING_TERMS = re.compile(
    r"\bplanning\b|\bplanner\w*\b|\bplanung\w*\b|\bplaner\w*\b|"
    r"\blogistikplanung\b|\bmaterialflussplanung\b|"
    r"\b(?:produktions?|fertigungs?|lager|anlagen|fabrik)planung\w*\b|"
    r"\bwarehouse design\b|\blogistics design\b|\blayout(?:planung| planning)?\b",
    re.IGNORECASE,
)
SIMULATION_TOOLS = re.compile(
    r"\banylogic\b|\bflexsim\b|\bplant\s*simulation\b|\btecnomatix\b|"
    r"\bvisual components\b|\bsimio\b|\bwitness\b|\bautomod\b|\bjaamsim\b|"
    r"\benterprise dynamics\b|\bdosimis(?:-3)?\b|\bemulate3d\b|\bsimul8\b|"
    r"\barena(?:\s+simulation)?\b|\bextendsim\b|\bextend\s+sim\b|"
    r"\bpromodel\b|\bem[\s-]*plant\b|\bsimpy\b|\bsalabim\b|\bpydsol\b|"
    r"\bhades\b|\bakatosh\b",
    re.IGNORECASE,
)
PROFILE_ROLE_TERMS = re.compile(
    r"\b(?:engineer\w*|ingenieur\w*|\w*ingenieur\w*|analyst\w*|planner\w*|planer\w*|"
    r"consultant\w*|berater\w*|specialist\w*|spezialist\w*|scientist\w*|"
    r"researcher\w*|forscher\w*|technician\w*|techniker\w*|technologist\w*|"
    r"developer\w*|entwickler\w*|designer\w*|manager\w*|projektleiter\w*|"
    r"teamleader|teamleiter\w*|supervisor|\w*planung\w*)\b",
    re.IGNORECASE,
)
PROFILE_SPECIALTY_TERMS = re.compile(
    r"\b(?:simulation\w*|material[\s-]*flow\w*|materialfluss\w*|"
    r"intralogistics?\w*|intralogistik\w*|logistics?\w*|logistik\w*|"
    r"warehouse\w*|lager\w*|production\w*|produktion\w*|manufactur\w*|"
    r"fertigung\w*|industrial\w*|industrie\w*|process\w*|prozess\w*|"
    r"systems?\s+(?:engineering|engineer\w*)|systemingenieur\w*|automation|automatis\w*|"
    r"controls?|steuerung\w*|supply[\s-]*chain|quality|qualit[aä]t\w*|"
    r"operations research|data analyst|business intelligence|digital[\s-]*twin|"
    r"digitaler?\s+zwilling\w*|fleet|robot\w*|agv|as[/\s-]*rs|"
    r"autostore|conveyor|material[\s-]*handling)\b",
    re.IGNORECASE,
)
PROFILE_JOB_CONTEXT_TERMS = re.compile(
    r"\b(?:material[\s-]*flow\w*|materialfluss\w*|intralogistics?\w*|"
    r"intralogistik\w*|logistics?\w*|logistik\w*|warehouse\w*|lager\w*|"
    r"supply[\s-]*chain|manufactur\w*|fertigung\w*|"
    r"produktions?simulat\w*|fertigungssimulat\w*|"
    r"production[\s-]*(?:line|planning|planner|system|engineer\w*|engineering|simulation|digital[\s-]*twin)|"
    r"industrial[\s-]*(?:engineer\w*|engineering)|factory|fabrik\w*|"
    r"automation|automatis\w*|controls?|"
    r"steuerung\w*|robot\w*|agv|as[/\s-]*rs|autostore|conveyor|"
    r"material[\s-]*handling|mechatron\w*|process[\s-]*(?:engineering|engineer\w*)|"
    r"quality[\s-]*(?:engineering|engineer)|operations research)\b",
    re.IGNORECASE,
)
PROFILE_DESCRIPTION_CONTEXT_TERMS = re.compile(
    r"\b(?:material[\s-]*flow\w*|materialfluss\w*|intralogistics?\w*|"
    r"intralogistik\w*|logistics?\w*|logistik\w*|warehouse\w*|lager\w*|"
    r"supply[\s-]*chain|manufactur\w*|fertigung\w*|production[\s-]*"
    r"(?:line|planning|planner|system|engineering|simulation|digital[\s-]*twin)|"
    r"industrial[\s-]*engineering|factory|fabrik\w*|plant[\s-]*simulation|"
    r"agv|amr|as[/\s-]*rs|autostore|conveyor|material[\s-]*handling|"
    r"quality[\s-]*(?:engineering|engineer))\b",
    re.IGNORECASE,
)
PROFILE_CORE_ROLE_TERMS = re.compile(
    r"\b(?:engineers?\b|ingenieur\w*|\w*ingenieur\w*|analyst\w*|planner\w*|"
    r"\w*planung\w*|planer\w*|consultant\w*|berater\w*|specialist\w*|"
    r"spezialist\w*|scientist\w*|researcher\w*|forscher\w*|technologist\w*|"
    r"developer\w*|entwickler\w*|designer\w*)\b",
    re.IGNORECASE,
)
PROFILE_SIMULATION_DOMAIN_TERMS = re.compile(
    r"\b(?:(?:material[\s-]*flow|materialfluss|intralogistics?|intralogistik|"
    r"logistics?|logistik|warehouse|lager|manufactur\w*|fertigung\w*|"
    r"production[\s-]*(?:line|planning|system|engineering)|factory|fabrik|"
    r"plant[\s-]*simulation|industrial[\s-]*engineering)"
    r".{0,60}(?:simulat\w*|discrete[\s-]*event|digital[\s-]*twin|"
    r"model(?:ling|ing)?)|(?:simulat\w*|discrete[\s-]*event|digital[\s-]*twin|"
    r"model(?:ling|ing)?).{0,60}(?:material[\s-]*flow|materialfluss|"
    r"intralogistics?|intralogistik|logistics?|logistik|warehouse|lager|"
    r"manufactur\w*|fertigung\w*|production[\s-]*(?:line|planning|system|"
    r"engineering)|factory|fabrik|plant[\s-]*simulation|industrial[\s-]*engineering))\b",
    re.IGNORECASE | re.DOTALL,
)
PROFILE_SOFTWARE_SKILLS = re.compile(
    r"\bpython\b|\bc\s*#\b|\bsimtalk\b|\bsql\b|\bpower\s*bi\b|"
    r"\btableau\b|\bmatlab\b|\bpy(?:torch|thon)\b|\bdata analytics?\b",
    re.IGNORECASE,
)
PROFILE_AUTOMATION_SKILLS = re.compile(
    r"\bplc\b|\bkuka\b|\bagv\b|\bamr\b|\brobot\w*\b|\bcontrols?\b|"
    r"\bsteuerung\w*\b|\bautostore\b|\bmaterial[\s-]*handling\b|"
    r"\bmechatron\w*\b|\bautomation\b|\bautomatis\w*\b",
    re.IGNORECASE,
)
PROFILE_METHOD_SKILLS = re.compile(
    r"\bbottleneck\w*\b|\bthroughput\b|\blayout\w*\b|\blean\b|"
    r"\bsix[\s-]*sigma\b|\boptimization\b|\boptimisation\b|"
    r"\boptimierung\w*\b|\bcontinuous improvement\b|\bkaizen\b|"
    r"\bproduction planning\b|\bproduktionsplanung\b",
    re.IGNORECASE,
)
PROFILE_STUDENT_ROLE_TERMS = re.compile(
    r"\b(?:intern\w*|werkstudent\w*|student\w*|praktik\w*|trainee|"
    r"apprentice\w*|ausbildung)\b",
    re.IGNORECASE,
)
PROFILE_GENERIC_SOFTWARE_ROLE_TERMS = re.compile(
    r"\b(?:software|developer|entwickler|programmer|programmierer)\b",
    re.IGNORECASE,
)
PROFILE_NONMATCH_TERMS = re.compile(
    r"\b(?:cae|fea|finite[\s-]*element\w*|cfd|computational fluid dynamics|"
    r"account[\s-]*(?:manager|executive|director))\b",
    re.IGNORECASE,
)
NON_TARGET_ROLE_TERMS = re.compile(
    r"\b(?:hr|human resources|personalwesen|personalreferent\w*|recruit\w*|"
    r"sales|vertrieb\w*|verkauf\w*|key[\s-]*account|account[\s-]*(?:manager|executive|director)|"
    r"business development|"
    r"einkauf\w*|procurement|purchasing|(?:project|projekt)?controller\w*|"
    r"controlling|finance|accountant\w*|buchhaltung|marketing|"
    r"full[\s-]*stack|frontend|backend|systemadministrator\w*|"
    r"system administrator|it support|initiativ\w*)\b",
    re.IGNORECASE,
)
DOMAIN_BOARD_NON_TARGET_CATEGORIES = {
    "sales",
    "internal services",
    "administration & facility",
}
START_MARKER = "<!-- jobs:start -->"
END_MARKER = "<!-- jobs:end -->"


def parse_date(value: Any) -> str | None:
    """Return a source date as YYYY-MM-DD, accepting ISO strings and Unix times."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            timestamp = float(value)
            if timestamp > 100_000_000_000:
                timestamp /= 1000
            return datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()
        text = str(value).strip()
        if text.isdigit():
            return parse_date(int(text))
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).date().isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def find_country(location: str) -> str | None:
    normalized = location.casefold().strip()
    if not normalized:
        return None
    for country, aliases in COUNTRIES.items():
        for alias in aliases:
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", normalized):
                return country
    # Country codes are accepted only as a full location or a separated location
    # segment, avoiding false matches such as "de" in a job title or URL.
    segments = [part.strip(" ,.;()[]") for part in re.split(r"[,/|]", location)]
    for segment in segments:
        code = segment.upper()
        if code in COUNTRY_CODES:
            return COUNTRY_CODES[code]
    for city, country in CITY_COUNTRIES.items():
        if re.search(rf"(?<!\w){re.escape(city)}(?!\w)", normalized):
            return country
    return None


def is_relevant(
    title: str, description: str, tags: str = "", domain_employer: bool = False
) -> bool:
    score, _ = profile_match_score(title, description, tags, domain_employer)
    return score > PROFILE_MATCH_THRESHOLD


def profile_match_score(
    title: str, description: str, tags: str = "", domain_employer: bool = False
) -> tuple[int, list[str]]:
    if NON_TARGET_ROLE_TERMS.search(title):
        return 0, []
    title = html.unescape(title)
    title_text = " ".join((title, tags))
    description_text = html.unescape(description)
    description_text = re.sub(r"<[^>]+>", " ", description_text)
    section = re.search(
        r"\b(?:responsibilities|your role|the role|what you(?:'|’)ll do|"
        r"aufgaben|deine aufgaben|ihre aufgaben|requirements|qualifications)\b",
        description_text,
        re.IGNORECASE,
    )
    if section:
        description_text = description_text[section.start():]
    description_text = re.sub(r"\s+", " ", description_text).strip()
    text = " ".join((title, description_text, tags))
    if PROFILE_NONMATCH_TERMS.search(title_text) and not MATERIAL_TERMS.search(title_text):
        return 0, []
    if re.search(
        r"\b(?:cae|fea|finite[\s-]*element\w*|cfd|computational fluid dynamics)\b",
        description_text,
        re.IGNORECASE,
    ) and not (
        MATERIAL_TERMS.search(title_text)
        or PROFILE_SIMULATION_DOMAIN_TERMS.search(title_text)
        or PLANNING_TERMS.search(title_text)
    ):
        return 0, []
    has_role = bool(PROFILE_ROLE_TERMS.search(title))
    if PROFILE_GENERIC_SOFTWARE_ROLE_TERMS.search(title) and not (
        PROFILE_JOB_CONTEXT_TERMS.search(title)
        or MATERIAL_TERMS.search(text)
        or PROFILE_SIMULATION_DOMAIN_TERMS.search(description_text)
    ):
        return 0, []
    if domain_employer:
        category = tags.casefold().strip()
        if category in DOMAIN_BOARD_NON_TARGET_CATEGORIES:
            return 0, []
        if not (has_role and PROFILE_JOB_CONTEXT_TERMS.search(title)):
            return 0, []

    has_material_flow = bool(MATERIAL_TERMS.search(text))
    has_target_context_title = bool(PROFILE_JOB_CONTEXT_TERMS.search(title))
    has_specialty_title = bool(
        PROFILE_SPECIALTY_TERMS.search(title) and has_target_context_title
    )
    has_simulation_title = bool(
        SIMULATION_TERMS.search(title)
        and (
            has_target_context_title
            or PROFILE_DESCRIPTION_CONTEXT_TERMS.search(description_text)
        )
    )
    has_simulation_phrase = bool(
        PROFILE_SIMULATION_DOMAIN_TERMS.search(description_text)
    )
    has_tool_context = bool(
        SIMULATION_TOOLS.search(text)
        and (
            has_target_context_title
            or PROFILE_DESCRIPTION_CONTEXT_TERMS.search(description_text)
        )
    )
    has_planning_title = bool(
        PLANNING_TERMS.search(title) and has_target_context_title
    )
    has_core_domain_title = bool(
        has_target_context_title and PROFILE_CORE_ROLE_TERMS.search(title)
    )

    if has_material_flow:
        domain_points = 45
        reasons = ["Material-flow or intralogistics evidence"]
    elif has_simulation_title or has_simulation_phrase or has_tool_context:
        domain_points = 45
        reasons = ["Simulation role/software with relevant industrial context"]
    elif has_planning_title:
        domain_points = 45
        reasons = ["Logistics or production planning role"]
    elif has_core_domain_title:
        domain_points = 45
        reasons = ["Engineering specialty stated in the job title"]
    elif (
        PROFILE_SPECIALTY_TERMS.search(title)
        and PROFILE_DESCRIPTION_CONTEXT_TERMS.search(description_text)
    ):
        domain_points = 35
        reasons = ["Related manufacturing, automation, logistics, or systems domain"]
    else:
        return 0, []

    skill_points = 0
    matched_skills: list[str] = []
    if SIMULATION_TOOLS.search(text):
        skill_points += 15
        matched_skills.append("simulation software")
    if PROFILE_SOFTWARE_SKILLS.search(text):
        skill_points += 12
        matched_skills.append("programming or data tools")
    if PROFILE_AUTOMATION_SKILLS.search(text):
        skill_points += 12
        matched_skills.append("automation or controls")
    if PROFILE_METHOD_SKILLS.search(text):
        skill_points += 8
        matched_skills.append("optimization or process methods")
    skill_points = min(skill_points, 30)
    if matched_skills:
        reasons.append("Profile skills: " + ", ".join(matched_skills))

    if PROFILE_CORE_ROLE_TERMS.search(title) and (
        has_target_context_title or has_material_flow
    ):
        role_points = 20
        reasons.append("Role title matches the profile's engineering specialties")
    elif has_role:
        role_points = 12
        reasons.append("Related technical role")
    else:
        role_points = 0

    qualification_points = 10 if role_points == 20 else 5 if role_points else 0
    score = min(100, domain_points + skill_points + role_points + qualification_points)
    if PROFILE_STUDENT_ROLE_TERMS.search(title):
        score = max(0, score - 15)
        reasons.append("Reduced fit for student or trainee-level role")
    return score, reasons


def canonical_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    query = [(key, value) for key, value in query if not key.casefold().startswith("utm_")]
    return urllib.parse.urlunsplit((
        parsed.scheme.casefold(),
        parsed.netloc.casefold(),
        parsed.path.rstrip("/"),
        urllib.parse.urlencode(query),
        "",
    ))


def make_job(
    title: Any,
    company: Any,
    location: Any,
    url: Any,
    description: Any,
    posted_at: Any,
    source: str,
    tags: Any = "",
    domain_employer: bool = False,
    now: date | None = None,
) -> dict[str, Any] | None:
    title_text = html.unescape(str(title or "")).strip()
    company_text = html.unescape(str(company or "Unspecified employer")).strip()
    location_text = html.unescape(str(location or "")).strip()
    description_text = html.unescape(str(description or ""))
    tags_text = " ".join(str(tag) for tag in tags) if isinstance(tags, list) else str(tags or "")
    link = canonical_url(str(url or ""))
    country = find_country(location_text)
    if not title_text or not link or country is None:
        return None
    match_score, match_reasons = profile_match_score(
        title_text, description_text, tags_text, domain_employer
    )
    if match_score <= PROFILE_MATCH_THRESHOLD:
        return None
    today = (now or datetime.now(timezone.utc).date()).isoformat()
    return {
        "title": title_text,
        "company": company_text,
        "location": location_text,
        "country": country,
        "url": link,
        "posted_at": parse_date(posted_at) or "",
        "first_seen": today,
        "last_seen": today,
        "status": "active",
        "source": source,
        "tags": tags_text,
        "domain_employer": "true" if domain_employer else "false",
        "match_score": match_score,
        "match_reasons": match_reasons,
        "profile_match_version": PROFILE_MATCH_VERSION,
    }


def fetch_json(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_html(url: str) -> str:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        encoding = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(encoding)


class KnappListingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.country = ""
        self.heading = False
        self.heading_text: list[str] = []
        self.job: dict[str, Any] | None = None
        self.div_depth = 0
        self.field: str | None = None
        self.field_depth = 0
        self.fields: dict[str, list[str]] = {}
        self.jobs: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "h3" and "country-name" in classes:
            self.heading = True
            self.heading_text = []
        if tag == "a" and {"job", "table-row"}.issubset(classes):
            self.job = {
                "url": attributes.get("href") or "",
                "country": self.country,
                "category": attributes.get("data-function") or "",
            }
            self.fields = {}
            self.div_depth = 0
            self.field = None
        if tag == "div" and self.job is not None:
            self.div_depth += 1
            for field, class_name in (
                ("title", "job-name"),
                ("company", "job-company"),
                ("location", "job-location"),
            ):
                if class_name in classes:
                    self.field = field
                    self.field_depth = self.div_depth
                    self.fields[field] = []

    def handle_data(self, data: str) -> None:
        if self.heading:
            self.heading_text.append(data)
        if self.job is not None and self.field:
            self.fields[self.field].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h3" and self.heading:
            self.country = " ".join(self.heading_text).strip()
            self.heading = False
        if tag == "div" and self.job is not None:
            if self.field and self.div_depth == self.field_depth:
                self.field = None
            self.div_depth = max(0, self.div_depth - 1)
        if tag == "a" and self.job is not None:
            self.job.update({
                key: " ".join(values).strip()
                for key, values in self.fields.items()
            })
            self.jobs.append(self.job)
            self.job = None
            self.field = None


class TgwListingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.job: dict[str, Any] | None = None
        self.jobs: list[dict[str, Any]] = []
        self.div_depth = 0
        self.part_depth = 0
        self.part: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "a" and "jobItem" in classes:
            self.job = {
                "title": attributes.get("title") or "",
                "url": attributes.get("href") or "",
                "description": attributes.get("data-job-description") or "",
                "parts": [],
            }
            self.div_depth = 0
            self.part_depth = 0
        if tag == "div" and self.job is not None:
            self.div_depth += 1
            if "jobListPart" in classes:
                self.part_depth = self.div_depth
                self.part = []

    def handle_data(self, data: str) -> None:
        if self.job is not None and self.part_depth:
            self.part.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "div" and self.job is not None:
            if self.part_depth and self.div_depth == self.part_depth:
                self.job["parts"].append(" ".join(" ".join(self.part).split()))
                self.part_depth = 0
                self.part = []
            self.div_depth = max(0, self.div_depth - 1)
        if tag == "a" and self.job is not None:
            parts = self.job.pop("parts")
            self.job["location"] = parts[1] if len(parts) > 1 else ""
            self.job["category"] = parts[2] if len(parts) > 2 else ""
            self.jobs.append(self.job)
            self.job = None


def fetch_knapp() -> list[dict[str, Any]]:
    parser = KnappListingParser()
    parser.feed(fetch_html("https://www.knapp.com/en/career/jobs/"))
    jobs = []
    for item in parser.jobs:
        location = str(item.get("location") or "")
        country = str(item.get("country") or "")
        if country:
            location = f"{location}, {country}"
        jobs.append({
            "title": item.get("title"),
            "company": item.get("company") or "KNAPP",
            "location": location,
            "url": item.get("url"),
            "description": "",
            "posted_at": "",
            "tags": item.get("category") or "",
            "domain_employer": True,
        })
    return jobs


def fetch_tgw() -> list[dict[str, Any]]:
    parser = TgwListingParser()
    parser.feed(fetch_html("https://www.tgw-group.com/en/career/jobs/"))
    return [
        {
            "title": item.get("title"),
            "company": "TGW Logistics",
            "location": item.get("location") or "",
            "url": item.get("url"),
            "description": item.get("description") or "",
            "posted_at": "",
            "tags": item.get("category") or "",
            "domain_employer": True,
        }
        for item in parser.jobs
    ]


def fetch_arbeitnow() -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    url = "https://www.arbeitnow.com/api/job-board-api"
    seen_pages: set[str] = set()
    for _ in range(MAX_ARBEITNOW_PAGES):
        if not url or url in seen_pages:
            break
        seen_pages.add(url)
        payload = fetch_json(url)
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("Arbeitnow API returned an unexpected response")
        for item in payload["data"]:
            if not isinstance(item, dict):
                continue
            jobs.append({
                "title": item.get("title"),
                "company": item.get("company_name"),
                "location": item.get("location"),
                "url": item.get("url"),
                "description": item.get("description"),
                "posted_at": item.get("created_at"),
                "tags": item.get("tags", []),
            })
        links = payload.get("links") or {}
        next_url = links.get("next_page_url") if isinstance(links, dict) else None
        if next_url:
            next_parsed = urllib.parse.urlsplit(next_url)
            if next_parsed.scheme != "https" or next_parsed.hostname != "www.arbeitnow.com":
                raise ValueError("Arbeitnow API returned an unexpected pagination URL")
            url = next_url
            continue
        meta = payload.get("meta") or {}
        current_page = meta.get("current_page")
        last_page = meta.get("last_page")
        if isinstance(current_page, int) and isinstance(last_page, int) and current_page < last_page:
            query = urllib.parse.urlencode({"page": current_page + 1})
            url = f"https://www.arbeitnow.com/api/job-board-api?{query}"
            continue
        break
    return jobs


def validate_handle(handle: Any, provider: str) -> str:
    text = str(handle).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", text):
        raise ValueError(f"Invalid {provider} board handle: {text!r}")
    return text


def fetch_greenhouse(handle: str) -> list[dict[str, Any]]:
    board = validate_handle(handle, "Greenhouse")
    payload = fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(board)}/jobs?content=true")
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise ValueError(f"Greenhouse board {board!r} returned an unexpected response")
    result = []
    for item in payload["jobs"]:
        location = item.get("location") or {}
        result.append({
            "title": item.get("title"),
            "company": item.get("company_name") or board,
            "location": location.get("name") if isinstance(location, dict) else location,
            "url": item.get("absolute_url"),
            "description": item.get("content"),
            "posted_at": item.get("updated_at"),
            "tags": " ".join(
                str(part.get("name", "")) for field in ("departments", "offices")
                for part in item.get(field, []) if isinstance(part, dict)
            ),
        })
    return result


def fetch_lever(handle: str) -> list[dict[str, Any]]:
    site = validate_handle(handle, "Lever")
    payload = fetch_json(f"https://api.lever.co/v0/postings/{urllib.parse.quote(site)}?mode=json")
    if not isinstance(payload, list):
        raise ValueError(f"Lever site {site!r} returned an unexpected response")
    result = []
    for item in payload:
        categories = item.get("categories") or {}
        result.append({
            "title": item.get("text"),
            "company": item.get("company") or site,
            "location": categories.get("location") or "",
            "url": item.get("hostedUrl"),
            "description": item.get("descriptionPlain") or item.get("description"),
            "posted_at": item.get("createdAt"),
            "tags": categories.get("team") or "",
        })
    return result


def fetch_ashby(handle: str) -> list[dict[str, Any]]:
    board = validate_handle(handle, "Ashby")
    payload = fetch_json(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(board)}")
    if not isinstance(payload, dict) or not isinstance(payload.get("jobPostings"), list):
        raise ValueError(f"Ashby board {board!r} returned an unexpected response")
    result = []
    for item in payload["jobPostings"]:
        result.append({
            "title": item.get("title"),
            "company": item.get("companyName") or board,
            "location": item.get("location") or "",
            "url": item.get("jobUrl"),
            "description": item.get("descriptionPlain") or item.get("descriptionHtml"),
            "posted_at": item.get("publishedAt"),
            "tags": item.get("department") or "",
        })
    return result


def fetch_softgarden(handle: str) -> list[dict[str, Any]]:
    board = validate_handle(handle, "Softgarden")
    if not re.fullmatch(r"[A-Za-z0-9-]+", board):
        raise ValueError(f"Invalid Softgarden board handle: {board!r}")
    url = f"https://{board}.career.softgarden.de/jobs.feed.json"
    payload = fetch_json(url)
    if (
        not isinstance(payload, dict)
        or payload.get("@type") != "DataFeed"
        or not isinstance(payload.get("dataFeedElement"), list)
    ):
        raise ValueError(f"Softgarden board {board!r} returned an unexpected response")
    result = []
    for feed_item in payload["dataFeedElement"]:
        item = feed_item.get("item") if isinstance(feed_item, dict) else None
        if not isinstance(item, dict):
            continue
        locations = item.get("jobLocation") or []
        if isinstance(locations, dict):
            locations = [locations]
        location_parts = []
        for place in locations:
            if not isinstance(place, dict):
                continue
            address = place.get("address") or {}
            if isinstance(address, dict):
                for field in ("addressLocality", "addressRegion", "addressCountry"):
                    value = address.get(field)
                    if isinstance(value, dict):
                        value = value.get("name")
                    if value and str(value) not in location_parts:
                        location_parts.append(str(value))
        hiring_org = item.get("hiringOrganization") or {}
        identifier = item.get("identifier") or {}
        result.append({
            "title": item.get("title"),
            "company": (
                hiring_org.get("name") if isinstance(hiring_org, dict) else None
            ) or (
                identifier.get("name") if isinstance(identifier, dict) else None
            ) or board,
            "location": ", ".join(location_parts),
            "url": item.get("url"),
            "description": item.get("description"),
            "posted_at": item.get("datePosted"),
            "tags": item.get("industry") or "",
        })
    return result


def fetch_workable(account: str) -> list[dict[str, Any]]:
    board = validate_handle(account, "Workable")
    payload = fetch_json(f"https://apply.workable.com/api/v1/widget/accounts/{urllib.parse.quote(board)}")
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise ValueError(f"Workable account {board!r} returned an unexpected response")
    result = []
    for item in payload["jobs"]:
        locations = item.get("locations") or []
        if isinstance(locations, dict):
            locations = [locations]
        location_labels = []
        for location in locations:
            if not isinstance(location, dict) or location.get("hidden"):
                continue
            parts = [
                location.get("city"),
                location.get("region"),
                location.get("country") or COUNTRY_CODES.get(str(location.get("countryCode") or "").upper()),
            ]
            label = ", ".join(str(part) for part in parts if part)
            if label and label not in location_labels:
                location_labels.append(label)
        if not location_labels:
            location_labels = [
                ", ".join(str(item.get(field)) for field in ("city", "state", "country") if item.get(field))
            ]
        result.append({
            "title": item.get("title"),
            "company": payload.get("name") or board,
            "location": " / ".join(location_labels),
            "url": item.get("url") or item.get("shortlink"),
            "description": item.get("description") or "",
            "posted_at": item.get("published_on") or item.get("created_at"),
            "tags": " ".join(
                str(item.get(field) or "")
                for field in ("department", "function", "industry")
            ),
        })
    return result


def normalize_source_jobs(
    raw_jobs: list[dict[str, Any]], source: str, now: date
) -> list[dict[str, Any]]:
    normalized = []
    for raw in raw_jobs:
        job = make_job(
            raw.get("title"), raw.get("company"), raw.get("location"), raw.get("url"),
            raw.get("description"), raw.get("posted_at"), source, raw.get("tags", ""),
            domain_employer=raw.get("domain_employer") is True, now=now,
        )
        if job:
            normalized.append(job)
    return normalized


def identity(job: dict[str, Any]) -> str:
    url = canonical_url(str(job.get("url") or ""))
    if url:
        return url
    fields = (job.get("company", ""), job.get("title", ""), job.get("location", ""))
    return "|".join(re.sub(r"\W+", " ", str(field).casefold()).strip() for field in fields)


def deduplicate(
    jobs: list[dict[str, Any]], previous: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    previous_by_id = {identity(job): job for job in previous or []}
    unique: dict[str, dict[str, str]] = {}
    for job in jobs:
        key = identity(job)
        if key in previous_by_id:
            old_seen = parse_date(previous_by_id[key].get("first_seen"))
            if old_seen:
                job["first_seen"] = old_seen
        current = unique.get(key)
        if current is None or (job.get("posted_at") or "") > (current.get("posted_at") or ""):
            if current:
                job["first_seen"] = min(job["first_seen"], current["first_seen"])
            unique[key] = job
        elif current:
            current["first_seen"] = min(current["first_seen"], job["first_seen"])
    return sorted(unique.values(), key=lambda item: (item.get("posted_at") or item["first_seen"], item["title"].casefold()), reverse=True)


def merge_with_previous(
    current: list[dict[str, Any]], previous: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    merged = deduplicate(current, previous)
    current_ids = {identity(job) for job in merged}
    for old_job in previous:
        key = identity(old_job)
        title = str(old_job.get("title") or "")
        tags = str(old_job.get("tags") or "")
        domain_employer = str(old_job.get("domain_employer") or "").casefold() == "true"
        try:
            old_score = int(old_job.get("match_score", 0) or 0)
        except (TypeError, ValueError):
            old_score = 0
        score, reasons = profile_match_score(title, "", tags, domain_employer)
        try:
            old_version = int(old_job.get("profile_match_version", 0) or 0)
        except (TypeError, ValueError):
            old_version = 0
        if key not in current_ids and (
            (old_version == PROFILE_MATCH_VERSION and old_score > PROFILE_MATCH_THRESHOLD)
            or score > PROFILE_MATCH_THRESHOLD
        ):
            retained = dict(old_job)
            retained["match_score"] = (
                old_score if old_version == PROFILE_MATCH_VERSION else score
            )
            if old_version == PROFILE_MATCH_VERSION:
                retained["match_reasons"] = old_job.get("match_reasons") or reasons
            else:
                retained["match_reasons"] = reasons
            retained["profile_match_version"] = PROFILE_MATCH_VERSION
            retained["status"] = "retained"
            retained["last_seen"] = (
                parse_date(old_job.get("last_seen"))
                or parse_date(old_job.get("first_seen"))
                or parse_date(old_job.get("posted_at"))
                or ""
            )
            merged.append(retained)
            current_ids.add(key)
    return sorted(
        merged,
        key=lambda item: (
            int(item.get("match_score") or 0),
            item.get("posted_at") or item.get("first_seen") or "",
            str(item.get("title", "")).casefold(),
        ),
        reverse=True,
    )


def remove_expired(
    jobs: list[dict[str, Any]], today: date, max_age_days: int = MAX_AGE_DAYS
) -> list[dict[str, Any]]:
    cutoff = today - timedelta(days=max_age_days)
    retained = []
    for job in jobs:
        if job.get("status") == "active":
            retained.append(job)
            continue
        reference = (
            parse_date(job.get("last_seen"))
            or parse_date(job.get("first_seen"))
            or parse_date(job.get("posted_at"))
        )
        if reference and date.fromisoformat(reference) >= cutoff:
            retained.append(job)
    return retained


def build_stats(
    jobs: list[dict[str, Any]], today: date, updated_at: str | None = None
) -> dict[str, Any]:
    country_counts = {
        country: sum(job.get("country") == country for job in jobs)
        for country in COUNTRIES
    }
    source_counts: dict[str, int] = {}
    for job in jobs:
        source = job.get("source") or "Unknown"
        source_counts[source] = source_counts.get(source, 0) + 1
    companies = {str(job.get("company") or "").casefold() for job in jobs}
    return {
        "total_jobs": len(jobs),
        "active_jobs": sum(job.get("status", "active") == "active" for job in jobs),
        "retained_jobs": sum(job.get("status") == "retained" for job in jobs),
        "target_active_jobs": TARGET_ACTIVE_JOBS,
        "profile_match_threshold": PROFILE_MATCH_THRESHOLD,
        "profile_match_version": PROFILE_MATCH_VERSION,
        "profile_match_rule": f"strictly greater than {PROFILE_MATCH_THRESHOLD}%",
        "active_job_shortfall": max(
            0, TARGET_ACTIVE_JOBS - sum(job.get("status", "active") == "active" for job in jobs)
        ),
        "unique_companies": len(companies),
        "last_updated": updated_at or today.isoformat(),
        "retention_days": MAX_AGE_DAYS,
        "country_counts": country_counts,
        "source_counts": dict(sorted(source_counts.items())),
    }


def escape_cell(value: Any) -> str:
    return (
        str(value or "")
        .replace("|", "&#124;")
        .replace("[", r"\[")
        .replace("]", r"\]")
        .replace("\r", " ")
        .replace("\n", " ")
        .strip()
    )


def render_listings(jobs: list[dict[str, Any]], updated_at: str | None = None) -> str:
    active_count = sum(job.get("status", "active") == "active" for job in jobs)
    retained_count = len(jobs) - active_count
    countries = [
        (country, sum(job["country"] == country for job in jobs))
        for country in COUNTRIES
    ]
    opening_label = "active job" if active_count == 1 else "active jobs"
    lines: list[str] = [
        f"**{active_count} {opening_label} above {PROFILE_MATCH_THRESHOLD}% profile fit** · "
        f"**Target:** {TARGET_ACTIVE_JOBS} "
        f"(**shortfall: {max(0, TARGET_ACTIVE_JOBS - active_count)}**) · "
        f"**Retained:** {retained_count} · **Last scan:** {updated_at or 'date unavailable'} · "
        "**Refresh:** every 8 hours (UTC)",
        "",
        "[All jobs JSON](data/jobs.json) · [Country/source statistics](data/stats.json)",
        "",
        "Browse by country: " + " · ".join(
            f"[{country} ({count})](#{country.casefold()})"
            for country, count in countries
        ),
        "",
    ]
    for country in COUNTRIES:
        country_jobs = [job for job in jobs if job["country"] == country]
        lines.extend((f"### {country}", ""))
        if not country_jobs:
            lines.extend(("_No matching openings in the latest scan._", ""))
            continue
        lines.extend((
            "| Role | Fit | Why it matches | Company | Location | Posted | Status |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ))
        country_jobs.sort(
            key=lambda job: (
                int(job.get("match_score") or 0),
                job.get("posted_at") or job.get("first_seen") or "",
            ),
            reverse=True,
        )
        for job in country_jobs:
            title = escape_cell(job["title"])
            url = urllib.parse.quote(job["url"], safe=":/?#@!$&'*,;=+-%")
            posted = escape_cell(job.get("posted_at") or "Date not provided")
            status = "Retained" if job.get("status") == "retained" else "Active"
            score = job.get("match_score")
            fit = f"{score}%" if score not in (None, "") else "Not scored"
            reasons = job.get("match_reasons") or []
            if not isinstance(reasons, list):
                reasons = [str(reasons)]
            lines.append(
                f"| [{title}]({url}) | {escape_cell(fit)} | "
                f"{escape_cell('; '.join(str(reason) for reason in reasons))} | "
                f"{escape_cell(job['company'])} | "
                f"{escape_cell(job['location'])} | {posted} | {status} |"
            )
        lines.append("")
    return "\n".join(lines).strip()


def update_readme(path: Path, jobs: list[dict[str, Any]], updated_at: str | None = None) -> None:
    content = path.read_text(encoding="utf-8")
    start = content.find(START_MARKER)
    end = content.find(END_MARKER)
    if start < 0 or end < 0 or end <= start:
        raise ValueError(f"README must contain {START_MARKER} and {END_MARKER} in order")
    updated = content[: start + len(START_MARKER)] + "\n" + render_listings(jobs, updated_at) + "\n" + content[end:]
    path.write_text(updated, encoding="utf-8")


def load_previous(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise ValueError(f"Existing job data has an unexpected format: {path}")
    return [job for job in payload["jobs"] if isinstance(job, dict)]


def collect(config: dict[str, Any], today: date) -> tuple[list[dict[str, Any]], list[str]]:
    providers: list[tuple[str, Any]] = []
    if config.get("arbeitnow", True):
        providers.append(("Arbeitnow", fetch_arbeitnow))
    if config.get("knapp", True):
        providers.append(("KNAPP Careers", fetch_knapp))
    if config.get("tgw", True):
        providers.append(("TGW Careers", fetch_tgw))
    for key, label, fetcher in (
        ("softgarden_boards", "Softgarden", fetch_softgarden),
        ("greenhouse_boards", "Greenhouse", fetch_greenhouse),
        ("lever_sites", "Lever", fetch_lever),
        ("ashby_boards", "Ashby", fetch_ashby),
        ("workable_accounts", "Workable", fetch_workable),
    ):
        handles = config.get(key, [])
        if not isinstance(handles, list):
            raise ValueError(f"{key} must be a JSON array")
        for handle in handles:
            providers.append((f"{label}:{handle}", lambda handle=handle, fetcher=fetcher: fetcher(handle)))
    if not providers:
        raise ValueError("At least one job source must be enabled in the config")

    collected: list[dict[str, Any]] = []
    errors: list[str] = []
    for source, fetcher in providers:
        try:
            collected.extend(normalize_source_jobs(fetcher(), source, today))
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as error:
            message = f"{source}: {error}"
            errors.append(message)
            print(f"WARNING: {message}", file=sys.stderr)
    if not collected and len(errors) == len(providers):
        raise RuntimeError("Every configured source failed; refusing to publish an empty result")
    return collected, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--readme", type=Path, default=DEFAULT_README)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--stats", type=Path, default=DEFAULT_STATS)
    args = parser.parse_args(argv)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("Source config must be a JSON object")
        scan_time = datetime.now(timezone.utc)
        today = scan_time.date()
        updated_at = scan_time.strftime("%Y-%m-%d %H:%M UTC")
        collected, errors = collect(config, today)
        previous = load_previous(args.output)
        jobs = remove_expired(merge_with_previous(collected, previous), today)
        update_readme(args.readme, jobs, updated_at)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps({
                "updated_at": updated_at,
                "job_count": len(jobs),
                "profile_match_threshold": PROFILE_MATCH_THRESHOLD,
                "profile_match_version": PROFILE_MATCH_VERSION,
                "jobs": jobs,
            }, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        args.stats.parent.mkdir(parents=True, exist_ok=True)
        args.stats.write_text(
            json.dumps(build_stats(jobs, today, updated_at), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        fresh_ids = {identity(job) for job in collected}
        refreshed_count = sum(identity(job) in fresh_ids for job in jobs)
        retained_count = len(jobs) - refreshed_count
        print(
            f"Published {len(jobs)} matching jobs "
            f"({refreshed_count} refreshed, {retained_count} retained)."
        )
        if errors:
            print(f"{len(errors)} source(s) failed; see warnings above.", file=sys.stderr)
        return 0
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
