# Assumptions, Scope & Exclusions

## 1. Target System & Versions
- **Repository:** `https://github.com/informatici/openhospital-core`
- **Compared Versions (Git Tags):** `v1.14.0` (commit `5a5dd56822d902fd811a17ca924198eed4c597dc`, 2024-02-18) vs. `v1.15.2` (commit `69dc086a797639409c93f0a30794c6ad41d340a5`, 2026-10-07)
- **Primary Language:** Java (`src/main/java` and `src/test/java`).

## 2. Exclusions from Size Metrics
Per project Rule 6, generated code, third-party libraries, and configuration/data assets are excluded from source-code size metrics:

- **Excluded Directories (verified against `v1.14.0` and `v1.15.2` trees):**
  - `.git`, `.github`, `.ide-settings`, `.mvn` (VCS, CI, IDE, and Maven wrapper metadata)
  - `target`, `build`, `dist`, `out`, `generated`, `generated-sources` (compiled/generated outputs)
  - `lib`, `libs`, `vendor`, `node_modules` (third-party dependencies)
  - `doc`, `docs` (documentation)
  - `dotenv` (environment template files in `v1.15.2`)
  - `sql` (database schema and migration SQL scripts)
  - `rpt_base` (JasperReports `.jrxml` / `.jasper` templates in `v1.15.2`)
  - `rsc-test` (test resource fixtures)
  - `src/main/resources`, `src/test/resources` (Spring/application configuration properties and XML resources)
- **Excluded File Extensions:**
  - `.xml`, `.properties`, `.yml`, `.yaml`, `.json`, `.md`, `.txt` (configuration & documentation)
  - `.sql`, `.sh`, `.bat`, `.cmd`, `.jrxml`, `.jasper` (SQL scripts, shell/batch wrappers, report templates)
  - `.png`, `.jpg`, `.gif`, `.ico`, `.jar`, `.class` (binary assets & compiled bytecode)

*(Note: Code metrics in Step 4 measure production source under `src/main/java` only—excluding `src/test/java`—so production code complexity and duplication are not skewed by test fixtures. Because `cloc` and `java` (PMD CPD) are not installed on this machine, `scripts/collect_code_metrics.py` uses a Python Java line classifier cross-checked 1:1 against `lizard` NLOC (`26,331` / `28,082`) and a Pygments `JavaLexer` 100-token clone detector as the PMD CPD equivalent.)*

## 3. Object-Oriented Metric Definitions (CKJM-extended, Goal G2)
When executed on compiled `.class` files in `target/classes/` (`java -jar ckjm_ext.jar -x`), **CKJM-extended** (default flags: `-s` omitted so Java SDK `java.*`/`javax.*` classes are excluded; `-p` omitted so all visibility methods—public, protected, package, and private—are included) defines each metric as follows:

- **WMC (Weighted Methods per Class — Q2.1):** Sum of method weights in a class. Standard CKJM assigns unit weight (`1`) per method (`WMC = method count`); CKJM-extended also supports McCabe complexity weighting (`cc`), defaulting to unit weights in standard `-x` output.
- **DIT (Depth of Inheritance Tree — Q2.2):** Maximum inheritance path length from the class up to `java.lang.Object` (root class depth = `1` for direct subclasses of `Object`).
- **NOC (Number of Children — Q2.3):** Number of immediate subclasses within the analyzed project classes inheriting directly from the class.
- **CBO (Coupling Between Object Classes — Q2.4):** Number of other non-SDK classes coupled to the class (via method calls, field accesses, inheritance, exceptions, or argument/return types).
- **RFC (Response for a Class — Q2.5):** Number of distinct methods in the class's response set: all methods declared in the class plus distinct external methods directly invoked by them.
- **LCOM (Lack of Cohesion in Methods — Q2.6):** CKJM's standard `LCOM` follows the original Chidamber & Kemerer pair-difference definition:
  $$\text{LCOM} = \max(0, |P| - |Q|)$$
  where $|P|$ is the number of method pairs sharing **no** instance fields and $|Q|$ is the number of method pairs sharing **at least one** instance field (and `LCOM3` in CKJM-extended measures connected components in the method–field graph). Higher `LCOM` indicates lower cohesion.

## 4. Parser Dependencies (`tree-sitter`)
- Installed into `backend/venv/` only and pinned in [`backend/requirements.txt`](file:///C:/Users/Beza/Desktop/ass/backend/requirements.txt):
  - `tree-sitter==0.27.0`
  - `tree-sitter-java==0.23.5`
- **Why:** `v1.14.0` and `v1.15.2` target **Java 17** (`record`, `yield`, etc.). `tree-sitter-java` parsed **360/360** files in `v1.14.0` and **370/370** files in `v1.15.2` with **0 syntax errors** (whereas `javalang` stops at Java 8).

## 5. Process & Release Intervals (Step 8, Goals G3/G4/G5)
Because GitHub Issues are disabled on `informatici/openhospital-core` (`has_issues: false`), defect and requirement-change issues are collected from OpenHospital's public Atlassian Jira project **`OP`** (`https://openhospital.atlassian.net`, filtered to `component = "oh-core"`), combined with Git commit history (`workdir/_repo`) and GitHub Pull Requests / PR review comments.

### Version Intervals
- **`v1.14.0` interval:** Previous minor tag **`v1.13.0`** (`2023-06-20T23:24:53Z`) up to tag **`v1.14.0`** (`2024-02-18T19:11:38Z`), git range `v1.13.0..v1.14.0` (`325` commits). Jira `fixVersion = "1.14.0"`.
- **`v1.15.2` interval:** Tag **`v1.14.0`** (`2024-02-18T19:11:38Z`) up to tag **`v1.15.2`** (`2026-10-07T08:34:42Z`), git range `v1.14.0..v1.15.2` (`476` commits). Cumulative Jira fixVersions released in this interval: `"1.14.1"`, `"1.14.2"`, `"1.15.0"`, `"1.15.1"`, `"1.15.2"`.
- **Post-release window for DRE (`Q3.3`):** Exactly **90 days** immediately following each tag's release timestamp (`tag_date < issue.created <= tag_date + 90 days`) among `component = "oh-core"` `Bug Fixes` issues, representing defects reported shortly after release versus pre-release resolved bugs (`resolutiondate <= tag_date`).

## 6. Handling Unavailable Metrics
Per project Rule 2, no metric value is ever fabricated or guessed. If required source data is unavailable, the normalized JSON records:

```json
{
  "value": null,
  "reason": "...",
  "assumption": "..."
}
```
