#!/usr/bin/env python3
"""Black-box CVM++ regression checks. Uses Python 3.9+ and an already-built cvm."""
import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile


def lines(numbers):
    return "".join(f"{n}\n" for n in numbers)


EXPECTED = {
    "b1_int32min": [-2147483648],
    "b2_right_shift": [-1, -2, 4],
    "b3_unary_plus": [5, 0, 10],
    "b6_unary_folding": [-5, -1, 1, 0, 1, 0, -256],
    "break_continue": [1, 2, 4, 0, 1, 3],
    "calculator": [1111, 2222, 3333, 42],
    "edge_cases": [-2147483648, 2147483647, 30, 20, 10, 11, 1, 7, 6, 0,
                   16, 1, 2, 4, 32, 5, 5, 5, 6, 7],
    "fibonacci": [0, 1, 1, 2, 3, 5, 8, 13, 21, 34],
    "inc_dec": [5, 6, 7, 7, 7, 6, 5, 5],
    "o2_logical_folding": [1, 0, 1, 0, 0, 1],
    "o3_rle_test": [1, 2, 3, 100, 101, 200],
    "phase3_features": [26, 10, 15, 0, 1, 2],
    "scope": [20, 10, 1, 0, *range(10)],
    "test_script": [0, 1],
    "truth_machine": [8888, 0],
}
STDIN = {"calculator": "1\n19\n23\n", "truth_machine": "0\n"}
GROUPS = ["fixtures", "behavior", "dump", "errors", "optimizer", "repl", "limits"]


class Checks:
    def __init__(self, args, tmp):
        self.bin = args.binary.resolve()
        self.tests = args.root.resolve() / "tests"
        self.tmp = tmp
        self.timeout = args.timeout
        self.count = Counter()
        self.bad = Counter()
        self.verbose = args.verbose

    def check(self, name, *args, source=None, stdin="", expect=(), error=None,
              repl=False, inspect=None, timeout=None):
        self.count[self.group] += 1
        label = f"{self.group}/{name}"
        cmd = [self.bin, *args]
        if source is not None:
            file = self.tmp / "case.cvm"
            file.write_text(source + "\n", encoding="utf8")
            cmd.append(file)
        try:
            # Use temporary streams so a runaway script cannot fill Python's heap.
            with TemporaryFile() as out, TemporaryFile() as err:
                p = subprocess.run(cmd, input=stdin.encode(), stdout=out, stderr=err,
                                   timeout=timeout or self.timeout, cwd=self.tmp)
                if out.tell() > 1048576 or err.tell() > 1048576:
                    raise ValueError("more than 1 MiB of output")
                out.seek(0)
                err.seek(0)
                stdout = out.read().decode().replace("\r\n", "\n")
                stderr = err.read().decode().replace("\r\n", "\n")
            issues = []
            if error and not repl:
                if not 1 <= p.returncode <= 125:
                    issues.append(f"expected normal failure, got status {p.returncode}")
            elif p.returncode != 0:
                issues.append(f"expected success, got status {p.returncode}")
            if error:
                patterns = error if isinstance(error, list) else [error]
                msgs = stderr.splitlines()
                if len(msgs) != len(patterns) or any(not re.search(x, y) for x, y in zip(patterns, msgs)):
                    issues.append(f"expected {patterns!r}, got stderr {stderr[:300]!r}")
            elif stderr:
                issues.append(f"unexpected stderr {stderr[:300]!r}")
            if inspect:
                inspect(stdout)
            else:
                if repl:
                    # Ignore the version banner and prompts. Keep every program output line.
                    parts = stdout.split("cvm> ")
                    if len(parts) == 1:
                        raise ValueError("no REPL prompt")
                    stdout = "".join(parts[1:])
                if stdout != lines(expect):
                    issues.append(f"expected {lines(expect)[:200]!r}, got stdout {stdout[:200]!r}")
            if issues:
                raise ValueError(" | ".join(issues))
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            self.bad[self.group] += 1
            print(f"FAIL {label}  {exc}")
        else:
            if self.verbose:
                print(f"PASS {label}")

    def fixtures(self):
        wanted = set(EXPECTED)
        found = {f.stem for f in self.tests.glob("*.cvm")}
        if found != wanted:
            raise SystemExit(f"Fixture inventory changed. Missing {wanted-found}, no oracle for {found-wanted}")
        for name in sorted(wanted):
            self.check(name, self.tests / (name + ".cvm"), stdin=STDIN.get(name, ""), expect=EXPECTED[name])

    def behavior(self):
        empty = self.tmp / "empty.cvm"
        empty.touch()
        self.check("empty-file", empty)
        for args, result in [([2, 4, 7], -3), ([3, 7, 6], 42), ([4, -7, 3], -2),
                             ([4, 42, 0], 9999), ([9, 1, 2], 8888)]:
            self.check("calc-" + "-".join(map(str, args)), self.tests / "calculator.cvm",
                       stdin=lines(args), expect=[1111, 2222, 3333, result])
        positives = [
            ("nested", """
                let n=0;
                for(let i=0;i<4;i++){
                    if(i==1) continue;
                    let j=0;
                    while(j<5){
                        ++j;
                        if(j==2) continue;
                        if(j==4) break;
                        n=n+10*i+j;
                    }
                    if(i==2) break;
                }
                print n;""", [48]),
            ("scope-reuse", "let x=9; {let x=x+1; print x;} {let y; print y;} print x;", [10,0,9]),
            ("for-shadow", "let i=40; for(let i=0;i<2;++i){print i;} print i;", [0,1,40]),
            ("skip-rhs", """
                let f=0; let t=42; let z=0;
                print f && (z=1); print t || (z=2); print z;
                print t && (z=7); print z; print f || (z=9); print z;
                print t || (1/f); print f && (1/f);""", [0,1,0,1,7,1,9,1,0]),
            ("mixed-precedence", "print 2 | 4 ^ 6 & 3; print 3 << 1 + 2; print 4 | 2 && 0; print 2 & 3 == 2;",
             [6,24,0,0]),
            ("bitwise-parity", "let a=5; let b=3; print 5^3; print a^b; print ~a; print ~5;", [6,6,-6,-6]),
            ("shift-bounds", "let n=-8; let x=1; print n>>0; print n>>31; print x<<31; print 1<<31; print x<<0;",
             [-8,-1,-2147483648,-2147483648,1]),
            ("signed", "let n=-7; print n/3; print n%3; print 7/(-3); print 7%(-3);", [-2,-1,-2,1]),
            ("comparison", "let a=4; let b=5; print a<=a; print b>=a; print b!=a; print a>b; print a==b;",
             [1,1,1,0,0]),
            ("chained-side-effects", "let a; let b; let z=3; print a=b=z++; print a; print b; print z;",
             [3,3,3,4]),
            ("literal-bases", "/* comment */ print 0X7FFFFFFF; print 0B11; print 0O10;", [2147483647,3,8]),
            ("stack-balance", "let n=0; for(let i=0;i<5000;i++){ if(i%2) continue; n++; } print n;", [2500]),
            ("slot-256", "".join(f"let a{i}={i};" for i in range(257)) +
             "a256=900; print a0; print a255; print a256;", [0,255,900]),
        ]
        for name, source, expected in positives:
            self.check(name, source=source, expect=expected)

    def dump(self):
        def inspect(text, test):
            header, *rows = text.splitlines()
            if header != "== Compiled Bytecode ==" or not rows:
                raise ValueError("expected one nonempty dump")
            simple = set(("PUSH_0 PUSH_1 ADD SUB MUL DIV MOD EQ NEQ LT GT LTE GTE BIT_XOR BIT_AND "
                          "BIT_OR SHL SHR BIT_NOT NOT NORMALIZE NEG POP PRINT INPUT HALT").split())
            widths = {"PUSH_INT": 5, "PUSH_BOOL": 2, "JMP": 5, "JMP_IF_FALSE": 5}
            widths.update(dict.fromkeys(["GET_VAR", "SET_VAR", "SET_VAR_PUSH"], 3))
            offsets, jumps, ops, byline = {}, [], [], {}
            pos = 0
            line = None
            for row in rows:
                fields = row.split()
                if len(fields) < 3 or not fields[1].isdigit() or int(fields[1]) != pos:
                    raise ValueError(f"unexpected output or offset at {pos}: {row!r}")
                src, _, op, *args = fields
                if src != "|":
                    if not src.isdigit() or int(src) == line:
                        raise ValueError(f"unexpected source marker {row!r}")
                    line = int(src)
                if line is None or op not in simple | widths.keys():
                    raise ValueError(f"bad instruction {row!r}")
                offsets[pos] = op
                byline.setdefault(line, []).append(op)
                ops.append(op)
                if op in ("JMP", "JMP_IF_FALSE"):
                    if len(args) != 3 or args[:2] != [str(pos), "->"] or not args[2].isdigit():
                        raise ValueError(f"bad jump {row!r}")
                    jumps.append((pos, int(args[2])))
                elif op in widths:
                    if len(args) != 1 or not re.fullmatch(r"-?\d+", args[0]):
                        raise ValueError(f"bad operand {row!r}")
                elif args:
                    raise ValueError(f"unexpected operand {row!r}")
                pos += widths.get(op, 1)
            if ops[-1:] != ["HALT"] or ops.count("HALT") != 1 or any(t not in offsets for _, t in jumps):
                raise ValueError("invalid HALT or jump destination")
            if test == "fibonacci":
                gold = [(21,68),(63,12)]
                if jumps != gold:
                    raise ValueError(f"expected forward and backward targets {gold}, got {jumps}")
            if test == "o3_rle_test" and (byline.get(4, []).count("PRINT") != 2 or
                                         byline.get(11, []).count("PRINT") != 1):
                raise ValueError("incorrect line mapping at lines 4 or 11")
            if test == "edge_cases" and not {"BIT_XOR","BIT_OR","BIT_AND","SHL","SHR","SET_VAR_PUSH"} <= set(ops):
                raise ValueError("missing edge-case instructions")
            if test == "test_script" and ({"JMP","JMP_IF_FALSE"} & set(ops) or
                                          not {"PUSH_0","PUSH_1"} <= set(ops)):
                raise ValueError("constant branches or compact literals changed")
            if test in ("o2_logical_folding","b6_unary_folding"):
                if set(ops) - {"PUSH_0","PUSH_1","PUSH_INT","PRINT","HALT"}:
                    raise ValueError("expected folded constants")
                if ops.count("PRINT") != len(EXPECTED[test]):
                    raise ValueError("wrong folded print count")
            if test == "input" and ops != ["INPUT", "PRINT", "HALT"]:
                raise ValueError("dump must not read stdin or execute the program")

        names = ["fibonacci", "o3_rle_test", "o2_logical_folding", "b6_unary_folding",
                 "edge_cases", "test_script"]
        for name in names:
            self.check(name, "--dump", self.tests / (name + ".cvm"), inspect=lambda text: inspect(text, name))
        self.check("input", "--dump", source="print input;", inspect=lambda text: inspect(text, "input"))

    def errors(self):
        self.check("missing", self.tmp / "missing.cvm", error=r"Could not open file")
        # A directory can open successfully on Unix, then fail on the first read.
        self.check("directory", self.tmp, error=r"Could not (open|read) file")
        self.check("dump-directory", "--dump", self.tmp, error=r"Could not (open|read) file")
        self.check("calculator-eof", self.tests / "calculator.cvm", expect=[1111],
                   error=r"Runtime Error \[line 4\].*Invalid input")
        self.check("truth-eof", self.tests / "truth_machine.cvm", expect=[8888],
                   error=r"Runtime Error \[line 6\].*Invalid input")
        self.check("dump-parse", "--dump", source="print 1; let bad=;", error=r"Parser Error")
        self.check("operator-line", source="let z=0;\nprint 1 /\n z;",
                   error=r"Runtime Error \[line 2\].*Division by zero")
        self.check("unary-operator-line", source="let n=-2147483648;\nprint -\nn;",
                   error=r"Runtime Error \[line 2\].*overflow in negation")
        self.check("prefix-operator-line", source="let n=2147483647;\n++\nn;",
                   error=r"Runtime Error \[line 2\].*overflow in addition")
        self.check("postfix-operator-line", source="let n=-2147483648;\nn\n--;",
                   error=r"Runtime Error \[line 3\].*overflow in subtraction")
        cases = [
            ("update-name-line", "++\nmissing;", r"Compile Error \[line 2\].*Undeclared variable 'missing'"),
            ("prefix", "print 0x;", r"Lexer Error.*Expected hex digits"),
            ("block", "/* never closed", r"Lexer Error.*Unterminated block comment"),
            ("invalid-digit", "print 0b2;", r"Lexer Error.*Expected binary digits"),
            ("parse-no-partial", "print 10; let a = ; print 42;", r"Parser Error.*Expect expression"),
            ("invalid-target", "(2+3)=4;", r"Parser Error.*Invalid assignment target"),
            ("invalid-target-line", "(2+3) =\n 4;", r"Parser Error \[line 1:7\].*Invalid assignment target"),
            ("assignment-line", "missing =\n 42;", r"Compile Error \[line 1\].*Undeclared variable 'missing'"),
            ("unused-name-line", "(missing\n);", r"Compile Error \[line 1\].*Undeclared variable 'missing'"),
            ("input-line", "print\n input;", r"Runtime Error \[line 2\].*Invalid input"),
            ("duplicate", "let a=1; let a=2;", r"Compile Error \[line 1\].*already declared"),
            ("duplicate-line", "let a=1;\nlet a=\n 2;", r"Compile Error \[line 2\].*already declared"),
            ("scope-exit", "{let x=1;} print x;", r"Compile Error \[line 1\].*Undeclared variable"),
            ("for-exit", "for(let i=0;i<1;i++){} print i;", r"Compile Error \[line 1\].*Undeclared variable"),
            ("break", "break;", r"Compile Error \[line 1\].*outside of a loop"),
            ("continue", "continue;", r"Compile Error \[line 1\].*outside of a loop"),
            ("range", "print 2147483648;", r"Compile Error \[line 1(:\d+)?\].*out of range"),
            ("constant-add", "print 2147483647+1;", r"Compile Error \[line 1(:\d+)?\].*overflow"),
            ("constant-mul", "print 50000*50000;", r"Compile Error \[line 1(:\d+)?\].*overflow"),
            ("constant-zero", "print 1/0;", r"Compile Error \[line 1(:\d+)?\].*Division by zero"),
            ("constant-mod", "print 1%0;", r"Compile Error \[line 1(:\d+)?\].*Modulo by zero"),
            ("constant-shift", "print 2<<32;", r"Compile Error \[line 1(:\d+)?\].*Invalid shift"),
            ("constant-neg", "print -2147483649;", r"Compile Error \[line 1(:\d+)?\].*overflow in constant negation"),
            ("constant-bitnot", "print ~2147483648;", r"Compile Error \[line 1(:\d+)?\].*out of range: 2147483648"),
        ]
        for name, src, regex in cases:
            self.check(name, source=src, error=regex)
        for name, value, expr, msg in [
            ("add", 2147483647, "n+1", "overflow in addition"),
            ("sub", -2147483648, "n-1", "overflow in subtraction"),
            ("mul", 50000, "n*n", "overflow in multiplication"),
            ("div", -2147483648, "n / -1", "overflow in division"),
            ("mod", -2147483648, "n % -1", "overflow in modulo"),
            ("neg", -2147483648, "-n", "overflow in negation"),
            ("update", 2147483647, "n++", "overflow in addition"),
            ("zero", 0, "1/n", "Division by zero"),
            ("modzero", 0, "1%n", "Modulo by zero"),
            ("shift-low", -1, "1>>n", "Invalid shift amount"),
            ("shift-high", 32, "1<<n", "Invalid shift amount"),
        ]:
            self.check("runtime-"+name, source=f"let n={value};\n\n// gap\nprint {expr};\nprint 42;",
                       error=r"Runtime Error \[line 4\].*" + msg)

    def optimizer(self):
        for name, source, pattern in [
            ("div", "let z=0; 5/z; print 42;", "Runtime Error.*Division by zero"),
            ("overflow", "let n=2147483647; n+1; print 42;", "Runtime Error.*overflow in addition"),
            ("name", "missing; print 42;", r"Compile Error \[line 1\].*Undeclared variable"),
            ("if-range", "if(2147483648) print 42;", r"Compile Error \[line 1(:\d+)?\].*out of range"),
            ("while-range", "while(2147483648) print 42;", r"Compile Error \[line 1(:\d+)?\].*out of range"),
            ("constant", "1/0; print 42;", r"Compile Error \[line 1(:\d+)?\].*Division by zero"),
        ]:
            self.check(name, source=source, error=pattern)

    def repl(self):
        for name, script, errors, expected in [
            ("parse-keeps-state", "let k=11;\nlet = ;\nprint k;", ["Parser Error"], [11]),
            ("runtime-keeps-state", "let k=11;\nlet z=0;\nprint 5+1/z;\nprint k;",
             ["Runtime Error.*Division by zero"], [11]),
            ("range-keeps-state", "let k=11;\nprint 3333333333333333333333+1;\nprint k;",
             ["Compile Error.*out of range"], [11]),
            ("loop-recovery", "let k=11;\nwhile(true){print missing;}\nbreak;\nprint k;",
             ["Compile Error.*Undeclared", "Compile Error.*outside of a loop"], [11]),
            ("failed-declaration", "let k=11;\nlet z=0;\nlet bad=1/z;\nprint bad;\nlet bad=42;\nprint bad;\nprint k;",
             ["Runtime Error.*Division by zero", "Compile Error.*Undeclared"], [42,11]),
            ("slot-reuse", "let z=0;\n{let previous=89;}\nlet bad=1/z;\nprint bad;",
             ["Runtime Error.*Division by zero", "Compile Error.*Undeclared"], []),
            ("partial-effects", "let x=1;\nlet z=0; x=7; print x; 1/z;\nprint z;\nprint x;\nlet z=9; print z;",
             ["Runtime Error.*Division by zero", "Compile Error.*Undeclared variable 'z'"], [7,7,9]),
        ]:
            self.check(name, stdin=script+"\nexit\n", error=errors, repl=True, expect=expected)

    def limits(self):
        src = "".join(f"let v{i}={i};\n" for i in range(65536))
        self.check("last-slot", source=src+"v65535=42; print v0; print v32768; print v65535;",
                   expect=[0,32768,42], timeout=max(30, self.timeout))
        self.check("one-too-many", source=src+"let excess=0;", error=r"Compile Error.*Variable limit exceeded",
                   timeout=max(30, self.timeout))

    def run(self, groups):
        for group in groups:
            self.group = group
            getattr(self, group)()
            n = self.count[group]
            print(f"{group}: {n-self.bad[group]}/{n} passed")
        total = sum(self.count.values())
        bad = sum(self.bad.values())
        print(f"TOTAL {total-bad}/{total} passed, {bad} failed")
        return int(bool(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("binary", type=Path, help="path to cvm or cvm.exe")
    ap.add_argument("root", type=Path, nargs="?", default=Path("."), help="source root containing tests")
    ap.add_argument("--groups", nargs="+", choices=GROUPS, default=GROUPS)
    ap.add_argument("--timeout", type=float, default=4.0)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    if not args.binary.is_file() or not (args.root/"tests").is_dir() or args.timeout <= 0:
        ap.error("Need an existing binary, source root with tests/ and a positive timeout")
    with TemporaryDirectory(prefix="cvm-check-") as tmp:
        return Checks(args, Path(tmp)).run(args.groups)


if __name__ == "__main__":
    sys.exit(main())
