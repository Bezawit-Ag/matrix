# Halstead, Maintainability Index & Basic COCOMO Rules (Step 6)

## 1. Java Parser
- Parser: `tree-sitter==0.27.0` with `tree_sitter_java==0.23.5` (`Language(tree_sitter_java.language())`, `Parser(lang)`).
- Any file where `tree.root_node.has_error` is `True` is explicitly reported rather than skipped silently.

## 2. Halstead Operator & Operand Classification (`Q1.3`)
Tokens are extracted directly from the `tree-sitter-java` Concrete Syntax Tree (CST):

- **Ignored:**
  - `line_comment` (`// ...`) and `block_comment` (`/* ... */`).
  - Closing paired delimiters `)`, `]`, `}` (each pair `()`, `[]`, `{}` is counted **once** on the opening delimiter `(`, `[`, `{`).
- **Operands (`n2`, `N2`):**
  - `identifier`, `type_identifier` (variable, method, class, package, and type names)
  - `this`, `super`
  - Numeric, boolean, character, null, and string literals: `decimal_integer_literal`, `hex_integer_literal`, `octal_integer_literal`, `binary_integer_literal`, `decimal_floating_point_literal`, `hex_floating_point_literal`, `true`, `false`, `null_literal`, `character_literal`, and `string_literal` (each string literal is counted as **one** operand token by its full text, e.g. `"HI"`).
- **Operators (`n1`, `N1`):**
  - Arithmetic, relational, logical, bitwise, assignment, lambda, method-ref, member-access, ternary, and varargs symbols (`+`, `-`, `*`, `/`, `%`, `++`, `--`, `=`, `+=`, `-=`, `*=`, `/=`, `==`, `!=`, `<`, `<=`, `>`, `>=`, `&&`, `||`, `!`, `&`, `|`, `^`, `<<`, `>>`, `>>>`, `|=`, `^=`, `->`, `::`, `.`, `?`, `:`, `...`, `@`).
  - Delimiters / statement separators: `(`, `[`, `{`, `,`, `;`.
  - Java keywords & primitive/void type keywords: `package`, `import`, `class`, `interface`, `@interface`, `enum`, `record`, `extends`, `implements`, `throws`, `public`, `private`, `protected`, `static`, `final`, `abstract`, `synchronized`, `volatile`, `transient`, `native`, `default`, `if`, `else`, `for`, `while`, `do`, `switch`, `case`, `break`, `continue`, `return`, `throw`, `try`, `catch`, `finally`, `new`, `instanceof`, `assert`, `yield`, `void`, `boolean`, `byte`, `short`, `int`, `long`, `float`, `double`, `char`.
- **Halstead Formulas:**
  - Vocabulary: $n = n_1 + n_2$
  - Program Length: $N = N_1 + N_2$
  - Volume: $V = N \cdot \log_2(n)$ (0 if $n \le 1$)
  - Difficulty: $D = \frac{n_1}{2} \cdot \frac{N_2}{n_2}$ (0 if $n_2 = 0$)
  - Effort: $E = D \cdot V$
  - Estimated Bugs (Halstead volume estimator): $B = \frac{V}{3000}$

## 3. Maintainability Index (`Q1.4`)
Using per-file Halstead Volume $V$, per-file average method Cyclomatic Complexity $\text{CC}$ from Step 4 (`raw/<version>/lizard.csv`, defaulting to `1.0` for files with 0 methods such as marker interfaces), and per-file code lines $\text{LOC}$ (`code_lines` from Step 4 `raw/<version>/loc_files.csv`):

- **Raw SEI formula:**
  $$\text{MI}_{\text{raw}} = 171 - 5.2 \ln(\max(V, 1)) - 0.23 \cdot \text{CC} - 16.2 \ln(\max(\text{LOC}, 1))$$
- **Normalized 0–100 formula (reported as primary `Q1.4` value):**
  $$\text{MI}_{\text{norm}} = \max\!\left(0,\; \min\!\left(100,\; \frac{\text{MI}_{\text{raw}} \times 100}{171}\right)\right)$$
- Both `mi_raw` and `mi_normalized` are saved per file and averaged at project level; `Q1.4` reports `mi_normalized` (`0–100` scale) so benchmarks ($\ge 65$ good, $50\text{–}64$ moderate, $< 50$ low maintainability) apply consistently.

## 4. Basic COCOMO — Organic Mode (`Q5.2`)
Computed from production `src/main/java` size $\text{KLOC} = \text{code\_lines} / 1000$:
- Organic coefficients: $a = 2.4$, $b = 1.05$, $c = 2.5$, $d = 0.38$
- Effort: $E = 2.4 \times \text{KLOC}^{1.05}$ (person-months)
- Schedule: $T_{\text{dev}} = 2.5 \times E^{0.38}$ (months)
- Average Team Size: $P = E / T_{\text{dev}}$ (persons)
