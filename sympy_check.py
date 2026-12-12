"""Exact, bounded checks of one explicitly stated real-variable problem.

Only the last labeled result, a boxed result or a bare answer is checked. A
positive comparison says nothing about the derivation. Neither input is ever
sent to a Python or SymPy text parser. A short-lived isolated worker imports
SymPy only after a question passes the grammar below.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

_TIMEOUT = 6
_MAX_EXPRESSION = 260
_MAX_ANSWER = 32768
_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)?|[a-zA-Z]+|[-+*/^()]")
_NUMBER = r"-?[0-9]{1,8}"


class Unsupported(ValueError):
    """Decline an ambiguous or unsupported check rather than guessing."""


def _require(condition):
    if not condition:
        raise Unsupported()


def _unwrap(text):
    text = text.strip()
    _require(".." not in text)
    if text.endswith("."):
        text = text[:-1].strip()
    for left, right in (("**", "**"), ("$$", "$$"), ("$", "$"),
                        (r"\[", r"\]"), (r"\(", r"\)")):
        if text.startswith(left) and text.endswith(right):
            text = text[len(left):-len(right)].strip()
    return text


def _notation(text):
    # An OCR scan may retain only the superscript and subscript on an integral.
    text = re.sub(r"∫([₀-₉])([⁰¹²³⁴⁵⁶⁷⁸⁹])", lambda m: "∫_" +
                  str("₀₁₂₃₄₅₆₇₈₉".index(m[1])) + "^" + str("⁰¹²³⁴⁵⁶⁷⁸⁹".index(m[2])) + " ", text)
    text = text.translate(str.maketrans({"−": "-", "×": "*", "·": "*", "÷": "/",
                                        "²": "^2", "³": "^3", "′": "'"}))
    for macro in ("left", "right", "cdot", "times", "sin", "cos", "exp", "pm", "int"):
        value = {"left":"", "right":"", "cdot":"*", "times":"*", "pm":"±",
                 "int":"∫"}.get(macro, " " + macro)
        text = re.sub(r"\\" + macro + "(?![a-zA-Z])", value, text)
    text = text.replace(r"\,", " ").replace(r"\!", " ").replace("**", "^")
    # Preserve the end of an exponent or upper bound in e.g. \int_{0}^{1}2x.
    text = re.sub(r"\^\{([0-9]+)\}", r"^\1 ", text)
    text = re.sub(r"\\sqrt\{([0-9]+)\}", r"sqrt(\1)", text)
    text = re.sub(r"√([0-9]+)", r"sqrt(\1)", text)
    text = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", text)
    return " ".join(text.split())


class _Expression:
    """A deliberately small grammar. Leaves are exact fractions and x.

    Power and product nodes share a degree budget, even on constants, so
    repeated exponentiation cannot manufacture enormous integers. Division
    is by a literal constant only. This preserves the original real domain.
    """
    def __init__(self, text, roots=False):
        _require(0 < len(text) <= _MAX_EXPRESSION)
        # 0.1(6) can mean a recurring decimal instead of a product.
        _require(not re.search(r"\.[0-9]+ *\( *[0-9]+ *\)", text))
        self.tokens = _TOKEN.findall(text)
        _require(0 < len(self.tokens) <= 90 and "".join(self.tokens) == text.replace(" ", ""))
        self.i = self.depth = self.radicals = 0
        self.roots = roots
        self.functions = set()
        self.tree, _ = self.sum()
        _require(not self.peek())

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else ""

    def take(self, expected=None):
        token = self.peek()
        _require(token and (expected is None or expected == token))
        self.i += 1
        return token

    def sum(self):
        left, degree = self.product()
        while self.peek() in ("+", "-"):
            op = self.take()
            right, n = self.product()
            left = op, left, right
            degree = max(degree, n)
        return left, degree

    def product(self):
        left, degree = self.power()
        while self.peek() in ("*", "/", "(", "x", "sin", "cos", "exp", "sqrt"):
            if self.peek() == "/":
                self.take()
                divisor, _ = self.power()
                _require(divisor[0] == "num" and divisor[1] != 0)
                # Do not decide whether "1/2x" means x/2 or 1/(2x).
                _require(self.peek() in ("", "+", "-", ")", "/", "*"))
                left = "/", left, divisor
            else:
                if self.peek() == "*":
                    self.take()
                right, n = self.power()
                degree += n
                _require(degree <= 16)
                left = "*", left, right
        return left, degree

    def power(self):
        sign = self.take() if self.peek() in ("+", "-") else "+"
        atom = self.take()
        if atom == "(":
            self.depth += 1
            _require(self.depth <= 10)
            node, degree = self.sum()
            self.take(")")
            self.depth -= 1
        elif atom[0].isdigit():
            _require(len(atom) <= 10)
            scale = len(atom.partition(".")[2])
            node, degree = ("num", int(atom.replace(".", "")), 10**scale), 1
        elif atom == "x" and not self.roots:
            node, degree = ("x",), 1
        elif atom in ("sin","cos","exp") and not self.roots:
            self.take("(")
            multiplier = 1
            if self.peek().isdigit():
                k = self.take()
                _require(len(k) == 1 and k != "0")
                multiplier = int(k)
                if self.peek() == "*":
                    self.take()
            self.take("x")
            exponent = 1
            if self.peek() == "^":
                self.take("^")
                n = self.take()
                _require(len(n) == 1 and n.isdigit() and n != "0")
                exponent = int(n)
            self.take(")")
            self.functions.add((atom,multiplier,exponent))
            _require(len(self.functions) <= 2)
            node, degree = (atom, multiplier, exponent), 1
        elif atom == "sqrt" and self.roots:
            self.take("(")
            radicand = self.take()
            self.take(")")
            self.radicals += 1
            _require(self.radicals == 1 and radicand.isdigit() and len(radicand) <= 8)
            node, degree = ("sqrt", int(radicand)), 1
        else:
            raise Unsupported()
        if self.peek() == "^":
            self.take()
            exponent = self.take()
            _require(exponent.isdigit() and len(exponent) <= 2 and not self.roots)
            degree *= int(exponent)
            _require(1 <= degree <= 16)
            node = "^", node, int(exponent)
        if sign == "-":
            node = ("num",-node[1],node[2]) if node[0] == "num" else ("neg",node)
        return node, degree


def _question(q):
    _require(isinstance(q,str) and 0 < len(q) <= 512)
    q = q.strip()
    q = _unwrap(q[:-1] if q.endswith("?") else q)
    q = re.sub(r"^(?:please )?(?:what is |calculate |compute |evaluate |find )?", "", q, flags=re.I)
    q = _notation(_unwrap(q))
    q = re.sub(r"^(?:[Tt]he )", "", q)
    d = re.fullmatch(r"(?:(?i:differentiate|derivative of|second derivative of)\b|d/dx\b|"
                     r"\(\(d\)/\(dx\)\)|f'\(x\) (?:if|for)\b)\s*:?\s*(.+)", q)
    if d:
        text = re.sub(r"\s+with respect to x$", "", d[1])
        point = re.fullmatch(rf"(.+) at (?:x\s*=\s*)?({_NUMBER})",text)
        body = _unwrap(point[1] if point else text)
        if q.startswith(("d/dx","((d)/(dx))")):
            # A trailing operation may be outside the derivative. Require one
            # complete group, a function application, or a single power of x.
            term = re.sub(r"^(?:sin|cos|exp)\s*(?=\()", "", body)
            if term.startswith("("):
                depth = 0
                for ch in term[:-1]:
                    depth += (ch=="(") - (ch==")")
                    _require(depth > 0)
                _require(depth==1 and term.endswith(")"))
            else:
                _require(re.fullmatch(r"x(?:\s*\^\s*[0-9]+)?",term))
        else:
            body = re.sub(r"^(?:f\(x\)|y)\s*=\s*", "", body)
        mode = "second" if q.lower().startswith("second derivative") else "derivative"
        return mode, [_Expression(_unwrap(body))], int(point[2]) if point else None
    if q.startswith("∫") or re.match(r"(?i:integrate|integral)(?: |$)",q):
        body = re.sub(r"^(?i:integrate|integral|∫)\s*(?:of )?", "", q)
        _require(len(re.findall(r"d\s*x", body)) <= 1)
        body = re.sub(r"\s*d\s*x$", "", body)
        bounds = None
        limits = re.fullmatch(rf"from ({_NUMBER}) to ({_NUMBER}) (?:of )?(.+)", body)
        if limits:
            lo, hi, body = limits.groups()
            bounds = int(lo),int(hi)
        else:
            limits = re.fullmatch(rf"(.+) from ({_NUMBER}) to ({_NUMBER})", body)
            if limits:
                body, lo, hi = limits.groups()
                bounds = int(lo),int(hi)
            elif body.startswith("_"):
                body = re.sub(r"\{(-?[0-9]+)\}",r" \1 ",body)
                limits = re.fullmatch(rf"_\s*({_NUMBER})\s*\^\s*({_NUMBER})(?![0-9])(\s*)(.+)",body)
                _require(limits)
                lo, hi, gap, body = limits.groups()
                _require(gap or len(hi) == 1)
                bounds = int(lo),int(hi)
        body = re.sub(r"\s*d\s*x$", "",body)
        return "integral", [_Expression(_unwrap(body))], bounds
    roots = re.fullmatch(r"(?:(?i:solve)(?: for x)?|(?i:(?:real )?roots of))(?:\s*:\s*|\s+)(.+)",q)
    if roots:
        equation = re.sub(r" (?:for x|over the reals|over the real numbers)$","",roots[1])
        sides = _unwrap(equation).split("=")
        if len(sides)==1 and "roots" in q.lower():
            sides.append("0")
        _require(len(sides)==2)
        return "roots", [_Expression(side) for side in sides], None
    identity = re.fullmatch(r"(?i:(?:verify|check|prove|show) (?:the )?(?:polynomial )?identity|identity)"
                            r"(?:\s*:\s*|\s+)(.+)", q)
    if not identity:
        identity = re.fullmatch(r"(?i:is) (.+) (?:an identity|true for all (?:real )?x)",q)
    if not identity:
        identity = re.fullmatch(r"(?i:verify|check|prove|show)(?: that)? (.+) for all (?:real )?x", q)
    if not identity and "x" not in q and "=" in q:
        identity = re.fullmatch(r"(?i:is|verify|check)(?: that)? (.+)",q)
    if identity:
        sides = _unwrap(identity[1]).split("=")
        _require(len(sides)==2)
        return "identity", [_Expression(side) for side in sides], None
    expr = re.fullmatch(r"(?i:simplify|expand)\s*:?\s+(.+)",q)
    # A bare expression involving x has no explicit requested operation.
    _require(expr or "x" not in q)
    return "expression", [_Expression(_unwrap(expr[1] if expr else q))], None


def result_kind(question):
    """Use the parsed operation to ask for a single appropriate output type."""
    try:
        return _question(question)[0]
    except Unsupported:
        return None


def supports(question):
    """Cheap preflight. No import of the optional symbolic dependency."""
    return result_kind(question) is not None


def _answer(answer):
    _require(isinstance(answer,str) and 0 < len(answer) <= _MAX_ANSWER)
    answer = answer.strip()
    marker = r"(?im)^[ \t]*(?:\*\*)?(?:final(?: answer)?|answer):(?:\*\*)?[ \t]*"
    parts = re.split(marker,answer)
    _require(len(parts) <= 2 and answer.count(r"\boxed") <= 1)
    if len(parts) == 2:
        _require(r"\boxed" not in parts[0] and len(parts[-1].splitlines()) == 1)
    answer = _unwrap(parts[-1])
    if len(parts) == 1 and "\n" in answer:
        lines = answer.splitlines()
        line = _unwrap(lines[-1])
        if len(lines)>=3 and lines[-1].strip() in (r"\]","$$") and lines[-3].strip() in (r"\[","$$"):
            line = _unwrap(lines[-2])
        _require(line.startswith(r"\boxed{"))
        answer = line
    _require(len(answer) <= _MAX_EXPRESSION)
    if answer.startswith(r"\boxed{") and answer.endswith("}"):
        answer = answer[7:-1]
    return _notation(_unwrap(answer))


def _claimed(mode,answer):
    if mode == "identity":
        _require(answer.lower() in ("true","yes","false","no"))
        return answer.lower() in ("true","yes")
    if mode == "roots":
        if answer.lower() in ("no real roots","no real solutions","{}","∅",r"\emptyset"):
            return []
        text = re.sub(r"^x\s*(?:=|∈|\\in)\s*","",answer)
        text = text.replace(r"\{","{").replace(r"\}","}")
        if text.startswith("{") and text.endswith("}"):
            text = text[1:-1]
        text = text.replace(r"\text{ or }"," or ")
        _require(not re.search(r"\d,\d{3}(?!\d)",text))
        if "±" in text:
            _require(text.count("±")==1)
            parts = [text.replace("±",s) for s in ("+","-")]
        else:
            parts = re.split(r"\s*(?:,|\bor\b|\band\b)\s*",text)
        _require(1 <= len(parts) <= 2)
        return [_Expression(re.sub(r"^x\s*=\s*","",part), roots=True) for part in parts]
    if mode == "derivative":
        answer = re.sub(r"^(?:f'\(x\)|y'|dy/dx)\s*=\s*","",answer)
    if mode == "second":
        answer = re.sub(r"^(?:f''\(x\)|y''|d\^2y/dx\^2)\s*=\s*","",answer)
    if mode == "primitive":
        answer = re.sub(r"^F\(x\)\s*=\s*","",answer)
        answer = re.sub(r"\s*\+\s*C$","",answer)
    return _Expression(answer)


def _build(node, sp, x):
    kind = node[0]
    if kind == "num":
        return sp.Rational(node[1],node[2])
    if kind == "x":
        return x
    if kind == "sqrt":
        return sp.sqrt(node[1])
    if kind in ("sin","cos","exp"):
        return {"sin":sp.sin,"cos":sp.cos,"exp":sp.exp}[kind](node[1]*x**node[2])
    left = _build(node[1],sp,x)
    if kind == "neg":
        return -left
    if kind == "^":
        return left**node[2]
    right = _build(node[2],sp,x)
    return {"+":sp.Add,"-":lambda a,b:a-b,"*":sp.Mul,"/":lambda a,b:a/b}[kind](left,right)


def _compare(sp, x, a, b):
    # No random sampling as proof. An exact value or derivative at zero can
    # refute equality. Failure to simplify a functional identity is inconclusive.
    delta = sp.expand(a-b)
    if delta == 0:
        return True
    if delta.is_polynomial(x):
        return False
    for _ in range(3):
        if delta.subs(x,0).is_zero is False:
            return False
        delta = sp.diff(delta,x)
    raise Unsupported()


def _display(value):
    text = str(value).replace("**","^")
    _require(len(text)<=150)
    return text


def _verdict(match, detail, correction):
    if match is None:
        return {"status":"computed","detail":correction}
    if match:
        return {"status":"verified","detail":"SymPy confirmed " + detail + "."}
    return {"status":"contradicted","detail":"SymPy found a mismatch in " + detail + ".",
            "correction":correction}


def _solve(sp,x,sides,claim):
    p = sp.Poly(sides[0]-sides[1],x,domain=sp.QQ)
    _require(p.degree() in (1,2))
    coefficients = p.all_coeffs()
    if p.degree() == 1:
        a,b = coefficients
        expected = [-b/a]
        method = f"Divide both sides of {_display(a*x)} = {_display(-b)} by {_display(a)}."
    else:
        a,b,c = coefficients
        disc = b*b-4*a*c
        method = "The discriminant b^2 - 4ac is " + _display(disc) + "."
        if disc >= 0:
            method += " Use x = (-b ± sqrt(b^2 - 4ac))/(2a)."
        expected = [] if disc<0 else [(-b-sp.sqrt(disc))/(2*a),(-b+sp.sqrt(disc))/(2*a)]
    roots = {sp.expand(v) for v in expected}
    submitted = {sp.expand(_build(v.tree,sp,x)) for v in claim or []}
    result = ", ".join(_display(v) for v in sorted(roots,key=sp.default_sort_key))
    result = "The real solution set is {" + result + "}." if roots else "There are no real solutions."
    return _verdict(None if claim is None else roots==submitted,"the real solution set",
                    "Write " + _display(p.as_expr()) + " = 0. " + method + " " + result)


def _verify(sp,problem,claim):
    mode, expressions, bounds = problem
    x = sp.Symbol("x",real=True)
    sides = [_build(e.tree,sp,x) for e in expressions]
    f = sides[0]
    if mode == "roots":
        _require(not any(e.functions for e in expressions))
        return _solve(sp,x,sides,claim)
    if mode == "identity":
        same = _compare(sp,x,*sides)
        diff = _display(sp.expand(sides[0]-sides[1]))
        return _verdict(None if claim is None else same == claim, "the truth value of the identity",
                        "Subtracting the right side from the left gives " + diff + ". " +
                        ("The identity holds." if same else "This is not identically zero."))
    proposed = None if claim is None else _build(claim.tree,sp,x)
    description = "the equivalence of the final expression"
    if mode in ("derivative","second"):
        order = 2 if mode == "second" else 1
        expected = sp.diff(f,x,order)
        description = "the second derivative" if order == 2 else "the final derivative"
        times = " twice" if order == 2 else ""
        correction = f"Differentiating {_display(f)}{times} with respect to x gives {_display(expected)}."
        if bounds is not None:
            _require(bounds==0 or not expressions[0].functions)
            expected = expected.subs(x,bounds)
            correction += f" At x = {bounds} this gives {_display(expected)}."
            description += " at x = " + str(bounds)
    elif mode == "integral":
        if not expressions[0].functions:
            primitive = sp.Poly(f,x,domain=sp.QQ).integrate().as_expr()
        else:
            _require(bounds is None and expressions[0].tree[0] in ("sin","exp","cos")
                     and expressions[0].tree[2] == 1)
            primitive = sp.integrate(f,x)
        if bounds is None:
            return _verdict(None if claim is None else _compare(sp,x,sp.diff(proposed,x),f),
                            "the antiderivative by differentiation",
                            f"An antiderivative is {_display(primitive)} + C. Its derivative is {_display(f)}.")
        lo,hi = bounds
        expected = primitive.subs(x,hi)-primitive.subs(x,lo)
        description = "the definite integral"
        correction = (f"Use F(x) = {_display(primitive)}. "
                      f"The integral equals F({hi}) - F({lo}) = {_display(expected)}.")
    else:
        expected = sp.expand(f)
        correction = "Expanding and combining terms gives " + _display(expected) + "."
    return _verdict(None if claim is None else _compare(sp,x,proposed,expected),description,correction)


def _unchecked(detail="SymPy could not verify this form."):
    return {"status":"unchecked","detail":detail}


def _inputs(q,a):
    problem = _question(q)
    mode = "primitive" if problem[0]=="integral" and problem[2] is None else problem[0]
    return problem, _claimed(mode,_answer(a))


def _worker():
    try:
        if sys.platform.startswith("linux"):
            import resource
            for key,cap in ((resource.RLIMIT_AS,512*1024**2),(resource.RLIMIT_CPU,5)):
                soft,_ = resource.getrlimit(key)
                if soft == resource.RLIM_INFINITY or soft > cap:
                    resource.setrlimit(key,(cap,cap))
        question,answer = json.loads(sys.stdin.buffer.read(250000))
        values = (_question(question),None) if answer is None else _inputs(question,answer)
        import sympy
        return _verify(sympy,*values)
    except ImportError:
        return _unchecked("SymPy is unavailable on this PC.")
    except Exception:
        return _unchecked()


def readable(question,answer):
    try:
        _inputs(question,answer)
        return True
    except Unsupported:
        return False


def check(question: str, answer: str) -> dict:
    """Verify only a supported final result. Never run text supplied by either party."""
    if not readable(question,answer):
        return _unchecked()
    return _run(question,answer)


def compute(question):
    """Derive the answer independently when there is no single parseable draft result."""
    if not supports(question):
        return _unchecked()
    return _run(question,None)


def _run(question,answer):
    allowed = ("computed","unchecked") if answer is None else ("verified","contradicted","unchecked")
    try:
        request = json.dumps([question,answer]).encode("ascii")
        env = {k:v for k,v in os.environ.items() if k.upper() in
               ("SYSTEMROOT","WINDIR","TEMP","TMP","TMPDIR","LANG","LC_ALL","SYSTEMDRIVE")}
        result = subprocess.run([sys.executable,"-I","-B",str(Path(__file__).resolve()),"--worker"],
                                input=request, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=_TIMEOUT, check=True, env=env)
        verdict = json.loads(result.stdout)
        if (isinstance(verdict,dict) and verdict.get("status") in allowed
                and "detail" in verdict and set(verdict) <= {"status","detail","correction"}
                and all(isinstance(v,str) and len(v)<=700 for v in verdict.values())):
            return verdict
    except subprocess.TimeoutExpired:
        return _unchecked("The SymPy check timed out.")
    except (OSError, ValueError, TypeError, RecursionError, subprocess.SubprocessError):
        pass
    return _unchecked("The SymPy check could not finish.")


if __name__ == "__main__" and sys.argv[1:] == ["--worker"]:
    print(json.dumps(_worker()))
