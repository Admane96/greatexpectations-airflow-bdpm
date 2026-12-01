# French Medicines Database – Data Quality Monitoring with Great Expectations, PostgreSQL and Airflow

[![BDPM Data Quality](../../actions/workflows/data-quality.yml/badge.svg)](../../actions/workflows/data-quality.yml)

Automated **data quality monitoring of the Base de données publique des médicaments (BDPM)**, the official French
database of medicines published by the ANSM, the HAS and the national health insurance: 15,845 medicines,
20,880 boxes with their prices, compositions, HAS opinions, generic groups, shortages… in 10 linked files.

Every month the database is downloaded, its files are checked, loaded into **PostgreSQL**, validated with
**83 Great Expectations rules**, compared with the previous version, and a report is published.
The whole run is orchestrated by an **Apache Airflow** DAG.

The checks found **27 kinds of defects in the official data, 4 in the files themselves and 3 in the official
documentation** – including a price format that breaks naive parsing and a shortage list naming medicines
that are not in the database.

> Portfolio project by **Amine Admane** – QA / Test Automation, with a background in pharmaceutical engineering.
> Live reports: [amineadmane.fr/greatexpectations-airflow-bdpm](http://amineadmane.fr/greatexpectations-airflow-bdpm/)

---

## What this project demonstrates

| Skill | Where to look |
|---|---|
| **Great Expectations (GX Core 1.x)** | [`bdpm/expectations.py`](bdpm/expectations.py): 83 expectations in 20 suites, written as code, with tolerances (`mostly`) and Data Docs |
| **Data quality dimensions** | Completeness, validity, consistency, uniqueness, timeliness, referential integrity – every expectation is tagged |
| **Domain knowledge (pharma)** | CIS / CIP13 codes, EAN-13 check digit, ATC codes, reimbursement rates, HAS SMR / ASMR opinions, originator vs generics, shortages |
| **PostgreSQL / SQL** | Raw, typed (`clean`) and rules (`quality`) layers, `COPY`, views, a SQL function, correlated sub-queries, regular expressions with look-ahead |
| **Orchestration** | [`dags/bdpm_quality.py`](dags/bdpm_quality.py): Airflow 3 DAG (TaskFlow API), monthly schedule, retries, quality gate, `airflow dags test` in CI |
| **Data monitoring** | [`bdpm/compare.py`](bdpm/compare.py): changes between versions (medicines added/removed, prices, shortages, volumes, file format) with alert thresholds |
| **File-level checks** | [`bdpm/fileformat.py`](bdpm/fileformat.py): encodings, line endings, field counts – what a database cannot see |
| **Mutation testing for data** | 11 defects injected into a copy of the data: the validation must fail on exactly those 11 rules |
| **Reproducibility** | A reference version kept in the repository with SHA-256 checksums, plus a live check of the official website |
| **Reporting** | A one-page scorecard, Great Expectations Data Docs, a pytest-html report, alerts on the CI run page |
| **CI/CD** | [GitHub Actions](.github/workflows/data-quality.yml) with a PostgreSQL service container, separate jobs for the code and for the source |
| **Documentation** | [`docs/TEST_CASES_EXPLAINED.md`](docs/TEST_CASES_EXPLAINED.md) – every check explained, findings, problems solved |

## How it works

```
                 Airflow DAG "bdpm_quality" (monthly, the 25th)
 ┌──────────┐   ┌─────────────┐   ┌────────┐   ┌──────────────┐   ┌─────────┐   ┌──────────────┐
 │ extract  │──►│ check_files │──►│  load  │──►│   validate   │──►│ report  │──►│ quality_gate │
 │ official │   │ encoding,   │   │ Postgre│   │ 83 Great     │   │ score-  │   │ fails the run│
 │ website  │   │ endings,    │   │ SQL    │   │ Expectations │   │ card +  │   │ on any alert │
 │ or ref.  │   │ fields      │   │ raw /  │   ├──────────────┤   │ Data    │   └──────────────┘
 └──────────┘   └─────────────┘   │ clean /│──►│   compare    │──►│ Docs    │
                                  │ quality│   │ with the     │   └─────────┘
                                  └────────┘   │ reference    │
                                               └──────────────┘
```

Two kinds of runs, on purpose:

| | Reference run | Live run |
|---|---|---|
| Data | The November 2026 version kept in the repository (checksums) | Downloaded from the official website |
| Question | Does **my code** still work? | Has **the source** changed or degraded? |
| When | Every push and every weekday | Every weekday (and monthly in Airflow) |
| A failure means | A bug in the pipeline: the build is red | An alert about the data: reported, does not block the code |

## Test coverage

**169 pytest tests** (the 83 expectations are listed one by one) plus the end-to-end Airflow run in CI.

| Test file | Tests | Content |
|---|---:|---|
| `test_files.py` | 36 | Checksums, encodings and line endings pinned per file, field counts, accents, readers, format drift alert |
| `test_expectations.py` | 86 | The whole reference passes; one test per expectation; every tolerated defect is documented |
| `test_parsing.py` | 13 | French prices (`1,234,56` = 1234.56), harmonised rates, EAN-13 check digit, dates |
| `test_anomaly_injection.py` | 13 | 11 injected defects caught, no false alarm |
| `test_compare.py` | 7 | A simulated next month (exact changes found) and a truncated download (alerts raised) |
| `test_dag.py` | 12 | DAG loads, schedule, tasks, dependencies, retries, parameters |
| `test_report.py` | 2 | Full run end to end, report and JSON results |

## Main findings in the official data (version of 20/11/2026)

| Finding | Rows |
|---|---:|
| Every holder name starts with a space | 15,845 (100 %) |
| Substance codes used under several names | 8,275 composition rows |
| HAS opinions without a link to the full opinion | 3,623 |
| Reimbursement rates written in two ways (`65%` and `65 %`) | 2,589 |
| Compositions without dosage | 2,843 |
| Medicines without any box | 1,237 |
| Prices above 999 € with a comma for thousands **and** decimals (`1,234,56`) | 507 |
| Generic groups with no originator (11) or several (130) | 141 groups |
| Shortages starting after their last update | 47 |
| Shortages for medicines that are not in the database | 26 |
| Boxes declared marketed while their medicine is "not marketed" | 18 |
| Public price ≠ medicine price + dispensing fee | 5 |
| Boxes reimbursed at 35 %, not a national rate | 4 |
| Lines broken by a stray carriage return in the prescription file | 3 |

Files: 8 files in Windows-1252 and 2 in UTF-8, one file with Unix line endings, one without a final end of line.
Documentation: therapeutic fractions documented as "ST" but coded "FT", and two other inconsistencies.

## Project structure

```
bdpm/
├── sources.py         The 10 files, their columns (official order) and the reference checksums
├── extract.py         Reference snapshot (zip in the repo) or live download
├── fileformat.py      File-level profile: encoding, line endings, fields per line
├── load.py            PostgreSQL loading (COPY) and the typed views
├── sql/quality_views.sql   Cross-table and business rules, materialised for Great Expectations
├── expectations.py    The Great Expectations suites
├── validate.py        Builds the GX project from code, runs the checkpoint, Data Docs
├── compare.py         Changes between two versions, with alert thresholds
├── report.py          Scorecard (Jinja2 template in templates/)
└── run.py             The steps, called by the DAG or from the command line
dags/bdpm_quality.py   Airflow DAG
snapshots/             Reference version (official files, zipped, untouched)
tests/                 pytest suites
```

## Run it locally

Requirements: Docker (for PostgreSQL) and Python 3.12.

```bash
docker compose up -d
pip install -r requirements.txt --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt

python -m bdpm.run --source reference        # whole run without Airflow, report in reports/index.html
python -m bdpm.run --source live             # same on the latest official version
pytest                                       # 169 tests

# With Airflow
export AIRFLOW_HOME=$PWD/airflow-home AIRFLOW__CORE__DAGS_FOLDER=$PWD/dags PYTHONPATH=$PWD
airflow db migrate
airflow dags test bdpm_quality -c '{"source": "reference"}'
```

## Design decisions

- **Tolerances that mean something.** A rule broken by the source itself gets a `mostly` just below today's level:
  the known defect is documented, and the run fails if it gets worse. Rules that must never be broken have none.
  A test checks that every tolerance comes with a written finding.
- **Raw data kept as published.** Values are loaded as text, exactly as in the files, so the expectations see the real
  defects; a typed layer (`clean`) is built on top, never in place.
- **File checks before the database.** Encodings and broken lines are invisible once loaded, and a wrong guess
  silently corrupts every accent: they are checked on the raw bytes first.
- **A reference AND a live run.** The reference makes every result reproducible and tells code bugs apart from data
  changes; the live run is the actual monitoring.
- **Expectations as code.** The GX project is rebuilt from `expectations.py` at every run: rules are reviewed in pull
  requests and nothing is edited by hand in a generated folder.

Source data: [base-donnees-publique.medicaments.gouv.fr](https://base-donnees-publique.medicaments.gouv.fr) –
ANSM, HAS, UNCAM – Licence Ouverte. Version of 20/11/2026, downloaded on 01/12/2026.
