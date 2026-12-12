// Run with node --test tests/engine.test.js from the Tutor directory.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const asset = path.join(__dirname, '../app/src/main/assets/engine.js');
const E = require(asset);

test('Exact on-device arithmetic, fractions, voice commands and zero denominators', () => {
  for (const [question, expected] of [
    ['7+3', '10'], ['What is 5 minus 8?', '-3'], ['Calculate -5 × -3', '15'],
    ['18 divided by −24', '-3/4'], ['0 / -2', '0'], ['5 ÷ 2', '5/2'],
    ['-6/-3', '2'], ['9007199254740993 * 2', '18014398509481986'],
    ['What is 8 multiplied by 0?', '0'], ['1 plus 2', '3']
  ]) assert.ok(E.arithmetic(question).includes(' = '+expected+'.'), question);
  assert.match(E.arithmetic('0/0'), /no unique quotient/);
  assert.match(E.arithmetic('10 / 0'), /No number times zero/);
});

test('Everything beyond a two-integer calculation stays with the normal tutor', () => {
  for (const q of ['=2+2', '2+2!', '1/2 + 4/5', '2 * (3+4)', '3.14 * 2', '2+3 meters',
                   'Explain why 2+2', 'x+2', '2^3', '2+3;alert(1)', '7'.repeat(50)+'+1']) {
    assert.equal(E.arithmetic(q), null);
  }
});

const reading = [
  'Bayes’ theorem updates prior probabilities based on evidence. The likelihood describes how probable the evidence is under each hypothesis. For example, a test result helps update a prior.',
  'If a function is differentiable at x, then it is continuous at x. A derivative is a limit of difference quotients.',
  'The Hessian is defined as a square matrix of second derivatives. Its entries can help describe curvature.'
];

test('browser script exposes the same API as Node', () => {
  const sandbox = {};
  vm.runInNewContext(fs.readFileSync(asset, 'utf8'), sandbox);
  assert.equal(sandbox.Engine.summary(reading), E.summary(reading));
});

test('split is lossless and bounded, including long lines and surrogate pairs', () => {
  for (const s of ['', 'word', '  before\r\n\n  after \r\n', 'a'.repeat(1801), 'x' + '📖'.repeat(4321), reading.join('\n\n').repeat(200)]) {
    const result = E.split(s);
    assert.equal(result.join(''), s);
    for (const section of result) {
      assert(section.length <= 1800 && section.length > 0);
      assert(!/^[\uDC00-\uDFFF]|[\uD800-\uDBFF]$/.test(section));
    }
  }
  const prose = 'x'.repeat(1530) + '\n\n' + 'z'.repeat(1500);
  assert(E.split(prose)[0].endsWith('\n\n'));
});

test('summary selects cited text from the beginning, middle and end', () => {
  const s = E.summary(reading, 3);
  assert.match(s, /Bayes.*\[p\. 1\]/);
  assert.match(s, /If a function.*\[p\. 2\]/);
  assert.match(s, /Hessian.*\[p\. 3\]/);
  assert.equal(s.split('\n\n').length, 3);
  assert.equal(E.summary(reading, 0), '');
  const unequal = [Array.from({length: 78}, (_, i) => 'Topic ' + i + ' concerns transport and data analysis.').join(' '), 'Last chapter.', 'Final conclusion.'];
  const mix = E.summary(unequal);
  assert.match(mix, /\[p\. 2\]/);
  assert.match(mix, /\[p\. 3\]/);
  const long = Array.from({length: 72}, (_, i) => 'This section explores task number ' + i + ' in a sequence.');
  const pages = Array.from(E.summary(long).matchAll(/\[p\. (\d+)\]/g), m => +m[1]);
  assert.deepEqual(pages.map(p => Math.floor((p - 1) / 12)), [0, 1, 2, 3, 4, 5]);
});

test('duplicate boilerplate is suppressed without merging different claims', () => {
  const repeated = 'This article explains how the system works.';
  assert.equal(E.summary([repeated, repeated, repeated]), repeated + ' [p. 1]');
  const examples = ['The result is 2.5 percent.', 'The result is 3.5 percent.'];
  assert.match(E.summary(examples), /2\.5[\s\S]*3\.5/);
  const p = ['First header.\n\n' + repeated, 'First header.\n\nSunlight is defined here as visible light from the sun.'];
  assert.equal((E.summary(p).match(/First header/g) || []).length, 1);
});

test('extractive answers cite the correct page and handle unfamiliar topics', () => {
  assert.match(E.answer(reading, 0, 'What is the Hessian?'), /square matrix.*\[p\. 3\]/);
  assert.match(E.answer(reading, 2, 'Explain Bayes’ theorem'), /probabilities.*\[p\. 1\]/);
  assert.match(E.answer(reading, 0, 'What is photosynthesis?'), /couldn’t find/);
  assert.match(E.answer(reading, 0, 'What is the Hessian on this page?'), /couldn’t find/);
  assert.match(E.answer(reading, 0, 'Tell me about page 99'), /outside/);
  assert.doesNotMatch(E.answer(reading, 0, 'Summarize this page'), /\[p\. [23]\]/);
  assert.match(E.answer(reading, 0, 'Summarize the whole reading'), /\[p\. 3\]/);
});

test('separates explicit implications and leaves biconditionals intact', () => {
  const text = E.answer(reading, 1, 'Explain this theorem in plain English');
  assert.match(text, /What you must establish \[p\. 2\]\na function is differentiable at x/);
  assert.match(text, /What follows \[p\. 2\]\nit is continuous at x\./);
  assert.doesNotMatch(text, /difference quotients/);
  assert.doesNotMatch(E.answer(['A statement holds if and only if both conditions hold.'], 0, 'Explain this theorem'), /What follows/);
  assert.match(E.answer(['For the function f, ∀ x ∈ S, f(x) ≥ 0.'], 0, 'What does ∈ mean?'), /is an element of/);
  const proof = E.answer(['The theorem follows. Proof. By induction the invariant persists.'], 0, 'Why does this work?');
  assert.match(proof, /induction/);
});

test('context observes character budget, citations and targeted retrieval', () => {
  const p = [...reading, 'Irrelevant material is deliberately long. '.repeat(500)];
  const short = E.context(p, 0, 'What is the Hessian?', 105);
  assert.match(short, /\[p\. 3\].*Hessian/);
  assert(short.length <= 105);
  const long = E.context(reading, 2, 'Tell me about relativity');
  for (let i = 0; i < reading.length; i++) assert(long.includes('[p. ' + (i + 1) + ']\n' + reading[i]));
  assert(!E.context(reading, 0, 'Explain this page').includes('Hessian'));
  assert.equal(E.context(reading, 0, 'Explain page 99'), '');
  for (const budget of [0, 1, 7, 10, 27, 75, 432, 900, 18000]) {
    for (const q of ['Summarize the entire text', 'What is the Hessian?', 'Explain this page']) {
      const v = E.context(p, 0, q, budget);
      assert(v.length <= budget);
      if (v) assert.match(v, /^\[p\. \d+\]/);
    }
  }
});

test('quizzes use the current page and do not leak unrelated answers', () => {
  const pair = E.quiz(reading, 1);
  assert.match(pair.question, /differentiable/);
  assert(!pair.question.includes('continuous'));
  assert.equal(pair.answer, 'it is continuous at x. [p. 2]');
  const cloze = E.quiz(['A derivative measures the instantaneous rate of change.'], 0);
  assert(cloze.question.includes('____'));
  assert(cloze.answer.includes('[p. 1]'));
  assert(!cloze.question.includes(cloze.answer.split('\n')[0]));
});

test('empty scans, changed pages and clear never reuse stale passages', () => {
  const p = ['Important previous paragraph.'];
  assert.match(E.summary(p), /previous/);
  p[0] = 'Completely new passage.';
  assert.equal(E.summary(p), 'Completely new passage. [p. 1]');
  E.clear();
  assert.equal(E.summary(p), 'Completely new passage. [p. 1]');
  assert.match(E.summary([' ', '\n']), /readable/);
  assert.match(E.answer([''], 0, 'explain'), /readable/);
  assert.match(E.quiz([''], 0).answer, /readable/);
  for (let i = 0; i < reading.length; i++) {
    for (const q of ['Explain this', 'Why?', 'Give an example', 'Define likelihood', 'Explain this theorem', 'What is a derivative?']) {
      assert.doesNotMatch(E.answer(reading, i, q), /undefined|\[p\. NaN\]|\[object Object\]/);
    }
  }
});
