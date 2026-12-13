"""Independently prove or refute a limited mathematical statement with Lean 4.

Only the parsed question determines the proposition. The answer contributes
one Boolean verdict. No supplied Lean source, tactic or file is ever executed.
See lean/README.md for the grammar and the exact scope of a successful check.
"""
from dataclasses import dataclass
from itertools import combinations, product
import operator
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Callable

import solvealoud_paths as paths

LEAN_VERSION = "4.36.0"
_ROOT = Path(__file__).resolve().parent
_VARS = "abcijkmnxyz"
_VAR = "[" + _VARS + "]"
_DOMAIN = r"(?:natural(?: numbers?)?|nonnegative integers?|nat|ℕ|integers?|int|ℤ)"
_VLIST = rf"{_VAR}(?:\s*(?:,|and)\s*{_VAR}){{0,2}}"
_QUANTIFIER = (rf"(?:∀|(?i:forall|for all|for every|for any))\s*"
               rf"(?:({_VLIST})\s*(?:∈|in|:)\s*((?i:{_DOMAIN}))|"
               rf"((?i:{_DOMAIN}))\s+({_VLIST}))")
_PREFIX = re.compile(r"(?i)^(?:prove(?: or disprove)?|show|verify|check|is it true|identity)"
                     r"\b(?:\s+(?:by|using) (?:mathematical )?induction)?"
                     r"(?:\s+that|\s+(?:the )?identity)?\s*:?\s*")
_TOTAL = """def solvealoudSum (f : Nat → Int) : Nat → Int
  | 0 => 0
  | n+1 => solvealoudSum f n + f (n+1)
"""
_AUDIT = re.compile(r"'solvealoudClaim' depends on axioms: \[([a-zA-Z., ]+)\]")
_FOUNDATIONS = {"propext", "Classical.choice", "Quot.sound"}


@dataclass(frozen=True)
class _Expr:
    code: str
    value: Callable[[dict], int]
    degree: int

    def __post_init__(self):
        # Charge one degree for constants too. Check at *every* node so
        # nested powers cannot make huge numbers even inside a zeroth power.
        if self.degree > 8:
            raise ValueError


def _polynomial(source, names):
    """Compile a short polynomial from fixed tokens. Variables get fresh names."""
    tokens = re.findall(r"[0-9]+|[^\s]", source)
    if not tokens or len(tokens) > 52:
        raise ValueError
    # Never reinterpret familiar functions or words as adjacent variables.
    if re.search(r"\b(?:max|min|by|in|any)\b", source):
        raise ValueError
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else ""

    def take():
        nonlocal pos
        if pos == len(tokens):
            raise ValueError
        pos += 1
        return tokens[pos - 1]

    def number(token):
        if not re.fullmatch("[0-9]{1,4}", token):
            raise ValueError
        n = int(token)
        return _Expr(str(n), lambda v: n, 1)

    def atom():
        token = take()
        if token == "(":
            expr = add()
            if take() != ")":
                raise ValueError
        elif token in names:
            expr = _Expr(names[token], lambda v: v[token], 1)
        else:
            expr = number(token)
        if peek() == "^":
            take()
            power = take()
            if not re.fullmatch("[0-6]", power) or tokens.count("^") > 6:
                raise ValueError
            n = int(power)
            return _Expr(f"({expr.code} ^ {n})", lambda v: expr.value(v)**n, max(1, expr.degree * n))
        return expr

    def multiply():
        expr = atom()
        while peek() == "*" or peek() == "(" or peek() in names:
            if peek() == "*":
                take()
            left, right = expr, atom()
            expr = _Expr(f"({left.code} * {right.code})",
                         lambda v, a=left, b=right: a.value(v) * b.value(v),
                         left.degree + right.degree)
        return expr

    def add():
        negative = peek() == "-"
        if negative:
            take()
        first = multiply()
        expr = _Expr(f"(-{first.code})", lambda v: -first.value(v), first.degree) if negative else first
        while peek() in ("+", "-"):
            op = take()
            sign = 1 if op == "+" else -1
            left, right = expr, multiply()
            expr = _Expr(f"({left.code} {op} {right.code})",
                         lambda v, a=left, b=right, s=sign: a.value(v) + s * b.value(v),
                         max(left.degree, right.degree))
        return expr

    result = add()
    if pos != len(tokens):
        raise ValueError
    return result


def _normalize(question):
    if not isinstance(question, str) or len(question) > 420:
        raise ValueError
    text = " ".join(question.split()).rstrip(".?")
    for old, new in ((r"\mathbb{N}", "ℕ"), (r"\mathbb{Z}", "ℤ"),
                     (r"\forall", "∀"), (r"\cdot", "*"), (r"\times", "*"),
                     (r"\leq", "≤"), (r"\geq", "≥"), (r"\neq", "≠"),
                     (r"\mid", "∣"), (r"\sum", "∑"),
                     ("²", "^2"), ("³", "^3"), ("×", "*"), ("·", "*"),
                     ("−", "-"), ("...", "…"), ("<=", "≤"), (">=", "≥"), ("!=", "≠")):
        text = text.replace(old, new)
    text = re.sub(r"\\in(?=\s|ℕ|ℤ)", "∈", text)
    text = re.sub(r"\^\{([0-6])\}", r"^\1", text)
    text = re.sub(r"\\frac\{([^{}]+)\}\{([1-9][0-9]?)\}", r"(\1)/\2", text)
    text = text.replace("$", " ").strip()
    if "--" in text or "/-" in text:
        raise ValueError
    return text


def _domain(text):
    """Extract an explicit prefix or suffix quantifier without dropping conditions."""
    identity = re.fullmatch(r"(?i:is) (.+) (?i:an identity)", text)
    if identity:
        return None, [], identity[1]
    stripped = _PREFIX.sub("", text, count=1)
    m = re.fullmatch(_QUANTIFIER + r"\s*[,.:]\s*(.+)", stripped)
    if m:
        variables, domain, dom, names, body = m.groups()
    else:
        m = re.fullmatch(r"(.+?),?\s+" + _QUANTIFIER, stripped)
        if not m:
            if text == stripped:
                raise ValueError
            # "Verify x=4" may refer to an earlier equation. Require the
            # student to ask about an identity or state a domain explicitly.
            if (re.match(r"(?i)^(?:verify|check|is it true)\b", text)
                    and not re.search(r"(?i)\bidentity\b", text)
                    and not _sum_claim(stripped)):
                raise ValueError
            return None, [], stripped
        body, variables, domain, dom, names = m.groups()
    natural = (domain or dom).lower().startswith(("nat", "nonnegative", "ℕ"))
    letters = re.split(r"\s*(?:,|and)\s*", variables or names)
    if len(set(letters)) != len(letters):
        raise ValueError
    return natural, letters, _PREFIX.sub("", body, count=1)


def _require_product(source):
    # Reject unparenthesized sums where the scope of ∑ or / is ambiguous.
    depth = 0
    for char in source:
        if char in "+-" and depth == 0:
            raise ValueError
        depth += int(char == "(") - int(char == ")")


def _sum_claim(body):
    """Sums are interpreted at all n ≥ 0 with the empty sum equal to zero."""
    if not body.startswith("∑") and "…" not in body:
        return None
    left, right = [part.strip() for part in body.rsplit("=", 1)]
    short = re.sub(r"\s+", "", left)
    examples = {"1+2+…+n": "k", "1+3+…+(2n-1)": "2*k-1", "1+3+…+(2*n-1)": "2*k-1",
                "1^2+2^2+…+n^2": "k^2", "1^3+2^3+…+n^3": "k^3"}
    summand = examples.get(short)
    if summand is None:
        m = re.fullmatch(r"∑_\{k\s*=\s*1\}\^(?:n|\{n\})\s*(.+)", left)
        if not m:
            raise ValueError
        summand = m[1].strip()
        _require_product(summand)
    # A slash applies to a product or a single grouped numerator. Never
    # interpret a+b/c as (a+b)/c.
    numerator, slash, divisor = right.partition("/")
    if slash:
        if not re.fullmatch("[1-9][0-9]?", divisor.strip()):
            raise ValueError
        _require_product(numerator)
    factor = int(divisor) if slash else 1
    term = _polynomial(summand, {"k": "(k : Int)"})
    total = _Expr(f"({factor} * solvealoudSum (fun k => {term.code}) v0)",
                  lambda v: factor * sum(term.value({"k": i}) for i in range(1, v["n"] + 1)),
                  term.degree + 1)
    return total, _polynomial(numerator, {"n": "(v0 : Int)"})


_OPS = {"=": operator.eq, "≠": operator.ne, "<": operator.lt,
        ">": operator.gt, "≤": operator.le, "≥": operator.ge}


def _relation(body):
    m = re.fullmatch(r"(.+) is (even|odd)", body)
    if m:
        return m[1], "=", "0" if m[2] == "even" else "1", 2
    m = re.fullmatch(r"(.+) is divisible by ([2-8])", body)
    if m:
        return m[1], "=", "0", int(m[2])
    m = re.fullmatch(r"([2-8])\s*[∣|]\s*(.+)", body)
    if m:
        return m[2], "=", "0", int(m[1])
    parts = re.split(r"([=≠<>≤≥])", body)
    if len(parts) != 3:
        raise ValueError
    return parts[0], parts[1], parts[2], 0


def _statement(question):
    natural, letters, body = _domain(_normalize(question))
    summation = _sum_claim(body)
    if summation:
        if natural is False or (letters and letters != ["n"]):
            raise ValueError
        natural, letters = True, ["n"]
        left, right = summation
        op, modulus = "=", 0
    else:
        a, op, b, modulus = _relation(body)
        if natural is None:
            # An unqualified identity is checked over integers only.
            if op != "=":
                raise ValueError
            letters = sorted(set(re.findall(_VAR, a + b)))
            if "i" in letters or "j" in letters:
                # They can denote the imaginary unit in unqualified questions.
                raise ValueError
        if not 1 <= len(letters) <= 3 or (modulus and len(letters) != 1):
            raise ValueError
        names = {letter: f"(v{i} : Int)" for i, letter in enumerate(letters)}
        left, right = _polynomial(a, names), _polynomial(b, names)
    scalar = "Nat" if natural else "Int"
    binders = "".join(f"∀ v{i} : {scalar}, " for i in range(len(letters)))
    lhs = f"({left.code} % {modulus})" if modulus else left.code
    proposition = f"{binders}({lhs} : Int) {op} ({right.code} : Int)"
    # Python only proposes a witness. Lean must independently prove the
    # negation before SolveAloud may report a failed claim.
    sample = range(10) if natural else (0, 1, -1, 2, -2, 3, -3, 4, -4, 5)
    witness = None
    for values in product(sample, repeat=len(letters)):
        v = dict(zip(letters, values))
        x = left.value(v)
        if not _OPS[op](x % modulus if modulus else x, right.value(v)):
            witness = v
            break
    intro = "  intro " + " ".join(f"v{i}" for i in range(len(letters))) + "\n"
    if witness:
        args = " ".join(f"({n})" for n in witness.values())
        proof = f"  intro h\n  have hk := h {args}\n  revert hk\n  decide"
        proposition = f"¬ ({proposition})"
    elif summation:
        proof = intro + ("  induction v0 with\n  | zero => decide\n"
                         "  | succ n ih => simp only [solvealoudSum]; grind")
    elif modulus:
        cases = " ∨ ".join(f"(v0 : Int) = {modulus} * ((v0 : Int) / {modulus}) + {i}"
                           for i in range(modulus))
        patterns = "|".join(["h"] * modulus)
        proof = intro + (f"  have h : {cases} := by omega\n"
                         f"  rcases h with {patterns} <;> rw [h] <;> grind")
    else:
        proof = intro
        if op not in ("=", "≠"):
            # Supply nonnegative squares, including (x - y)² for bounds
            # such as 2xy ≤ x² + y², as independently proven hypotheses.
            squares = list(names.values())
            squares.extend(f"({x} {sign} {y})" for x, y in combinations(names.values(), 2)
                           for sign in ("+", "-"))
            proof += "".join(f"  have := Int.sq_nonneg {term}\n" for term in squares)
        if len(letters) == 1 and op != "=":
            induction = "induction v0" if natural else "cases v0 <;> rename_i n <;> induction n"
            proof += f"  first | grind | {induction} <;> first | decide | grind"
        else:
            proof += "  grind"
    code = ((_TOTAL if summation else "") + f"theorem solvealoudClaim : {proposition} := by\n"
            + proof + "\n#print axioms solvealoudClaim\n")
    return code, witness, "nonnegative integers" if natural else "integers"


def supports(question):
    """Preflight the grammar without requiring a Lean installation or a proof."""
    try:
        _statement(question)
        return True
    except (ValueError, RecursionError, OverflowError):
        return False


def executable():
    """Only launch a bundled compiler or a trusted, explicitly configured path."""
    name = "lean.exe" if os.name == "nt" else "lean"
    default = _ROOT / "lean-runtime" / "bin" / name
    path = Path(paths.env("LEAN", default))
    if path.name == name and path.is_absolute() and path.is_file():
        return path
    return None


def _kernel(path, code):
    # Use a fresh working directory and no LEAN_PATH or dynamic library overrides.
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TMP", "TEMP") if k in os.environ}
    env["PATH"] = str(path.parent)
    with tempfile.TemporaryDirectory(prefix="solvealoud-lean-") as tmp:
        def lean(args, data=b""):
            return subprocess.run([str(path), *args], input=data, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, cwd=tmp, env=env, timeout=5,
                                  check=True).stdout.decode("utf-8").strip()
        if lean(["--short-version"]) != LEAN_VERSION:
            return False
        result = lean(["-j1", "-M512", "-T100000", "-E", "warning", "--stdin"], code.encode("utf-8"))
    if result == "'solvealoudClaim' does not depend on any axioms":
        return True
    match = _AUDIT.fullmatch(result)
    return bool(match and set(match[1].split(", ")) <= _FOUNDATIONS)


def compute(question: str) -> dict:
    """Prove the statement independently of any draft. A failed proof is inconclusive."""
    def skip(reason):
        return {"status": "unchecked", "detail": reason}
    try:
        code, witness, domain = _statement(question)
    except (ValueError, RecursionError, OverflowError):
        return skip("Lean 4 could not formalize this question.")
    try:
        path = executable()
        if not path:
            return skip("Lean 4 is not installed or configured.")
        if not _kernel(path, code):
            return skip("Lean 4 could not certify the claim with the pinned runtime.")
    except (OSError, ValueError, subprocess.SubprocessError):
        return skip("Lean 4 did not finish a proof within its limits.")
    claim_true = witness is None
    if witness:
        example = ", ".join(f"{name} = {value}" for name, value in witness.items())
        reason = f"Lean 4 refuted the claim over {domain} at {example}."
    else:
        reason = f"Lean 4 proved the claim over {domain}."
    return {"status": "computed", "truth": claim_true, "detail": reason}


def verdict(answer):
    if not isinstance(answer, str) or not 0 < len(answer) <= 65536:
        return None
    lines = answer.strip().splitlines()
    if not lines:
        return None
    final = re.fullmatch(r"(?i)(?:final:\s*)?(true|false)[.]?", lines[-1].strip())
    if not final or any(re.match(r"(?i)^\s*(?:\**(?:final(?: answer)?|answer):|(?:true|false)\.?\s*$)", line)
                        for line in lines[:-1]):
        return None
    return final[1].lower() == "true"


def check(question: str, answer: str) -> dict:
    """Compare a single unambiguous truth verdict against the certified statement."""
    claim = verdict(answer)
    if claim is None:
        return {"status": "unchecked", "detail": "The answer needs a single final true or false verdict."}
    result = compute(question)
    if result["status"] != "computed":
        return result
    claim_true, reason = result["truth"], result["detail"]
    if claim_true != claim:
        return {"status": "contradicted", "detail": reason,
                "correction": ("True. " if claim_true else "False. ") + reason}
    return {"status": "verified", "detail": reason}
