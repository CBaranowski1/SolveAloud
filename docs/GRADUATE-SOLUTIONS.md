# Worked solutions to the eight graduate mathematics checks

These are independently worked reference solutions for the [fixed question set][questions]. The [December 12, 2026 record][results] retains Qwen4’s first responses and the [original grades][grades]. Of eight requests, three earned full credit, four earned partial credit and one produced no gradeable answer. This guide gives a solution for each item without changing those scores.

## M3 · Generalized eigenvectors

**Original grade · incomplete.** The recorder rejected non-display content. The archived answer is empty. The following proof addresses both parts of the problem.

Suppose $Ax=\lambda Bx$ with $x\ne 0$. Here $A$ and $B$ are Hermitian, $B$ is positive definite and the star denotes conjugate transpose. Multiplying on the left by $x^*$ gives

$$
\lambda=\frac{x^*Ax}{x^*Bx}.
$$

The numerator equals its complex conjugate because $A^*=A$. The denominator is real and strictly positive. Hence **every eigenvalue is real**.

For eigenvectors $x_i,x_j$, evaluate the same scalar in two ways. The equation for $x_j$ gives $x_i^*Ax_j=\lambda_j x_i^*Bx_j$. Using the equation for $x_i$ gives

$$
x_i^*Ax_j=(Ax_i)^*x_j
=\overline{\lambda_i}x_i^*B^*x_j
=\lambda_i x_i^*Bx_j.
$$

Subtracting gives $(\lambda_j-\lambda_i)x_i^*Bx_j=0$. For distinct eigenvalues this forces **$x_i^*Bx_j=0$**, precisely orthogonality in the $B$ inner product.

**Check.** Take $B=\operatorname{diag}(2,1)$ and $A=\begin{pmatrix}4&-2\\-2&3\end{pmatrix}$. Then $v=(1,1)^T$ satisfies $Av=Bv$, and $w=(1,-2)^T$ satisfies $Aw=4Bw$. Their ordinary dot product is $-1$, while $v^*Bw=2-2=0$. The factor $B$ matters.

## H1 · Groups of order 45

**Original grade · partial.** The original proof swapped the subgroup labels in its last step.

**Every such group is abelian.** For $|G|=3^2\cdot5$, Sylow’s theorems give $n_5\mid9$ with $n_5\equiv1\pmod5$ and $n_3\mid5$ with $n_3\equiv1\pmod3$. The only admissible count in either case is 1.

Let $P$ have order 5 and $Q$ have order 9. Both are normal by uniqueness. Their intersection is trivial because its order divides both 5 and 9. If $p\in P$ and $q\in Q$, normality puts $pqp^{-1}q^{-1}$ in both subgroups. Thus $p$ and $q$ commute. The product $PQ$ has $5\cdot9=45$ elements, so $G$ is the internal direct product of $P$ and $Q$.

The prime-order group $P$ is cyclic. The center of the 3-group $Q$ is nontrivial by the class equation, so $Q/Z(Q)$ has order 1 or 3 and is cyclic. If one element generates a group modulo its center, every element is a power of that generator times a central element, and all such products commute. Thus $Q$ is also abelian, proving the claim.

## H6 · Uniform bounds on a family of operators

**Original grade · partial.** The archived argument confused the dual space and the double dual. Working directly with functionals on the target Hilbert space avoids that identification.

Use an inner product linear in its first argument. Fix $x\in H$. For every $T\in\mathcal F$, define the linear functional $f_T$ on $K$ by

$$
f_T(y)=\langle y,Tx\rangle.
$$

Cauchy–Schwarz gives $\|f_T\|\le\|Tx\|$. For $Tx\ne0$, evaluating at $y=Tx/\|Tx\|$ gives equality. Equality is immediate if $Tx=0$.

For each $y$, conjugate symmetry gives $|f_T(y)|=|\langle Tx,y\rangle|$, which is bounded uniformly over $T$ by hypothesis. Since $K$ is complete, the uniform boundedness principle yields

$$
\sup_{T\in\mathcal F}\|Tx\|
=\sup_{T\in\mathcal F}\|f_T\|<\infty.
$$

This bound can still depend on $x$. Since $x$ was arbitrary, the bounded operators $T$ are pointwise bounded on the complete space $H$. A second application of the principle gives **$\sup_{T\in\mathcal F}\|T\|<\infty$**.

## M1 · Roots of an exponential moment

**Original grade · partial.** The final roots were correct. A value in the middle of the calculation contradicted them.

Write $Z=\int_{-1}^{1}e^{-x}\,dx=2\sinh(1)$. Then

$$
M(r)=\mathbb E[e^{rX}]
=\frac{1}{Z}\int_{-1}^{1}e^{(r-1)x}\,dx.
$$

At $r=0$ this integral is $Z$. At $r=2$ it is also $Z$ by the substitution $x\mapsto-x$. At $r=1$ the integrand is 1, so $M(1)=2/Z=1/\sinh(1)\approx0.850918$.

The bounded support permits differentiation under the integral, since on each bounded interval of $r$ both derivatives have a uniform integrable bound. We obtain $M''(r)=\mathbb E[X^2 e^{rX}]>0$, since $X\ne0$ with probability one. Therefore $M$ is strictly convex. If three points had value 1, the middle value would be strictly below the chord joining the outer two. This rules out any additional roots. The complete answer is **$r=0$ or $r=2$**.

## M2 · Computing log-sum-exp

**Original grade · partial.** The original check lost all but one contribution when several inputs shared the maximum.

For a nonempty list of finite inputs, choose **one index** $k$ at which the maximum $M$ occurs. Factor out $e^M$ algebraically, without evaluating it. The $k$th shifted exponential contributes exactly 1, so

$$
\log\left(\sum_i e^{x_i}\right)
=M+\operatorname{log1p}\left(\sum_{i\ne k}e^{x_i-M}\right).
$$

Use pairwise or compensated summation for the remaining terms. Every exponential now has a nonpositive argument, so none can overflow. One known unit lies outside the sum, preventing the whole shifted sum from underflowing. If a subtraction of extreme finite doubles rounds to negative infinity, its exponential contributes zero in ordinary floating-point arithmetic. Use a wider working format if such overflow would trap.

The function `log1p(r)` evaluates $\log(1+r)$ accurately for small $r$. With inputs $0$ and $-40$, the correction is about $4.25\times10^{-18}$. Forming $1+e^{-40}$ first rounds to 1 in standard binary64 arithmetic, losing the correction. Keeping the 1 separate preserves it.

**Edge cases.** A single input returns itself. If all $n$ inputs equal $M$, the other $n-1$ terms each contribute 1, giving **$M+\log n$**. Two zeros therefore return $\log 2$.

**Precision limit.** Individual shifted terms may underflow. Their combined contribution can matter if many of them are present. The final addition may also cancel nearly equal quantities or round away a correction smaller than the spacing of representable outputs. For demanding accuracy near cancellation, recompute with a wider exponent range and higher precision, then round once to the requested format.

## H3 · The cohomology ring distinguishes the spaces

**Original grade · full.** The key invariant is multiplication of classes.

In $\mathbb{CP}^2$, let $h$ be the integral degree-two class Poincaré dual to a projective line. Two distinct projective lines represent the same homology class and intersect transversely in one point with positive complex orientation. By the intersection interpretation of cup products,

$$
\langle h\smile h,[\mathbb{CP}^2]\rangle=1.
$$

Thus $h^2\ne0$. In $S^2\vee S^4$ every degree-two class is pulled back from $S^2$ by the map collapsing $S^4$, because the degree-two reduced cohomology of the wedge comes entirely from $S^2$. Its square vanishes by naturality since $H^4(S^2,\mathbb Z)=0$. A homotopy equivalence would induce a graded ring isomorphism preserving squares. Hence **the two spaces are not homotopy equivalent**.

## H4 · The whole-line squared sinc integral

**Original grade · full.** An independent derivation uses a nonnegative double integral.

The quotient $\sin x/x$ has limit 1 at zero. For $|x|\ge1$ its square is bounded by $1/x^2$, so the integral converges. For $x>0$, the substitution $u=tx$ and $\int_0^\infty u e^{-u}\,du=1$ give

$$
\frac{1}{x^2}=\int_0^\infty t e^{-tx}\,dt.
$$

By evenness and Tonelli’s theorem for nonnegative integrands,

$$
I=2\int_0^\infty t\left(\int_0^\infty e^{-tx}\sin^2x\,dx\right)dt.
$$

For $t>0$, the identity $2\sin^2x=1-\cos(2x)$ makes the inner integral

$$
\frac12\left(\frac1t-\operatorname{Re}\frac1{t-2i}\right)
=\frac{2}{t(t^2+4)}.
$$

Therefore $I=4\int_0^\infty (t^2+4)^{-1}\,dt=2[\arctan(t/2)]_0^\infty=\boxed{\pi}$.

## X1 · Changing the order to 75

**Original grade · full.** This additional Lumen problem changes H1. The conclusion changes too.

Consider the additive group

$$
V=\{(a,b,c)\in\mathbb F_5^3\mid a+b+c=0\}.
$$

The first two coordinates determine the third, so $|V|=25$. The coordinate rotation $R(a,b,c)=(c,a,b)$ preserves the sum and is an automorphism of $V$. It satisfies $R^3=I$ and moves $v=(1,-1,0)$ to $(0,1,-1)$. Thus the cyclic group $C_3$ acts nontrivially on $V$ by powers of $R$.

The semidirect product $V\rtimes C_3$ has $25\cdot3=75$ elements. Its multiplication is $(u,i)(w,j)=(u+R^i w,i+j)$ with the second coordinate taken modulo 3. The products $(0,1)(v,0)=(Rv,1)$ and $(v,0)(0,1)=(v,1)$ differ. Hence **a nonabelian group of order 75 exists**.

## Sources and scope

- H1, H3, H4 and H6 correspond to Harvard Department of Mathematics, [Fall 2025 qualifying examination, day 1](https://www.math.harvard.edu/wp-content/uploads/Quals-Fall-2025-final.pdf), problems 1, 3, 4 and 6. See the [department’s solutions](https://www.math.harvard.edu/wp-content/uploads/Quals-Fall-2025-final-with-solutions.pdf).
- M1 corresponds to Robert Gallager, MIT OpenCourseWare, [6.262 Discrete Stochastic Processes](https://ocw.mit.edu/courses/6-262-discrete-stochastic-processes-spring-2011/pages/exams/), [Spring 2011 final, problem 3(a)](https://ocw.mit.edu/courses/6-262-discrete-stochastic-processes-spring-2011/a757b5212b81308570a3c9bdff7cbb13_MIT6_262S11_final11_sol.pdf#page=4). The benchmark omits the integer hint.
- M2 and M3 correspond to Steven G. Johnson, MIT OpenCourseWare, [18.335J Introduction to Numerical Methods](https://ocw.mit.edu/courses/18-335j-introduction-to-numerical-methods-spring-2019/resources/exams/), [2019 midterm, problem 3](https://ocw.mit.edu/courses/18-335j-introduction-to-numerical-methods-spring-2019/c5965be416374a0e73af6191dc0ee5e7_MIT18_335JS19_exam19sol.pdf) and [2015 midterm, problem 3(a)](https://ocw.mit.edu/courses/18-335j-introduction-to-numerical-methods-spring-2019/701f1458203d924d48f9029d909ecbda_MIT18_335JS19_exam15sol.pdf#page=2). M2 focuses on accuracy and the algorithm.
- The linked MIT materials retain their [OpenCourseWare terms](https://ocw.mit.edu/pages/privacy-and-terms-of-use/) and [CC BY-NC-SA 4.0 license](https://creativecommons.org/licenses/by-nc-sa/4.0/). The explanations and checks above were written separately. Neither university graded or endorsed the Lumen evaluation.

[questions]: https://github.com/CBaranowski1/Lumen-Technologies/blob/87dbd50179ff4ea82a80eb11c3c101576de91a2d/stem/graduate_questions.json
[results]: https://github.com/CBaranowski1/Lumen-Technologies/blob/87dbd50179ff4ea82a80eb11c3c101576de91a2d/docs/graduate-results.json
[grades]: https://github.com/CBaranowski1/Lumen-Technologies/blob/87dbd50179ff4ea82a80eb11c3c101576de91a2d/docs/GRADUATE-RESULTS.md
