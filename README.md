# Material Flow Simulation Jobs

A regularly refreshed tracker for material-flow-simulation and closely related logistics, intralogistics, warehouse, and production-simulation roles in Germany and its neighboring countries: Austria, Switzerland, the Netherlands, Belgium, Luxembourg, France, Poland, Czechia, and Denmark. This repository's README is the live dashboard; matching jobs are grouped by country with direct application links.

The collector uses Arbeitnow's public job-board API, verified HÖRMANN Intralogistics Softgarden, Mujin Lever, and Exotec Workable feeds, plus optional Greenhouse and Ashby APIs. It does not scrape LinkedIn, Indeed, or other sites that prohibit automated access. Results are filtered by location and role relevance, deduplicated, and retained across scans for up to 30 days, including when a source temporarily omits a listing. Listings are snapshots of public job-board data; apply through the employer's original posting.

## Live job dashboard

<!-- jobs:start -->
**1 matching opening** · **Last scan:** 2026-12-08 10:43 UTC · **Refresh:** every 8 hours (UTC) · **Retention:** 30 days

[All jobs JSON](data/jobs.json) · [Country/source statistics](data/stats.json)

Browse by country: [Germany (0)](#germany) · [Austria (0)](#austria) · [Switzerland (1)](#switzerland) · [Netherlands (0)](#netherlands) · [Belgium (0)](#belgium) · [Luxembourg (0)](#luxembourg) · [France (0)](#france) · [Poland (0)](#poland) · [Czechia (0)](#czechia) · [Denmark (0)](#denmark)

### Germany

_No matching openings in the latest scan._

### Austria

_No matching openings in the latest scan._

### Switzerland

| Role | Company | Location | Posted |
| --- | --- | --- | --- |
| [Software Project Manager (Warehouse Management)](https://www.arbeitnow.ch/jobs/companies/swisspeak-partners-gmbh/software-project-manager-warehouse-management-zurich-352534) | SwissPeak Partners GmbH | Zurich, Zürich, Switzerland | 2026-12-08 |

### Netherlands

_No matching openings in the latest scan._

### Belgium

_No matching openings in the latest scan._

### Luxembourg

_No matching openings in the latest scan._

### France

_No matching openings in the latest scan._

### Poland

_No matching openings in the latest scan._

### Czechia

_No matching openings in the latest scan._

### Denmark

_No matching openings in the latest scan._
<!-- jobs:end -->

## Sources and configuration

`job_sources.json` enables the Arbeitnow feed, the verified Softgarden board handle `intralogistics-hoermann-gruppe`, the verified Lever site `mujininc`, and the verified Workable account `exotec`. HÖRMANN's [official Intralogistics career page](https://www.hoermann-intralogistics.com/de/company/karriere) links to this board; its public [active-jobs JSON feed](https://intralogistics-hoermann-gruppe.career.softgarden.de/jobs.feed.json) was validated and publishes Schema.org `JobPosting` records. Mujin's public [Lever postings API](https://api.lever.co/v0/postings/mujininc?mode=json) was validated and includes Netherlands openings; postings in other countries are discarded. Exotec's official career page links to its [public Workable board](https://apply.workable.com/exotec/), whose public [job-feed API](https://apply.workable.com/api/v1/widget/accounts/exotec) was validated. That feed provides job metadata rather than descriptions, so the role filter relies on its titles and available category fields. Every listing passes the same role and country filters.

The Greenhouse and Ashby arrays are intentionally empty: no additional material-flow/intralogistics employer handles for those APIs were verified for this setup. GEBHARDT's official portal is hosted by SAP SuccessFactors, for which a stable public feed was not verified. Add only handles linked from an employer's official career page and validated against its public API. The collector does not infer or guess handles and requires no API keys or secrets. Coverage is not exhaustive, and countries with no matching source postings may have no listings.

Every target country is shown in the dashboard, including an explicit no-results message when a scan finds no matching openings there. Country and source totals are published in [`data/stats.json`](data/stats.json), and all current listings are in [`data/jobs.json`](data/jobs.json).

The workflow scans every 8 hours (UTC), runs on relevant source/code changes, and can also be started manually from the Actions tab. Each run tests the collector, refreshes the job data, statistics, and dashboard, then commits changed results. The keyword taxonomy and supported countries live in `scripts/job_tracker.py`.

## Matching scope

The filter recognizes English and German wording for material flow/materialfluss, intralogistics/intralogistik, logistics and warehouse simulation, discrete-event simulation in a logistics/production context, production and plant simulation, logistics planning, contextual digital-twin roles, and common simulation tools such as AnyLogic, FlexSim, Siemens Plant Simulation/Tecnomatix, Visual Components, Simio, and Witness. Tool names or generic simulation wording alone do not qualify a listing.
