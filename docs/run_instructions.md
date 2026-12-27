# Run Instructions

All scripts run from the repository root (`c:\Users\Beza\Desktop\ass`) and accept `--version <tag|all>`.

## Step 2: Setup Shared Clone, Tag Worktrees & Feasibility Check

1. Clone the repository once into `workdir/_repo` and create detached git worktrees in `workdir/v1.14.0/` and `workdir/v1.15.2/`:

```powershell
.\backend\venv\Scripts\python.exe scripts\setup_repos.py --version all
```

2. Run the feasibility check across both tags:

```powershell
.\backend\venv\Scripts\python.exe scripts\feasibility_check.py --version all
```

## Step 3: Build & Run Tests with JaCoCo (`Q3.4`, `Q3.5`)

**Prerequisites:**
- **JDK 17** installed with `JAVA_HOME` set and `%JAVA_HOME%\bin` on `PATH` (not currently installed on this machine).
- Maven itself is provided per-tag via `mvnw.cmd` (`3.8.8` in `v1.14.0`, `3.9.6` in `v1.15.2`).
- Tests use the bundled **in-memory H2 database** (`src/test/resources/database.properties`)—no external MySQL/MariaDB instance is needed. Network access is needed on first run so Maven can download dependencies and `jacoco-maven-plugin`.

Once JDK 17 is installed and `JAVA_HOME` is set, run:

```powershell
.\backend\venv\Scripts\python.exe scripts\collect_tests_coverage.py --version all
```

The script leaves `pom.xml` untouched by generating a temporary `pom_jacoco.xml` copy (`mvnw.cmd -f pom_jacoco.xml clean test`), copies `surefire-reports/`, `jacoco.xml`, and `maven_test.log` into `raw/<version>/`, and writes `Q3.4` / `Q3.5` into `data/<version>/goal_3.json`.

## Step 4: LOC, Cyclomatic Complexity & 100-Token Duplication (`Q1.1`, `Q1.2`, `Q3.6`)

Runs on `src/main/java` only (excluding `src/test`, `target/`, resources, and generated/third-party folders):

```powershell
.\backend\venv\Scripts\python.exe scripts\collect_code_metrics.py --version all
```

Raw outputs are saved in `raw/<version>/` (`loc_files.csv`, `loc_summary.txt`, `lizard.txt`, `lizard.csv`, `cpd_100tokens.txt`, `cpd_100tokens.json`) and normalized JSON in `data/<version>/g1_size.json` and `data/<version>/goal_3.json`.

## Step 5: Compile & Run CKJM-extended (`Q2.1`–`Q2.6`)

**Prerequisites:**
- **JDK 17** installed with `JAVA_HOME` set and `java` on `PATH`.
- **CKJM-extended** (`ckjm_ext.jar`) placed in `tools/ckjm_ext.jar` or pointed to by the `CKJM_JAR` environment variable.

Exact commands executed by `scripts/collect_oo_metrics.py` per version:
```powershell
# 1. Compile only project source (into workdir/<version>/target/classes)
.\mvnw.cmd compile

# 2. Pipe only target/classes/**/*.class (no dependency JARs) to CKJM-extended (-x for XML; -s omitted to exclude Java SDK)
Get-ChildItem -Recurse target\classes -Filter *.class | ForEach-Object { $_.FullName } | java -jar <path-to-ckjm_ext.jar> -x > raw\<version>\ckjm_ext.xml
```

Via Python wrapper:
```powershell
.\backend\venv\Scripts\python.exe scripts\collect_oo_metrics.py --version all
```

## Step 6: Halstead, Maintainability Index & Basic COCOMO (`Q1.3`, `Q1.4`, `Q5.2`)

Run the Halstead unit tests on the 2 tiny hand-countable Java files:

```powershell
.\backend\venv\Scripts\python.exe -m unittest tests/test_halstead_mi.py -v
```

Run the Step 6 collector on `src/main/java` (requires Step 4 outputs in `raw/<version>/`):

```powershell
.\backend\venv\Scripts\python.exe scripts\halstead_mi.py --version all
```

## Step 7: Function Points Estimate (`Q1.5`)

Scan JPA entities, managers, services, and controllers (`src/main/java`), export a human-reviewable CSV (`raw/<version>/fp_items.csv`), and write `data/<version>/g1_fp.json`:

```powershell
.\backend\venv\Scripts\python.exe scripts\collect_function_points.py --version all
```

## Step 8: Process, Quality, Requirements Change & Effort/Cost (`Q3.1`–`Q3.3`, `Q4.1`–`Q4.6`, `Q5.1`, `Q5.3`, `Q5.4`)

Optional: set `GITHUB_TOKEN` in the environment to avoid GitHub's 60 req/hr anonymous limit:

```powershell
$env:GITHUB_TOKEN = "ghp_..."
.\backend\venv\Scripts\python.exe scripts\collect_process_data.py --version all
```

Raw Jira/GitHub API responses, git logs, and the 30-commit random samples are cached in `raw/process/`. Pass `--refresh` to re-fetch cached API responses.

## Step 9: Merge Summary & Run Backend API (`data/`, `raw/`)

1. Merge per-version metric files from `data/<version>/` into `data/summary.json`:

```powershell
.\backend\venv\Scripts\python.exe scripts\build_summary.py --version all
```

2. Run backend API tests:

```powershell
$env:PYTHONPATH = "c:\Users\Beza\Desktop\ass\backend"
.\backend\venv\Scripts\python.exe -m unittest discover -s backend/tests -v
```

3. Start the FastAPI server (`http://localhost:8000`) for the frontend dev server (`http://localhost:5173`):

```powershell
.\backend\venv\Scripts\uvicorn.exe app.main:app --app-dir backend --reload --port 8000
```

Available GQM dataset endpoints:
- `GET /api/v1/summary` (merged comparison table + status counts)
- `GET /api/v1/goals` (list of G1–G5 goals and questions)
- `GET /api/v1/goals/{goal_id}` (per-goal metrics & details from `data/<version>/`, optional `?version=`)
- `GET /api/v1/raw` (list of raw files in `raw/`, optional `?folder=`)
- `GET /api/v1/raw/content?path=<relpath>` (preview lines from a raw file)
