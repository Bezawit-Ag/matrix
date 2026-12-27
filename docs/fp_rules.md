# Function Points Estimation Rules (`Q1.5` — Unadjusted Function Points)

> **Important:** Function Points are inherently a functional/requirements-level sizing method that requires human review of elementary processes and Data Element Types (DETs) / Record Element Types (RETs). The counts produced by `scripts/collect_function_points.py` are **static-scan estimates only** (`manually reviewed: false`), intended as a starting worksheet for manual review using the generated `raw/<version>/fp_items.csv`.

## 1. Candidate Discovery Scope (`src/main/java` only)
Every `.java` file under `src/main/java` is parsed with `tree-sitter-java` to identify:
1. **JPA Entities / Tables (`@Entity`, `@Table`):** Data model classes representing persistent domain entities.
2. **REST Controllers (`@RestController`, `@Controller`):** Web/API entrypoints (`0` found in `openhospital-core`, because HTTP endpoints live in the separate `openhospital-api` repository).
3. **Manager Classes (`src/main/java/**/manager/*.java`):** Business-layer managers exposed to `openhospital-gui` and `openhospital-api` (excluding interfaces and `abstract` classes).
4. **Service / IO Classes (`src/main/java/**/service/*.java` or `@Service`):** Persistence/integration classes (`*IoOperations`, `*Service`, excluding Spring Data `*Repository` interfaces and `*EventListener` classes).

## 2. Counting Boundary (Avoiding Layer Double-Counting)
Because `openhospital-core` uses a layered `Manager -> IoOperations -> Repository` architecture where each `*BrowserManager` method typically delegates directly to a matching `*IoOperations` method (e.g. `AgeTypeBrowserManager.getAgeType()` → `AgeTypeIoOperations.getAgeType()`):
- All candidate managers and services are listed in `raw/<version>/fp_candidates.json`.
- For **transaction counting (EI, EO, EQ)**, only **concrete Manager classes** (plus REST controllers if any existed, and concrete `*Service` classes in modules with no manager class) are counted, avoiding 2× double-counting across the manager and service layers.
- Standard Java boilerplate (`toString`, `equals`, `hashCode`, `compareTo`) and simple bean getters/setters on entities are excluded from transaction counts.

## 3. IFPUG Average Complexity Weights
Using standard IFPUG Unadjusted Function Point (UFP) average weights:

| Component Type | Code | Mapping Rule in `openhospital-core` | Average Weight |
| --- | --- | --- | ---: |
| Internal Logical File | **ILF** | Each concrete JPA `@Entity` (or `@Table`) class | **10** |
| External Output | **EO** | Public manager methods in reporting/export classes (`*Report*`, `*Excel*`, `*Stat*`) or whose name indicates report/aggregation/export (`report`, `pdf`, `excel`, `export`, `count`, `sum`, `total`, `stat`, `aggregate`, `calculate`, `compute`, `chart`) | **5** |
| External Input | **EI** | Public manager methods whose name starts with / indicates state mutation or input validation (`new`, `create`, `insert`, `add`, `save`, `store`, `update`, `edit`, `modify`, `delete`, `remove`, `cancel`, `close`, `pay`, `merge`, `validate`, `discharge`, `admit`, `set`) | **4** |
| External Inquiry | **EQ** | Public manager methods whose name starts with / indicates read/lookup (`get`, `find`, `search`, `load`, `list`, `fetch`, `read`, `is`, `has`, `check`, `exists`, `select`, `show`, `print`) | **4** |
| Unclassified Helper | `EXCLUDED` | Remaining public helper/utility methods (e.g., `compileDefaultFilename`, `getManager`) listed in CSV with weight `0` for human review | **0** |

$$\text{Estimated UFP} = (10 \times N_{\text{ILF}}) + (4 \times N_{\text{EI}}) + (5 \times N_{\text{EO}}) + (4 \times N_{\text{EQ}})$$
