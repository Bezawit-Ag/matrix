# Metric Status, Validation & Known Limitations

Target repository: `https://github.com/informatici/openhospital-core`  
Compared versions: **`v1.14.0`** (`2024-02-18`) vs **`v1.15.2`** (`2026-10-07`)  
Overall coverage (`data/summary.json`): **`27` total metrics** — **`16` measured**, **`3` proxy**, **`8` not_available** (`null` with documented reason, never `0`).

---

## 1. Complete GQM Metric Status Table (Report-Ready)

| ID | Metric | v1.14.0 | v1.15.2 | Unit | % Change | Status | Tool | Assumption / Notes |
| --- | --- | ---: | ---: | --- | ---: | --- | --- | --- |
| **Q1.1** | Lines of code (SLOC) | 26,331 | 28,082 | lines | +6.65% | `measured` | Python Java LOC classifier (`cloc` equivalent, cross-checked 1:1 with Lizard NLOC) | Measures `src/main/java` only; excludes tests, `target/`, config/resources, docs, SQL, `.jrxml`, and third-party dirs. Physical totals: `47,879` vs `50,923`. |
| **Q1.2** | Cyclomatic complexity | 1.63 | 1.62 | avg CCN/method | -0.61% | `measured` | Lizard 1.26.1 (`python -m lizard -l java --csv`) | McCabe complexity averaged over all Java methods in `src/main/java` (`2,967` vs `3,241` methods; max `78` vs `80`). |
| **Q1.3** | Halstead volume (project) | 2,170,503.91 | 2,345,127.54 | bits | +8.05% | `measured` | `tree-sitter-java` 0.23.5 CST parser | Java 17 CST token classification (keywords/operators/punctuators = operators; identifiers/literals = operands; comments excluded). Clean parse on `360/360` and `370/370` files. |
| **Q1.4** | Maintainability Index | 42.01 | 41.98 | 0-100 scale | -0.07% | `measured` | `tree-sitter-java` + Lizard CC + Step 4 SLOC | Mean normalized 0–100 scale `clamp(0, 100, (171 - 5.2*ln(V) - 0.23*CC - 16.2*ln(LOC)) * 100 / 171)` per file. Raw SEI means: `71.84` vs `71.79`. |
| **Q1.5** | Function Points (estimated UFP) | 2,493 | 2,739 | UFP (estimated) | +9.87% | `measured` | `tree-sitter-java` static FP candidate estimator | **Estimated by static scan (`manually_reviewed: false`)** using IFPUG average weights (`ILF=10`, `EI=4`, `EO=5`, `EQ=4`) on JPA entities and concrete managers; reviewable via `raw/<ver>/fp_items.csv`. |
| **Q2.1** | WMC (Weighted Methods per Class) | `not available` | `not available` | methods | — | `not_available` | CKJM-extended (`java -jar ckjm_ext.jar -x`) | Requires running `ckjm_ext.jar` over compiled `target/classes/**/*.class` (JDK 17 is now installed, `ckjm_ext.jar` still pending Step 5 re-run). No source-regex fallback fabricated. |
| **Q2.2** | DIT (Depth of Inheritance Tree) | `not available` | `not available` | levels | — | `not_available` | CKJM-extended (`java -jar ckjm_ext.jar -x`) | Same as Q2.1: requires compiled `.class` files via JDK 17 and `ckjm_ext.jar`. |
| **Q2.3** | NOC (Number of Children) | `not available` | `not available` | subclasses | — | `not_available` | CKJM-extended (`java -jar ckjm_ext.jar -x`) | Same as Q2.1: requires compiled `.class` files via JDK 17 and `ckjm_ext.jar`. |
| **Q2.4** | CBO (Coupling Between Objects) | `not available` | `not available` | classes | — | `not_available` | CKJM-extended (`java -jar ckjm_ext.jar -x`) | Same as Q2.1: requires compiled `.class` files via JDK 17 and `ckjm_ext.jar`. |
| **Q2.5** | RFC (Response for a Class) | `not available` | `not available` | methods | — | `not_available` | CKJM-extended (`java -jar ckjm_ext.jar -x`) | Same as Q2.1: requires compiled `.class` files via JDK 17 and `ckjm_ext.jar`. |
| **Q2.6** | LCOM (Lack of Cohesion in Methods) | `not available` | `not available` | pairs | — | `not_available` | CKJM-extended (`java -jar ckjm_ext.jar -x`) | Same as Q2.1: requires compiled `.class` files via JDK 17 and `ckjm_ext.jar`. |
| **Q3.1** | Defect density | 0.342 | 1.389 | defects/KLOC | +306.14% | `measured` | Jira REST API v3 (`OP`, `component=oh-core`) + Step 4 SLOC | Uses Jira `Bug Fixes` (`9` vs `39` bugs in interval) divided by `src/main/java` KLOC (`26.331` vs `28.082`) because GitHub Issues are disabled (`has_issues: false`). Note `v1.15.2` spans a longer interval (`~31.6` months vs `~8` months for `v1.14.0`). |
| **Q3.2** | Mean Time to Repair (MTTR) | 662.13 | 659.26 | hours | -0.43% | `measured` | Jira REST API v3 (`OP`, `component=oh-core`) | Mean `(resolutiondate - created)` across resolved `Bug Fixes` (`8/9` vs `35/39`). Right-skewed by long-lived backlog tickets; medians are `78.2h` vs `53.23h`. |
| **Q3.3** | Defect removal efficiency (DRE) | 80.0 | 97.22 | % | +21.52% | `measured` | Jira REST API v3 (`OP`, `component=oh-core`) | `pre_release_closed / (pre_release_closed + post_release_90d_reported) * 100` (`8/(8+2)` vs `35/(35+1)`). Note: `v1.15.2` 90-day post-release window (`2026-10-07` to `2027-01-05`) is still open (`71` days elapsed). |
| **Q3.4** | Test coverage | 64.52 | 84.01 | % | +30.21% | `measured` | JaCoCo (`jacoco-maven-plugin 0.8.12`) | Line coverage (`7,155/11,090` vs `10,198/12,139` lines) from `raw/<ver>/jacoco.xml` via temporary `pom_jacoco.xml`. Branch coverage: `62.69%` (`2,208/3,522`) vs `72.53%` (`2,839/3,914`). |
| **Q3.5** | Test pass rate | 100.0 | 100.0 | % | 0.0% | `measured` | Maven Surefire | `(tests_run - skipped - failures - errors) / (tests_run - skipped) * 100` from `raw/<ver>/surefire-reports/`. `v1.14.0`: `2,015` run (`2,008` passed, `0` failed/err, `7` skipped, `125.99s`); `v1.15.2`: `2,451` run (`2,447` passed, `0` failed/err, `4` skipped, `284.54s`). Uses bundled in-memory H2. |
| **Q3.6** | Code duplication | 1.82 | 1.77 | % | -2.75% | `measured` | Pygments `JavaLexer` 100-token clone detector (PMD CPD equivalent) | Minimum 100 normalized Java tokens excluding whitespace and comments across `src/main/java` (`478` lines in `31` regions vs `498` lines in `33` regions). |
| **Q4.1** | Requirements volatility | 35.0 | 14.94 | % | -57.31% | `proxy` | Jira REST API v3 (`OP`, `component=oh-core`) `[proxy]` | **Proxy:** Without a formal versioned SRS baseline, uses share of `(New Features + Improvements) / total oh-core issues` (`14/40` vs `23/154`) in each release window. |
| **Q4.2** | Requirement stability | 65.0 | 85.06 | % | +30.86% | `proxy` | Jira REST API v3 (`OP`, `component=oh-core`) `[proxy]` | **Proxy:** Complement of requirements volatility (`100 - Q4.1`; `26/40` vs `131/154` non-feature issues). |
| **Q4.3** | Change request closure rate | 86.11 | 85.33 | % | -0.91% | `measured` | Jira REST API v3 (`OP`, `component=oh-core`) | Resolved/Done `oh-core` change issues divided by total change issues in release interval (`31/36` vs `128/150`). |
| **Q4.4** | Change implementation time | 3,585.95 | 3,284.07 | hours | -8.42% | `measured` | Jira REST API v3 (`OP`, `component=oh-core`) | Mean `(resolutiondate - created)` across resolved interval change issues (`31` vs `128` issues). Medians: `1,201.55h` vs `771.86h`. |
| **Q4.5** | Change impact | 4.23 | 5.15 | files/commit | +21.75% | `measured` | `git log --numstat` | Mean files modified per non-empty commit across `v1.13.0..v1.14.0` (`226` non-empty of `325` total commits) and `v1.14.0..v1.15.2` (`344` non-empty of `476` total commits). Empty merge commits excluded. |
| **Q4.6** | Traceability coverage | 67.5 | 84.42 | % | +25.07% | `measured` | `git log` + GitHub PRs + Jira `OP` | % of release `oh-core` Jira issues referenced by >= 1 commit message or PR title/body (`OP-\d+`: `27/40` vs `130/154`). Separate 30-commit random sample (`seed=42`): `7/30` (`23.33%`) vs `19/30` (`63.33%`). |
| **Q5.1** | Review efficiency | 16.12 | 23.19 | % of PRs with review comments | +43.86% | `proxy` | GitHub Pull Requests & Review Comments API `[proxy]` | **Proxy:** Fagan inspection defect-detection rate (`defects / review-hour`) is unavailable; inline GitHub PR review comment participation (`39/242` vs `96/414` PRs) approximates peer-review engagement. |
| **Q5.2** | Effort estimate (Basic COCOMO Organic) | 74.42 | 79.63 | person-months | +7.0% | `measured` | Basic COCOMO Organic formula | `Effort = 2.4 * (KLOC ** 1.05)`, `Schedule = 2.5 * (Effort ** 0.38)` from `src/main/java` KLOC (`26.331` vs `28.082`). Implies `12.86` vs `13.19` mo schedule. |
| **Q5.3** | Schedule variance | `not available` | `not available` | % | — | `not_available` | Jira Versions API | Jira records only actual `startDate`/`releaseDate` (`0` sampled issues had `duedate`); no planned release schedule baseline exists. |
| **Q5.4** | Cost variance | `not available` | `not available` | % | — | `not_available` | Project budget records | Open-source project publishes no payroll, timesheets, or planned budget baseline. |

---

## 2. Independent Validation of 5 Metrics

Five metrics spanning Goals G1, G3, G4, and G5 were recomputed directly from raw source files, raw Jira JSON caches, and raw `git` history without calling the collector scripts:

| Metric & Version | Independent Method & Raw Input | Independent Value | Pipeline Reported Value | Difference |
| --- | --- | ---: | ---: | ---: |
| **Q1.1** Physical LOC (`v1.15.2`, `org/isf/ward` package + full tree) | Counted lines directly with PowerShell `Get-Content` / Python `splitlines()` on the 4 files in `workdir/v1.15.2/src/main/java/org/isf/ward` (`320 + 330 + 50 + 198`) and across all `370` files in `src/main/java`. | `898` lines (`org/isf/ward`)<br>`50,923` lines (all main) | `898` (`raw/v1.15.2/loc_files.csv`)<br>`50,923` (`data/v1.15.2/g1_size.json`) | **`0`** (`0.0%`) |
| **Q3.2** MTTR (`v1.14.0`) | Hand-summed `(resolutiondate - created)` across the 8 resolved `Bug Fixes` (`component=oh-core`) in `raw/process/jira_oh_core_issues.json`: `OP-1119` (`38.67h`), `OP-1127` (`59.95h`), `OP-1136` (`2474.48h`), `OP-1137` (`2460.36h`), `OP-1165` (`19.48h`), `OP-1166` (`25.82h`), `OP-1177` (`96.45h`), `OP-1179` (`121.84h`). Mean = `5,297.05 / 8`. | `662.13` hours | `662.13` hours (`data/v1.14.0/goal_3.json`) | **`0.00` hours** |
| **Q3.3** DRE (`v1.14.0`) | Counted pre-release closed bugs (`8`) and bugs filed within 90 days after `2024-02-18` (`2`) directly from `raw/process/jira_oh_core_issues.json`: `8 / (8 + 2) * 100`. | `80.0` % | `80.0` % (`data/v1.14.0/goal_3.json`) | **`0.00` %** |
| **Q4.5** Change impact (`v1.15.2`) | Ran `git -C workdir/_repo log v1.14.0..v1.15.2 --shortstat` directly and summed modified file counts: `1,771` files across `344` non-empty commits = `1771 / 344`. | `5.15` files/commit (`5.1483`) | `5.15` files/commit (`data/v1.15.2/g4_requirements.json`) | **`0.00`** |
| **Q5.2** Basic COCOMO Organic Effort (`v1.15.2`) | Direct arithmetic from `KLOC = 28.082`: `2.4 * (28.082 ** 1.05) = 79.6279` person-months. | `79.63` PM | `79.63` PM (`data/v1.15.2/g5_cost.json`) | **`0.00` PM** |

---

## 3. Known Limitations of the Pipeline

1. **Pending Bytecode Run for CK Object-Oriented Metrics (`Q2.1`–`Q2.6`):**
   - Initially JDK 17 was absent (`raw/<version>/ckjm_run.log` showed `mvnw.cmd compile` failing). Eclipse Adoptium JDK 17.0.21.1 has since been installed and used to compile and execute Step 3 tests (`Q3.4`/`Q3.5`), so `Q2.1`–`Q2.6` remain `not available` (`null`) until `ckjm_ext.jar` is provided and Step 5 is re-run. No source-regex approximations were fabricated.
2. **Tool Substitutions for CLI Binaries (`Q1.1`, `Q3.6`):**
   - Because standalone `cloc` and Java-based PMD CPD were unavailable without a JRE, Step 4 used a Python Java line classifier (verified 1:1 against Lizard `NLOC`) and a Pygments `JavaLexer` 100-token sliding-window clone detector (matching PMD CPD's minimum 100-token rule).
3. **Interval Duration Asymmetry Between Compared Tags:**
   - `v1.14.0` (`v1.13.0..v1.14.0`) covers **~8 months** (`2023-06-20` to `2024-02-18`, `40` `oh-core` Jira issues), whereas `v1.15.2` (`v1.14.0..v1.15.2`) aggregates five releases (`1.14.1`–`1.15.2`) over **~31.6 months** (`2024-02-18` to `2026-10-07`, `154` `oh-core` Jira issues). Issue-count metrics like Defect Density (`Q3.1`: `0.342` vs `1.389` bugs/KLOC) reflect cumulative defects logged across the interval rather than defects per unit time.
4. **Incomplete 90-Day Post-Release Observation Window for `v1.15.2` (`Q3.3` DRE):**
   - `v1.15.2` was tagged on `2026-10-07`. As of `2026-12-17` (`71` days post-release), `19` days remain in its 90-day post-release window (`2026-10-07` to `2027-01-05`), so additional post-release defects could lower its `97.22%` DRE.
5. **Process Proxies vs. True Organizational Baselines (`Q4.1`, `Q4.2`, `Q5.1`, `Q5.3`, `Q5.4`):**
   - OpenHospital does not publish a versioned SRS, formal Fagan inspection logs, planned milestone due dates, or developer payroll/timesheets. Thus `Q4.1`/`Q4.2` rely on Jira issue-type shares, `Q5.1` uses inline GitHub PR review participation, and `Q5.3`/`Q5.4` are `null`.
6. **Heavy-Tailed Jira Durations (`Q3.2`, `Q4.4`) & Key Filtering (`Q4.6`):**
   - Mean MTTR (`~660h`) and Change Implementation Time (`~3,284–3,586h`) are strongly pulled upward by a few long-lived tickets (`~2,460h+`); medians (`78.2h`/`53.23h` for MTTR; `1,201.55h`/`771.86h` for changes) are much lower. Traceability checks (`OP-\d+`) also miss cross-repo sibling keys such as `OH2-\d+` seen in 2 of the 30 sampled `v1.14.0` commits and Dependabot/Chore PRs.
7. **Automated Function Point Estimate Not Manually Audited (`Q1.5`):**
   - Function Points (`2,493` vs `2,739` UFP) come from an automated `tree-sitter-java` scan of JPA entities and public manager methods using IFPUG average weights (`manually_reviewed: false`). Manual audit of `raw/<version>/fp_items.csv` is needed to exclude helper/non-transactional methods before treating the UFP count as exact.
8. **Basic Organic COCOMO Sensitivity (`Q5.2`):**
   - COCOMO (`74.42` vs `79.63` PM) is a size-only parametric estimate on `src/main/java` KLOC and assumes clean-room organic development rather than incremental maintenance across releases.
