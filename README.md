# CVM++

**CVM++** is a high-performance, stack-based virtual machine and compiler written from scratch in modern C++17. It features a complete pipeline — lexer, recursive-descent parser, single-pass compiler with constant folding, and a bytecode VM with strict runtime safety guarantees.

[![CI](https://github.com/Komal-ai417/CVM-plus-plus/actions/workflows/ci.yml/badge.svg)](https://github.com/Komal-ai417/CVM-plus-plus/actions/workflows/ci.yml)

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Build Instructions](#build-instructions)
- [Usage](#usage)
  - [REPL Mode](#repl-mode)
  - [Script Execution](#script-execution)
  - [Bytecode Dump](#bytecode-dump)
- [Language Reference](#language-reference)
- [Tests](#tests)
- [Contributing](#contributing)
- [License](#license)

---

## Features

- **Stack-Based VM** — Executes tightly packed bytecode with bounded stack operations and runtime overflow/underflow protection.
- **Direct Threading (Computed Gotos)** — Fetch-decode-execute loop utilizes computed gotos on GCC/Clang to completely eliminate branch mispredictions for extreme opcode throughput.
- **Dead-Code Elimination** — The compiler removes unreachable branches with literal conditions and skips unused literal and variable loads after validation. Unused arithmetic still runs when it can raise an error.
- **Single-Pass Compiler** — Translates the AST directly into dense, RLE-compressed bytecode in one linear pass.
- **Constant Folding** — Binary, unary, and logical expressions on literal operands are evaluated at compile time, eliminating runtime overhead.
- **Deep Block Scoping** — Full lexical scoping with variable shadowing. Nested scopes clean up automatically on exit.
- **Short-Circuit Evaluation** — `&&` and `||` skip the right operand when the result is already determined.
- **Memory-Optimized Line Mapping** — Uses Run-Length Encoding (RLE) to store source-line info, dramatically reducing the memory footprint of compiled bytecode.
- **Bytecode Disassembler** — Human-readable bytecode dump via `--dump` flag or REPL `disasm on` command.
- **Interactive REPL** — Execute code line-by-line with robust error recovery. Valid variable bindings are preserved across lines even if a subsequent line contains a syntax or runtime error.
- **Portable Arithmetic** — Right shifts on negative integers use explicit sign-bit replication, avoiding implementation-defined C++ behavior.
- **Zero RTTI** — AST node identification uses a compile-time `NodeType` enum instead of `dynamic_cast`, enabling builds with `-fno-rtti`.

---

## Architecture

```mermaid
flowchart LR
    A["Source Code"] --> B["Lexer"]
    B -- "Tokens" --> C["Parser"]
    C -- "AST" --> D["Compiler"]
    D -- "Bytecode" --> E["Virtual Machine"]
    D -. "--dump" .-> F["Disassembler"]

    style A fill:#2d2d2d,stroke:#7c3aed,color:#e2e8f0
    style B fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style C fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style D fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style E fill:#064e3b,stroke:#10b981,color:#e2e8f0
    style F fill:#44403c,stroke:#a8a29e,color:#e2e8f0,stroke-dasharray: 5 5
```

| Layer            | File(s)                  | Description                                                                                         |
| :--------------- | :----------------------- | :-------------------------------------------------------------------------------------------------- |
| **Lexer**        | `lexer.cpp` `lexer.h`   | Tokenizes source text. Handles single-line/block comments, hex/binary/octal literals, and keywords. |
| **Parser**       | `parser.cpp` `parser.h` | Recursive-descent parser producing a typed AST. Uses `NodeType` enum for O(1) node identification.  |
| **Compiler**     | `compiler.cpp` `compiler.h` | Single-pass AST visitor emitting bytecode. Constant folding (binary, unary, logical) and short-circuit evaluation. |
| **Bytecode**     | `chunk.h` `opcode.h`    | Defines the bytecode format (including optimized 16-bit variable IDs and specialized zero/one opcodes), and the `Chunk` container for RLE-optimized source mapping. |
| **VM**           | `vm.cpp` `vm.h`         | High-speed stack interpreter using direct-threading dispatch (GCC/Clang), pre-allocated variable limits, portable arithmetic, and overflow traps. |
| **Disassembler** | `disasm.cpp` `disasm.h` | Pretty-prints bytecode with opcodes, operands, and absolute jump targets.                           |

---

## Getting Started

### Prerequisites

- A **C++17** compatible compiler (GCC 7+, Clang 5+, or MSVC 2017+)
- **CMake 3.10+**

### Build Instructions

```bash
git clone https://github.com/Komal-ai417/CVM-plus-plus.git
cd CVM-plus-plus

cmake -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
```

---

## Usage

### REPL Mode

Launch without arguments for an interactive session:

```bash
./build/cvm
> let x = 10;
> if (x > 5) { print x * 20; }
200
> disasm on
Bytecode disassembly enabled.
> print 1 + 2;
== Compiled Bytecode ==
0000  PUSH_INT        3
0005  PRINT
0006  HALT
3
```

**REPL commands:**

| Command       | Description                        |
| :------------ | :--------------------------------- |
| `exit`/`quit` | Exit the REPL                      |
| `disasm on`   | Enable bytecode disassembly output |
| `disasm off`  | Disable bytecode disassembly       |

### Script Execution

```bash
./build/cvm tests/fibonacci.cvm
./build/cvm tests/scope.cvm
./build/cvm tests/break_continue.cvm
```

### Bytecode Dump (inspect only)

Use `--dump` to print the compiled bytecode **without executing** the program:

```bash
./build/cvm --dump tests/fibonacci.cvm
```

> In the REPL, `disasm on` works differently — it prints the bytecode **and then executes** each line, so you can inspect what your code compiles to interactively.

---

## Language Reference

### Variables & Scoping

```javascript
let x = 42;
{
    let x = 100;    // shadows outer x
    print x;        // 100
}
print x;            // 42
```

### Control Flow

```javascript
if (x > 0) {
    print x;
} else {
    print -x;
}

while (x > 0) {
    x--;
}

for (let i = 0; i < 10; i++) {
    if (i == 5) continue;
    if (i == 8) break;
    print i;
}

// Empty clauses are valid
for (;;) {
    if (done) break;
}
```

### Operators

| Category       | Operators                                  |
| :------------- | :----------------------------------------- |
| **Arithmetic** | `+` `-` `*` `/` `%`                       |
| **Unary**      | `-` (negate) `+` (identity) `!` `~`       |
| **Update**     | `++` `--` (prefix and postfix)             |
| **Comparison** | `==` `!=` `<` `>` `<=` `>=`               |
| **Logical**    | `&&` `\|\|` `!`                            |
| **Bitwise**    | `&` `\|` `^` `<<` `>>` `~`               |

> **Note:** CVM++ performs strictly integer-based math. Division (`/`) and modulo (`%`) of negative numbers match C++ semantics by truncating toward zero, rather than flooring (as Python does).

### Numeric Literals

```javascript
let dec = 255;
let hex = 0xFF;      // hexadecimal
let bin = 0b11111111; // binary
let oct = 0o377;     // octal
```

### Comments

```javascript
// Single-line comment

/* Multi-line
   block comment */
```

### I/O

```javascript
print 42;           // output: 42
let x = input;      // reads an integer from stdin
```

### Booleans

Booleans function as a subset of integers, with 1 representing true and 0 representing false. While conditional contexts evaluate any non-zero integer as truthy, the NORMALIZE opcode strictly converts all non-zero values to 1 to maintain logical consistency:

```javascript
print true;         // 1
print false;        // 0
print true + 1;     // 2  (booleans are integers)
if (42) { print 1; } // 1 (non-zero = truthy)
```

> **Note:** `&&` and `||` always evaluate to `0` or `1` (boolean normalization via the `NORMALIZE` opcode). Unlike JavaScript or Python where `0 || 5` returns `5`, CVM++ returns `1`. This is by design — logical operators produce strict boolean results.

---

## Tests

The `tests/` directory contains regression and feature tests:

| Test File                | Coverage                                      |
| :----------------------- | :--------------------------------------------- |
| `fibonacci.cvm`          | Loops, variables, arithmetic                   |
| `scope.cvm`              | Block scoping, variable shadowing              |
| `break_continue.cvm`     | Loop control flow                              |
| `inc_dec.cvm`            | Prefix/postfix increment and decrement         |
| `b1_int32min.cvm`        | INT32_MIN literal representation               |
| `b2_right_shift.cvm`     | Portable arithmetic right shift                |
| `b3_unary_plus.cvm`      | Unary plus operator                            |
| `b6_unary_folding.cvm`   | Compile-time unary constant folding            |
| `o2_logical_folding.cvm` | Logical expression constant folding            |
| `phase3_features.cvm`    | Block comments, hex/bin/oct, empty `for(;;)`   |
| `edge_cases.cvm`         | 20 outputs for boundaries, shadowing, precedence, bitwise operators, short circuiting, a single loop and updates |
| `o3_rle_test.cvm`        | Repeated source lines, line gaps and jump targets |
| `test_script.cvm`        | Constant conditions, skipped branches and unused expression results |
| `calculator.cvm`         | Fixed inputs for arithmetic, division by zero and unknown operations |
| `truth_machine.cvm`      | Input 0 terminates. Input 1 intentionally loops forever. |

Run all tests:

```bash
# Linux/macOS
for f in tests/*.cvm; do echo "=== $f ===" && ./build/cvm "$f"; done

# Windows (PowerShell)
Get-ChildItem .\tests\*.cvm | ForEach-Object { Write-Host "=== $($_.Name) ===" ; .\build\cvm.exe $_.FullName }
```

`calculator.cvm` and `truth_machine.cvm` read `input`; pipe fixed values into them so they finish, for
example `printf '1\n19\n23\n' | ./build/cvm tests/calculator.cvm`. In CI each script takes its stdin from
the matching `tests/<name>.stdin` file when one exists.

For the full black-box regression checks, run the checker from the project root using Python 3.9 or later:

```bash
# Linux and macOS
python3 tests/validate.py ./build/cvm .

# Windows PowerShell with a multi-configuration generator
python tests/validate.py ./build/Release/cvm.exe .
```

The runner supplies input, sets timeouts, checks output and diagnostics, and validates the disassembly.
Use `--groups fixtures` for only the checked-in scripts or `-v` to list each check. Add expectations in
`tests/validate.py` when adding a new script.

Script and dump errors return a nonzero process status. A parse error prevents execution of the whole
script or REPL line. After a runtime error in the REPL, new names from that line are discarded.
Earlier writes to existing variables and printed output are retained. An unused expression can still
raise an arithmetic error.

---

## Contributing

We welcome contributions! Please see our [Contributing Guidelines](CONTRIBUTING.md) for details on how to build the project, our architectural rules, and the pull request process.
