# Worked solutions for the 32 math checks

Use the problem ID from your [math report](MATH-CHECK.md) to find the calculation. The [question bank](../stem/math_levels.json) groups questions by subject. The runner rotates through all eight subjects before starting the next set. Each bold integer includes any scaling factor the question requested.

These are independent reference solutions. They do not count toward a model's score. A matching final number alone cannot establish that a tutor's explanation is sound. With SymPy installed, run `python3 tests/check_math_key.py` from the project root to [check the answer key](../tests/check_math_key.py) without loading the model.

| Subject | First | Second | Third | Fourth |
| --- | --- | --- | --- | --- |
| Calculus I | [1](#1-calculus-i) | [9](#9-calculus-i) | [17](#17-calculus-i) | [25](#25-calculus-i) |
| Calculus II | [2](#2-calculus-ii) | [10](#10-calculus-ii) | [18](#18-calculus-ii) | [26](#26-calculus-ii) |
| Calculus III | [3](#3-calculus-iii) | [11](#11-calculus-iii) | [19](#19-calculus-iii) | [27](#27-calculus-iii) |
| Linear algebra | [4](#4-linear-algebra) | [12](#12-linear-algebra) | [20](#20-linear-algebra) | [28](#28-linear-algebra) |
| Differential equations | [5](#5-differential-equations) | [13](#13-differential-equations) | [21](#21-differential-equations) | [29](#29-differential-equations) |
| Probability | [6](#6-probability) | [14](#14-probability) | [22](#22-probability) | [30](#30-probability) |
| Real analysis | [7](#7-real-analysis) | [15](#15-real-analysis) | [23](#23-real-analysis) | [31](#31-real-analysis) |
| Abstract algebra | [8](#8-abstract-algebra) | [16](#16-abstract-algebra) | [24](#24-abstract-algebra) | [32](#32-abstract-algebra) |

## Problems 1–8

### 1. Calculus I

Find the slope of $f(x)=x^2 e^{3x-3}$ at $x=1$. The product rule gives one term from differentiating each factor. The chain rule adds a factor of 3 to the exponential term.

$$
f'(x)=2x e^{3x-3}+3x^2 e^{3x-3}.
$$

At $x=1$ the exponential is 1. The slope is $2+3$, or **5**.

### 2. Calculus II

Compute $9\int_0^1 x^2\ln x\,dx$. Because $\ln x$ is undefined at zero, start at a positive lower limit $a$. Integration by parts with $u=\ln x$ and $dv=x^2\,dx$ gives

$$
\int_a^1 x^2\ln x\,dx
=\left[\frac{x^3\ln x}{3}-\frac{x^3}{9}\right]_a^1.
$$

As $a\to0^+$, write $a=e^{-t}$ to see $a^3\ln a=-te^{-3t}\to0$. The integral is $-1/9$. Multiplying by 9 gives **-1**.

### 3. Calculus III

Find five times the directional derivative of $f(x,y)=x^2y+y^3$ at $(2,1)$ toward $(5,5)$. Subtract the starting point from the destination. The displacement is $(3,4)$ and its length is 5, so the unit direction is $(3/5,4/5)$.

$$
\nabla f(2,1)=(2xy,x^2+3y^2)\big|_{(2,1)}=(4,7).
$$

The derivative per unit distance is $(4,7)\cdot(3/5,4/5)=8$. The scaled result is **40**.

### 4. Linear algebra

Given a $4\times4$ matrix $A$ with $\det A=-3$, find $\det(-2A)$. Each of four rows gains a factor of $-2$. Multilinearity gives $\det(-2A)=(-2)^4\det A=16(-3)$, or **-48**.

### 5. Differential equations

Solve $y'+2y=6$ with $y(0)=7$. The equilibrium is 3. Subtracting it gives $(y-3)'=-2(y-3)$, so $y(t)=3+4e^{-2t}$. At $t=(\ln 2)/2$ the initial gap has halved. The value is **5**.

### 6. Probability

Two cards come from five red and four blue cards without replacement. There are $\binom{9}{2}=36$ equally likely unordered pairs. Of these, $5\cdot4=20$ have different colors. The requested $18(20/36)$ is **10**.

### 7. Real analysis

Find the spread between the upper and lower limits of $a_n=(-1)^n(3+1/n)+\cos(n\pi/2)$. Both oscillating terms repeat their signs or values every four indices, while $1/n\to0$.

| Remainder of $n$ modulo 4 | First term tends to | Cosine | Sum tends to |
| --- | ---: | ---: | ---: |
| 0 | 3 | 1 | 4 |
| 1 | −3 | 0 | −3 |
| 2 | 3 | −1 | 2 |
| 3 | −3 | 0 | −3 |

Every index belongs to one of these four subsequences. Thus $\limsup a_n-\liminf a_n=4-(-3)$, or **7**.

### 8. Abstract algebra

Count the units modulo 84. A residue is invertible precisely when it is relatively prime to $84=2^2\cdot3\cdot7$. Euler's totient counts these residues. The product $84(1-1/2)(1-1/3)(1-1/7)$ equals **24**.

## Problems 9–16

### 9. Calculus I

Find $5\,dy/dx$ on $x^2+xy+y^2=7$ at $(1,2)$. Implicit differentiation gives $2x+y+xy'+2yy'=0$. Rearranging gives $(x+2y)y'=-(2x+y)$. At the point, the coefficient of $y'$ is 5, so the requested product is **-4**.

### 10. Calculus II

How many real $x$ give conditional convergence of $\sum_{n=2}^{\infty}(x-3)^n/(n\ln n)$? The root test gives the limit $|x-3|$. Inside radius 1 the series converges absolutely. Outside it the terms fail to approach zero.

At $x=4$, the integral test gives divergence because $\int_2^R dx/(x\ln x)=\ln\ln R-\ln\ln2$ grows without bound. At $x=2$ the signs alternate and the magnitudes decrease to zero. The absolute series still diverges. Only $x=2$ qualifies, giving **1**.

### 11. Calculus III

Count the saddles of $f(x,y)=x^4-2x^2+y^2$. Setting the gradient $(4x(x^2-1),2y)$ to zero gives $(0,0)$ and $(\pm1,0)$. The Hessian is diagonal with entries $12x^2-4$ and 2. The entries have opposite signs at the origin and are both positive at the other two points. The saddle count is **1**.

### 12. Linear algebra

Find the maximum number of independent eigenvectors of the upper triangular matrix with 3 on the diagonal, 1 immediately above it and zeros elsewhere. The only eigenvalue is 3. For $v=(x,y,z)^T$, the equation $(A-3I)v=0$ reduces to $(y,z,0)^T=0$. Only $x$ is free, giving an eigenspace of dimension **1**.

### 13. Differential equations

For $y'=y^2(y-1)(y+2)$, count equilibria attracting nearby solutions from both sides. The zeros are $-2,0,1$. The signs of $y'$ on the four consecutive open intervals from left to right are $+,-,-,+$.

At $-2$, solutions increase from below and decrease from above. Uniqueness prevents crossing the equilibrium. Nearby solutions therefore converge to it. At zero the flow points down on both sides, and at 1 it points away on both sides. The count is **1**.

### 14. Probability

For two independent fair coin tosses, let $A$ mean a first head, $B$ a second head and $C$ matching faces. Each event contains two of the four outcomes and has probability $1/2$. Each pair intersects only at HH, so every pair has intersection probability $1/4=(1/2)(1/2)$. The number of independent pairs is **3**.

The three events together fail mutual independence. Their triple intersection has probability $1/4$, while the product of the three probabilities is $1/8$.

### 15. Real analysis

For $f_n(x)=nx/(1+n^2x^2)$ on $[0,1]$, the pointwise limit $f$ is zero. At zero this is immediate, and for each fixed $x>0$, $0\le f_n(x)\le1/(nx)\to0$.

Set $u=nx$. Since $(u-1)^2\ge0$, we have $u/(1+u^2)\le1/2$. Equality occurs at $x=1/n$ for every positive integer $n$. The supremum of $|f_n-f|$ stays at $1/2$ even as the maximizing point moves. Twice its limit is **1**.

### 16. Abstract algebra

Count nonzero idempotents modulo 30 that fail to be units. The Chinese remainder theorem decomposes each residue into its coordinates modulo 2, 3 and 5. In each field, $a^2=a$ gives $a(a-1)=0$, hence $a$ is either 0 or 1. There are $2^3=8$ choices. Remove the all-zero choice and the sole invertible choice, the all-one triple. This leaves **6**.

## Problems 17–24

### 17. Calculus I

Count the critical points of $f(x)=x^3(x-2)^2$ that are neither maxima nor minima. The derivative factors as

$$
f'(x)=3x^2(x-2)^2+2x^3(x-2)=x^2(x-2)(5x-6).
$$

Its sign changes at the simple roots $6/5$ and 2. At the double root 0 it stays positive on both sides, so the graph continues rising through a horizontal tangent. The count is **1**.

### 18. Calculus II

Compute $4\int_0^\infty x^4e^{-2x}\,dx$. The substitution $u=2x$ contributes a factor $1/16$ from $x^4$ and a further factor $1/2$ from $dx$. Let $I_m=\int_0^\infty u^m e^{-u}\,du$. Integration by parts gives $I_m=m I_{m-1}$ for positive integers $m$, with $I_0=1$. Thus $4I_4/32=4(4!)/32$, or **3**.

### 19. Calculus III

Integrate $xy$ over the first-octant solid $x+y+z\le2$, then multiply by 15. At fixed $x,y$, the height is $2-x-y$. Therefore

$$
\iiint xy\,dV
=\int_0^2 x\int_0^{2-x} y(2-x-y)\,dy\,dx
=\frac16\int_0^2 x(2-x)^3\,dx.
$$

Putting $u=2-x$ gives $\frac16\int_0^2(2u^3-u^4)\,du=\frac16(8-32/5)=4/15$. Scaling by 15 gives **4**.

### 20. Linear algebra

Find $\operatorname{tr}((I-3P)^5)$ for a $9\times9$ matrix with $P^2=P$ and rank 4. Each vector splits as $v=Pv+(v-Pv)$. The first part lies in the image of $P$, where $P$ acts as the identity. The second lies in its kernel, where $P$ acts as zero. The two subspaces intersect only at zero.

The image has dimension 4 and the kernel has dimension 5. The trace is $4(1-3)^5+5(1-0)^5=-128+5$, or **-123**.

### 21. Differential equations

Solve $y''-4y'+4y=12t e^{2t}$ with $y(0)=y'(0)=0$. Put $y=e^{2t}u$. Applying $d/dt-2$ once gives $e^{2t}u'$ and applying it twice gives $e^{2t}u''$. Canceling the exponential leaves $u''=12t$, with $u(0)=u'(0)=0$. Two integrations give $u'=6t^2$ and $u=2t^3$. The requested $e^{-4}y(2)=u(2)$ is **16**.

### 22. Probability

Choose one coin uniformly from coins with head probabilities $p=1/4,1/2,3/4$. Keep that coin for all four tosses. After three heads, each coin's posterior weight is proportional to $p^3$ because the prior probabilities were equal. The relative weights are $1,8,27$.

$$
P(H_4\mid H_1H_2H_3)
=\frac{1\cdot(1/4)+8\cdot(1/2)+27\cdot(3/4)}{1+8+27}
=\frac{98}{144}.
$$

Multiplying by 72 gives **49**.

### 23. Real analysis

Find how many accumulation points of the sums $1/m+1/n$, with $m,n$ positive integers, are strictly greater than $1/6$.

Every $1/k$ is an accumulation point. Fix $m=k$ and let $n$ increase without bound. Conversely, suppose distinct sums approach $L>0$. Order each pair so $m\le n$. For all sufficiently late terms, $L/2<1/m+1/n\le2/m$, so $m<4/L$. Some fixed value $m=k$ occurs infinitely often. Along that subsequence the $n$ values are distinct positive integers, hence tend to infinity, and $L=1/k$.

The strict inequality $1/k>1/6$ permits $k=1,2,3,4,5$, giving **5**.

### 24. Abstract algebra

Count surjective homomorphisms from $\mathbb Z/12\mathbb Z\times\mathbb Z/18\mathbb Z$ onto $\mathbb Z/6\mathbb Z$. The two generator images $a,b$ are arbitrary residues modulo 6 because both 12 and 18 are multiples of 6.

Their generated subgroup has size $6/\gcd(a,b,6)$. They generate the target exactly when they are neither both zero modulo 2 nor both zero modulo 3. The Chinese remainder theorem lets us choose the two residue pairs independently. There are $(2^2-1)(3^2-1)$ choices, or **24**.

## Problems 25–32

### 25. Calculus I

For $F(x)=\int_0^{x+x^2} e^{t+t^2}\,dt$, find $F'''(0)$. Write $u=x+x^2$ and $g(t)=e^{t+t^2}$. By the fundamental theorem of calculus, $F'=g(u)u'$. Two more differentiations give

$$
F'''=g''(u)(u')^3+3g'(u)u'u''+g(u)u'''.
$$

At zero, $u=0$, $u'=1$, $u''=2$ and $u'''=0$. Since $g'(t)=(1+2t)g(t)$, we have $g'(0)=1$ and $g''(0)=2+1=3$. The result is $3+3(1)(1)(2)$, or **9**.

### 26. Calculus II

Find $9!$ times the coefficient of $x^9$ in $e^x\sin x$. Euler's formula gives $e^x\sin x=\operatorname{Im}(e^{(1+i)x})$. The coefficient is $\operatorname{Im}((1+i)^9)/9!$. Now $(1+i)^2=2i$, so $(1+i)^4=-4$ and $(1+i)^8=16$. Taking the imaginary part of $16(1+i)$ gives **16**.

### 27. Calculus III

Find $5/\pi$ times the outward flux of $\mathbf F=(x^3,y^3,z^3+1)$ through the curved upper hemisphere of radius 2. Close the surface with its bottom disk. The divergence is $3(x^2+y^2+z^2)=3r^2$. The upper half of a spherical shell has area $2\pi r^2$. The divergence theorem gives

$$
\Phi_{\mathrm{closed}}=\int_0^2 3r^2(2\pi r^2)\,dr=\frac{192\pi}{5}.
$$

On the disk the outward normal points down, so the flux density is $-1$ and the disk contributes $-4\pi$. Subtract this contribution to isolate the curved surface. The scaled flux is $(5/\pi)(192\pi/5+4\pi)$, or **212**.

### 28. Linear algebra

A nilpotent $15\times15$ matrix has nullities $6,10,13,15$ for powers one through four. A Jordan block of size $s$ contributes $\min(k,s)$ to the nullity of power $k$. The increase from power $k-1$ to $k$ therefore counts blocks of size at least $k$.

The successive increases from zero are $6,4,3,2$. There are three blocks of size at least 3 and two of size at least 4. The number of blocks of size exactly 3 is **1**.

### 29. Differential equations

For $x>0$, solve $x^2y''-3xy'+4y=6x^2\ln x$ with $y(1)=2$ and $y'(1)=1$. Write $s=\ln x$ and $y=x^2u(s)$. With primes on $u$ denoting differentiation in $s$,

$$
y'=x(2u+u'),\qquad y''=2u+3u'+u''.
$$

Substitution cancels the $u$ and $u'$ terms, leaving $u''=6s$. The conditions give $u(0)=2$ and $2u(0)+u'(0)=1$, so $u'(0)=-3$. Integrating twice gives $u(s)=s^3-3s+2$. The requested $e^{-6}y(e^3)=u(3)=27-9+2$ is **20**.

### 30. Probability

Find the expected number of fair coin tosses until HTH first appears. Track the longest suffix that is also a prefix of HTH. Let $a,b,c$ be the expected remaining tosses with no match, H, and HT respectively. These means are finite because each disjoint block of three tosses has an independent $1/8$ chance to be HTH.

$$
a=1+\frac{a+b}{2},\qquad
b=1+\frac{b+c}{2},\qquad
c=1+\frac{0+a}{2}.
$$

After H, another H preserves the one-letter match. After HT, a head completes the pattern and a tail resets it. Each equation counts the current toss. Solving gives $a=2+b=4+c=5+a/2$. Starting from no match, the expected count is **10**.

### 31. Real analysis

For $S_n=\sum_{k=1}^n k/(n+k)^3$, find $24\lim_{n\to\infty}nS_n$. Factor the powers of $n$ to get

$$
nS_n=\frac1n\sum_{k=1}^n\frac{k/n}{(1+k/n)^3}
\longrightarrow \int_0^1\frac{x}{(1+x)^3}\,dx.
$$

This is a right-endpoint Riemann sum of a continuous function. With $u=1+x$, the integral becomes $\int_1^2 (u^{-2}-u^{-3})\,du=[-1/u+1/(2u^2)]_1^2=1/8$. The scaled limit is **3**.

### 32. Abstract algebra

Find the conjugacy class size of $\sigma=(1\,2\,3\,4\,5)(6\,7\,8)$ in $A_8$. A permutation commuting with $\sigma$ must map each orbit to an orbit of the same size. There is only one orbit of each size, so the 5-cycle and 3-cycle must each be preserved.

Within one cycle, the image of any one point determines all the others by commutation. This allows exactly the rotations of each cycle. Both cycles are even, so all $5\cdot3=15$ rotations in combination belong to $A_8$. The orbit-stabilizer formula for conjugation gives $(8!/2)/15$, or **1344**.
