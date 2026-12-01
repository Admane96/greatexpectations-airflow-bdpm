# Test Cases Explained

This document describes every automated check of this project: **what** it checks, **how**, and **why** it matters.

**In numbers:** 83 Great Expectations rules in 20 suites, 169 pytest tests, an Airflow DAG run end to end in CI;
34 defects found (27 in the data, 4 in the files, 3 in the official documentation).

---

## 1. The data and why it matters

The **Base de données publique des médicaments (BDPM)** is the official French reference on medicines, published by
the ANSM (medicines agency), the HAS (health technology assessment) and the national health insurance. Pharmacy
software, hospital systems, apps and researchers reuse it every month. A defect in it travels into all of them.

It comes as **10 tab-separated text files without header**, linked by the **CIS code** (one medicine) and, for the
HAS opinions, by the **HAS file code**:

| File | Table | Rows | Content |
|---|---|---:|---|
| CIS_bdpm.txt | specialites | 15,845 | Medicines: name, form, routes, authorisation, marketing state, holders |
| CIS_CIP_bdpm.txt | presentations | 20,880 | Boxes: CIP7/CIP13 codes, prices, reimbursement rates |
| CIS_COMPO_bdpm.txt | compositions | 32,297 | Active substances and dosages |
| CIS_HAS_SMR_bdpm.txt | avis_smr | 15,595 | HAS opinions on the medical benefit |
| CIS_HAS_ASMR_bdpm.txt | avis_asmr | 10,146 | HAS opinions on the improvement of medical benefit |
| HAS_LiensPageCT_bdpm.txt | liens_avis_ct | 10,510 | Links to the full opinions |
| CIS_GENER_bdpm.txt | groupes_generiques | 10,745 | Generic groups: originator (princeps) and generics |
| CIS_CPD_bdpm.txt | conditions_prescription | 28,516 | Prescription and dispensing conditions |
| CIS_CIP_Dispo_Spec.txt | disponibilite | 725 | Shortages and supply tensions |
| CIS_MITM.txt | mitm | 7,855 | Medicines of major therapeutic interest |

**Reference version:** database of 20/11/2026, downloaded on 01/12/2026, kept zipped in `snapshots/` with the SHA-256
of every file. **Live version:** downloaded from the official website by the monitoring job.

## 2. How the pipeline is organised

1. **extract** – unzip the reference (and verify the checksums) or download the 10 official files.
2. **check_files** – profile each file on its raw bytes: encoding, line endings, last line, fields per line.
3. **load** – load into PostgreSQL in three layers:
   - `raw.<table>`: every value exactly as published (text), plus the snapshot name, line number and field count;
   - `clean.<table>`: typed views (prices as numbers, dates as dates, trimmed text);
   - `quality.<table>`: one boolean column per cross-table or business rule, computed once.
4. **validate** – run the Great Expectations checkpoint (20 suites) and build the Data Docs.
5. **compare** – compare with the reference version (live runs only).
6. **report** – the scorecard and the Data Docs; then a **quality gate** fails the Airflow run on any alert.

Each step is a plain Python function in `bdpm/run.py`: the DAG calls them one task each, the command line in a row,
and the tests directly.

---

## 3. File checks (`tests/test_files.py`, 36 tests)

**Reference integrity (10 tests)** – every reference file still has its SHA-256 fingerprint. The tests always run on
exactly the bytes downloaded from the official website.

**Known format of each file (10 tests)** – encoding and line ending are pinned per file. The official description does
not say which encoding is used, and the files differ: 8 are Windows-1252, 2 are UTF-8 (the presentations and links
files), and the presentations file alone uses Unix line endings.

**Fields per line (9 tests)** – every line has the number of fields of the official description.

**Characterization of two file defects:**
- the prescription file has 3 broken lines: three conditions end with two carriage returns (`\r\r\n`), which
  creates a fake empty line after each of them (lines 28,001, 28,003 and 28,005);
- `CIS_MITM.txt` is the only file whose last line has no end-of-line character.

**Accents** – "comprimé" stays "comprimé" in both encodings; no "comprimÃ©" (the classic UTF-8 / Windows-1252 mix-up).

**Readers (3 unit tests)** – decoding (UTF-8 first, then Windows-1252), Windows and Unix line endings, a short line
padded while its real field count is kept.

**Format drift alert** – if the provider re-encodes a file (simulated: CIS_bdpm.txt converted to UTF-8), the run
raises "CIS_bdpm.txt: encoding changed from cp1252 to utf-8".

## 4. Great Expectations rules (`tests/test_expectations.py`, 86 tests)

The 83 expectations live in `bdpm/expectations.py`, as code. Each has a plain-language description, a quality
dimension, and – when the source breaks it – a written **finding**. The **tolerance** is the GX `mostly` parameter:
`mostly=0.92` means at least 92 % of the rows must pass. Rules the source must never break have no tolerance.
For known defects, the tolerance sits just below today's level: the run fails if the defect gets worse.

pytest runs the checkpoint once, then has **one test per expectation**, plus:
- the whole reference passes (83 / 83);
- every expectation has a description and a dimension;
- every rule with a tolerance documents its finding (a tolerance without explanation would hide a defect).

### Rules per table (summary)

| Suite | What is checked |
|---|---|
| specialites | 10,000–25,000 medicines, 12 fields per line, CIS filled in / 8 digits / unique, name filled in, authorisation date format, known values for status, marketing state, BDM status and black triangle, no leading spaces, no double spaces |
| specialites_rules | European number if and only if centralised procedure, authorisation date not in the future, every medicine has a composition and at least one box |
| presentations | 13 fields, CIS / CIP7 / CIP13 formats, CIP7 and CIP13 unique, known statuses, approval for hospitals oui/non/inconnu, French price format, rate spelling |
| presentations_rules | EAN-13 check digit of the CIP13, CIP13 contains the CIP7, price if and only if reimbursed, public price = price + dispensing fee, national rates only, box linked to a known medicine, declaration not in the future, marketing state consistent with the medicine |
| compositions (+ rules) | 8 fields, formats, component nature SA/FT, dosage filled in, linked to a medicine, one name per substance code |
| avis_smr / avis_asmr (+ rules) | 6 fields, CIS and HAS file code formats, date format, known opinion values, date between 2002 and today, link to the full opinion, opinion about a medicine of the database |
| liens_avis_ct | HAS file code format, https link to has-sante.fr, one link per file |
| groupes_generiques (+ rules) | 5 fields, generic type 0/1/2/4 (official list), CIS format, exactly one originator per group |
| conditions_prescription | 2 fields, CIS format, no hidden control character |
| disponibilite (+ rules) | 8 fields, status 1–4, label matching the code, ANSM link, back-in-stock date if and only if status 4, start not after the last update, medicine and box exist, start not in the future |
| mitm (+ rules) | 7 fields, unique CIS, WHO ATC code format, date format, https, link to its own page, medicine exists, same name as in the medicines file |

**Cross-table and business rules** cannot be expressed on one column, so `bdpm/sql/quality_views.sql` computes them
in SQL (for example, `quality.ean13_is_valid()` recomputes the barcode check digit) and stores one boolean per rule;
GX then measures each boolean with its tolerance. The views are materialised once per load: the first version
recomputed them for every expectation and took more than 5 minutes (see section 9).

## 5. Typed layer (`tests/test_parsing.py`, 13 tests)

- **French prices** – five cases including `1,234,56` → 1234.56 and `66,596,25` → 66596.25: only the last comma is
  the decimal separator. A naive replacement of commas by dots would turn 507 prices into errors or wrong numbers.
- No published price is lost by the conversion; the most expensive box is read as 66,596.25 €.
- Rates `65 %` and `65%` become one spelling in the clean view.
- EAN-13 check digit function: a real CIP13 is valid; a changed last digit, 12 digits or letters are not.
- Dates are converted (no opinion date lost).

## 6. Do the rules really catch defects? (`tests/test_anomaly_injection.py`, 13 tests)

A rule that never fails proves nothing. The reference is copied as a "mutant" snapshot and **11 defects** are
injected: a duplicated CIS, a line with 11 fields, a CIP13 with a wrong check digit, a price with a dot, 20 boxes at a
45 % rate, an "ST" component, an opinion dated 2031, a generic type 3, a shortage label that does not match its code,
a MITM link pointing to another medicine – and a **tolerated defect made worse**: removing the boxes of 400 more
medicines takes "medicines without box" from 7.8 % to 10.3 %, above its 8 % tolerance.

The validation must fail on **exactly** these 11 expectations: each one catches its defect (11 tests), and no other
expectation fails (no false alarm).

## 7. Monitoring between versions (`tests/test_compare.py`, 7 tests)

`bdpm/compare.py` compares a new version with the reference: row counts per table (alert above ±10 %), medicines
added and removed (alert above 2 % removed), medicines no longer marketed, box prices changed (alert above ±50 %),
new shortage notices.

- **A normal month** is simulated: 10 medicines removed, 3 added, 4 no longer marketed, 6 prices +5 %, 2 prices ×3,
  2 new shortages. The comparison finds exactly these changes and raises only one alert: the two prices ×3.
- **A truncated download** is simulated (30 % of the medicines and half of the boxes missing): the row count and
  removed-medicines alerts are raised.

## 8. Airflow DAG and end-to-end run (`tests/test_dag.py`, 12 tests; `tests/test_report.py`, 2 tests)

- The DAG folder imports without error; the DAG runs on the 25th of each month (the database is updated around the
  20th), without catch-up; it has the 7 expected tasks with the intended dependencies; the report task runs even when
  a check fails (`trigger_rule="all_done"`); every task retries twice; the source parameter accepts only `reference`
  or `live`.
- In CI, `airflow dags test bdpm_quality -c '{"source": "reference"}'` runs the whole DAG for real.
- The end-to-end test runs every step on the reference and checks the report: 83 / 83, no alert, findings present,
  Data Docs generated, JSON results saved.

---

## 9. Findings

### In the data (27 rules measure a real defect)

| Finding | Rows | Dimension |
|---|---:|---|
| Every holder name starts with a space | 15,845 | Validity |
| Substance codes appearing under several names | 8,275 | Consistency |
| HAS opinions about medicines no longer in the database (by design: different retention rules) | 6,488 | Referential integrity |
| HAS opinions without link to the full opinion (1,594 SMR, 2,029 ASMR) | 3,623 | Referential integrity |
| Compositions without dosage | 2,843 | Completeness |
| Rates written "65 %" instead of "65%" | 2,589 | Validity |
| Medicines without any box | 1,237 | Referential integrity |
| Pharmaceutical forms starting with a space | 1,124 | Validity |
| Prices with a comma for thousands and decimals ("1,234,56") | 507 | Validity |
| Generic groups with no originator (11) or several (130) | 141 groups | Consistency |
| Shortages starting after their last update | 47 | Consistency |
| HAS files with two different links | 16 files | Uniqueness |
| Medicines with a different name in the MITM list | 32 | Consistency |
| Shortages for medicines not in the database | 26 | Referential integrity |
| Medicine names with a double space | 18 | Validity |
| Boxes marketed while their medicine is "not marketed" | 18 | Consistency |
| Public price ≠ medicine price + dispensing fee | 5 | Consistency |
| Boxes for a CIS code not in the medicines file | 4 | Referential integrity |
| Boxes reimbursed at 35 % | 4 | Validity |
| Fake lines and hidden carriage returns in the prescription file | 3 | Validity |
| Medicines without composition | 2 | Referential integrity |
| Shortage naming a box that does not exist; shortage starting in the future; box declared in the future; MITM medicine not in the database | 1 each | Various |
| MITM links in http instead of https | 7,855 | Validity |

### In the files

8 files in Windows-1252 and 2 in UTF-8 (not documented); one file with Unix line endings, the others Windows;
`CIS_MITM.txt` without final end of line; 3 broken lines in the prescription file.

### In the official documentation

- Therapeutic fractions are documented as "ST" but coded "FT" in the data (5,515 rows).
- For the shortages file, the text announces a CIP13 column while the data model diagram shows CIP7.
- The encoding of the files is not documented, although it differs from file to file.

---

## 10. Reports

- **Scorecard** (`index.html`) – for any reader: expectations met, alerts, every finding in plain words, file profiles,
  expectations by dimension with rows failing, share and tolerance, and the changes since the reference.
- **Great Expectations Data Docs** (`data-docs/`) – the standard GX report: every suite and validation run, with
  examples of failing values.
- **pytest-html** (`pytest_report.html`) and **JUnit XML** – every test with its result.
- **JSON** – `gx_results.json`, `file_profiles.json`, `comparison.json` for other tools.
- **Live report** (`live/`) – the same scorecard on the latest official version, with the comparison.
- **Run page** – the live job writes its alerts in the GitHub Actions summary.

---

## 11. Problems met and how they were solved

**The official website was unreachable from the development environment.** → The 10 files were downloaded once by
hand and kept in the repository as the reference, with their checksums. The CI downloads the live version itself.
This also became a design choice: the reference tells code bugs apart from data changes.

**Mixed encodings.** Reading every file as UTF-8 failed on 8 of them; reading them as Latin-1 would have silently
damaged the curly apostrophes of the HAS texts. → Strict UTF-8 first, then Windows-1252, decided per file and
recorded in the profile. The expected encoding of each file is pinned by a test.

**Three lines with a single field.** The prescription file showed 28,516 lines but 3 with one field. Looking at the bytes
showed `\r\r\n` endings: a carriage return copied inside three conditions. → Short lines are padded (never dropped),
their real field count is stored, and the defect is measured by three expectations.

**The price "1,234,56".** The comma is both the thousands and the decimal separator. → In SQL, every comma followed by
another comma is removed (regular expression with look-ahead), then the last one becomes the decimal point.

**Validation took 5 minutes 26 seconds.** The cross-table rules were plain views with sub-queries, and Great
Expectations queries a table once per metric, so each view was recomputed dozens of times. → The rules are
materialised into tables at load time and the join columns are indexed: **under 10 seconds**.

**The tests froze.** A test reading the database kept a transaction open; the next step recreated the views and
waited for that transaction forever. → The test connection runs in autocommit mode (each read ends immediately).

**Injected defects that hid each other.** In the first mutant, deleting the boxes of 400 medicines also deleted the box
whose barcode had just been damaged, so that defect was no longer visible. → The deletion skips the damaged rows;
the "no false alarm" test makes such interactions visible.

**Tolerances for 100 % defects.** A rule broken by every row (holder names starting with a space) cannot have a
meaningful tolerance. → `mostly=0` keeps it as a measured finding in every report, and the characterization tests
on the files cover the cases where a change must be detected.

**Airflow and Great Expectations in one environment.** Both bring many dependencies. → Installed with the official
Airflow constraints file, which pins every package to a tested version; `pip check` reports no conflict.

---

## 12. CI/CD

The workflow (`.github/workflows/data-quality.yml`) runs on every push, on pull requests, every weekday and on demand.

1. **Lint** – Ruff checks and formatting.
2. **Reference** – a PostgreSQL 16 service container; Airflow, Great Expectations and the test tools installed with
   the Airflow constraints; `airflow db migrate`; the DAG run end to end with `airflow dags test`; then the 169
   pytest tests. This job protects the **code**.
3. **Live monitoring** – downloads the official files, runs every check and compares with the reference; alerts are
   written on the run page. It is allowed to fail without blocking the code (`continue-on-error`), because an alert
   about the **source** is information, not a bug in the project. If the website cannot be reached, a page explains it.
4. **Publish** – the reference report, the Data Docs, the pytest report and the live report go to GitHub Pages.
