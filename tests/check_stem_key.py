"""Recompute all 45 STEM answers independently of the model, scorer and key."""
from fractions import Fraction as Q
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import statistics

ROOT = Path(__file__).resolve().parents[1]
# Pin only the questions, domains and their order. Audit answer values separately.
QUESTIONS_SHA = "c9d199b87bc6cd9ec2f5bfc8380390552dc90b4022f79331a27e556bdf6a7ffe"


def calculate():
    """Compute the numbers in the units requested, indexed by original line number."""
    # The derivative at 1 is the coefficient of h in (4 + 3h)^3.
    derivative = math.comb(3, 1) * 4**2 * 3
    rabbits, = (r for r in range(15) if 4 * r + 2 * (14 - r) == 40)
    vertices = itertools.combinations(range(6), 2)
    diagonals = sum(j - i not in (1, 5) for i, j in vertices)
    a, b, c = [2, 4, 7], [0, -3, 1], [0, 0, 5]
    determinant = (a[0] * (b[1]*c[2] - b[2]*c[1])
                   - a[1] * (b[0]*c[2] - b[2]*c[0])
                   + a[2] * (b[0]*c[1] - b[1]*c[0]))
    progression = 31
    for _ in range(9):
        progression -= 4
    stack = [8, 3]
    stack.pop()
    stack.extend((5, 7))
    stack.pop()
    second_pop = stack.pop()
    # (x^2 - a^2)/(x - a) is the difference quotient of x^2 at a.
    limit = 2 * math.isqrt(25)
    squared_speed = Q(144) / Q("0.04")
    speed = math.isqrt(squared_speed.numerator)
    if speed**2 != squared_speed:
        raise ValueError("Expected an exact integer wave speed")
    return {
        1: derivative,
        2: 250 * Q("0.08"),
        3: rabbits,
        4: max([45] * 6),
        5: 6 * (10 + 2),
        6: 17 - 18,
        7: Q(64 * 1000, 8),
        8: min(90, 55, 75),
        9: list(range(15, 0, -1))[3],
        10: progression,
        11: diagonals,
        12: math.prod(range(1, 7)),
        13: 3 * Q("0.2"),
        14: determinant,
        15: 12 * 15 * 4,
        16: 2 * Q(22, 7) * 7,
        17: Q(2 * 6 + 4 * 0, 2 + 4),
        18: 11 << 3,
        19: next(n for n in range(18, 18 * 24 + 1, 18) if n % 24 == 0),
        20: len("a,,b,c,".split(",")),
        21: 100 * Q(330, 8 * 60),
        22: sum(x * y for x, y in zip((2, -3, 4), (5, 1, -2))),
        23: 3 * Q(360, 12),
        24: 100 * Q(40, 960 + 40),
        25: Q(36, 4)**2,
        26: 20 * Q(100, 500),
        27: 100 * Q(80 - 14, 80),
        28: 2**5,
        29: len(dict.fromkeys(("red", "blue", "red", "green", "blue"))),
        30: sum(-3 < 2 * x + 1 <= 9 for x in range(-3, 10)),
        31: statistics.median((12, 4, 9, 18, 7, 3, 20)),
        32: sum(x + y == 8 for x, y in itertools.product(range(1, 7), repeat=2)),
        33: second_pop,
        34: 90 / Q("0.3"),
        35: 150 * Q(80, 100) * Q(120, 100),
        36: Q(240, 4),
        37: limit,
        38: len("".join(map(str, range(1, 26)))),
        39: 12 * Q("1.5"),
        40: len(list(zip(range(5), range(8), range(4)))),
        41: 45 - 39,
        42: Q(300000, 200000),
        43: Q(2 * 750000, 300000),
        44: speed,
        45: Q(1000, 250),
    }


def check(rows, solutions):
    identity = json.dumps([[r["domain"], r["question"]] for r in rows], separators=(",", ":"))
    if hashlib.sha256(identity.encode("ascii")).hexdigest() != QUESTIONS_SHA:
        raise ValueError("STEM questions or order changed. Review the independent calculations.")
    calculated = calculate()
    documented = {}
    for line in solutions.splitlines():
        if not re.match(r"^\| \d+ ", line):
            continue
        row = re.fullmatch(r"\| (\d+) \| .+ \| \*\*(-?\d+(?:\.\d+)?)\*\* \|", line)
        if row is None or int(row[1]) in documented:
            raise ValueError(f"Unrecognized or duplicate worked answer in {line!r}")
        documented[int(row[1])] = Q(row[2])
    ids = set(range(1, len(rows) + 1))
    if set(calculated) != ids or set(documented) != ids:
        raise ValueError("Need one independent calculation and one worked answer per question")
    failures = []
    for i, row in enumerate(rows, 1):
        key = row["expected"]
        if type(key) not in (int, Q) or key != calculated[i] or documented[i] != calculated[i]:
            failures.append(f"ID {i} calculated {calculated[i]}, key {key}, worked answer {documented[i]}")
    if failures:
        raise ValueError("\n".join(failures))


if __name__ == "__main__":
    raw = (ROOT / "stem/heldout.jsonl").read_text(encoding="utf-8")
    questions = [json.loads(line, parse_float=Q) for line in raw.splitlines() if line.strip()]
    check(questions, (ROOT / "docs/STEM-SOLUTIONS.md").read_text(encoding="utf-8"))
    print("All 45 independent calculations match the STEM key and documented final answers.")
