"""Rebuild SolveAloud's original miniature STEM curriculum using Python 3.9+.

Run python3 curriculum.py. The examples use exact arithmetic wherever possible.
Every program fragment is text for a learner to trace. No fragment is executed.
The hand-written challenge set uses different tasks from the worked families.
"""

from collections import Counter
from fractions import Fraction as F
from itertools import combinations
from math import ceil, comb, gcd, isclose, isfinite, prod
from pathlib import Path
from random import Random
import json
import re

if __package__:
    from . import verified_examples
else:
    import verified_examples

HERE = Path(__file__).resolve().parent
TRAIN = []
TEST = []
FAMILIES = Counter()
DOMAINS = ("math", "science", "engineering", "code", "reasoning")


def verify(value, reference):
    if isinstance(reference, float):
        valid = isclose(float(value), reference, abs_tol=1e-12, rel_tol=1e-12)
    else:
        valid = value == reference
    if not valid:
        raise ValueError(f"Unexpected result {value!r}, wanted {reference!r}")


def add(domain, family, question, answer):
    TRAIN.append(dict(domain=domain, question=question, answer=answer))
    FAMILIES[domain, family] += 1


def held(domain, question, expected, independent):
    verify(expected, independent)
    TEST.append(dict(domain=domain, question=question, expected=expected))


def number(n):
    """Use short exact decimals where they are easier to read than fractions."""
    n = F(n)
    if n.denominator == 1:
        return str(n.numerator)
    if 10000 % n.denominator == 0:
        return f"{float(n):.4f}".rstrip("0").rstrip(".")
    return str(n)


def label(items):
    return ", ".join(map(str, items))


def quantity(n, unit, plural=None):
    return f"{n} {unit if n == 1 else (plural or unit+'s')}"


def math_examples(emit=add):
    def ex(*args):
        emit("math", *args)

    for a, b, x in [(2, 8, 3), (5, 11, -4), (9, 17, 0), (3, 5, 14), (7, 13, -1), (11, 4, 6)]:
        c = a*x+b
        verify(F(c-b, a), x)
        ex("linear", f"Solve {a}x + {b} = {c}. How can I check the sign?",
           f"Subtract {b} from both sides to get {a}x = {c-b}. Divide both sides by {a}, giving x = {x}. Substituting back gives {a} × ({x}) + {b} = {c}, so the sign works.")

    for p, q in [(2, 5), (4, 9), (5, 8), (3, 10), (6, 11), (7, 15)]:
        b, c = q-p, p*q
        verify([x*x+b*x-c for x in (p, -q)], [0, 0])
        ex("factor", f"Find both real solutions of x² + {b}x − {c} = 0 by factoring.",
           f"Two numbers must add to {b} and multiply to −{c}. The pair −{p} and {q} works, so the polynomial equals (x − {p})(x + {q}). A product is zero if a factor is zero. This gives x = {p} or x = −{q}.")

    for a, b, c, expected in [(3, 4, 5, True), (5, 6, 8, False), (8, 15, 17, True),
                               (7, 9, 12, False), (9, 12, 15, True), (6, 8, 11, False)]:
        verify(a+b > c, True)
        verify(a*a+b*b == c*c, expected)
        outcome = "equal, so the converse of the Pythagorean theorem gives a right angle" if expected else "different, so a right angle is impossible"
        ex("right triangle", f"A triangle has sides {a}, {b} and {c} cm. Is it right-angled?",
           f"The longest side, {c} cm, is the only possible hypotenuse. The shorter sides give {a}² + {b}² = {a*a+b*b}. The longest gives {c}² = {c*c}. These are {outcome}.")

    for total, damaged, detected, other in [(200, 20, 18, 12), (500, 45, 40, 10), (400, 30, 27, 33),
                                              (250, 80, 75, 25), (1000, 10, 9, 81), (600, 90, 60, 15)]:
        chance = F(detected, detected+other)
        verify(chance, F(detected, damaged)*F(damaged, total)/F(detected+other, total))
        ex("conditional", f"Of {total} packages, {damaged} are damaged. A scanner flags {detected} damaged and {other} intact packages. What is the chance a randomly chosen flagged package is damaged?",
           f"Restrict the sample to the {detected} + {other} = {detected+other} flagged packages. Of these, {detected} are damaged. The conditional probability is {detected}/{detected+other} = {number(100*chance)}%. Dividing by {total} would instead give the joint probability.")

    for a, b, x in [(2, 1, 2), (5, 3, 0), (3, 4, 1), (8, 2, 2), (4, 5, 6), (7, 3, 4)]:
        left, right = 2*x*(x-b), x*x+a
        verify(left+right, 3*x*x-2*b*x+a)
        ex("product rule", f"For f(x) = (x² + {a})(x − {b}), what is the slope at x = {x}?",
           f"The product rule differentiates one factor at a time. We get f′(x) = 2x(x − {b}) + (x² + {a}). At x = {x} the two terms are {left} and {right}. Their sum gives a slope of {left+right}.")

    for l, u, a in [(0, 4, 3), (1, 3, 6), (2, 5, 7), (4, 9, 2), (3, 4, 8), (5, 11, 4)]:
        start, end = l*l+a*l, u*u+a*u
        verify(end-start, (u-l)*(a+l+u))
        ex("area", f"Compute the integral of 2x + {a} from {l} to {u}.",
           f"An antiderivative is x² + {a}x. Evaluating at the upper and lower limits gives {end} and {start}, so the integral is {end} − {start} = {end-start}. A trapezoid of width {u-l} and mean height {a+l+u} has the same area.")

    for m, x, y in [(3, 1, 4), (4, 3, 2), (5, 0, 7), (7, -2, 3), (9, 8, -1), (8, 4, 3)]:
        s, t = x+y, x+m*y
        verify(F(t-s, m-1), y)
        verify(s-y, x)
        ex("elimination", f"Solve the simultaneous equations x + y = {s} and x + {m}y = {t}.",
           f"Subtract the first equation from the second to cancel x. This gives {m-1}y = {t-s}, so y = {y}. The first equation now gives x = {s} − ({y}) = {x}. The second checks because {x} + {m} × ({y}) = {t}.")

    for n, m, a, b in [(10, 15, 80, 90), (12, 4, 70, 96), (25, 25, 82, 94), (40, 10, 75, 100),
                        (5, 20, 70, 85), (18, 6, 96, 80)]:
        mean = F(n*a+m*b, n+m)
        verify(mean, a+F(m, n+m)*(b-a))
        ex("weighted mean", f"A group of {n} students averages {a} and another {m} average {b}. Find the combined mean.",
           f"Reconstruct the point totals, {n} × {a} = {n*a} and {m} × {b} = {m*b}. Divide their sum by all {n+m} students to get {number(mean)}. This lies between the two group means, as it should.")

    for first, ratio, n in [(1, 2, 6), (3, 2, 5), (2, 3, 4), (4, 3, 5), (5, 2, 4), (7, 4, 3)]:
        seq = [first*ratio**i for i in range(n)]
        total = sum(seq)
        verify(total, F(first*(ratio**n-1), ratio-1))
        ex("geometric sum", f"A sequence starts at {first} and each successive term is multiplied by {ratio}. Sum its first {n} terms.",
           f"The terms are {label(seq)}. Multiplying their sum S by {ratio} shifts the sequence by one place. Subtract S to cancel the middle terms. Then ({ratio} − 1)S = {first*ratio**n} − {first}, giving S = {total}.")

    for base, x, shift in [(2, 4, 3), (3, 3, 1), (5, 1, 2), (4, 2, 3), (10, 0, 2), (2, -2, 5)]:
        y = base**(x+shift)
        verify(y, prod([base]*(x+shift)))
        ex("exponential", f"Solve {base}^(x + {shift}) = {y} for real x.",
           f"Write {y} as {base}^{x+shift}. Powers of a fixed base greater than one increase strictly, so equal outputs require equal exponents. Thus x + {shift} = {x+shift}, giving x = {x}.")

    for a, m in [(3, 7), (5, 11), (7, 16), (4, 9), (11, 17), (9, 20)]:
        x = next(j for j in range(1,m) if a*j % m == 1)
        verify(gcd(a,m), 1)
        verify(x, pow(a, -1, m))
        ex("modular inverse", f"Find the least positive x for which {a}x leaves remainder 1 on division by {m}.",
           f"Look for a multiple of {a} that is one above a multiple of {m}. We get {a} × {x} = {a*x} = {(a*x-1)//m} × {m} + 1. The numbers {a} and {m} are coprime, so only one residue class works. Its least positive representative is {x}.")

    for l, u, a in [(0, 4, 2), (2, 6, 1), (3, 9, 3), (1, 4, 5), (2, 7, 6), (4, 10, 4)]:
        slope, mid = u+l+a, F(u+l, 2)
        verify(F(u*u+a*u-l*l-a*l, u-l), 2*mid+a)
        ex("mean value theorem", f"Where does the mean value theorem give a tangent parallel to the secant of f(x) = x² + {a}x on [{l}, {u}]?",
           f"This polynomial is continuous on [{l}, {u}] and differentiable inside. The secant slope is ({u*u+a*u} − {l*l+a*l})/({u} − {l}) = {slope}. Set f′(c) = 2c + {a} equal to {slope}. We get c = {number(mid)}, strictly inside the interval.")


def science_examples(emit=add):
    def ex(*args):
        emit("science", *args)

    for v, a, t in [(2, 3, 4), (0, 4, 5), (5, 1, 6), (7, -1, 4), (12, -3, 4), (3, 2, 7)]:
        u = v+a*t
        distance = F((u+v)*t, 2)
        verify(distance, v*t+F(a*t*t, 2))
        ex("kinematics", f"A cart starts at {v} m/s and accelerates steadily at {a} m/s² for {t} s in one dimension. Find the displacement.",
           f"Final velocity is {v} + ({a}) × {t} = {u} m/s. Constant acceleration makes the velocity graph a straight line, so average velocity is ({v} + {u})/2 = {number(F(u+v,2))} m/s. Multiply by {t} s to get {number(distance)} m.")

    for m, v, mult in [(2, 4, 2), (4, 2, 3), (3, 6, 2), (5, 4, 3), (1, 8, 4), (8, 3, 2)]:
        before, after = F(m*v*v, 2), F(m*(v*mult)**2, 2)
        verify(after/before, mult**2)
        ex("kinetic energy", f"A {m} kg cart speeds up from {v} to {v*mult} m/s. How much translational kinetic energy does it gain?",
           f"Kinetic energy is mv²/2. The starting value is {number(before)} J. Speed grows by a factor of {mult}, so energy grows by {mult}² = {mult**2} to {number(after)} J. The gain is the difference, {number(after-before)} J.")

    for m, v, liquid in [(75, 100, 1), (120, 100, 1), (40, 50, 1), (150, 75, 2), (300, 200, 1), (25, 25, 1)]:
        d = F(m,v)
        state = "rises toward the surface" if d<liquid else "sinks" if d>liquid else "is neutrally buoyant"
        verify(d < liquid, m < v*liquid)
        ex("buoyancy", f"A sealed {m} g object displaces {v} cm³ when fully submerged in a liquid of density {liquid} g/cm³. Released from rest, what happens?",
           f"Average density is {m}/{v} = {number(d)} g/cm³. At full immersion the displaced liquid has mass {liquid} × {v} = {liquid*v} g. Compare that with the object’s {m} g. The object {state} because buoyant force equals the displaced liquid’s weight.")

    for m, c, low, high in [(50, 2, 10, 15), (100, 4, 25, 30), (30, 3, 20, 32), (25, 4, 18, 18), (15, 2, 40, 35), (60, 5, 12, 8)]:
        q = m*c*(high-low)
        verify(F(q, m*c)+low, high)
        meaning = "Absorbing heat raises the temperature." if q>0 else "A negative value means heat leaves the sample." if q<0 else "There is no temperature change or net heat transfer."
        ex("calorimetry", f"A {m} g sample has specific heat {c} J/(g·°C). It moves from {low}°C to {high}°C without work or phase change. Find heat absorbed, including its sign.",
           f"The temperature change is {high} − {low} = {high-low}°C. Multiply mass by specific heat and this change. We get Q = {m} × {c} × ({high-low}) = {q} J. {meaning}")

    for v, f in [(340, 170), (300, 1500), (1500, 750), (330, 660), (360, 90), (1200, 3000)]:
        wavelength = F(v,f)
        verify(wavelength*f, v)
        ex("wave", f"A wave travels at {v} m/s with frequency {f} Hz. What is the distance between adjacent crests?",
           f"Adjacent crests are one wavelength apart. The wave travels {v} m during {f} cycles, so each cycle spans {v}/{f} = {number(wavelength)} m. Multiplying by cycles per second recovers {v} m/s.")

    for p, v, end in [(100, 8, 4), (120, 5, 10), (90, 4, 3), (150, 2, 5), (200, 3, 8), (80, 9, 6)]:
        p2 = F(p*v, end)
        verify(p2*end, p*v)
        ex("gas", f"A fixed amount of ideal gas at {p} kPa occupies {v} L. Temperature stays constant as it reaches {end} L. Find its new pressure.",
           f"At constant temperature the pressure-volume product is fixed. Initially it is {p} × {v} = {p*v} kPa·L. Divide by {end} L to get {number(p2)} kPa. The volume and pressure changed in opposite directions, consistent with Boyle’s law.")

    for m, molar, ml in [(12, 60, 500), (18, 90, 250), (4, 40, 200), (20, 100, 1000), (30, 120, 500), (15, 50, 750)]:
        mol, liters = F(m,molar), F(ml,1000)
        concentration = mol/liters
        verify(molar*concentration*liters, m)
        ex("molarity", f"A solution contains {m} g of solute with molar mass {molar} g/mol in a final volume of {ml} mL. What is its molarity?",
           f"The amount of solute is {m}/{molar} = {number(mol)} mol. Convert the final solution volume to {number(liters)} L. Dividing amount by volume gives {number(mol)}/{number(liters)} = {number(concentration)} mol/L.")

    for v, multiples in [(120, 2), (180, 3), (256, 4), (500, 5), (72, 3), (80, 2)]:
        result = F(v, multiples*multiples)
        verify(result*multiples*multiples, v)
        ex("inverse square", f"At 1 m from an isotropic point source, intensity is {v} W/m². What is it at {multiples} m in a lossless medium?",
           f"The same power spreads over a sphere whose area grows with distance squared. The area grows by {multiples}² = {multiples*multiples}. Divide {v} by {multiples*multiples} to get {number(result)} W/m². Total power stays fixed.")

    for n, years, halflife in [(80, 6, 2), (200, 20, 5), (160, 12, 6), (96, 0, 8), (320, 35, 7), (128, 36, 6)]:
        k = years//halflife
        remaining = F(n, 2**k)
        check = F(n)
        for _ in range(k):
            check /= 2
        verify(check, remaining)
        ex("decay", f"A material follows exponential decay with half-life {halflife} years. It starts at {n} arbitrary units. What remains after {years} years?",
           f"The time covers {years}/{halflife} = {k} half-lives. Each completed half-life halves the current amount. The remaining fraction is (1/2)^{k}, so the amount is {n}/{2**k} = {number(remaining)} units.")

    for a, b in [(6, 4), (4, 5), (8, 4), (14, 3), (12, 8), (18, 10)]:
        batches = min(a//2, b)
        left_a, left_b = a-2*batches, b-batches
        verify(2*batches+left_a, a)
        verify(batches+left_b, b)
        verify(min(left_a,left_b), 0)
        ex("stoichiometry", f"In the idealized reaction 2A + B → A₂B, start with {a} mol of A and {b} mol of B. How many moles of product form at completion?",
           f"Every mole of product consumes two moles of A and one of B. A can supply {a//2} mol of product, while B can supply {b} mol. The smaller capacity gives {batches} mol of A₂B. This leaves {left_a} mol of A and {left_b} mol of B.")

    for f, u in [(10, 20), (6, 18), (12, 36), (8, 12), (15, 60), (9, 12)]:
        v = F(f*u,u-f)
        verify(F(1,u)+1/v, F(1,f))
        ex("thin lens", f"An ideal converging thin lens has focal length {f} cm. A real object is {u} cm in front. How far behind the lens is its sharp image?",
           f"Using positive object and real image distances, 1/f = 1/u + 1/v. Rearranging gives v = fu/(u − f). With these values v = {f*u}/{u-f} = {number(v)} cm. The positive value fits a real image because the object lies outside the focal length.")

    for original, multiple in [(2, 4), (3, 9), (5, 4), (4, 16), (7, 9), (1, 25)]:
        k = next(i for i in range(1,6) if i*i==multiple)
        final = original*k
        verify(F(final**2, original**2), multiple)
        ex("pendulum", f"A small-angle pendulum has period {original} s. Its length becomes {multiple} times as large in the same gravity. Find the new period.",
           f"For small oscillations the period scales with the square root of length. The ratio of new to old periods is √{multiple} = {k}. Multiplying the original {original} s by {k} gives {final} s. Squaring that ratio recovers the length ratio.")


def reasoning_examples(emit=add):
    def ex(*args):
        emit("reasoning", *args)

    for n, a, b, both in [(50,22,30,9), (48,20,28,0), (100,52,61,24), (45,30,28,25), (20,10,10,10), (80,30,36,12)]:
        neither = n-a-b+both
        verify(sum([a-both,b-both,both,neither]), n)
        verify(min(a-both,b-both,neither)>=0, True)
        ex("overlap", f"Of {n} students, {a} study math, {b} study art and {both} study both. How many study neither?",
           f"Adding the two class sizes counts the overlap twice. Subtract it once to get {a} + {b} − {both} = {n-neither} students in at least one class. The remaining {n} − {n-neither} = {neither} study neither.")

    for colors, k in [(3,2), (5,3), (6,4), (4,5), (7,2), (10,3)]:
        n = colors*(k-1)+1
        verify(ceil(n/colors), k)
        verify(ceil((n-1)/colors), k-1)
        ex("pigeonhole", f"An opaque bag holds many beads of each of {colors} colors. How many draws without replacement guarantee at least {k} of one color?",
           f"The longest way to avoid a group of {k} is to take {quantity(k-1, 'bead')} of every color. That uses {colors} × {k-1} = {n-1} draws. One more forces a color to reach {k}, so the minimum guarantee is {n} draws.")

    for n, degree in [(6,2), (8,3), (7,4), (10,5), (12,3), (9,6)]:
        edges = n*degree//2
        verify(edges*2,n*degree)
        ex("degree", f"A simple undirected graph has {n} vertices, each with degree {degree}. How many edges are there?",
           f"Sum the degrees to obtain {n} × {degree} = {n*degree} edge ends. Every edge contributes one end at each of two vertices. Divide the number of ends by two to get {edges} edges.")

    for a, b, k in [(2,3,8), (3,5,7), (5,8,3), (1,4,11), (4,7,9), (2,9,5)]:
        total = (a+b)*k
        verify(F(a*k,total), F(a,a+b))
        ex("ratio", f"Two teams share {total} tokens in the ratio {a} to {b}. How many tokens are in the smaller share?",
           f"The ratio has {a} + {b} = {a+b} equal parts. Divide {total} by {a+b} to get {k} tokens per part. The smaller share has {quantity(a, 'part')}, or {a*k} tokens. Together with the larger {b*k}, that accounts for all {total}.")

    days = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
    for start, elapsed in [(0,17), (3,21), (6,15), (2,50), (5,100), (1,31)]:
        weeks, rem = divmod(elapsed,7)
        end = days[(start+rem)%7]
        verify((days*20)[start+elapsed], end)
        ex("calendar", f"Today is {days[start]}. What weekday is it exactly {elapsed} days later?",
           f"Divide {elapsed} by seven. There are {weeks} complete weeks and {quantity(rem, 'extra day')}. Complete weeks return to {days[start]}. Moving forward {quantity(rem, 'day')}, with today counted as day zero, lands on {end}.")

    for c, first, second in [(7,3,4), (12,4,7), (16,8,2), (20,5,1), (24,6,3), (31,7,8)]:
        b, a = c+second, c+second+first
        verify(F(a+b+c-first-2*second,3), c)
        ex("ages", f"Sara is {first} years older than Jay, who is {quantity(second, 'year')} older than Lin. Their ages sum to {a+b+c}. How old is Lin?",
           f"If Lin is x, Jay is x + {second} and Sara is x + {first+second}. Their sum gives 3x + {first+2*second} = {a+b+c}, so x = {c}. The three ages {c}, {b} and {a} add to {a+b+c}.")

    for n, k in [(6,2), (8,3), (10,4), (5,3), (7,2), (9,3)]:
        count = comb(n,k)
        ordered = prod(range(n-k+1,n+1))
        verify(count,len(list(combinations(range(n),k))))
        ex("committee", f"How many committees of {k} can be formed from {n} people if there are no special roles?",
           f"Picking in order would give {ordered} sequences. Each committee appears {k}! = {ordered//count} times, once for each internal ordering. Remove that overcount by dividing {ordered} by {ordered//count}, leaving {count} distinct committees.")

    for a, b, c, d in [(4,6,7,2), (3,5,5,3), (6,9,2,4), (10,4,8,2), (5,2,7,1), (2,10,6,8)]:
        total = a+max(b,c)+d
        verify(total,max(a+b+d,a+c+d))
        ex("dependencies", f"Setup takes {a} minutes. Afterward two people can work in parallel on tasks lasting {b} and {c} minutes. A review lasting {quantity(d, 'minute')} requires both tasks. What is the earliest finish?",
           f"Both tasks start at minute {a}. They finish at minutes {a+b} and {a+c}. The review must wait for the later finish at minute {total-d}. Add {quantity(d, 'minute')} for the review to get {total} minutes overall.")

    for d, a, b in [(60,30,60), (120,40,60), (90,45,30), (100,25,50), (80,20,40), (150,30,50)]:
        t1,t2 = d//a,d//b
        v = F(2*d,t1+t2)
        verify(v,F(2*a*b,a+b))
        ex("round trip", f"A trip covers {d} km at {a} km/h, then {d} km back at {b} km/h with no stops. What is the average speed?",
           f"The two legs take {quantity(t1, 'hour')} and {quantity(t2, 'hour')}. Divide total distance by total time to get {2*d}/{t1+t2} km/h, or about {float(v):.2f} km/h. The slower leg gets more weight because it takes longer.")

    for n, cap in [(41,8), (48,6), (19,12), (61,10), (102,9), (3,7)]:
        trips, rem = divmod(n,cap)
        need = trips+int(bool(rem))
        verify((need-1)*cap<n<=need*cap, True)
        tail = "The remaining cargo needs an extra trip." if rem else "No extra trip is needed."
        ex("capacity", f"A cart carries at most {cap} boxes. How many loaded trips are needed to move {n} identical boxes?",
           f"Division gives {trips} full loads with {quantity(rem, 'box', 'boxes')} left. {tail} That makes {quantity(need, 'loaded trip')}. One fewer could carry only {(need-1)*cap} boxes, which rules out a smaller answer.")

    for r, b in [(3,2), (8,2), (1,4), (4,4), (5,3), (6,4)]:
        prob = F(r,r+b)**2
        verify(prob, F(r*r,(r+b)**2))
        ex("replacement", f"A bag contains {quantity(r, 'red bead')} and {quantity(b, 'blue bead')}. Each random draw is followed by replacement and mixing. Find the probability that both of two draws are red.",
           f"The probability of red on each draw is {r}/{r+b}. Replacement restores the original mix, so the two draws are independent. Multiply the two probabilities to get {r*r}/{(r+b)**2} = {number(prob*100)}%.")

    for first, step, result in [(70,4,86), (65,6,89), (82,3,94), (60,5,80), (75,2,83), (77,1,81)]:
        current = [first+step*i for i in range(4)]
        mean = F(sum(current)+result,5)
        verify(5*mean-sum(current),result)
        ex("missing score", f"Four equally weighted scores are {label(current)}. What fifth score gives an overall mean of {number(mean)}?",
           f"Five scores averaging {number(mean)} need a total of {number(5*mean)} points. The first four supply {sum(current)}. Subtract to find the missing {result} points. Dividing the completed total by five recovers the target mean.")


def engineering_examples(emit=add):
    def ex(*args):
        emit("engineering", *args)

    for a, b, expected in [(10, 10, 5), (6, 3, 2), (12, 4, 3), (15, 30, 10), (8, 24, 6), (5, 20, 4)]:
        r = F(a*b, a+b)
        verify(r, expected)
        verify(1/r, F(1, a)+F(1, b))
        ex("parallel resistance", f"An ideal circuit model has {a} Ω and {b} Ω resistors in parallel. What resistance replaces the pair?",
           f"Both branches have the same voltage, and their currents add. That makes the combined conductance 1/{a} + 1/{b} siemens. Invert the sum to get ({a} × {b})/({a} + {b}) = {number(r)} Ω. This is below either branch resistance.")

    for v, top, bottom, expected in [(12, 2, 4, 8), (9, 3, 6, 6), (24, 10, 2, 4),
                                      (5, 3, 3, F(5, 2)), (3, 1, 4, F(12, 5)), (18, 5, 1, 3)]:
        out = F(v*bottom, top+bottom)
        verify(out, expected)
        verify((v-out)/top, out/bottom)
        ex("voltage divider", f"A divider has {top} kΩ from a {v} V supply to the output and {bottom} kΩ from the output to ground. Find the unloaded output voltage.",
           f"With no load, the same current passes through both resistors. The lower resistor gets {bottom}/({top} + {bottom}) of the supply voltage. That gives {v} × {bottom}/{top+bottom} = {number(out)} V. The upper resistor drops the remaining {number(v-out)} V.")

    for total, useful, expected in [(100, 83, 83), (250, 200, 80), (600, 450, 75),
                                    (320, 280, F(175, 2)), (125, 120, 96), (900, 0, 0)]:
        efficiency = F(100*useful, total)
        verify(efficiency, expected)
        verify(efficiency + F(100*(total-useful), total), 100)
        ex("energy efficiency", f"A converter receives {total} J and delivers {useful} J of useful energy. Find its efficiency as a percentage and the energy outside the useful output.",
           f"Divide the useful energy by the input and multiply by 100. That gives ({useful}/{total}) × 100 = {number(efficiency)}% efficiency. Subtracting the useful output from the input leaves {total-useful} J. Together, the two energy amounts account for all {total} J.")

    for size, rate, delay, expected in [(120, 30, 2, 6), (450, 25, 0, 18), (75, 10, 1, F(17, 2)),
                                         (102, 12, 3, F(23, 2)), (3600, 60, 4, 64), (42, 8, 2, F(29, 4))]:
        transfer = F(size, rate)
        total = delay + transfer
        verify(total, expected)
        verify((total-delay)*rate, size)
        ex("file transfer", f"An upload has a setup delay of {delay} s. The {size} MB file then travels at a steady {rate} MB/s. When does the upload finish relative to the start?",
           f"The transfer itself takes {size} MB divided by {rate} MB/s, which is {number(transfer)} s. Add the one-time setup delay of {delay} s to get {number(total)} s overall. Only the transfer interval contributes to the number of megabytes sent.")

    for span, position, force, expected in [(6, 3, 80, 40), (8, 2, 100, 25), (10, 7, 60, 42),
                                             (12, 5, 90, F(75, 2)), (4, 0, 24, 0), (9, 9, 15, 15)]:
        right = F(position*force, span)
        left = force-right
        verify(right, expected)
        verify(left*span, force*(span-position))
        ex("static equilibrium", f"A weightless horizontal bar rests on two end supports {span} m apart. A downward force of {force} N acts {position} m from the left support. In static equilibrium, what is the right reaction?",
           f"Take moments about the left support so its reaction contributes zero. The right reaction R satisfies {span}R = {force} × {position}. Taking upward as positive, R = {number(right)} N. Vertical balance gives {number(left)} N on the left, bringing the total reaction to {force} N.")

    for hz, seconds, include, expected in [(10, 5, False, 50), (50, 2, True, 101), (8, 4, True, 33),
                                            (125, 3, False, 375), (60, 1, False, 60), (20, 6, True, 121)]:
        intervals = hz*seconds
        count = intervals+int(include)
        verify(count, expected)
        verify(count, sum(1 for i in range(intervals+1) if include or F(i,hz) < seconds))
        rule = "Include" if include else "Exclude"
        ending = "Including the final instant adds a sample at the last boundary." if include else "Excluding the final instant leaves one sample per interval."
        ex("sampling boundaries", f"A recorder samples at {hz} Hz starting exactly at t = 0. {rule} the instant t = {seconds} s. How many samples are in this interval?",
           f"Each second has {hz} equal sampling intervals. Over {seconds} s that makes {hz} × {seconds} = {intervals} intervals. The first sample is already at time zero. {ending} The count is {count} samples.")

    for length, alpha, change, expected in [(2, 12, 20, F(12, 25)), (5, 10, 30, F(3, 2)),
                                             (3, 20, -10, F(-3, 5)), (1, 25, 40, 1),
                                             (4, 15, 0, 0), (8, 5, 15, F(3, 5))]:
        mm = F(length*alpha*change, 1000)
        verify(mm, expected)
        verify(F(mm, length*1000), F(alpha*change, 1000000))
        meaning = "The positive sign indicates expansion." if mm > 0 else "The negative sign indicates contraction." if mm < 0 else "An unchanged temperature gives no expansion."
        ex("linear thermal expansion", f"A freely expanding strip starts at {length} m. Its linear expansion coefficient is {alpha} parts per million per kelvin. Find the signed length change in millimeters for ΔT = {change} K.",
           f"The fractional change is {alpha} × ({change}) = {alpha*change} parts per million. Multiply that fraction by the original length of {length*1000} mm. The change is {length*1000} × ({alpha*change})/1,000,000 = {number(mm)} mm. {meaning}")

    for driver, follower, rpm, expected in [(20, 40, 120, 60), (50, 25, 150, 300), (24, 36, 90, 60),
                                            (30, 30, 75, 75), (15, 60, 250, F(125, 2)), (42, 18, 180, 420)]:
        speed = F(driver*rpm, follower)
        verify(speed, expected)
        verify(speed*follower, driver*rpm)
        ex("gear speed", f"A {driver}-tooth external gear turns clockwise at {rpm} rpm. It directly meshes with a {follower}-tooth external gear. Find the second gear’s speed and direction.",
           f"The driving gear passes {driver} × {rpm} = {driver*rpm} teeth per minute through the contact point. The second gear needs {follower} teeth per revolution, giving {driver*rpm}/{follower} = {number(speed)} rpm. A single external mesh reverses rotation, so the follower turns counterclockwise.")

    # All inputs in this table are hundredths of a millimeter.
    for slot, a, tab, b, expected in [(1000, 4, 990, 3, 3), (1500, 5, 1490, 5, 0), (2200, 8, 2190, 6, -4),
                                       (800, 3, 780, 2, 15), (1200, 2, 1195, 5, -2), (1600, 6, 1580, 4, 10)]:
        low, high = slot-a, tab+b
        gap = low-high
        verify(gap, expected)
        verify(gap, min(s-t for s in (slot-a,slot+a) for t in (tab-b,tab+b)))
        meaning = "There is always a positive gap." if gap > 0 else "The parts can just touch." if gap == 0 else "Some allowed combinations give interference."
        ex("worst-case clearance", f"A slot is {slot/100:.2f} ± {a/100:.2f} mm wide and a tab is {tab/100:.2f} ± {b/100:.2f} mm wide. Find the minimum signed clearance, defined as slot width minus tab width.",
           f"Pair the narrowest allowed slot, {low/100:.2f} mm, with the widest allowed tab, {high/100:.2f} mm. Their difference is {low/100:.2f} − {high/100:.2f} = {gap/100:.2f} mm. This is the least clearance because widening the slot or narrowing the tab increases the gap. {meaning}")

    for capacity, initial, incoming, drain, expected in [(100, 20, 12, 2, 8), (75, 0, 15, 5, F(15, 2)),
                                                         (200, 50, 25, 0, 6), (90, 90, 7, 3, 0),
                                                         (60, 35, 10, 6, F(25, 4)), (480, 80, 30, 5, 16)]:
        net = incoming-drain
        minutes = F(capacity-initial, net)
        verify(minutes, expected)
        verify(initial+incoming*minutes, capacity+drain*minutes)
        ex("reservoir balance", f"A {capacity} L reservoir starts with {initial} L. Constant inflow is {incoming} L/min and outflow is {drain} L/min. How many minutes until it is full?",
           f"The reservoir needs {capacity} − {initial} = {capacity-initial} L more. Each minute it retains {incoming} − {drain} = {net} L. Divide the missing volume by that net rate to get {number(minutes)} minutes. The final volume is {initial} + {net} × {number(minutes)} = {capacity} L.")

    for setup, own, buy, expected in [(90, 4, 10, 15), (100, 3, 9, 17), (240, 5, 13, 30),
                                       (25, 8, 11, 9), (360, 12, 17, 72), (45, 2, 6, 12)]:
        saving = buy-own
        count = ceil(F(setup, saving))
        verify(count, expected)
        verify(setup+own*count <= buy*count and setup+own*(count-1) > buy*(count-1), True)
        ex("break-even volume", f"A workshop pays a one-time setup cost of ${setup} plus ${own} per part. Buying each part costs ${buy}. What is the smallest whole order for which making the parts costs no more than buying?",
           f"Each part made saves ${buy} − ${own} = ${saving} toward setup. We need {saving}n ≥ {setup}. The least integer at or above {setup}/{saving} is {count}. At {count} parts, making costs ${setup+own*count} and buying costs ${buy*count}, confirming the comparison.")

    for outward, compute, back, rounds, expected in [(8, 4, 8, 3, 60), (20, 7, 13, 5, 200),
                                                      (3, 12, 5, 6, 120), (15, 0, 10, 8, 200),
                                                      (9, 2, 6, 4, 68), (30, 10, 25, 2, 130)]:
        latency = outward+compute+back
        duration = rounds*latency
        verify(duration, expected)
        verify(duration, rounds*outward+rounds*compute+rounds*back)
        ex("sequential latency", f"A request takes {outward} ms to arrive, {compute} ms to process and {back} ms to return. How long does a sequence of {rounds} such requests take if each waits for the previous reply?",
           f"The outbound trip, processing and return happen in sequence, so a single round takes {outward} + {compute} + {back} = {latency} ms. Since requests cannot overlap, multiply the whole round time by the request count. This gives {rounds} × {latency} = {duration} ms.")


def code_examples(emit=add):
    def ex(*args):
        emit("code", *args)

    word = "PLANETS"
    for spec, indices, expected, rule in [
        ("1:6:2", [1, 3, 5], "LNT", "Start at 1 and advance by two, stopping before 6."),
        ("6:0:-2", [6, 4, 2], "SEA", "The negative step moves left by two, stopping before index 0."),
        ("-4:", [3, 4, 5, 6], "NETS", "Count four places from the right to start. An omitted stop includes the final letter here."),
        ("::-1", [6, 5, 4, 3, 2, 1, 0], "STENALP", "The step is negative, so both omitted bounds default to a full backward traversal."),
        ("4:2", [], "", "The default step is positive. Starting at 4 already puts you past the exclusive stop of 2."),
        (":20:3", [0, 3, 6], "PNS", "The stop extends beyond the word, so the slice reaches the end without raising an index error.")]:
        result = "".join(word[i] for i in indices)
        verify(result, expected)
        ex("slice", f'In Python, s is "{word}". What is s[{spec}]?',
           f"{rule} Numbering letters from zero gives the index sequence {indices}. Read the letters at those positions in order. The resulting string is {result!r}. The original string stays unchanged.")

    for mode, n, expected, explanation in [
        ("an alias", 7, [7, 7], "Both names refer to the same list. Updating a slot through either name changes that one list."),
        ("a shallow copy", 8, [1, 8], "A shallow copy has its own outer slots. Replacing one slot in the copy leaves the original slot intact."),
        ("a deep copy", 9, [1, 9], "The copied list and its inner lists are independent. Updating the new outer slot leaves the original slot intact."),
        ("an alias", 12, [12, 12], "There is a single inner list, so changing its first value can be seen through both names."),
        ("a shallow copy", 15, [15, 15], "The outer lists are distinct, but their first slots still refer to one shared inner list."),
        ("a deep copy", 18, [1, 18], "The copy has a separate inner list. Only the copied first element changes when the assignment takes place.")]:
        nested = n > 10
        operation = f"b[0][0] = {n}" if nested else f"b[0] = [{n}]"
        shared = mode == "an alias" or (nested and mode == "a shallow copy")
        result = [n if shared else 1, n]
        verify(result, expected)
        ex("aliasing", f"Start with a = [[1], [2]] in Python. Let b be {mode} of a. After {operation}, what are a[0][0] and b[0][0]?",
           f"{explanation} The assignment {operation} puts {n} in the position reached through b. Reading through a first and then b gives {result[0]} and {result[1]}, respectively.")

    for size, key, occupied, answer in [(7, 10, [3, 4], 5), (8, 15, [7, 0, 1], 2),
                                         (9, 22, [0, 2, 5], 4), (5, 14, [4, 1], 0),
                                         (11, 23, [1, 2, 3, 4, 6], 5), (6, 18, [0, 2, 3], 1)]:
        home = key % size
        order = [(home + i) % size for i in range(size)]
        first = next(i for i in order if i not in occupied)
        verify(first, answer)
        path = order[:order.index(first)+1]
        ex("linear probing", f"A zero-based hash table has {size} slots. Only {occupied} are occupied. Insert a new key {key} using key modulo {size} and linear probing. Where does it go?",
           f"The home slot is {key} mod {size} = {home}. Probe one slot at a time, wrapping to zero after slot {size-1}. The probe sequence is {path}. Slot {first} is the first available location, so insertion stops there.")

    data = [2, 5, 8, 11, 14, 17, 20, 23, 26]
    for target, expected in [(2, [14, 5, 2]), (14, [14]), (26, [14, 20, 23, 26]),
                             (10, [14, 5, 8, 11]), (17, [14, 20, 17]), (1, [14, 5, 2])]:
        lo, hi, probes = 0, len(data)-1, []
        while lo <= hi:
            mid = (lo+hi)//2
            value = data[mid]
            probes.append(value)
            if value == target:
                break
            if value < target:
                lo = mid+1
            else:
                hi = mid-1
        verify(probes, expected)
        end = "The final value matches." if target in data else "The search interval becomes empty without a match."
        ex("binary search", f"Search {data} for {target} using binary search with inclusive bounds and the lower midpoint. Count one comparison per midpoint inspected.",
           f"Begin with the middle value, 14. After each mismatch, keep only the half that could contain {target}, excluding the midpoint just tested. The visited values are {probes}. {end} The comparison count is {len(probes)}.")

    data = [3, -2, 7, 4, -6, 8]
    prefix = [0, 3, 1, 8, 12, 6, 14]
    for low, high, expected in [(0, 6, 14), (1, 5, 3), (2, 4, 11), (4, 5, -6), (3, 3, 0), (3, 6, 6)]:
        total = prefix[high]-prefix[low]
        verify(total, expected)
        verify(total, sum(v for i,v in enumerate(data) if low <= i < high))
        ex("prefix sums", f"Use prefix sums on {data} to total the entries with zero-based indices in [{low}, {high}).",
           f"Let P[k] be the sum of the first k entries. Starting with a zero gives P = {prefix}. Subtract the prefix before the range from the prefix ending at its boundary. The result is P[{high}] − P[{low}] = {prefix[high]} − {prefix[low]} = {total}.")

    for text, runs, expected in [("AAAABBBB", "4A4B", 4), ("ABABAB", "1A1B1A1B1A1B", 12),
                                  ("ZZZ", "3Z", 2), ("AAABBBAA", "3A3B2A", 6),
                                  ("ABBA", "1A2B1A", 6), ("AAAABCCD", "4A1B2C1D", 8)]:
        verify("".join(runs[i+1]*int(runs[i]) for i in range(0,len(runs),2)), text)
        size = 2*(1+sum(a!=b for a,b in zip(text,text[1:])))
        verify(size, expected)
        change = "saves space" if size < len(text) else "takes extra space" if size > len(text) else "breaks even"
        ex("run length", f"Encode {text} as runs of adjacent identical letters, using one byte for each count and one for each letter. What is the size compared with one byte per original letter?",
           f"Start a new run each time the letter changes. Writing each count before its letter gives {runs}. That makes {quantity(size//2, 'run')} at two bytes per run, or {size} bytes. Compared with the original {len(text)} bytes, this representation {change}.")

    for a,b,c,d,e,expected in [(2, 8, 6, 3, 1, 6), (1, 2, 5, 2, 4, 3), (6, 4, 2, 3, 1, 5),
                               (3, 5, 4, 4, 5, 8), (1, 7, 3, 2, 2, 5), (4, 2, 2, 4, 1, 6)]:
        costs = [a+b, c+d, a+e+d]
        best = min(costs)
        verify(best, expected)
        winners = [path for path,cost in zip(["S→A→T", "S→B→T", "S→A→B→T"], costs) if cost == best]
        ex("shortest path", f"A directed graph has exactly these weighted edges. S→A costs {a}, A→T {b}, S→B {c}, B→T {d}, and A→B {e}. Find all cheapest routes from S to T.",
           f"The route through A alone costs {a}+{b} = {costs[0]}. Going through B alone costs {c}+{d} = {costs[1]}. Visiting both costs {a}+{e}+{d} = {costs[2]}. Those exhaust the possible routes. The minimum cost is {best}, attained by {' and '.join(winners)}.")

    for seed, inc, n, expected in [(1, 3, 3, 29), (2, 1, 4, 47), (5, 2, 0, 5),
                                    (0, 4, 2, 12), (3, 0, 5, 96), (4, 2, 1, 10)]:
        trace = [seed]
        for _ in range(n):
            trace.append(2*trace[-1]+inc)
        verify(trace[-1], expected)
        verify(trace[-1], (seed+inc)*2**n-inc)
        ex("recursion", f"A recursive function returns {seed} at n = 0. For positive n it returns 2 × f(n − 1) + {inc}. Evaluate f({n}) and count all calls.",
           f"Each nonzero argument leads to one smaller argument. The coefficient 2 doubles the returned value, so it creates no extra call. From the base case upward, the values are {trace}. Hence f({n}) = {expected}, with {n+1} total {'call' if n == 0 else 'calls'} including the base case.")

    for n, expected in [(1, 0), (3, 3), (5, 10), (8, 28), (12, 66), (15, 105)]:
        counts = list(range(n))
        verify(sum(counts), expected)
        verify(n*(n-1)//2, expected)
        ex("nested loops", f"For every integer i from 0 through {n-1}, a loop visits every integer j with 0 ≤ j < i. How many pairs does it visit?",
           f"Fixing i gives exactly i choices for j. The counts are {counts}. Their sum is {expected}. Another check is that every pair of distinct indices appears once, with the larger index first. This gives {n} × {n-1} / 2 = {expected}.")

    for bits, a, b, expected in [(4, 9, 8, 1), (8, 200, 55, 255), (8, 255, 1, 0),
                                  (5, 23, 19, 10), (6, 40, 40, 16), (3, 3, 2, 5)]:
        modulus, raw = 2**bits, a+b
        verify(raw % modulus, expected)
        ex("unsigned wrap", f"An unsigned {bits}-bit register adds {a} and {b} using wraparound arithmetic. What value does it store?",
           f"There are 2^{bits} = {modulus} possible bit patterns, representing 0 through {modulus-1}. Ordinary addition gives {raw}. Wrapping keeps the remainder after division by {modulus}. Since {raw} = {raw//modulus} × {modulus} + {expected}, the stored value is {expected}.")

    for a, b, expected in [(13, 10, 8), (15, 6, 6), (5, 10, 0), (9, 9, 9), (12, 7, 4), (14, 11, 10)]:
        left, right = f"{a:04b}", f"{b:04b}"
        result = "".join("1" if x==y=="1" else "0" for x,y in zip(left,right))
        verify(int(result,2), expected)
        ex("bitwise intersection", f"Evaluate the bitwise AND of decimal {a} and {b}. Show the result in four bits and decimal.",
           f"Write the operands as {left} and {right}, aligning by place value. A column gives 1 only when both of its input bits are 1. Reading the resulting bits from left to right gives {result}. With place values 8, 4, 2 and 1, that equals decimal {expected}.")

    for initial, arrivals, removed, expected in [("ABC", "DE", 2, "CDE"), ("XY", "Z", 2, "Z"),
                                                ("MN", "OPQ", 3, "PQ"), ("D", "EF", 3, ""),
                                                ("HKL", "M", 1, "KLM"), ("QR", "ST", 0, "QRST")]:
        order = initial+arrivals
        remaining = order[removed:]
        verify(remaining, expected)
        removed_text = label(order[:removed]) or "none"
        ex("queue", f"A FIFO queue holds {list(initial)} with the front on the left. Append {list(arrivals)} in order, then remove {quantity(removed, 'item')}. Which items remain?",
           f"Appending at the back gives {list(order)}. First in, first out means removing from the left. The removal sequence is {removed_text}. The remaining queue is {list(remaining)}. Its length checks out at {len(order)} − {removed} = {len(remaining)}.")


def concepts(emit=add):
    # Handwritten teaching moments. These focus on proof structure, exceptions,
    # assumptions and counterexamples instead of another plug-in exercise.
    items = {
        "math": [
            ("Why does differentiability at a point imply continuity there?",
             "Write f(a+h) − f(a) as h times the difference quotient for h ≠ 0. Differentiability says the quotient tends to a finite limit. Multiplication by h sends the product to zero. Thus f(a+h) tends to f(a). The converse fails for |x| at zero."),
            ("How would I prove that the square root of two is irrational?",
             "Assume √2 = p/q in lowest terms. Then p² = 2q², so p is even because an odd square is odd. Set p = 2k. Substitution gives q² = 2k², so q is even too. This contradicts the fraction being in lowest terms."),
            ("Why is a zero derivative at a point insufficient to establish a local maximum?",
             "Consider f(x) = x³. Its derivative is 3x², which vanishes at zero. Small positive inputs give positive values, while small negative inputs give negative values. The function takes values on both sides of f(0), so zero is neither a maximum nor a minimum."),
            ("Explain the induction step in the sum of the first n positive integers.",
             "The base case is 1 = 1 × 2/2. Assume the sum through k is k(k+1)/2. Add the next integer k+1. Factoring gives (k+1)(k+2)/2, exactly the proposed formula at k+1. The base case and this implication cover all positive integers."),
            ("Why must a continuous real function changing sign on a closed interval have a zero?",
             "Suppose f(a) < 0 < f(b). The intermediate value theorem guarantees every value between f(a) and f(b), including zero, somewhere between a and b. Continuity matters. A step that jumps from −1 to 1 can change sign without ever taking the value zero.")
        ],
        "science": [
            ("At the top of a vertical toss, does zero velocity mean zero acceleration?",
             "Neglect air resistance. At the top the object has stopped moving upward and is about to move downward. Gravity still acts downward, so acceleration remains downward. Velocity describes the current motion. Acceleration describes how that motion changes."),
            ("How can an object move at constant speed and still accelerate?",
             "Velocity includes direction. In uniform circular motion the speed stays fixed while the direction continually turns. Subtract the velocity vectors at neighboring instants. Their difference points inward in the small-time limit, giving an inward acceleration of magnitude v²/r."),
            ("Does a hot object always contain more thermal energy than a cooler one?",
             "Temperature alone leaves out the amount and kind of matter. Compare a small drop of warm water with a much larger container of slightly cooler water. Relative to the same lower reference temperature, the larger mass can release more energy while cooling to that reference."),
            ("Why does changing the amplitude of an ideal linear wave leave its frequency unchanged?",
             "Write the displacement as A sin(2πft). Doubling A doubles the vertical displacement at each instant. The argument inside the sine stays the same, so peaks still recur every 1/f seconds. This argument assumes a prescribed frequency and a linear system."),
            ("A scatterplot shows a strong association. Can I conclude one variable causes the other?",
             "Consider ice cream demand and swimming attendance. Warm weather can increase both, even if neither directly changes the other. A scatterplot alone cannot rule out that common cause. A controlled experiment or justified causal model would provide stronger evidence.")
        ],
        "engineering": [
            ("Why can raising the sample rate fail to improve a measurement?",
             "Imagine a sensor with a constant offset of two units. Ten readings and a thousand readings can both share the same two-unit bias. Averaging can reduce independent random noise. A systematic offset calls for calibration against a reference."),
            ("Why does a feedback controller sometimes oscillate when the gain increases?",
             "A delayed measurement describes an earlier state. A large correction based on it may continue after the output reaches its target. The output overshoots, then the next correction acts in the other direction. Stability depends on the plant, delay and controller together."),
            ("How does a dimensional check catch a mistaken distance formula?",
             "Suppose someone proposes distance = speed divided by time. Its units would be (m/s)/s = m/s², an acceleration. For constant speed, multiplying by elapsed time gives meters. Matching units is necessary, though a missing dimensionless factor can still leave a formula wrong."),
            ("Why do engineers check steady-state assumptions before applying a flow balance?",
             "Conservation says the rate of accumulation equals inflow minus outflow when there are no other sources. A changing tank level implies accumulation. Setting input equal to output would silently drop that change. At steady state the accumulation term vanishes."),
            ("Can a design with a higher peak speed still finish a short task later?",
             "Yes. Compare two devices that must start, process a small job and stop. A faster device with a long startup can spend most of the job starting. Compare total elapsed time at the intended workload before choosing on the basis of peak speed.")
        ],
        "code": [
            ("What invariant explains why binary search can discard half of a sorted array?",
             "Maintain the statement that any matching position still under consideration lies inside the active interval. If the midpoint value is too small, every earlier value is also too small. Removing that half preserves the invariant. Each unsuccessful comparison shrinks the interval, ensuring termination."),
            ("Why is modifying a list while iterating over it risky?",
             "Suppose a loop removes the first of two neighboring matching elements. The second slides left into the position just visited. An advancing iterator may skip it. Building a separate list of retained elements avoids that index shift and handles consecutive matches."),
            ("Why should I distinguish a missing value from the integer zero?",
             "A score of zero records an observation. A missing score records uncertainty about that observation. For scores 10 and missing, the observed mean is 10. Replacing the missing value with zero changes the mean to 5 and adds an assumption the data never supplied."),
            ("Why might a recursive algorithm fail even if it includes a base case?",
             "Every recursive branch needs progress toward a reachable base case. A function that stops at zero but subtracts two from an odd positive input eventually reaches −1 and continues downward. Test both parity classes and decide how the function should handle invalid inputs."),
            ("Why can a floating-point equality test fail for an apparently exact decimal sum?",
             "Finite binary fractions have denominators that are powers of two when reduced. One tenth has a factor of five in its denominator, so binary floating point rounds it. A later sum can differ slightly from the expected value. Use a tolerance chosen for the problem or exact decimal arithmetic.")
        ],
        "reasoning": [
            ("If every square is a rectangle, does every rectangle have to be a square?",
             "A square satisfies the rectangle conditions and adds equal side lengths. A rectangle with sides two and five satisfies the original conditions but fails that extra requirement. One counterexample disproves the reversed claim."),
            ("How does a contrapositive differ from a converse?",
             "Take the statement that divisibility by four implies evenness. Its contrapositive says an odd integer cannot be divisible by four. That is logically equivalent to the original. The converse says every even integer is divisible by four, and six disproves it."),
            ("Can two events be both independent and mutually exclusive?",
             "Mutual exclusivity makes their joint probability zero. Independence would make it the product of their probabilities. Both statements can hold only if at least one probability is zero. Two disjoint events of positive probability therefore cannot be independent."),
            ("Why does testing a rule on a handful of examples fail to prove it in general?",
             "The expression n² + n + 11 is prime for n = 0, 1 and 2. At n = 10 it equals 121, which is 11². A few successful examples can suggest a pattern. A general proof must account for every allowed case."),
            ("Does doubling the number of people always halve the time for a project?",
             "Split a project into one hour of setup followed by four hours of perfectly divisible work. With twice as many people, the work takes two hours and setup still takes one. Total time drops from five hours to three, showing how a fixed dependency limits speedup.")
        ]
    }
    for domain, pairs in items.items():
        for question, answer in pairs:
            emit(domain, "concepts", question, answer)


def family_index():
    """Map every published question to its source family without writing data."""
    index = {}

    def record(domain, family, question, answer):
        index[question] = (domain, family)

    for emit in (math_examples, science_examples, engineering_examples,
                 code_examples, reasoning_examples, concepts):
        emit(record)
    for row in verified_examples.examples():
        index[row["question"]] = (row["domain"], verified_examples.family(row))
    return index


def challenges():
    # Independent problems, each with a human-specified key and arithmetic
    # verification. The reference computations are omitted from the JSONL.
    def group(domain, cases):
        for question, expected, check in cases:
            held(domain, question, expected, check)

    group("math", [
        ("The first term of an arithmetic progression is 31 and the common difference is −4. What is the tenth term?", -5, 31-9*4),
        ("What is the determinant of the upper triangular matrix with rows [2, 4, 7], [0, −3, 1] and [0, 0, 5]?", -30, 2*(-3)*5),
        ("Find the median of 12, 4, 9, 18, 7, 3 and 20.", 9, sorted([12,4,9,18,7,3,20])[3]),
        ("What is the circumference of a circle with radius 7, using 22/7 for π?", 44, 14*F(22,7)),
        ("Evaluate the limit of (x² − 25)/(x − 5) as x approaches 5.", 10, 5+5),
        ("What is the derivative of f(x) = (3x + 1)³ at x = 1?", 144, 3*3*(3+1)**2),
        ("How many integers satisfy −3 < 2x + 1 ≤ 9?", 6, sum(-3<2*x+1<=9 for x in range(-10,10))),
        ("Find the dot product of the vectors (2, −3, 4) and (5, 1, −2).", -1, 2*5-3-8),
        ("What is the smallest positive common multiple of 18 and 24?", 72, 18*24//gcd(18,24)),
    ])

    group("science", [
        ("An ideal spring with stiffness 250 N/m stretches by 0.08 m. What is the restoring force magnitude in newtons?", 20, 250*F(8,100)),
        ("A 6 kg object rests on a horizontal scale in an elevator accelerating upward at 2 m/s². Use g = 10 m/s². What is the scale force in newtons?", 72, 6*(10+2)),
        ("Light travels at 300,000 km/s in vacuum and 200,000 km/s in a transparent material. What is its refractive index?", 1.5, 300000/200000),
        ("A radio signal travels at 300,000 km/s. A reflector is 750,000 km away. How many seconds does the round trip take?", 5, F(2*750000,300000)),
        ("A uniform normal force of 90 N acts over 0.3 m². What pressure in pascals does it produce?", 300, 90/F(3,10)),
        ("An ion has 17 protons, 18 neutrons and 18 electrons. What is its signed net charge in units of the positive elementary charge?", -1, 17-18),
        ("A string has tension 144 N and linear mass density 0.04 kg/m. Using v = √(tension/density), what is its wave speed in m/s?", 60, (144/0.04)**0.5),
        ("In a one-dimensional collision, a 2 kg cart moving at 6 m/s sticks to a stationary 4 kg cart. With no external impulse, what is their common speed in m/s?", 2, F(2*6,2+4)),
        ("A falling ball loses 45 J of gravitational potential energy and gains 39 J of kinetic energy. How many joules of mechanical energy dissipate?", 6, 45-39),
    ])

    group("engineering", [
        ("An ideal DC load draws 1.5 amperes from a 12-volt source. How many watts does it consume?", 18, 12*F(3,2)),
        ("A three-stage line has capacities of 90, 55 and 75 units per hour, with no scrap. What is the maximum steady throughput in units per hour?", 55, min(90,55,75)),
        ("Each frame has 960 bytes of payload and a 40-byte header. What percentage of all transmitted bytes is header overhead?", 4, F(100*40,960+40)),
        ("An incompressible flow has mean speed 3 m/s across 0.2 m². What is the volumetric flow rate in cubic meters per second?", 0.6, 3*0.2),
        ("An ideal pulley system supports 240 N with four equal-tension vertical rope segments. What is the tension in each segment in newtons?", 60, F(240,4)),
        ("A clock runs at 250 Hz. How long is one cycle in milliseconds?", 4, F(1000,250)),
        ("A machine is available for an eight-hour shift and active for 330 minutes. What is its utilization as a percentage of the shift?", 68.75, 100*F(330,8*60)),
        ("A channel carries 64 kilobits per second, where a kilobit is 1000 bits. How many bytes per second is this at eight bits per byte?", 8000, 64000//8),
        ("An ideal transformer has 500 primary turns and 100 secondary turns. With 20 V AC across the primary, what is the secondary voltage in volts?", 4, 20*F(100,500)),
    ])

    group("code", [
        ("A dictionary receives assignments to keys 'red', 'blue', 'red', 'green' and 'blue' in that order. Repeated keys overwrite earlier values. How many keys remain?", 3, len({'red','blue','red','green','blue'})),
        ("Python zip uses its default settings on lists with 5, 8 and 4 entries. How many tuples are produced?", 4, min(5,8,4)),
        ("How many fields result from splitting the string 'a,,b,c,' on commas while preserving empty fields?", 5, 1+4),
        ("A dense 12 by 15 array stores one four-byte float per cell. Ignoring metadata, how many bytes are required?", 720, 12*15*4),
        ("A routine multiplies the positive integers from 1 through 6 inclusive. What number does it return?", 720, prod(range(1,7))),
        ("A perfect binary tree has edge height 5, with the root at depth 0. How many leaf nodes does it have?", 32, 2**5),
        ("An unbounded nonnegative integer starts at 11. What value results from a binary left shift of 3 places?", 88, 11*2**3),
        ("A cache receives 80 lookups and misses 14 times. What percentage of requests are hits?", 82.5, 100*F(80-14,80)),
        ("A last-in, first-out stack starts empty. Push 8, push 3, pop once, push 5 and push 7. What value does the second of the next two pops return?", 5, [8,5,7][-2]),
    ])

    group("reasoning", [
        ("On a farm there are 14 chickens and rabbits in total, with 40 legs. How many rabbits are there?", 6, next(x for x in range(15) if 4*x+2*(14-x)==40)),
        ("A clock shows exactly 3:00. What is the smaller angle between the hour and minute hands in degrees?", 90, 3*360//12),
        ("A price falls by 20% and then rises by 20% from its new value. If it began at 150, what is the final price?", 144, 150*F(4,5)*F(6,5)),
        ("A ladder has 15 rungs numbered from the bottom. What is the number of the fourth rung from the top?", 12, 15-4+1),
        ("One pair of socks takes 45 minutes to dry. Six pairs hang simultaneously with the same independent drying conditions. How many minutes until all are dry?", 45, max([45]*6)),
        ("A book uses consecutively numbered pages from 1 to 25. How many decimal digits are printed in those page numbers altogether?", 41, sum(len(str(i)) for i in range(1,26))),
        ("A square garden has perimeter 36 m. How many square meters are inside it?", 81, (36//4)**2),
        ("Two fair six-sided dice are rolled. How many ordered outcomes give a sum of 8?", 5, sum(i+j==8 for i in range(1,7) for j in range(1,7))),
        ("A regular hexagon has six vertices. How many diagonals connect pairs of nonadjacent vertices?", 9, 6*(6-3)//2),
    ])


def validate():
    additions = verified_examples.examples()
    verify(TRAIN[-len(additions):], additions)
    verify(Counter(map(verified_examples.family, additions)),
           Counter({f: 6 for f in verified_examples.FAMILIES}))
    verify(Counter(x["domain"] for x in TRAIN[:-len(additions)]), Counter({d:77 for d in DOMAINS}))
    verify(Counter(x["domain"] for x in TEST), Counter({d:9 for d in DOMAINS}))
    verify(len(FAMILIES), 65)
    for (domain, family), count in FAMILIES.items():
        verify(count, 5 if family == "concepts" else 6)
    def normalized(s):
        return re.sub(r'[^\w]+', ' ', s.casefold()).strip()
    def pattern(s):
        return re.sub(r'\d+', '#', normalized(s))
    verify(len(set(normalized(x["question"]) for x in TRAIN+TEST)), len(TRAIN)+len(TEST))
    verify(set(pattern(x["question"]) for x in TRAIN) & set(pattern(x["question"]) for x in TEST), set())
    for row in TRAIN + TEST:
        verify(row["domain"] in DOMAINS, True)
        verify(20 <= len(row["question"]) <= 380, True)
        if "answer" in row:
            verify(set(row), {"domain","question","answer"})
            verify(100 <= len(row["answer"]) <= 550, True)
        else:
            verify(set(row), {"domain","question","expected"})
            verify(type(row["expected"]) in (int,float) and isfinite(row["expected"]), True)
        for value in row.values():
            if isinstance(value, str):
                verify(value.strip(), value)
                verify(any(ch in value for ch in ['\x00', '\n', '\r', '\ufffd']), False)


def main():
    TRAIN.clear()
    TEST.clear()
    FAMILIES.clear()
    math_examples()
    science_examples()
    engineering_examples()
    code_examples()
    reasoning_examples()
    concepts()
    challenges()
    # Shuffle the original splits first to preserve their order and test set.
    rng = Random(23041)
    rng.shuffle(TRAIN)
    rng.shuffle(TEST)
    TRAIN.extend(verified_examples.examples())
    validate()
    for filename, rows in [("train.jsonl", TRAIN), ("heldout.jsonl", TEST)]:
        out = HERE / filename
        packed = "".join(json.dumps(row, ensure_ascii=False, allow_nan=False)+"\n" for row in rows)
        out.write_bytes(packed.encode("utf-8"))
        verify([json.loads(s) for s in out.read_text(encoding="utf-8").splitlines()], rows)
        print(f"{filename} verified {len(rows)} examples, {dict(Counter(r['domain'] for r in rows))}")


if __name__ == "__main__":
    main()
