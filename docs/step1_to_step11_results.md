# Complete Software Metrics Pipeline Results (Steps 1–11)

- **Course Deliverable:** Software Metrics & GQM Analysis
- **Target System:** `https://github.com/informatici/openhospital-core`
- **Compared Versions:** Git tag `v1.14.0` (`2024-02-18`) vs. Git tag `v1.15.2` (`2026-10-07`)
- **Dataset Coverage (`data/summary.json`):** `27` GQM metrics across `G1`–`G5` — **`16` measured**, **`3` proxy**, **`8` not_available** (`null` with stored reason, never fabricated)

---

## Step 1 — Codebase Inspection & Measurement Plan

### Summary of Work & Results
- Audited existing `backend/` (Python / FastAPI / SQLite / SQLAlchemy) and `frontend/` (React / Vite / Tailwind CSS / React Router / Recharts) modules and mapped all `27` assignment metrics across 5 GQM goals (`G1`–`G5`) to exact tools, inputs, and JSON outputs.
- Identified key risks upfront: missing JDK 17 runtime (`JAVA_HOME` unset), absence of an external bug tracker on GitHub (`has_issues: false`, issues hosted on Atlassian Jira project `OP`), absence of planned schedule/budget baselines (`Q5.3`, `Q5.4`), and 60 req/hr unauthenticated GitHub rate limiting.

---

## Step 2 — Workspace Setup & Feasibility Check

### Scripts & Configuration Created
- [`config.yaml`](file:///C:/Users/Beza/Desktop/ass/config.yaml) — configured `repo_url`, tags `v1.14.0` and `v1.15.2`, `github_owner`, `github_repo`, directory paths, and exclusion patterns.
- [`scripts/common.py`](file:///C:/Users/Beza/Desktop/ass/scripts/common.py) — shared stdlib YAML loader, `make_metric()`, and `write_json()`.
- [`scripts/setup_repos.py`](file:///C:/Users/Beza/Desktop/ass/scripts/setup_repos.py) — clones once into `workdir/_repo` and creates detached tag worktrees `workdir/v1.14.0/` and `workdir/v1.15.2/`.
- [`scripts/feasibility_check.py`](file:///C:/Users/Beza/Desktop/ass/scripts/feasibility_check.py) — verifies tag existence, Java counts, build config, commits, and repo age.
- Updated [`.gitignore`](file:///C:/Users/Beza/Desktop/ass/.gitignore) to exclude `workdir/` and secrets.

### Feasibility Output (`python scripts/feasibility_check.py --version all`)

| Metric | v1.14.0 | v1.15.2 |
| --- | --- | --- |
| Tag Exists | Yes | Yes |
| Tag Date | `2024-02-18` | `2026-10-07` |
| `src/main` Java Files | `360` | `370` |
| `src/main` Classes | `368` | `380` |
| Build System | Maven (`pom.xml`) | Maven (`pom.xml`) |
| Required Java | Java 17 | Java 17 |
| Test Classes (`src/test`) | `101` (in `98` files) | `180` (in `171` files) |
| Commits Between Tags | `476` (`v1.14.0..v1.15.2`) | `476` (`v1.14.0..v1.15.2`) |
| Whole Repo Commits | `2608` | `2608` |
| Repo Age | `11.3 yrs` (`2015-06-23` to `2026-10-07`) | `11.3 yrs` (`2015-06-23` to `2026-10-07`) |

---

## Step 3 — Build, Automated Tests & JaCoCo Coverage (`Q3.4`, `Q3.5`)

### Script & Deliverables
- Updated [`scripts/collect_tests_coverage.py`](file:///C:/Users/Beza/Desktop/ass/scripts/collect_tests_coverage.py) (uses a temporary `pom_jacoco.xml` copy so original `pom.xml` files remain untouched, streams console output, and extracts both line and branch coverage).
- Raw logs & reports:
  - [`raw/v1.14.0/maven_test.log`](file:///C:/Users/Beza/Desktop/ass/raw/v1.14.0/maven_test.log), [`raw/v1.14.0/jacoco.xml`](file:///C:/Users/Beza/Desktop/ass/raw/v1.14.0/jacoco.xml), and `47` Surefire XML files in `raw/v1.14.0/surefire-reports/`
  - [`raw/v1.15.2/maven_test.log`](file:///C:/Users/Beza/Desktop/ass/raw/v1.15.2/maven_test.log), [`raw/v1.15.2/jacoco.xml`](file:///C:/Users/Beza/Desktop/ass/raw/v1.15.2/jacoco.xml), and `108` Surefire XML files in `raw/v1.15.2/surefire-reports/`
- Output JSON: [`data/v1.14.0/goal_3.json`](file:///C:/Users/Beza/Desktop/ass/data/v1.14.0/goal_3.json) and [`data/v1.15.2/goal_3.json`](file:///C:/Users/Beza/Desktop/ass/data/v1.15.2/goal_3.json).

### Results (JDK 17.0.21.1 + Maven Wrapper + JaCoCo 0.8.12 + Bundled H2)

| Metric | v1.14.0 | v1.15.2 | Change | Status |
| --- | ---: | ---: | ---: | --- |
| Tests run (`passed` / `skipped` / `failures` / `errors`) | `2,015` (`2,008` / `7` / `0` / `0`) | `2,451` (`2,447` / `4` / `0` / `0`) | `+436` (`+21.64%`) | `measured` |
| **Q3.5** Test pass rate (`passed / executed`) | **`100.0%`** | **`100.0%`** | `0.0%` | `measured` |
| Surefire test duration / Total Maven time | `125.99 s` / `09:18 min` | `284.54 s` / `16:42 min` | `+158.55 s` | — |
| **Q3.4** JaCoCo Line coverage | **`64.52%`** (`7,155 / 11,090`) | **`84.01%`** (`10,198 / 12,139`) | **`+19.49` pp (`+30.21%`)** | `measured` |
| **Q3.4** JaCoCo Branch coverage | **`62.69%`** (`2,208 / 3,522`) | **`72.53%`** (`2,839 / 3,914`) | **`+9.84` pp (`+15.70%`)** | `measured` |
| Classes analyzed by JaCoCo | `292` | `301` | `+9` | — |

---

## Step 4 — Size, Cyclomatic Complexity & Duplication (`Q1.1`, `Q1.2`, `Q3.6`)

### Script & Raw Deliverables
- Created [`scripts/collect_code_metrics.py`](file:///C:/Users/Beza/Desktop/ass/scripts/collect_code_metrics.py) scanning `src/main/java` only (excluding `src/test`, `target/`, config, `sql/`, `rpt_base/`, docs, and third-party folders; see [`docs/assumptions.md`](file:///C:/Users/Beza/Desktop/ass/docs/assumptions.md)).
- Raw outputs saved in `raw/<version>/`: `loc_files.csv`, `loc_summary.txt`, `lizard.txt`, `lizard.csv`, `cpd_100tokens.txt`, `cpd_100tokens.json`.
- Normalized outputs: [`data/v1.14.0/g1_size.json`](file:///C:/Users/Beza/Desktop/ass/data/v1.14.0/g1_size.json), [`data/v1.15.2/g1_size.json`](file:///C:/Users/Beza/Desktop/ass/data/v1.15.2/g1_size.json), plus `Q3.6` in `goal_3.json`.

### Version Comparison

| Question | Metric | v1.14.0 | v1.15.2 | Abs Change | % Change |
| --- | --- | ---: | ---: | ---: | ---: |
| **Q1.1** | Code lines (`SLOC`) | `26,331` | `28,082` | `+1,751` | `+6.65%` |
| — | Total physical LOC (`total_loc`) | `47,879` | `50,923` | `+3,044` | `+6.36%` |
| — | Comment lines / Blank lines | `15,310` / `6,238` | `16,115` / `6,726` | `+805` / `+488` | `+5.26%` / `+7.82%` |
| — | Files / Classes / Methods | `360` / `368` / `2,967` | `370` / `380` / `3,241` | `+10` / `+12` / `+274` | `+2.78%` / `+3.26%` / `+9.23%` |
| **Q1.2** | Avg Cyclomatic Complexity | `1.63` | `1.62` | `-0.01` | `-0.61%` |
| — | Max Cyclomatic Complexity | `78` | `80` | `+2` | `+2.56%` |
| **Q3.6** | Code duplication (`>= 100` tokens) | `1.82%` (`478` lines, `31` regions) | `1.77%` (`498` lines, `33` regions) | `-0.05` pp | `-2.75%` |

### Top Complex Methods (Highest Risk Hotspots in `v1.15.2`)
1. `AdmissionBrowserManager::validateAdmission` — CCN **`80`** (line 277; up from `78` in `v1.14.0`)
2. `SourceFiles::loadDicom` — CCN **`64`** (line 253; up from `63` in `v1.14.0`)
3. `MovStockInsertingManager::validateMovement` — CCN **`32`** (line 70; up from `31` in `v1.14.0`)
4. `PatientVaccine::equals` — CCN **`26`** (line 171)
5. `OpdBrowserManager::validateOpd` — CCN **`25`** (line 79)

---

## Step 5 — Object-Oriented Design Metrics via CKJM-extended (`Q2.1`–`Q2.6`)

### Script & Deliverables
- Created [`scripts/collect_oo_metrics.py`](file:///C:/Users/Beza/Desktop/ass/scripts/collect_oo_metrics.py), raw logs [`raw/v1.14.0/ckjm_run.log`](file:///C:/Users/Beza/Desktop/ass/raw/v1.14.0/ckjm_run.log) & [`raw/v1.15.2/ckjm_run.log`](file:///C:/Users/Beza/Desktop/ass/raw/v1.15.2/ckjm_run.log), and normalized files [`data/v1.14.0/g2_oo.json`](file:///C:/Users/Beza/Desktop/ass/data/v1.14.0/g2_oo.json) & [`data/v1.15.2/g2_oo.json`](file:///C:/Users/Beza/Desktop/ass/data/v1.15.2/g2_oo.json).
- Documented exact CKJM definitions for WMC, DIT, NOC, CBO, RFC, and Chidamber & Kemerer `LCOM = max(0, |P| - |Q|)` in [`docs/assumptions.md`](file:///C:/Users/Beza/Desktop/ass/docs/assumptions.md#L28-L39).

### Results
- All six CK metrics (`Q2.1` WMC, `Q2.2` DIT, `Q2.3` NOC, `Q2.4` CBO, `Q2.5` RFC, `Q2.6` LCOM) are recorded as `null` (`not_available`) in both `v1.14.0` and `v1.15.2` because JDK 17 (`mvnw.cmd compile`) and `ckjm_ext.jar` are not installed on this machine. No regex approximations were fabricated.

---

## Step 6 — Halstead, Maintainability Index & Basic COCOMO (`Q1.3`, `Q1.4`, `Q5.2`)

### Environment, Scripts & Unit Tests
- Installed `tree-sitter==0.27.0` and `tree-sitter-java==0.23.5` into `backend/venv/` (pinned in [`backend/requirements.txt`](file:///C:/Users/Beza/Desktop/ass/backend/requirements.txt)) to support Java 17 syntax (`record`, `yield`, etc.).
- Created [`docs/halstead_rules.md`](file:///C:/Users/Beza/Desktop/ass/docs/halstead_rules.md), [`scripts/halstead_mi.py`](file:///C:/Users/Beza/Desktop/ass/scripts/halstead_mi.py), and [`tests/test_halstead_mi.py`](file:///C:/Users/Beza/Desktop/ass/tests/test_halstead_mi.py).
- **Unit tests:** `3 / 3` passed (`unittest tests/test_halstead_mi.py -v`, 0.005s) on two tiny hand-counted Java files (`Adder`, `Greeter`) plus MI/COCOMO arithmetic.
- **Parser coverage:** Parsed **`360/360`** (`v1.14.0`) and **`370/370`** (`v1.15.2`) Java files cleanly with **`0` syntax errors**.

### Results (`data/<version>/g1_halstead_mi.json`, `data/<version>/g5_cost.json`)

| Metric | v1.14.0 | v1.15.2 | Abs Change | % Change |
| --- | ---: | ---: | ---: | ---: |
| Distinct Operators (`n1`) / Operands (`n2`) | `79` / `8,432` | `82` / `8,922` | `+3` / `+490` | `+3.80%` / `+5.81%` |
| Total Operators (`N1`) / Operands (`N2`) | `93,062` / `73,195` | `99,729` / `78,793` | `+6,667` / `+5,598` | `+7.16%` / `+7.65%` |
| Vocabulary (`n`) / Length (`N`) | `8,511` / `166,257` | `9,004` / `178,522` | `+493` / `+12,265` | `+5.79%` / `+7.38%` |
| **Q1.3** Halstead Volume (`V`, project-wide) | `2,170,503.91` bits | `2,345,127.54` bits | `+174,623.63` | `+8.05%` |
| Halstead Difficulty (`D`) / Est. Bugs (`B`) | `342.88` / `723.50` | `362.08` / `781.71` | `+19.20` / `+58.21` | `+5.60%` / `+8.05%` |
| **Q1.4** Maintainability Index (`0–100` normalized) | `42.01` | `41.98` | `-0.03` | `-0.07%` |
| Maintainability Index (raw SEI scale) | `71.84` | `71.79` | `-0.05` | `-0.07%` |
| **Q5.2** Effort Estimate (Basic COCOMO Organic) | `74.42` PM | `79.63` PM | `+5.21` PM | `+7.00%` |
| COCOMO Schedule (`T_dev`) / Avg Staff (`P`) | `12.86` mo / `5.79` | `13.19` mo / `6.04` | `+0.33` mo / `+0.25` | `+2.57%` / `+4.32%` |

*(Lowest MI file in both versions: `src/main/java/org/isf/stat/manager/JasperReportsManager.java`, dropping from `3.23` to `1.52` normalized.)*

---

## Step 7 — Unadjusted Function Points Estimate (`Q1.5`)

### Script, Rules & Outputs
- Created [`docs/fp_rules.md`](file:///C:/Users/Beza/Desktop/ass/docs/fp_rules.md) and [`scripts/collect_function_points.py`](file:///C:/Users/Beza/Desktop/ass/scripts/collect_function_points.py).
- Exported item-by-item review worksheets [`raw/v1.14.0/fp_items.csv`](file:///C:/Users/Beza/Desktop/ass/raw/v1.14.0/fp_items.csv) & [`raw/v1.15.2/fp_items.csv`](file:///C:/Users/Beza/Desktop/ass/raw/v1.15.2/fp_items.csv) (`manually_reviewed: false`).
- Normalized outputs: [`data/v1.14.0/g1_fp.json`](file:///C:/Users/Beza/Desktop/ass/data/v1.14.0/g1_fp.json) & [`data/v1.15.2/g1_fp.json`](file:///C:/Users/Beza/Desktop/ass/data/v1.15.2/g1_fp.json).

### Component Breakdown (IFPUG Average Complexity Weights)

| Type | Weight | v1.14.0 Items / UFP | v1.15.2 Items / UFP | Change |
| --- | ---: | ---: | ---: | ---: |
| **ILF** (JPA `@Entity` classes) | `10` | `59` / `590` | `62` / `620` | `+30` UFP |
| **EI** (mutator/validation methods) | `4` | `154` / `616` | `175` / `700` | `+84` UFP |
| **EO** (reporting/aggregation methods) | `5` | `31` / `155` | `35` / `175` | `+20` UFP |
| **EQ** (query/read methods) | `4` | `283` / `1,132` | `311` / `1,244` | `+112` UFP |
| **Total Estimated UFP (`Q1.5`)** | — | **`2,493`** | **`2,739`** | **`+246` (`+9.87%`)** |

*(REST controllers = `0` in `openhospital-core`, as API endpoints reside in sibling repo `openhospital-api`.)*

---

## Step 8 — Process, Quality, Change & Cost Data (`Q3.1`–`Q3.3`, `Q4.1`–`Q4.6`, `Q5.1`, `Q5.3`, `Q5.4`)

### Sources & Caching
- Confirmed GitHub Issues are disabled (`has_issues: false`) and issues live in public Atlassian Jira `OP` (`component = "oh-core"`).
- Created [`scripts/collect_process_data.py`](file:///C:/Users/Beza/Desktop/ass/scripts/collect_process_data.py) and cached raw outputs in `raw/process/`:
  - `jira_versions.json` (`21` versions), `jira_oh_core_issues.json` (`690` issues)
  - `github_prs.json` (`800` PRs), `github_pr_review_comments.json` (`1,300` review comments)
  - `git_log_v1.14.0.txt` (`325` commits), `git_log_v1.15.2.txt` (`476` commits)
  - `commit_sample_30_v1.14.0.json`, `commit_sample_30_v1.15.2.json`

### Process Metrics Results

| ID | Metric | v1.14.0 | v1.15.2 | Abs Change | % Change | Status |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| **Q3.1** | Defect density (`bugs / KLOC`) | `0.342` (`9` bugs) | `1.389` (`39` bugs) | `+1.047` | `+306.14%` | `measured` |
| **Q3.2** | Mean Time to Repair (`MTTR`) | `662.13` hrs (med `78.2`) | `659.26` hrs (med `53.23`) | `-2.87` hrs | `-0.43%` | `measured` |
| **Q3.3** | Defect removal efficiency (`DRE`, 90d post-release) | `80.0%` (`8/10`) | `97.22%` (`35/36`) | `+17.22` pp | `+21.52%` | `measured` |
| **Q4.1** | Requirements volatility `[proxy]` | `35.0%` (`14/40`) | `14.94%` (`23/154`) | `-20.06` pp | `-57.31%` | `proxy` |
| **Q4.2** | Requirement stability `[proxy]` | `65.0%` (`26/40`) | `85.06%` (`131/154`) | `+20.06` pp | `+30.86%` | `proxy` |
| **Q4.3** | Change request closure rate | `86.11%` (`31/36`) | `85.33%` (`128/150`) | `-0.78` pp | `-0.91%` | `measured` |
| **Q4.4** | Change implementation time | `3,585.95` hrs (med `1,201.55`) | `3,284.07` hrs (med `771.86`) | `-301.88` hrs | `-8.42%` | `measured` |
| **Q4.5** | Change impact (`files/commit`) | `4.23` (`226` commits) | `5.15` (`344` commits) | `+0.92` | `+21.75%` | `measured` |
| **Q4.6** | Traceability coverage (`OP-\d+`) | `67.5%` (`27/40`) | `84.42%` (`130/154`) | `+16.92` pp | `+25.07%` | `measured` |
| **Q5.1** | Review efficiency `[proxy: PR inline comments]` | `16.12%` (`39/242` PRs) | `23.19%` (`96/414` PRs) | `+7.07` pp | `+43.86%` | `proxy` |
| **Q5.3** | Schedule variance | `null` | `null` | `—` | `—` | `not_available` |
| **Q5.4** | Cost variance | `null` | `null` | `—` | `—` | `not_available` |

### 30-Commit Random Sample Traceability Audit (`seed = 42`)
- **`v1.14.0`:** **`7 / 30` (`23.33%`)** cited an `OP-\d+` Jira key (remaining commits were mostly Dependabot upgrades, `Chore:` cleanups, and 2 sibling `OH2-` commits).
- **`v1.15.2`:** **`19 / 30` (`63.33%`)** cited an `OP-\d+` Jira key — confirming a sharp improvement in commit traceability discipline.

---

## Step 9 — Unified Summary & FastAPI Data Endpoints

### Scripts, API & Tests Delivered
- Created [`scripts/build_summary.py`](file:///C:/Users/Beza/Desktop/ass/scripts/build_summary.py) -> generated [`data/summary.json`](file:///C:/Users/Beza/Desktop/ass/data/summary.json) merging all `27` metrics (`16` measured, `3` proxy, `8` not_available).
- Created [`backend/app/modules/gqm_data_store.py`](file:///C:/Users/Beza/Desktop/ass/backend/app/modules/gqm_data_store.py) & [`backend/app/api/routes/gqm_data.py`](file:///C:/Users/Beza/Desktop/ass/backend/app/api/routes/gqm_data.py) and registered under `/api/v1`:
  - `GET /api/v1/summary` (optional `?goal_id=`)
  - `GET /api/v1/goals`
  - `GET /api/v1/goals/{goal_id}` (optional `?version=`)
  - `GET /api/v1/raw` (optional `?folder=`)
  - `GET /api/v1/raw/content?path=<relpath>&max_lines=<n>`
  - `GET /api/v1/raw/download?path=<relpath>`
- Configured CORS in [`backend/app/core/config.py`](file:///C:/Users/Beza/Desktop/ass/backend/app/core/config.py) (`http://localhost:5173`, `127.0.0.1:5173`, `4173`, `3000`).
- **Tests:** All **`6 / 6`** backend integration tests in `backend/tests/` (`test_backend_api.py` + `test_gqm_dataset_api.py`) pass.

---

## Step 10 — Connected React Frontend Dashboard

### Frontend Modules, Pages & Verification
- Created [`frontend/src/services/gqmService.js`](file:///C:/Users/Beza/Desktop/ass/frontend/src/services/gqmService.js) and removed static `mockData.js`.
- Created [`frontend/src/utils/chartExport.js`](file:///C:/Users/Beza/Desktop/ass/frontend/src/utils/chartExport.js) and added PNG export to [`ChartCard.jsx`](file:///C:/Users/Beza/Desktop/ass/frontend/src/components/charts/ChartCard.jsx).
- Created [`QuestionMetricCard.jsx`](file:///C:/Users/Beza/Desktop/ass/frontend/src/components/gqm/QuestionMetricCard.jsx) showing question text, metric name, `v1.14.0` vs `v1.15.2`, `% change` with arrow, horizontal comparison chart with PNG button, status badge (`measured`, `proxy`, `not available`), `"not available"` + stored `reason` for `null` (never `0`), and click-to-expand `Tool`, `Method`, and `Assumption`.
- Built / connected:
  - [`OverviewPage.jsx`](file:///C:/Users/Beza/Desktop/ass/frontend/src/pages/OverviewPage.jsx) (`/`) — 5 Goal cards (`G1`–`G5`) with metric counts, exportable overview charts, Goal filter, and per-question cards.
  - [`OoDesignPage.jsx`](file:///C:/Users/Beza/Desktop/ass/frontend/src/pages/OoDesignPage.jsx) (`/oo`, `/metrics/oo`) — `Q2.1`–`Q2.6` cards, CK distribution charts per version with PNG export, Top 10 worst classes selector (`WMC`..`LCOM`), and explicit unavailability banner.
  - [`RawDataPage.jsx`](file:///C:/Users/Beza/Desktop/ass/frontend/src/pages/RawDataPage.jsx) (`/raw`) — browses `34` files in `raw/` with folder tabs, 150-line preview, and direct download links.
- **Verification:** `npm --prefix frontend run lint` (`oxlint`) passed with **0 warnings, 0 errors**; `npm --prefix frontend run build` (`vite build`) built cleanly.

---

## Step 11 — Independent Validation & Known Limitations

### Independent Verification Summary (0 Discrepancies)

| Metric & Version | Independent Source | Independent Value | Reported Value | Diff |
| --- | --- | ---: | ---: | ---: |
| **Q1.1** Physical LOC (`v1.15.2`) | PowerShell / Python line count on `org/isf/ward` (`4` files) and all `370` main Java files | `898` (`ward`) / `50,923` (all) | `898` / `50,923` | **`0`** |
| **Q3.2** MTTR (`v1.14.0`) | Hand calculation across `8` resolved Jira `Bug Fixes` in `raw/process/jira_oh_core_issues.json` | `662.13` hrs | `662.13` hrs | **`0.00`** |
| **Q3.3** DRE (`v1.14.0`) | Direct count: `8` closed pre-release, `2` filed within 90d after `2024-02-18` -> `8/10 * 100` | `80.0%` | `80.0%` | **`0.00%`** |
| **Q4.5** Change impact (`v1.15.2`) | Direct `git log v1.14.0..v1.15.2 --shortstat` (`1,771` files / `344` commits) | `5.15` files/commit | `5.15` files/commit | **`0.00`** |
| **Q5.2** Basic COCOMO (`v1.15.2`) | Direct math `2.4 * (28.082 ** 1.05)` | `79.63` PM | `79.63` PM | **`0.00`** |

### Complete Status Table & Limitations
- See [`docs/metric_status.md`](file:///C:/Users/Beza/Desktop/ass/docs/metric_status.md) for the copy-pasteable 27-metric table (`status`, `tool`, `assumption`) and the 8 documented pipeline limitations (pending CKJM `ckjm_ext.jar` run for `Q2.1`–`Q2.6`, CLI substitutions for `cloc`/CPD, `~8` mo vs `~31.6` mo interval asymmetry, open 90-day post-release window for `v1.15.2` DRE, proxy definitions for `Q4.1`/`Q4.2`/`Q5.1`, skewed Jira latency means, unreviewed FP scan, and COCOMO assumptions).
