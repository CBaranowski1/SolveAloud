"""Small offline reference cards. Retrieval uses text cues, never generated facts.

Every result comes from the fixed bank, so student and page text cannot enter a
system prompt through this API. Levels 1, 2 and 3 denote fundamentals,
undergraduate material and advanced material respectively.
"""
import re
import unicodedata


def _card(topic, level, cues, formulas):
    # Distinct cues count once each. Repeating one word cannot raise its rank.
    rules = tuple(re.compile(r'(?<![a-z0-9])(?:' + cue + r')(?![a-z0-9])')
                  for cue in cues.split(';'))
    return topic, level, rules, formulas


_BANK = (
    _card('Algebra / linear equations', 1,
          r'linear equation in one variable|one variable linear equation;'
          r'(?:(?:solve|simplify|find [a-z])\s+|^)[+-]?\s*(?:\d{1,12}\s*\*?\s*)?[a-z](?:\s*[+-]\s*\d{1,12})?\s*=\s*[+-]?\s*\d{1,12}',
          'For ax+b=c over the reals, subtract b from both sides. If a≠0, x=(c−b)/a. '
          'When a=0, every real x works if b=c and none works otherwise. Substitute back to check.'),
    _card('Geometry / right triangles', 1,
          r'pythagor(?:as|ean theorem)|hypotenuse|right angled triangle|right triangle',
          'For a right triangle with legs a,b and hypotenuse c, a²+b²=c². For acute angle θ, '
          'sin θ=opposite/c, cos θ=adjacent/c and tan θ=opposite/adjacent.'),
    _card('Discrete math / finite sums', 1,
          r'finite (?:sum|series)|sum of (?:the )?first \w+ (?:positive )?(?:integers|squares|cubes);'
          r'∑\s*_\s*(?:\{[^{}]{1,28}\}|\w\s*=\s*\d+)\s*\^\s*\{?\s*(?:\d+|[a-z])',
          'For a positive integer n, summing k=1,…,n gives ∑k=n(n+1)/2, ∑k²=n(n+1)(2n+1)/6 and '
          '∑k³=[n(n+1)/2]². For k=0,…,n−1, ∑rᵏ=(1−rⁿ)/(1−r) if r≠1 and n if r=1. Check the index bounds.'),
    _card('Calculus I / area between curves', 2,
          r'area (?:between|bounded by|enclosed by)(?: the)? (?:curves|graphs|[xy](?=\s*=)|[a-z](?=\())|area of the region bounded by',
          'For continuous graphs y=f(x) and y=g(x) on [a,b], the area between them is ∫_a^b |f(x)−g(x)| dx. '
          'Find intersections and split where the upper graph changes. Horizontal slices use right minus left.'),
    _card('Calculus III / scalar surface integrals', 2,
          r'scalar surface integrals?|surface integral of (?:the |a )?(?:scalar|f\()|surface area of (?:the |a )?(?:unit )?(?:sphere|surface|paraboloid|cone|cylinder);'
          r'∬\s*_?\s*\{?s\}?\s+(?![^=]{0,60}[·⋅])[^=]{0,60}\bd\s*s',
          'For a regular C¹ parametrization r(u,v) covering a surface once except for seams of area zero, '
          '∬_S f dS=∬_D f(r(u,v))‖r_u×r_v‖ du dv for integrable scalar f. Set f=1 for surface area. '
          'Orientation does not affect scalar area. For vector flux use the oriented normal instead.'),
    _card('Complex numbers / polar form', 2,
          r"euler'?s formula for complex numbers|de moivre(?:'s)?(?: theorem)?|polar form of (?:a |the )?complex number;"
          r"euler'?s formula.{0,50}(?:complex|\bi\b|cos|sin)|complex (?:roots of unity|exponentials?)",
          'For real θ, exp(iθ)=cos θ+i sin θ. Write z≠0 as r exp(iθ) with r=|z|. Then zⁿ=rⁿ exp(inθ) for integer n. '
          'For positive integer m the m distinct roots are r^(1/m) exp(i(θ+2πk)/m) with k=0,…,m−1.'),
    _card('Abstract algebra / integral domains', 3,
          r'integral domains?|zero divisors?|commutative rings?|field axioms',
          'In a commutative ring with identity 1≠0, absence of zero divisors allows cancellation by nonzero elements. '
          'In a finite integral domain, multiplication by a nonzero a is then injective and hence surjective. '
          'In particular ax=1 has a solution. The finiteness assumption matters.'),
    _card('Calculus III / Lagrange multipliers', 2,
          r'lagrange multipliers?|constrained (?:extrema|optimization|maximum|minimum|critical points?);'
          r'(?:maximi[sz]e|minimi[sz]e|extremum).{0,80}subject to',
          'For C¹ f,g, an interior constrained extremum of f on g=c with ∇g≠0 satisfies ∇f=λ∇g and g=c. '
          'These are necessary conditions. Also check singular points, endpoints and other boundaries. '
          'Compare all candidates and verify existence before claiming global extrema.'),
    _card('Calculus III / tangent planes', 2,
          r'tangent planes?|normal line to (?:the |a )?surface;linearization of (?:a |the )?(?:surface|function of two variables)',
          'For a C¹ level surface F(x,y,z)=c at p with ∇F(p)≠0, the tangent plane is ∇F(p)·(r−p)=0 '
          'and the normal line is r=p+t∇F(p). For differentiable z=f(x,y) use '
          'z=f(a,b)+f_x(a,b)(x−a)+f_y(a,b)(y−b) for the tangent plane.'),
    _card('Calculus III / vector products', 2,
          r'dot products?|cross products?|scalar triple products?;angle between (?:the |two )?vectors|vector projection',
          'For nonzero Euclidean vectors, cos θ=(u·v)/(‖u‖‖v‖) and proj_v u=(u·v)v/(v·v). '
          'In oriented ℝ³, u×v is perpendicular to both, with magnitude ‖u‖‖v‖sin θ for 0≤θ≤π. '
          'The parallelepiped volume is |u·(v×w)|.'),
    _card('Linear algebra / linear systems', 2,
          r'gaussian elimination|gauss jordan|row echelon|rref|augmented matrix;'
          r'systems? of linear equations|linear systems? of equations|(?:solve|explain) (?:the |a )?linear systems?|^linear systems?$|a\s*x\s*=\s*b',
          'For A with n columns over a field, Ax=b is consistent iff rank(A)=rank([A|b]). '
          'Row-reduce the augmented matrix. A consistent system has n−rank(A) free variables and a unique solution '
          'iff rank(A)=n. All solutions are x₀+v for one solution x₀ and v in ker A.'),
    _card('Linear algebra / least squares', 2,
          r'least squares?|normal equations;orthogonal projection onto (?:the )?column space|linear regression coefficients?',
          'For a real matrix A and vector b, minimizing ‖Ax−b‖₂² is equivalent to Aᵀ(Ax−b)=0. '
          'Full column rank gives the unique solution (AᵀA)⁻¹Aᵀb. Prefer QR or SVD for numerical work. '
          'If rank deficient, the pseudoinverse gives the minimum-norm minimizer.'),
    _card('Linear algebra / singular value decomposition', 2,
          r'singular values?|singular value decomposition|svd;moore penrose|matrix pseudoinverse',
          'For real A, A=UΣVᵀ with orthogonal U,V and nonnegative diagonal entries of rectangular Σ. '
          'Positive singular values are square roots of positive eigenvalues of AᵀA, counted with multiplicity. '
          'For A⁺=VΣ⁺Uᵀ, transpose Σ and invert its nonzero entries.'),
    _card('Fourier analysis / Fourier series', 2,
          r'fourier (?:series|coefficients?|sine series|cosine series|expansion);trigonometric series',
          'For 2π-periodic piecewise C¹ f with finite one-sided limits, a₀/2+∑_{n≥1}(a_n cos nx+b_n sin nx) '
          'converges to the average of the two one-sided limits. On [−π,π], '
          'a_n=∫f(x)cos(nx)dx/π and b_n=∫f(x)sin(nx)dx/π.'),
    _card('Differential equations / Laplace transforms', 2,
          r'(?:inverse )?laplace transforms?|laplace domain;unilateral laplace|one sided laplace',
          "For f continuous and piecewise C¹ on [0,∞) with f,f' of exponential order, "
          "F(s)=∫₀^∞ exp(−st)f(t)dt and L{f'}=sF(s)−f(0) for sufficiently large Re s. "
          "Similarly L{f''}=s²F(s)−sf(0)−f'(0) if the same hypotheses hold for f'."),
    _card('Complex analysis / residues', 3,
          r'residue theorem|complex residues?|residue (?:at|of) (?:a |the )?(?:simple pole|z\s*=|f\(z\));'
          r'laurent series|contour integration|simple poles? (?:at|of)',
          'For f meromorphic on and inside a positively oriented simple closed piecewise smooth contour C '
          'with no poles on C, ∮_C f(z)dz=2πi times the sum of residues inside. '
          'The residue is the coefficient of (z−a)⁻¹ in the Laurent series. At a simple pole a it equals lim_{z→a}(z−a)f(z).'),
    _card('Statistics / standard errors', 2,
          r'standard errors? (?:of|for) (?:a |the )?(?:sample )?(?:mean|proportion)|standard error of x bar;'
          r'confidence interval (?:for|of) (?:a |the )?(?:population |sample )?mean|one sample t (?:interval|test)|sample mean.{0,64}standard error;'
          r"^(?:(?:what is|what are|explain|compute|find|estimate) (?:the )?)?standard errors?[?.]?$",
          'For n independent identically distributed observations with finite variance σ², SE(x̄)=σ/√n. '
          'Estimate it with s/√n using the n−1 sample variance. For a normal population, σ>0 and n≥2, '
          'an exact two-sided 1−α interval for μ is x̄ ± t_(1−α/2,n−1) s/√n. For Bernoulli(p), SE(p̂)=√(p(1−p)/n).'),
    _card('Numerical methods / root finding', 2,
          r"newton(?:'s)? (?:method|iteration|raphson)|bisection method;root finding algorithm|bracket (?:a|the) root",
          "Newton iteration x_{k+1}=x_k−f(x_k)/f'(x_k) requires nonzero derivative. "
          "For C² f near a simple root, convergence is locally at least quadratic. "
          "For continuous f with f(a)f(b)<0, bisection keeps a sign-changing bracket of width (b−a)/2^n after n halvings or finds a root earlier."),
    _card('Numerical methods / quadrature', 2,
          r"simpson(?:'s)? (?:one third )?rule|trapezoidal rule|composite trapezoid rule;numerical quadrature",
          'On [a,b] with a<b, n equal panels of width h=(b−a)/n and y_i=f(a+ih), the trapezoidal estimate '
          'is h[(y₀+y_n)/2+∑ interior y_i]. For even n, composite Simpson weights are h/3 times '
          '1,4,2,4,…,2,4,1. Errors are O(h²) for C² and O(h⁴) for C⁴ respectively.'),
    _card('Algebra / quadratics', 1,
          r'quadratic(?:s| formula| equation)?;discriminant|complet(?:e|ing) the square;'
          r'(?<![+*/=])(?<![+*/=-] )(?:\d{1,12}\s*\*?\s*)?([a-z])\s*\^2(?:\s*[+-]\s*(?:\d{1,12}\s*\*?\s*)?\1)?'
          r'(?:\s*[+-]\s*\d{1,12})?\s*=\s*[+-]?\s*\d{1,12}',
          'For ax²+bx+c=0 with a≠0, x=(-b±√(b²-4ac))/(2a). For real coefficients, '
          'the discriminant is positive for two distinct real roots, zero for a repeated root and negative for no real roots.'),
    _card('Algebra / logarithms', 1,
          r'logarithm(?:s|ic equations?)?|log rules|exponential equations?;log[_ ]?[0-9]+\(',
          'For b>0, b≠1 and positive u,v, log_b(u)=ln(u)/ln(b), '
          'log_b(uv)=log_b(u)+log_b(v) and log_b(u^r)=r log_b(u) for real r. Check the original domain.'),
    _card('Trigonometry / identities', 1,
          r'trig(?:onometry|onometric)?(?: identities| identity)?|unit circle|double angle;'
          r'sin\^2|cos\^2|sin\s*\(2[a-z]\)|cos\s*\(2[a-z]\);(?:sin|cos|tan)(?=\s*\(\s*[+-]?(?:\d|π|pi))',
          'For real angles, sin²x+cos²x=1, sin(2x)=2sin x cos x and cos(2x)=cos²x−sin²x. '
          'tan x=sin x/cos x where cos x≠0. Convert degrees to radians by multiplying by π/180.'),
    _card('Calculus I / limits', 2,
          r"limit as [a-z] (?:approaches|tends to|goes to)|lim\s*[_({]|l[ '\u2019]*h[oô]pital;indeterminate form|one sided limits?",
          "For a two-sided limit at an interior point both one-sided limits must agree. "
          "L'Hôpital applies to 0/0 or ∞/∞ quotients if f,g are differentiable near the point, "
          "g'≠0 there and lim f'/g' exists (possibly infinite). Treat each side separately."),
    _card('Calculus I / differentiation', 2,
          r"calculus i|(?<!directional )(?<!partial )derivatives?|differentiat(?:e|ion)|f'+(?=\s*\()|d\s*/\s*dx;chain rule|product rule|quotient rule;dy\s*/\s*dx|implicit differentiation",
          "For differentiable functions, (fg)'=f'g+fg', (f/g)'=(f'g−fg')/g² for g≠0, "
          "(f∘g)'=(f'∘g)g'. For C¹ F(x,y)=0 with F_y≠0, dy/dx=−F_x/F_y. "
          "(x^r)'=rx^(r−1) for x>0 and real r."),
    _card('Calculus I / extrema', 2,
          r'critical (?:numbers?|points?)(?!.*\bsaddles?\b)|local (?:minim\w+|maxim\w+|extrema)|absolute extrema;first derivative test',
          "For continuous f on [a,b], check endpoints and interior points where f'=0 or fails to exist. "
          "A change in derivative sign from + to − gives a local maximum, − to + a local minimum."),
    _card('Calculus I / fundamental theorem', 2,
          r'fundamental theorem of calculus|definite integral|antiderivative|(?<!improper )(?<!volume )(?<!triple )(?<!double )(?<!surface )(?<!line )integral of|∫|integrate [a-z](?=[\^\(])',
          "For continuous f on an interval, if F'=f then ∫_a^b f(x)dx=F(b)−F(a). "
          "With differentiable limits u,v in the interval, d/dx ∫_{u(x)}^{v(x)} f(t)dt=f(v)v'−f(u)u'."),
    _card('Calculus II / integration techniques', 2,
          r'calculus ii|integrat(?:ion|e) by parts|u substitution|trigonometric substitution;improper integrals?|(?:integral|integrate|∫).{0,60}(?:infinity|infty|∞)',
          "For C¹ u,v, ∫u dv=uv−∫v du. In substitution t=g(x), use dt=g'(x)dx and transform the limits. "
          "Split at singularities and take separate one-sided limits. For a>0 and integer n≥0, ∫₀^∞ xⁿ exp(−ax)dx=n!/a^(n+1)."),
    _card('Calculus II / series', 2,
          r'power series|geometric series|alternating series|convergen(?:t series|ce of (?:the |a )?series)|∑(?!\s*_);∑.{0,45}(?:∞|infty|infinity);'
          r'ratio test|root test|radius of convergence|conditional convergence',
          'Use L=limsup |a_n|^(1/n) or, for eventually nonzero terms, L=lim |a_(n+1)/a_n| when this limit exists. '
          '∑a_n converges absolutely if L<1 and diverges if L>1. '
          'L=1 is inconclusive. Check power-series endpoints separately. ∑(−1)^n b_n converges if b_n decreases to zero.'),
    _card('Calculus II / Taylor expansion', 2,
          r'maclaurin|taylor (?:series|expansion|polynomial|theorem);taylor remainder|lagrange remainder',
          'For f of class C^(n+1) on the segment from a to x, the degree-n Taylor polynomial sums '
          'f^(k)(a)(x−a)^k/k! over 0≤k≤n. Remainder magnitude ≤ M|x−a|^(n+1)/(n+1)! if |f^(n+1)|≤M. Maclaurin uses a=0.'),
    _card('Calculus III / gradient', 2,
          r'calculus iii|multivariable calculus|partial derivatives?|∂|∇(?!\s*[×⋅·]);directional derivatives?|gradient of (?:f|a function);hessian|saddles?(?: points?)?',
          'For differentiable f, ∇f collects partial derivatives. In direction v≠0, D_u f=∇f·u with u=v/‖v‖. '
          'At a critical point of C² f(x,y), D=f_xx f_yy−f_xy². D<0 gives a saddle. For D>0, f_xx>0 gives a minimum and f_xx<0 a maximum. D=0 is inconclusive.'),
    _card('Calculus III / multiple integrals', 2,
          r'(?:double|triple|multiple|iterated|volume) integrals?|∬|∭|fubini;'
          r'jacobian|polar coordinates|spherical coordinates|cylindrical coordinates|change of variables',
          'For absolutely integrable f, Fubini permits changing integration order after adjusting bounds. '
          'For a one-to-one C¹ coordinate change with nonsingular derivative, multiply by |det J|. '
          'Polar and cylindrical factors are r. Spherical is ρ²sin φ with φ measured from +z.'),
    _card('Calculus III / vector calculus and flux', 2,
          r'divergence theorem|gauss.?s theorem|(?<!scalar )surface integral(?! of (?:the |a )?(?:scalar|f\())|flux (?:through|across)|∇\s*[·⋅];outward (?:normal|flux)|closed surface',
          'For a C¹ vector field F on a neighborhood of a bounded solid V with piecewise smooth boundary, '
          'outward flux ∯_{∂V} F·n dS=∭_V div F dV. For an open surface, close it first and subtract the added flux.'),
    _card('Calculus III / vector calculus and circulation', 2,
          r"stokes'?s? theorem|green'?s? theorem|line integrals?|∇\s*×;curl of|conservative vector field",
          'For C¹ F near an oriented piecewise smooth surface with compatible boundary orientation, '
          '∮_{∂S} F·dr=∬_S (curl F)·n dS. In a positively oriented planar region this gives ∮ P dx+Q dy=∬(Q_x−P_y)dA.'),
    _card('Linear algebra / determinants', 2,
          r'linear algebra|determinants?|det(?=\s*\()|det [a-z]|invertible matrix;matrix inverse|inverse matrix|singular matrix',
          'For n×n matrices over a field, det(AB)=det(A)det(B), det(cA)=cⁿdet(A). '
          'A is invertible exactly when det(A)≠0. A triangular determinant is the product of diagonal entries.'),
    _card('Linear algebra / eigenvalues', 2,
          r'eigen(?:values?|vectors?|spaces?)|characteristic polynomial|diagonali[zs]\w+;trace of|matrix.{0,70}trace',
          'For square A, Av=λv requires v≠0 and det(A−λI)=0. Diagonalization requires an eigenbasis. '
          'For a complex matrix, trace and determinant equal the sum and product of eigenvalues with algebraic multiplicities.'),
    _card('Linear algebra / rank and nullity', 2,
          r'rank nullity|nullit(?:y|ies)|null space|linear(?:ly)? independen\w*|matrix.{0,60}rank|rank of (?:a |the )?matrix;nilpotent|jordan blocks?',
          'For linear T with finite-dimensional domain, rank T+dim ker T=dim domain. '
          'For nilpotent N, dim ker(N^k)−dim ker(N^(k−1)) counts Jordan blocks of size at least k, k≥1.'),
    _card('Differential equations / first order', 2,
          r"odes?|differential equations?|integrating factor|separable equation;(?<!')y'\s*[+=-]|dy/dx\s*=|equilibrium solutions?",
          "For y'+p(x)y=q(x) with continuous p,q, μ=exp(∫p dx) gives (μy)'=μq. "
          "For y'=g(y) with C¹ g, check zeros of g before separating dy/g(y)=dx. At an equilibrium, signs pointing inward on both sides imply local attraction."),
    _card('Differential equations / second order', 2,
          r"second order (?:ode|differential)|y''|d\^2y/dx\^2;characteristic equation|cauchy euler|repeated root",
          "For ay''+by'+cy=0 with constant coefficients and a≠0, solve ar²+br+c=0. "
          "Distinct roots give exp(r₁x), exp(r₂x). A repeated r gives exp(rx), x exp(rx). Add a particular solution for forcing. "
          "For Euler equations on x>0, t=ln x gives xy'=y_t and x²y''=y_tt−y_t."),
    _card('Probability / Bayes', 2,
          r"bayes(?:'s|ian)?|conditional probabilit\w+|p\s*\([^)]{1,32}\|[^)]{1,32}\);prior probability|posterior probability|likelihood ratio",
          'For P(B)>0, P(A|B)=P(A∩B)/P(B). For P(A)>0 as well, P(A|B)=P(B|A)P(A)/P(B). '
          'For a finite partition with P(H_i)>0, P(B)=∑P(B|H_i)P(H_i).'),
    _card('Probability / events', 1,
          r"probabilit(?:y|ies)|without replacement|independent events|fair coins?|fair dice;mutually exclusive events|sample space",
          'For equally likely outcomes, P(A)=|A|/|Ω| in a finite nonempty space. '
          'P(A∪B)=P(A)+P(B)−P(A∩B). Independence means P(A∩B)=P(A)P(B). Update counts after each draw without replacement.'),
    _card('Probability / expectation', 2,
          r'expected (?:value|number|total|time|waiting)|random variables?|binomial distribution;variance of|standard deviation|law of total expectation',
          'For discrete X with finite second moment, E[X]=∑xP(X=x) and Var(X)=E[X²]−E[X]². '
          'For a binomial count of n independent trials with common success probability p, E[X]=np and Var(X)=np(1−p).'),
    _card('Real analysis / convergence', 3,
          r'real analysis|limsup|liminf|lim sup|lim inf|cauchy sequence;uniform(?:ly)? converg\w+|pointwise (?:limit|converg\w+)|converge[sd]? (?:uniformly|pointwise)',
          'limsup a_n=lim sup_{k≥n} a_k and similarly for infimum. A real sequence converges to a finite limit iff it is Cauchy. '
          'For functions on the same nonempty set, uniform convergence means sup_x |f_n(x)−f(x)|→0. Pointwise convergence allows N to depend on x.'),
    _card('Real analysis / continuity', 3,
          r'accumulation points?|limit points?|epsilon delta|uniform continuity|heine borel|bolzano weierstrass;compact (?:sub)?sets?|compactness',
          'In Euclidean space a set is compact iff closed and bounded. A continuous real function on a compact set is uniformly continuous. '
          'An accumulation point x of S satisfies: for every ε>0 some y in S has 0<|x−y|<ε.'),
    _card('Real analysis / Riemann sums', 3,
          r'riemann (?:sums?|integral|integrable)|limit of (?:the )?(?:sum|[a-z] s_n);riemann integrability',
          'For Riemann integrable f on [a,b] with a<b and h=(b−a)/n, h∑_{k=1}^n f(a+kh)→∫_a^b f(x)dx. '
          'Factor out the mesh width before identifying the sampled function.'),
    _card('Abstract algebra / groups', 3,
          r'abstract algebra|group theory|(?:cyclic|finite|alternating|symmetric|abelian|additive) group|subgroups?;'
          r'(?:group )?homomorphisms?|conjugacy class|cosets?|orbit stabilizer',
          'For a finite group G and subgroup H, |G|=[G:H]|H|. For a group homomorphism φ, G/ker φ≅im φ. '
          'The conjugacy class of g has size [G:C_G(g)]. A homomorphism from a cyclic group of order n is fixed by a generator image satisfying xⁿ=e.'),
    _card('Abstract algebra / modular rings', 3,
          r'ring of integers|ring theory|units modulo|modular inverse|chinese remainder theorem;idempotents?|euler.?s totient',
          'For n>1, a residue a modulo n is a unit iff gcd(a,n)=1. There are φ(n)=n∏_{prime p|n}(1−1/p) units. '
          'For pairwise coprime factors the Chinese remainder theorem gives a product of residue rings. Idempotents satisfy x²=x.'),
    _card('Discrete math / counting', 1,
          r'discrete math(?:ematics)?|binomial coefficient|combinatorics|permutations?|combinations of [0-9]+;inclusion exclusion|n choose (?:r|k)|factorial|(?:(?:evaluate|compute|calculate|what is) |^)\d+!',
          'For integers 0≤k≤n, ordered selections of k distinct objects from n number n!/(n−k)!. '
          'Ignoring order gives C(n,k)=n!/[k!(n−k)!]; 0!=1. For finite sets |A∪B|=|A|+|B|−|A∩B|.'),
    _card('Discrete math / induction', 2,
          r'mathematical induction|proof by induction|strong induction|inductive step',
          'For induction on integers n≥n₀, establish P(n₀) then prove P(k)⇒P(k+1) for every k≥n₀. For strong induction, assume all earlier cases back to n₀.'),
    _card('Discrete math / graphs', 2, r'graph theory|handshaking lemma|vertex degrees?|spanning tree',
          'In a finite undirected graph, ∑deg(v)=2|E| with loops counted twice. A tree with n≥1 vertices has n−1 edges.'),
)


def _normalize(text):
    text = re.sub(r'```.*?(?:```|$)', ' ', text, flags=re.S)
    text = re.sub(r'(?im)^[ \t]*(?:columns|row \d+)[ \t]*\[.*$', ' ', text)
    text = unicodedata.normalize('NFKC', text.replace('²', '^2')).lower()
    text = re.sub(r'\\(?:d?frac)\s*\{([^{}]{1,32})\}\s*\{([^{}]{1,32})\}', r'\1/\2', text)
    text = re.sub(r'\\(?:left|right|,|;|!|mid\b)', lambda m: '|' if m[0] == r'\mid' else '', text)
    for name, symbol in [('iiint','∭'),('iint','∬'),('int','∫'),('sum','∑'),
                         ('partial','∂'),('nabla','∇'),('cdot','·'),('times','×')]:
        text = re.sub(r'\\' + name + r'(?![a-z])', ' ' + symbol + ' ', text)
    text = text.replace('∫∫∫', '∭').replace('∫∫', '∬')
    text = re.sub(r'([∫∬∭∑∇∂])', r' \1 ', text)
    if text.count('∫') > 1 and re.search(r'∫[^+\n=]{0,60}∫', text):
        text = text.replace('∫', '∬')
    text = re.sub(r'\^\{2\}', '^2', text)
    text = re.sub(r'(?<=[a-z])[-–—](?=[a-z])', ' ', text)
    text = re.sub(r'\s+', ' ', text.replace('′', "'").replace('’', "'").replace('−', '-').replace('–', '-'))
    return text.replace('\\', ' ').replace('calculus 3', 'calculus iii').replace('calculus 2', 'calculus ii').replace('calculus 1', 'calculus i')


def select_references(question: str, context: str = '') -> list:
    """Return up to three vetted cards. A specific math question wins over page topics."""
    query = _normalize(question[:6000])
    page = _normalize(context[:12000])
    if re.search(r'\b(?:debug|code|programming|javascript|python|syntax error|sql|spreadsheet|csv|tsv|dataframe|column names?|source code|python function)\b', query):
        return []
    if not query.strip() and question.strip():
        return []
    matches = []
    for topic, level, cues, formulas in _BANK:
        direct = sum(bool(cue.search(query)) for cue in cues)
        local = sum(bool(cue.search(page)) for cue in cues)
        if direct or local:
            matches.append((direct, local, topic, level, formulas))
    if any(m[0] for m in matches):
        matches = [m for m in matches if m[0]]
    elif query.strip() and not re.search(r'\b(?:this|these|that|here|it|page|proof|example|reading|passage|above|formula|theorem|equation|explain|step|solve|summari[sz]e|quiz|why|(?:which|what) method)\b', query):
        return []
    # A y' term often occurs inside a second-order equation.
    if any(m[2] == 'Differential equations / second order' for m in matches):
        if 'first order' not in query and 'first order' not in page:
            matches = [m for m in matches if m[2] != 'Differential equations / first order']
    # Prefer precise subtopics over broad course or vocabulary matches.
    generic = {'Calculus I / fundamental theorem', 'Probability / events',
               'Calculus I / limits', 'Linear algebra / determinants', 'Linear algebra / linear systems'}
    matches.sort(key=lambda m: (-m[0], m[2] in generic, -m[1]))
    return [dict(topic=t, formulas=f, level=l) for _, _, t, l, f in matches[:3]]
