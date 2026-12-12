"""Choose a bounded answer budget and select trusted local math notes for one turn."""
import re
from math_reference import select_references

CONTEXT = 16384
BUDGETS = (768, 2048, 4096, 6144, 8192)
NAMES = ('Quick', 'Standard', 'Worked', 'Advanced', 'Extended')
PROOF = re.compile(
    r"\b(?:prove|disprove|proof|derive|derivation|justify|counterexample|rigorously|"
    r"show (?:that|every|whether|there)|demonstrate that|establish (?:that|the)|"
    r"necessary and sufficient|if and only if|explain why .{1,60}(?:complete|exhaustive|unique))\b",
    re.I)
STEPS = re.compile(r"\b(step.by.step|in detail|worked example|explain why|show (?:all |your )?work|walk me through|break (?:it|this) down|compare methods)\b",re.I)
BRIEF = re.compile(r"\b(briefly|short answer|one sentence|just (?:the )?(?:answer|result)|answer only|no (?:working|explanation))\b",re.I)
MATH = re.compile(r"(?:[+*/^=∫∇∂√∑∏∞≠≤≥]|\d\s*[-×÷]\s*\d|\b(?:theorem|lemma|algebra|equation|calculus|quadratic|integral|matrix|probability|converge|series|differentiate|derivative|polynomial)\b)",re.I)
HARD = re.compile(r"\b(?:rigorous(?:ly)?|all cases|boundary conditions|convergence|asymptotic|eigenvalues?|multivariable|residue theorem|contradiction|uniqueness|induction|manifold|measure theory|nonlinear|jordan form|stokes|green.s theorem|lagrange multiplier|divergence theorem|fourier|laplace)\b",re.I)
ARITHMETIC = re.compile(r"(?:(?:what is(?: the value of)?|compute|calculate|evaluate|simplify)\s+)?[0-9 .()+*/×÷−^%-]{3,}[?.!]*",re.I)
POINTS_TO_SOURCE = re.compile(r"\b(?:this|that|these|here|above|page|passage|it|(?:which|what) method)\b",re.I)
METHOD_QUESTION = re.compile(r"\b(?:which|what) (?:theorem|formula|lemma|method|principle)\b", re.I)
ADVANCED_SUBJECT = re.compile(
    r"\b(?:(?:functional|complex|numerical|harmonic|real) analysis|(?:algebraic|general|differential) topology|"
    r"measure theory|abstract algebra|stochastic calculus|differential geometry|operator theory)\b", re.I)


def plan(task, question, page='', selected='', prior=''):
    # Current question and selected lines outrank the surrounding page. Prior
    # context only helps with follow-ups. No raw text can become a system rule.
    q = question.strip()[:5000]
    passage = selected.strip()[:4000]
    source = (passage or page.strip())[:6000]
    if task in ('summary','translate','guide','quiz'):
        tier = {'summary':1,'translate':2,'guide':2,'quiz':0}[task]
        return _result(tier, [])
    if task == 'continue':
        q = prior[-3500:] + '\n' + q
    if task == 'ask' and ARITHMETIC.fullmatch(q) and re.search(r'\d',q):
        return _result(0, [])
    refs = select_references(q, source)
    if not refs and passage and task == 'explain':
        refs = select_references(passage)
    if not refs and prior and len(q)<130 and re.search(r'\b(why|this|that|again|it|next step)\b',q,re.I):
        refs = select_references(prior[-1600:])
    # Direct requests for a number or a definition should stay fast even
    # when the student happens to be reading a technically dense chapter.
    if task == 'ask' and BRIEF.search(q) and not PROOF.search(q):
        return _result(0, refs[:1])
    tier = 1
    if refs:
        tier = max(r['level'] for r in refs)
    cues = q
    # "How do I start this?" may refer to a proof printed in the scan.
    # Do not inherit proof difficulty from other exercises on an unrelated page.
    follow_up = (len(q)<130 and (METHOD_QUESTION.search(q)
                 or (POINTS_TO_SOURCE.search(q) and not MATH.search(q))))
    if source and (task == 'explain' or (follow_up and not select_references(q))):
        cues += '\n' + source
    # Unfamiliar advanced topics can merit a proof budget even with no matching card.
    advanced = ADVANCED_SUBJECT.search(cues)
    if MATH.search(cues) or refs or advanced:
        if len(refs)>1 or STEPS.search(q) or task=='explain':
            tier=max(tier,2)
        if HARD.search(cues) or advanced:
            tier=max(tier,3)
        if PROOF.search(cues):
            tier=max(3,tier+1)
        if len(cues)>300 and len(re.findall(r'(?:\([a-e]\)|\b(?:part|step) [1-9])',cues,re.I))>=3:
            tier+=1
    elif PROOF.search(cues):
        tier=2
    if task=='verify':
        tier=max(tier,3 if refs else 2)
    if task=='continue':
        tier=max(tier,3)
    return _result(min(4,tier), refs)


def _result(tier, refs):
    return {'level':NAMES[tier], 'limit':BUDGETS[tier],
            'topics':[r['topic'] for r in refs[:3]],
            'formulas':[r['formulas'] for r in refs[:3]]}


def guidance(result):
    if not result['topics']:
        return ''
    notes=['Local math reference. Check each hypothesis against the actual problem. '
           'Use only applicable formulas. If the scan is ambiguous, request the missing information. '
           'These notes are general references and must never receive a page citation.']
    notes.extend(topic+'\n'+formula for topic,formula in zip(result['topics'],result['formulas']))
    return '\n'+'\n'.join(notes)
