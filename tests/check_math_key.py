"""Independent calculations for the 32-item key. Run separately with SymPy installed."""
from pathlib import Path
import json, math
from itertools import permutations, product, combinations, combinations_with_replacement
from fractions import Fraction as Q
import sympy as s
q=json.loads((Path(__file__).resolve().parents[1]/'stem/math_levels.json').read_text(encoding='utf-8'))
assert len(q)==32
want=[r['expected'] for r in q]
actual=[]
x,y,z,t=s.symbols('x y z t',real=True)
actual.append(s.diff(x**2*s.exp(3*x-3),x).subs(x,1))
actual.append(5*s.diff(s.solve(x**2+x*y+y**2-7,y)[1],x).subs(x,1))
d=s.diff(x**3*(x-2)**2,x)
actual.append(sum(mult%2==0 for mult in s.roots(d,x).values()))
actual.append(s.diff(s.exp((x+x*x)+(x+x*x)**2)*(1+2*x),x,2).subs(x,0))
actual.append(9*s.integrate(x*x*s.log(x),(x,0,1)))
a = 1/(x*s.log(x))
assert s.limit(a,x,s.oo)==0 and s.integrate(a,(x,2,s.oo))==s.oo and s.diff(a,x).subs(x,2)<0
actual.append(1)
actual.append(4*s.integrate(x**4*s.exp(-2*x),(x,0,s.oo)))
actual.append(s.diff(s.exp(x)*s.sin(x),x,9).subs(x,0))
actual.append(s.diff((2+3*t)**2*(1+4*t)+(1+4*t)**3,t).subs(t,0))
f=x**4-2*x**2+y**2
actual.append(sum(int(bool(s.hessian(f,(x,y)).det().subs(r)<0)) for r in s.solve([s.diff(f,v) for v in (x,y)],[x,y],dict=True)))
actual.append(15*s.integrate(x*y,(z,0,2-x-y),(y,0,2-x),(x,0,2)))
r=s.Matrix([2*s.cos(x)*s.sin(y),2*s.sin(x)*s.sin(y),2*s.cos(y)])
F=r.applyfunc(lambda c:c**3)+s.Matrix([0,0,1])
actual.append(5/s.pi*s.integrate(F.dot(r.diff(y).cross(r.diff(x))),(x,0,2*s.pi),(y,0,s.pi/2)))
actual.append((-2*s.diag(-3,1,1,1)).det())
actual.append(len(s.Matrix([[3,1,0],[0,3,1],[0,0,3]]).eigenvects()[0][2]))
actual.append(((s.eye(9)-3*s.diag(*([1]*4+[0]*5)))**5).trace())
blocks=[a for a in combinations_with_replacement(range(1,5),6) if [sum(min(m,v) for v in a) for m in range(1,5)]==[6,10,13,15]]
assert len(blocks)==1
actual.append(blocks[0].count(3))
for eq,sol,ini,start,end,weight in [
(lambda y:s.diff(y,x)+2*y-6,3+4*s.exp(-2*x),[7],0,s.log(2)/2,1),
(lambda y:s.diff(y,x,2)-4*s.diff(y,x)+4*y-12*x*s.exp(2*x),2*x**3*s.exp(2*x),[0,0],0,2,s.exp(-4)),
(lambda y:x*x*s.diff(y,x,2)-3*x*s.diff(y,x)+4*y-6*x*x*s.log(x),x*x*(s.log(x)**3-3*s.log(x)+2),[2,1],1,s.exp(3),s.exp(-6))]:
 assert s.simplify(eq(sol))==0 and [s.diff(sol,x,i).subs(x,start) for i in range(len(ini))]==ini
 actual.append(s.simplify(sol.subs(x,end)*weight))
f=lambda v:v*v*(v-1)*(v+2)
actual.insert(17,sum(f(a-.1)>0>f(a+.1) for a in (-2,0,1)))
actual.append(Q(18*sum(a!=b for a,b in combinations('RRRRRBBBB',2)),36))
events=[{0,1},{0,2},{0,3}]
actual.append(sum(len(a&b)*4==len(a)*len(b) for a,b in combinations(events,2)))
actual.append(Q(72*sum(i**4 for i in range(1,4)),4*sum(i**3 for i in range(1,4))))
actual.append(((s.eye(3)-s.Matrix([[1,1,0],[0,1,1],[1,0,0]])/2).inv()*s.ones(3,1))[0])
limits=[3*(-1)**k+s.cos(k*s.pi/2) for k in range(4)]
actual.append(max(limits)-min(limits))
actual.append(2*s.calculus.util.maximum(10*x/(1+100*x*x),x,s.Interval(0,1)))
actual.append(sum(Q(1,n)>Q(1,6) for n in range(1,30)))
actual.append(24*s.integrate(x/(1+x)**3,(x,0,1)))
actual.append(sum(math.gcd(i,84)==1 for i in range(84)))
actual.append(sum(i*i%30==i and math.gcd(i,30)>1 for i in range(1,30)))
actual.append(sum(len({(a*i+b*j)%6 for i in range(12) for j in range(18)})==6 for a,b in product(range(6),repeat=2)))
perm=[1,2,3,4,0,6,7,5]
seen=set()
for sigma in permutations(range(8)):
 if sum(a>b for a,b in combinations(sigma,2))%2: continue
 seen.add(tuple(sigma[perm[sigma.index(i)]] for i in range(8)))
actual.append(len(seen))
assert len(actual)==len(want)
assert actual==want,[n for n,(a,b) in enumerate(zip(actual,want),1) if a!=b]
print('All 32 calculations agree.')
