import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import job_tracker


class CountryFilterTests(unittest.TestCase):
    def test_detects_requested_countries(self):
        cases = {
            "Berlin, Germany": "Germany",
            "Wien, AT": "Austria",
            "Zürich, Switzerland": "Switzerland",
            "Amsterdam, Netherlands": "Netherlands",
            "Bruxelles, Belgique": "Belgium",
            "Luxembourg": "Luxembourg",
            "Paris, France": "France",
            "Warszawa, PL": "Poland",
            "Praha, Czech Republic": "Czechia",
            "Kraków, Polen": "Poland",
            "Brno, Tschechien": "Czechia",
            "København, Denmark": "Denmark",
        }
        for location, expected in cases.items():
            with self.subTest(location=location):
                self.assertEqual(job_tracker.find_country(location), expected)

    def test_rejects_non_neighbor_and_ambiguous_locations(self):
        self.assertIsNone(job_tracker.find_country("Stockholm, Sweden"))
        self.assertIsNone(job_tracker.find_country("Remote - Europe"))
        self.assertIsNone(job_tracker.find_country(""))


class RelevanceTests(unittest.TestCase):
    def test_accepts_material_flow_and_contextual_related_terms(self):
        accepted = (
            ("Material Flow Simulation Engineer", "", ""),
            ("Simulationsingenieur Intralogistik", "", ""),
            ("Produktionssimulationsingenieur", "", ""),
            ("Digitaler Zwilling für Logistikplanung", "", ""),
            ("Warehouse Simulation Consultant", "", ""),
            ("Production Digital Twin Engineer", "", ""),
            ("Logistics Planning Specialist", "", ""),
            ("Simulation Engineer", "Designing intralogistics systems", ""),
            ("Warehouse Simulation Software Developer", "Experience with FlexSim", ""),
            ("Mechanical Engineer", "Design material flow simulations for intralogistics systems", ""),
            ("Projektingenieur Materialflusssimulation", "", ""),
        )
        for title, description, tags in accepted:
            with self.subTest(title=title):
                self.assertTrue(job_tracker.is_relevant(title, description, tags))

    def test_rejects_generic_simulation_and_unrelated_roles(self):
        rejected = (
            ("Financial Simulation Analyst", "Monte Carlo modeling", ""),
            ("Software Engineer", "Build web applications with Python", ""),
            ("AnyLogic Developer", "Developing healthcare workflows", ""),
            ("Digital Twin Consultant", "Digital twins for building energy", ""),
            ("Digitaler Zwilling", "Property asset management", ""),
            ("Marketing Manager", "Our logistics teams plan production simulations", ""),
            ("Senior CAE and AI Expert", "Experience with manufacturing simulations", ""),
            ("Senior Comms Strategist", "Production content planning and simultaneous launches", ""),
            ("HR Specialist", "Join our intralogistics company and support HR operations", ""),
            ("Full Stack Developer", "Build software for our intralogistics business", ""),
            ("Evaluation Engineer, Applied AI", "AI for manufacturing and production planning", ""),
            ("Mechanical Engineer", "Design machines for manufacturing and production simulations", ""),
            ("Software Project Manager (Warehouse Management)", "", ""),
            ("Techniker AutoStore", "", ""),
            ("Einkaufsleiter (m/w/d) Intralogistik", "", ""),
            ("Key Account Manager (m/w/d) - Intralogistik", "", ""),
            ("Initiativbewerbung", "Material flow simulation", ""),
        )
        for title, description, tags in rejected:
            with self.subTest(title=title):
                self.assertFalse(job_tracker.is_relevant(title, description, tags))

    def test_simulation_software_keywords_require_a_relevant_job_context(self):
        tools = (
            "Plant Simulation", "Tecnomatix", "AnyLogic", "FlexSim", "ExtendSim",
            "Visual Components", "Simio", "Witness", "SimPy", "salabim",
        )
        for tool in tools:
            with self.subTest(tool=tool):
                score, reasons = job_tracker.profile_match_score(
                    "Simulation Engineer",
                    f"Model warehouse material flow with {tool} and discrete-event simulation.",
                )
                self.assertGreater(score, job_tracker.PROFILE_MATCH_THRESHOLD)
                self.assertTrue(any("simulation software" in reason for reason in reasons))
        self.assertFalse(job_tracker.is_relevant(
            "ExtendSim Developer", "Build healthcare workflow software."
        ))

    def test_profile_filter_includes_adjacent_manufacturing_and_analytics_roles(self):
        accepted = (
            (
                "Manufacturing Engineer",
                "Production-line optimization using Python, PLC, and Lean methods.",
            ),
            (
                "Systems Engineer",
                "Build a digital twin for manufacturing operations using Python.",
            ),
            (
                "Supply Chain Data Analyst",
                "Improve warehouse operations with Python, SQL, and Power BI.",
            ),
        )
        for title, description in accepted:
            with self.subTest(title=title):
                score, _ = job_tracker.profile_match_score(title, description)
                self.assertGreater(score, job_tracker.PROFILE_MATCH_THRESHOLD)

    def test_company_boilerplate_and_loosely_related_simulation_do_not_create_a_match(self):
        examples = (
            (
                "Computer Vision Engineer",
                "About Us: aerospace robotics. Work with simulation teams to deploy "
                "models into production-ready environments.",
            ),
            (
                "STEM Data Quality Analyst",
                "We serve finance, manufacturing, defense, and healthcare. "
                "Responsibilities: evaluate AI model data quality.",
            ),
            (
                "Cybersecurity Solutions Engineer",
                "Run email attack simulations and analyze software in production.",
            ),
            (
                "Project Manager",
                "Manage deployment projects for a warehouse automation company.",
            ),
        )
        for title, description in examples:
            with self.subTest(title=title):
                score, _ = job_tracker.profile_match_score(title, description)
                self.assertLessEqual(score, job_tracker.PROFILE_MATCH_THRESHOLD)
        project_manager_score, _ = job_tracker.profile_match_score(
            "Project Manager - Control Engineering",
            "Lead control projects using PLCs for warehouse automation.",
            "Project Management",
            domain_employer=True,
        )
        self.assertLessEqual(project_manager_score, job_tracker.PROFILE_MATCH_THRESHOLD)

    def test_domain_employer_matches_technical_roles_but_rejects_unrelated_functions(self):
        self.assertTrue(job_tracker.is_relevant(
            "Advanced Controls Commissioning Engineer", "", "IT & Software",
            domain_employer=True,
        ))
        self.assertFalse(job_tracker.is_relevant(
            "Solution Engineer", "", "Engineering", domain_employer=True,
        ))
        self.assertTrue(job_tracker.is_relevant(
            "Software Engineer - Fleet Management of Mobile Robotic Systems", "",
            "Development / Software / IT", domain_employer=True,
        ))
        self.assertFalse(job_tracker.is_relevant(
            "Software Test Engineer", "", "Development / Software / IT",
            domain_employer=True,
        ))
        self.assertFalse(job_tracker.is_relevant(
            "HR Specialist", "", "Internal Services", domain_employer=True,
        ))
        self.assertFalse(job_tracker.is_relevant(
            "Solution Designer", "", "Sales", domain_employer=True,
        ))


class JobLifecycleTests(unittest.TestCase):
    def test_normalizes_and_filters_jobs(self):
        job = job_tracker.make_job(
            "Materialfluss-Simulationsingenieur", "Example GmbH", "Berlin, DE",
            "https://jobs.example/role?utm_source=feed", "Materialflussplanung",
            "2026-12-01T10:00:00Z", "Example", now=date(2026, 12, 8),
        )
        self.assertIsNotNone(job)
        self.assertEqual(job["country"], "Germany")
        self.assertEqual(job["url"], "https://jobs.example/role")
        self.assertEqual(job["posted_at"], "2026-12-01")
        self.assertEqual(job["status"], "active")
        self.assertEqual(job["last_seen"], "2026-12-08")
        self.assertGreater(job["match_score"], job_tracker.PROFILE_MATCH_THRESHOLD)
        self.assertTrue(job["match_reasons"])
        self.assertIsNone(job_tracker.make_job(
            "Simulation Engineer", "Example", "Oslo, Norway", "https://jobs.example/other",
            "Discrete event simulation", None, "Example", now=date(2026, 12, 8),
        ))

    def test_job_filter_uses_a_strict_greater_than_70_boundary(self):
        job_args = (
            "Manufacturing Engineer", "Example", "Berlin, Germany",
            "https://jobs.example/role", "Manufacturing", None, "Example",
        )
        with patch.object(job_tracker, "profile_match_score", return_value=(70, ["fit evidence"])):
            self.assertIsNone(job_tracker.make_job(*job_args, now=date(2026, 12, 8)))
        with patch.object(job_tracker, "profile_match_score", return_value=(71, ["fit evidence"])):
            job = job_tracker.make_job(*job_args, now=date(2026, 12, 8))
        self.assertIsNotNone(job)
        self.assertEqual(job["match_score"], 71)

    def test_deduplicates_and_preserves_first_seen(self):
        first = {
            "title": "Flow Simulation Engineer", "company": "A", "location": "Berlin",
            "country": "Germany", "url": "https://jobs.example/1", "posted_at": "2026-12-01",
            "first_seen": "2026-12-02", "source": "one",
        }
        duplicate = dict(first, source="two", first_seen="2026-12-08", posted_at="2026-12-03")
        result = job_tracker.deduplicate([first, duplicate], [dict(first, first_seen="2026-11-30")])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["source"], "two")
        self.assertEqual(result[0]["first_seen"], "2026-11-30")

    def test_merge_keeps_unseen_previous_jobs_and_refreshes_matching_jobs(self):
        previous = [
            {
                "title": "Old role title", "company": "A", "location": "Berlin",
                "country": "Germany", "url": "https://jobs.example/1",
                "posted_at": "2026-12-01", "first_seen": "2026-12-02", "source": "Old",
            },
            {
                "title": "Intralogistics Planner", "company": "B", "location": "Paris",
                "country": "France", "url": "https://jobs.example/2",
                "posted_at": "2026-12-03", "first_seen": "2026-12-03", "source": "Previous",
            },
            {
                "title": "HR Specialist", "company": "C", "location": "Berlin",
                "country": "Germany", "url": "https://jobs.example/3",
                "posted_at": "2026-12-04", "first_seen": "2026-12-04", "source": "Previous",
            },
        ]
        current = [{
            "title": "Updated role title", "company": "A", "location": "Berlin, Germany",
            "country": "Germany", "url": "https://jobs.example/1",
            "posted_at": "2026-12-01", "first_seen": "2026-12-08", "source": "Current",
        }]
        result = job_tracker.merge_with_previous(current, previous)
        self.assertEqual(len(result), 2)
        updated = next(job for job in result if job["url"] == "https://jobs.example/1")
        self.assertEqual(updated["title"], "Updated role title")
        self.assertEqual(updated["source"], "Current")
        self.assertEqual(updated["first_seen"], "2026-12-02")
        self.assertIn("https://jobs.example/2", {job["url"] for job in result})
        self.assertNotIn("https://jobs.example/3", {job["url"] for job in result})
        retained = next(job for job in result if job["url"] == "https://jobs.example/2")
        self.assertEqual(retained["status"], "retained")
        self.assertEqual(retained["last_seen"], "2026-12-03")

    def test_retained_jobs_recalculate_score_and_reasons_after_match_rule_changes(self):
        previous = [{
            "title": "Intralogistics Planner",
            "company": "Example",
            "location": "Berlin",
            "country": "Germany",
            "url": "https://jobs.example/planner",
            "first_seen": "2026-12-01",
            "last_seen": "2026-12-07",
            "posted_at": "2026-12-01",
            "status": "active",
            "source": "Example",
            "tags": "",
            "domain_employer": "false",
            "match_score": 99,
            "match_reasons": ["stale scoring explanation"],
            "profile_match_version": job_tracker.PROFILE_MATCH_VERSION - 1,
        }]
        retained = job_tracker.merge_with_previous([], previous)[0]
        self.assertEqual(retained["status"], "retained")
        self.assertEqual(retained["match_score"], 75)
        self.assertNotIn("stale scoring explanation", retained["match_reasons"])
        self.assertEqual(
            retained["profile_match_version"], job_tracker.PROFILE_MATCH_VERSION
        )

    def test_removes_jobs_older_than_retention_window(self):
        jobs = [
            {"posted_at": "2026-11-08", "first_seen": "2026-11-08"},
            {"posted_at": "", "first_seen": "2026-11-09"},
            {"posted_at": "", "first_seen": "2026-11-01"},
        ]
        result = job_tracker.remove_expired(jobs, date(2026, 12, 8))
        self.assertEqual(len(result), 2)

    def test_active_jobs_are_kept_and_retained_jobs_expire_from_last_seen(self):
        jobs = [
            {"status": "active", "posted_at": "2026-09-01", "last_seen": "2026-12-08"},
            {"status": "retained", "posted_at": "2026-09-01", "last_seen": "2026-11-09"},
            {"status": "retained", "posted_at": "2026-12-01", "last_seen": "2026-11-07"},
        ]
        result = job_tracker.remove_expired(jobs, date(2026, 12, 8))
        self.assertEqual(result, jobs[:2])

    def test_updates_only_the_readme_listing_region(self):
        with tempfile.TemporaryDirectory() as directory:
            readme = Path(directory) / "README.md"
            readme.write_text(
                "Intro\n<!-- jobs:start -->\nold listing\n<!-- jobs:end -->\nFooter\n",
                encoding="utf-8",
            )
            job_tracker.update_readme(readme, [])
            content = readme.read_text(encoding="utf-8")
            self.assertIn("Intro\n", content)
            self.assertIn("Footer\n", content)
            self.assertIn("No matching openings", content)
            self.assertNotIn("old listing", content)

    def test_listing_output_escapes_untrusted_markdown_fields(self):
        rendered = job_tracker.render_listings([{
            "title": "Flow [Simulation] Engineer",
            "company": "Example | GmbH",
            "location": "Berlin",
            "country": "Germany",
            "url": "https://jobs.example/role_(one)?ref=source",
            "posted_at": "2026-12-01",
            "first_seen": "2026-12-02",
            "source": "Example",
        }])
        self.assertIn(r"[Flow \[Simulation\] Engineer](https://jobs.example/role_%28one%29?ref=source)", rendered)
        self.assertIn("Example &#124; GmbH", rendered)

    def test_dashboard_shows_job_count_scan_time_and_country_navigation(self):
        rendered = job_tracker.render_listings([{
            "title": "Flow Simulation Engineer",
            "company": "Example",
            "location": "Berlin, Germany",
            "country": "Germany",
            "url": "https://jobs.example/role",
            "posted_at": "2026-12-01",
            "first_seen": "2026-12-02",
            "source": "Example",
            "match_score": 82,
            "match_reasons": ["Direct simulation domain"],
        }], "2026-12-08")
        self.assertIn("**1 active job above 70% profile fit**", rendered)
        self.assertIn("82%", rendered)
        self.assertIn("Direct simulation domain", rendered)
        self.assertIn("**Target:** 50 (**shortfall: 49**)", rendered)
        self.assertIn("**Last scan:** 2026-12-08", rendered)
        self.assertIn("[Germany (1)](#germany)", rendered)

    def test_dashboard_and_stats_include_empty_target_countries(self):
        rendered = job_tracker.render_listings([], "2026-12-08")
        for country in job_tracker.COUNTRIES:
            with self.subTest(country=country):
                self.assertIn(f"### {country}", rendered)
                self.assertIn(f"[{country} (0)](#{country.casefold()})", rendered)
        self.assertIn("_No matching openings in the latest scan._", rendered)

    def test_stats_count_jobs_by_country_and_source(self):
        jobs = [
            {"country": "Germany", "source": "Workable:exotec", "company": "Example"},
            {"country": "Germany", "source": "Workable:exotec", "company": "Example"},
            {"country": "France", "source": "Arbeitnow", "company": "Another"},
        ]
        stats = job_tracker.build_stats(jobs, date(2026, 12, 8), "2026-12-08 10:00 UTC")
        self.assertEqual(stats["total_jobs"], 3)
        self.assertEqual(stats["active_jobs"], 3)
        self.assertEqual(stats["retained_jobs"], 0)
        self.assertEqual(stats["target_active_jobs"], 50)
        self.assertEqual(stats["profile_match_threshold"], 70)
        self.assertEqual(stats["active_job_shortfall"], 47)
        self.assertEqual(stats["unique_companies"], 2)
        self.assertEqual(stats["country_counts"]["Germany"], 2)
        self.assertEqual(stats["country_counts"]["Denmark"], 0)
        self.assertEqual(stats["source_counts"]["Workable:exotec"], 2)
        self.assertEqual(stats["last_updated"], "2026-12-08 10:00 UTC")

    def test_softgarden_feed_normalizes_public_jobpostings(self):
        payload = {
            "@type": "DataFeed",
            "dataFeedElement": [{
                "@type": "DataFeedItem",
                "item": {
                    "@type": "JobPosting",
                    "title": "Intralogistics Simulation Engineer",
                    "url": "https://careers.example/jobs/123",
                    "datePosted": "2026-12-01T10:00:00Z",
                    "description": "Material flow simulation",
                    "hiringOrganization": {"name": "Example Intralogistics"},
                    "jobLocation": {
                        "@type": "Place",
                        "address": {
                            "addressLocality": "Graz",
                            "addressRegion": "Styria",
                            "addressCountry": "Österreich",
                        },
                    },
                },
            }],
        }
        with patch.object(job_tracker, "fetch_json", return_value=payload) as fetch:
            jobs = job_tracker.fetch_softgarden("intralogistics-hoermann-gruppe")
        fetch.assert_called_once_with(
            "https://intralogistics-hoermann-gruppe.career.softgarden.de/jobs.feed.json"
        )
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["company"], "Example Intralogistics")
        self.assertEqual(jobs[0]["location"], "Graz, Styria, Österreich")

    def test_workable_feed_normalizes_public_job_listings(self):
        payload = {
            "name": "Example Automation",
            "jobs": [{
                "title": "Material Flow Simulation Engineer",
                "url": "https://apply.workable.com/j/123",
                "published_on": "2026-12-01",
                "country": "Austria",
                "city": "Graz",
                "locations": [{
                    "country": "Austria",
                    "countryCode": "AT",
                    "city": "Graz",
                    "region": "Styria",
                    "hidden": False,
                }],
                "industry": "Logistics and Supply Chain",
            }],
        }
        with patch.object(job_tracker, "fetch_json", return_value=payload) as fetch:
            raw_jobs = job_tracker.fetch_workable("example")
        fetch.assert_called_once_with(
            "https://apply.workable.com/api/v1/widget/accounts/example"
        )
        jobs = job_tracker.normalize_source_jobs(raw_jobs, "Workable:example", date(2026, 12, 8))
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["company"], "Example Automation")
        self.assertEqual(jobs[0]["country"], "Austria")
        self.assertEqual(jobs[0]["location"], "Graz, Styria, Austria")

    def test_knapp_feed_parses_official_active_job_cards(self):
        payload = """
        <h3 class="country-name">Austria</h3>
        <a class="job table-row" href="https://www.knapp.com/en/jobs/controls-engineer/"
           data-function="Engineering (Electrical/Mechanical)" data-location-id="Hart bei Graz">
          <div class="job-name">Advanced Controls Commissioning Engineer</div>
          <div class="job-company">KNAPP AG</div>
          <div class="job-location">Hart bei Graz</div>
        </a>
        """
        with patch.object(job_tracker, "fetch_html", return_value=payload) as fetch:
            raw_jobs = job_tracker.fetch_knapp()
        fetch.assert_called_once_with("https://www.knapp.com/en/career/jobs/")
        jobs = job_tracker.normalize_source_jobs(
            raw_jobs, "KNAPP Careers", date(2026, 12, 8)
        )
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["country"], "Austria")
        self.assertEqual(jobs[0]["location"], "Hart bei Graz, Austria")
        self.assertEqual(jobs[0]["company"], "KNAPP AG")
        self.assertEqual(jobs[0]["domain_employer"], "true")

    def test_tgw_feed_parses_description_and_location_from_official_job_cards(self):
        payload = """
        <a class="jobItem" href="https://www.tgw-group.com/en/career/jobs/detail/engineer/"
           title="Process Engineer Realization"
           data-job-description="Design warehouse automation systems and logistics processes.">
          <div class="jobListWrapper">
            <div class="jobListPart">Process Engineer Realization</div>
            <div class="jobListPart">Wels, Austria</div>
            <div class="jobListPart">Project Management</div>
            <div class="jobListPart">Experienced Professionals</div>
          </div>
        </a>
        """
        with patch.object(job_tracker, "fetch_html", return_value=payload) as fetch:
            raw_jobs = job_tracker.fetch_tgw()
        fetch.assert_called_once_with("https://www.tgw-group.com/en/career/jobs/")
        jobs = job_tracker.normalize_source_jobs(
            raw_jobs, "TGW Careers", date(2026, 12, 8)
        )
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["country"], "Austria")
        self.assertEqual(jobs[0]["location"], "Wels, Austria")
        self.assertEqual(jobs[0]["status"], "active")
        self.assertEqual(jobs[0]["domain_employer"], "true")


if __name__ == "__main__":
    unittest.main()
