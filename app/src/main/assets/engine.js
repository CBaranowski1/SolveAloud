/* SolveAloud's local reading tools. Only the current document index lives in RAM.
 * All quotations and citations come from the supplied text. No model or network.
 */
(function (root) {
  'use strict';

  const set = s => new Set(s.split(/\s+/));
  const stop = set('a about after again all also am an and any are as at be been before being between both but by can could did do does doing each either for from further had has have having he her here hers herself him himself his how i if in into is it its itself just may me might more most my myself of on once or other our ours out over own same she should so some such than that the their theirs them themselves then there these they this those through to too under up us was we were what when where which while who why will with would you your yours');
  const requests = set('please tell help understand explain explanation mean meaning define definition example show give discuss describe relate use using find work way simple term easy step make sense again reading read text passage book say page section current here theorem proof prove result claim assumption condition argument point idea main key question according about know learn grasp word concept important interesting detail simpler language break down walk talk through summarize summary recap whole entire brief overview topic plain english formula equation symbol notation true actually exactly apply give provide tutor');
  const generic = set('theorem lemma proof result chapter section figure table example condition definition corollary page assume suppose let denote show exercise');
  const symbols = new Map([
    ['∀', 'for every'], ['∃', 'there exists'], ['∈', 'is an element of'], ['∉', 'is not an element of'],
    ['⇒', 'implies'], ['⟹', 'implies'], ['⇔', 'if and only if'], ['≤', 'is less than or equal to'],
    ['≥', 'is greater than or equal to'], ['≠', 'is not equal to'], ['≈', 'is approximately equal to'],
    ['∑', 'sum over the indicated terms'], ['∏', 'product of the indicated terms'],
    ['∫', 'integral'], ['∂', 'partial derivative'], ['√', 'square root'], ['∞', 'infinity']
  ]);
  const word = /[\p{L}\p{N}]+(?:['’][\p{L}]+)?/gu;
  const definition = /\b(?:is defined|defined as|refers to|means|is called|denotes|represents|definition|states that|consists of)\b/i;
  const premise = /\b(?:if|assume|suppose|given that|provided|whenever|let|hypothesis|requires?|condition)\b/i;
  const consequence = /\b(?:then|therefore|thus|implies|hence|consequently|follows|conclude|conclusion|as a result)\b|[⇒⟹]/i;
  const theorem = /\b(?:theorem|lemma|corollary|proposition|identity)\b/i;
  const reasoning = /\b(?:proof|because|since|by contradiction|by induction|follows from|due to|therefore|hence|thus|by applying)\b/i;
  const example = /\b(?:example|for instance|consider|imagine|illustrat\w*|e\.g\.)/i;
  const math = /[∀∃⇒⟹⇔∈≤≥≠∑∫=]/;
  const cue = /\b(?:important|main|central|key|principle|in summary|in conclusion|shows? that|reveals?|found that|in short|in other words)\b/i;
  const cite = p => '[p. ' + (p + 1) + ']';
  const quoted = r => r.text + ' ' + cite(r.p);
  const flatten = s => s.replace(/\s+/g, ' ').trim();
  const clean = s => String(s == null ? '' : s).replace(/\r\n?/g, '\n').trim();
  const isLow = c => c >= 0xDC00 && c <= 0xDFFF;
  const boundary = (s, i) => isLow(s.charCodeAt(i)) ? i - 1 : i;
  const valid = (pages, index) => Number.isInteger(index) && index >= 0 && index < pages.length ? index : 0;
  const unavailable = 'I couldn’t find readable text. Add a clearer scan or paste the passage.';
  let last = null;

  // Prefer paragraphs, then sentences, then word boundaries. Never trim the
  // original, break a surrogate pair, or leave a tiny last page when avoidable.
  function split(text) {
    const s = String(text == null ? '' : text);
    const pages = [];
    for (let i = 0; i < s.length;) {
      const left = s.length - i;
      if (left <= 1800) { pages.push(s.slice(i)); break; }
      const end = left < 2400 ? Math.ceil(left / 2) : 1800;
      const start = Math.floor(end * 0.65);
      const tail = s.slice(i + start, i + end);
      let cut = 0;
      for (const re of [/\n[ \t\r]*\n/g, /[.!?。！？][”’"')\]]*\s+|\n/g, /\s+/g]) {
        let m;
        while ((m = re.exec(tail))) cut = start + re.lastIndex;
        if (cut) break;
      }
      const j = boundary(s, i + (cut || end));
      pages.push(s.slice(i, j));
      i = j;
    }
    return pages;
  }

  function stem(s) {
    const t = s.toLowerCase().replace(/['’]s$/, '');
    if (t.length > 4 && /ies$/.test(t)) return t.slice(0, -3) + 'y';
    if (t.length > 3 && /[^siu]s$/.test(t) && !/^(bayes|newtons|calculus|series|species|mathematics|physics|economics)$/.test(t)) return t.slice(0, -1);
    return t;
  }

  function terms(s, query) {
    const tokens = s.match(word) || [];
    const keys = new Set();
    for (const token of tokens) {
      if (token.length > 64) continue; // OCR noise or binary text
      const key = stem(token);
      if (stop.has(key) || stop.has(token.toLowerCase())) continue;
      if (query && (requests.has(key) || /['’](?:s|t|d|m|ll|re|ve)$/i.test(token) && /^(?:what|how|who|where|why|i|can|is|it|we|you|could|would)/i.test(token))) continue;
      keys.add(key);
    }
    for (const symbol of s.match(/[∀∃∈∉⇒⟹⇔≤≥≠≈∑∏∫∂√∞]/gu) || []) keys.add(symbol);
    return { keys: Array.from(keys), n: tokens.length };
  }

  // Sentence segmentation is linear in the source length, even with OCR
  // output lacking spaces or punctuation. Keep decimals and labels together.
  function sentences(page) {
    const text = clean(page);
    const pieces = [];
    const cuts = /[.!?]+["'”’\])]*(?=\s|$)|[。！？]|\n+/g;
    let start = 0, match;
    function add(end) {
      const t = flatten(text.slice(start, end));
      start = end;
      if (!t) return;
      // Cap individual excerpts in long unpunctuated scans. This affects only
      // the index. Full pages are preserved in storage and in the reader.
      let a = 0;
      while (t.length - a > 560) {
        let b = t.lastIndexOf(' ', a + 480);
        if (b < a + 260) b = boundary(t, a + 480);
        pieces.push(t.slice(a, b));
        a = t.charAt(b) === ' ' ? b + 1 : b;
      }
      if (a < t.length) pieces.push(t.slice(a));
    }
    while ((match = cuts.exec(text))) {
      const end = cuts.lastIndex;
      if (match[0][0] === '\n') {
        if (match[0].length === 1 && end - start < 450 &&
            !/^\s*(?:[-•*]|\d+[.)]\s|(?:theorem|proof|example|definition)\b)/i.test(text.slice(end, end + 36)) &&
            !math.test(text.slice(Math.max(start, end - 70), end))) continue;
      } else if (match[0] === '.' && end < text.length &&
        (/\b(?:e\.g|i\.e|dr|mr|mrs|ms|prof|vs|fig|eq|pp|ch|no|prop)\.$/i.test(text.slice(Math.max(start, end - 15), end)) ||
         (end - start <= 16 && /^\s*(?:theorem|proof|definition|lemma|example)\.$/i.test(text.slice(start, end))))) continue;
      else if (end - start <= 5 && /^\s*\d+\.$/.test(text.slice(start, end))) continue;
      add(end);
    }
    add(text.length);
    return pieces;
  }

  function baseScore(text, n, first) {
    const length = n >= 8 && n <= 42 ? 2.1 : n >= 5 && n <= 58 ? 1.45 : n >= 3 ? 0.55 : 0;
    return length + (first ? 0.36 : 0) + (definition.test(text) ? 1.65 : 0) +
      (premise.test(text) ? 0.54 : 0) + (consequence.test(text) ? 0.82 : 0) +
      (theorem.test(text) ? 1.35 : 0) + (cue.test(text) ? 1.14 : 0) +
      (math.test(text) ? 0.44 : 0) - (text.endsWith('?') ? 0.75 : 0) -
      (text.length > 360 ? 0.8 : 0) - (/^(?:https?:|www\.|copyright|references|isbn|page \d|\d+\s*$)/i.test(text) ? 3 : 0);
  }

  function prepare(pages) {
    if (last && last.pages.length === pages.length && pages.every((s, i) => s === last.pages[i])) return last;
    const d = {pages: pages.slice(), rows: [], byPage: [], df: new Map(), turn: 0};
    const seen = new Map();
    for (let p = 0; p < pages.length; p++) {
      const group = [];
      d.byPage.push(group);
      for (const text of sentences(pages[p])) {
        const {keys, n} = terms(text, false);
        if (!n && !keys.length && !math.test(text)) continue;
        const signature = text.toLowerCase().replace(/[.!?]+$/, '');
        const prior = seen.get(signature);
        const row = {text, p, keys, n, pos: d.rows.length, id: prior ? prior.id : d.rows.length,
          score: baseScore(text, n, group.length === 0)};
        group.push(row);
        d.rows.push(row);
        if (prior) {
          row.score -= 2.3;
          prior.repeated = true;
        } else {
          seen.set(signature, row);
          for (const key of keys) d.df.set(key, (d.df.get(key) || 0) + 1);
        }
      }
    }
    // A modest bonus for sentences that connect recurring topics. Penalties
    // keep repeated headers and footers from swamping document summaries.
    for (const r of d.rows) {
      let topical = 0;
      for (const k of r.keys) {
        const freq = d.df.get(k);
        if (freq > 1) topical += Math.min(1, Math.log2(freq) / 3) * (1 - freq / seen.size);
      }
      r.score += 1.1 * topical / Math.sqrt(Math.max(1, r.keys.length)) - (r.repeated ? 1.4 : 0);
    }
    last = d;
    return d;
  }

  // Balanced coverage: choose one salient excerpt per region of the book,
  // then fill gaps caused by duplicate text. Avoid assigning a whole summary
  // to the most verbose page just because it contains more sentences.
  function highlights(groups, count) {
    const buckets = groups.filter(g => g.length);
    if (!buckets.length || !count) return [];
    const all = buckets.flat();
    const total = Math.min(Math.max(0, Math.floor(count)), all.length);
    const primary = Math.min(total, buckets.length);
    const ids = new Set(), used = new Set(), chosen = [];
    function select(candidates) {
      let best = null, score = -Infinity;
      for (const r of candidates) {
        if (ids.has(r.id)) continue;
        let shared = 0;
        for (const k of r.keys) if (used.has(k)) shared++;
        const overlap = shared / Math.max(1, r.keys.length);
        const value = r.score - overlap * overlap * 2.6;
        if (value > score) { best = r; score = value; }
      }
      if (!best) return false;
      chosen.push(best);
      ids.add(best.id);
      for (const k of best.keys) used.add(k);
      return true;
    }
    for (let i = 0; i < primary; i++) {
      const a = Math.floor(i * buckets.length / primary);
      const b = Math.floor((i + 1) * buckets.length / primary);
      select(buckets.slice(a, b).flat());
    }
    const extra = total - primary;
    for (let i = 0; i < extra; i++) {
      select(all.slice(Math.floor(i * all.length / extra), Math.floor((i + 1) * all.length / extra)));
    }
    if (chosen.length < total) {
      const remaining = all.filter(r => !ids.has(r.id)).sort((a, b) => b.score - a.score);
      for (const r of remaining) {
        if (chosen.length >= total) break;
        if (!ids.has(r.id)) { chosen.push(r); ids.add(r.id); }
      }
    }
    return chosen.sort((a, b) => a.pos - b.pos);
  }

  function summary(pages, maxSentences = 6) {
    if (maxSentences < 1) return '';
    return highlights(prepare(pages).byPage, maxSentences).map(quoted).join('\n\n') || unavailable;
  }

  function intent(pages, index, question) {
    const q = clean(question);
    const pageRef = q.match(/\b(?:page|p\.)\s*#?(\d+)\b/i);
    const target = pageRef ? Number(pageRef[1]) - 1 : valid(pages, index);
    const local = !!pageRef || /\b(?:this|current|single|just this)\s+(?:page|passage|paragraph)\b/i.test(q);
    const overview = /\b(?:summari[zs]\w*|summary|recap|overview|takeaways?|big picture|main (?:points?|ideas?)|key (?:points?|ideas?)|whole (?:reading|book)|entire (?:reading|book)|all pages)\b/i.test(q);
    const {keys} = terms(q.replace(/\b(?:page|p\.)\s*#?\d+\b/ig, ''), true);
    return {
      q, p: target, keys, local, overview,
      proof: /\b(?:prove|proof|derive|derivation|why|reason|justify|step)\b/i.test(q),
      example: /\b(?:examples?|illustrat\w*|demonstrate)\b/i.test(q),
      theorem: /\b(?:theorem|lemma|corollary|assumptions?|hypotheses|conditions?|implies|claim)\b/i.test(q),
      definition: /\b(?:what (?:is|are|does)|mean\w*|defin\w*|who is|stands? for)\b/i.test(q)
    };
  }

  function relevance(d, request) {
    const {p, keys} = request;
    const candidates = request.local || !keys.length ? d.byPage[p] || [] : d.rows;
    const matches = [];
    const weights = new Map(keys.map(k => [k, Math.log(1 + (d.rows.length + 1) / (0.5 + (d.df.get(k) || 0)))]));
    for (const row of candidates) {
      let hits = 0, similarity = 0;
      for (const term of row.keys) {
        if (!weights.has(term)) continue;
        hits++;
        similarity += weights.get(term);
      }
      if (keys.length && !hits) continue;
      const role = (request.definition && definition.test(row.text) ? 2 : 0) +
        (request.proof && reasoning.test(row.text) ? 2.7 : 0) +
        (request.example && example.test(row.text) ? 3.4 : 0) +
        (request.theorem && (theorem.test(row.text) || premise.test(row.text)) ? 2.2 : 0);
      const score = similarity * 2.6 / (0.8 + 0.008 * row.n) + hits * 2.2 +
        (p === row.p ? 0.9 : 0) + row.score * 0.6 + role;
      matches.push({row, score});
    }
    matches.sort((a, b) => b.score - a.score);
    return matches.map(m => m.row);
  }

  // An LLM gets full pages whenever they fit. Otherwise reserve space for
  // directly relevant evidence and its neighbors, then cover the wider text.
  function context(pages, index, question, budget = 18000) {
    const limit = Math.max(0, Math.floor(budget));
    if (!limit) return '';
    const req = intent(pages, index, question);
    const here = req.p;
    if (here < 0 || here >= pages.length) return '';
    let size = 0;
    const input = [];
    for (let p = 0; p < pages.length && size <= limit; p++) {
      if (req.local && p !== here) continue;
      const text = clean(pages[p]);
      if (!text) continue;
      const block = cite(p) + '\n' + text;
      size += block.length + (input.length ? 2 : 0);
      input.push(block);
    }
    if (size <= limit) return input.join('\n\n');

    const d = prepare(pages);
    const groups = req.local ? [d.byPage[here]] : d.byPage;
    const matches = req.overview ? [] : relevance(d, req);
    const out = [], seen = new Set();
    let left = limit;
    function offer(r, clip = false) {
      if (!r || seen.has(r.id)) return;
      const prefix = cite(r.p) + ' ';
      const room = left - prefix.length - (out.length ? 2 : 0);
      if (room <= 0) return;
      let t = r.text;
      if (t.length > room) {
        if (!clip || room < 4) return;
        // For very small budgets keep the matching term inside the excerpt.
        const center = req.keys.map(k => t.toLowerCase().indexOf(k)).find(i => i >= 0) || 0;
        const a = boundary(t, Math.max(0, Math.min(t.length - room + 2, center - Math.floor(room / 3))));
        const b = boundary(t, a + room - 2);
        t = (a ? '…' : '') + t.slice(a, b) + (b < t.length ? '…' : '');
      }
      const item = prefix + t;
      left -= item.length + (out.length ? 2 : 0);
      out.push(item);
      seen.add(r.id);
    }

    if (!req.overview) {
      offer(matches[0], true);
      const local = d.byPage[here];
      if (left > 0 && local.length) {
        const focus = highlights([local], 1)[0];
        offer(focus, !out.length);
      }
      for (let i = 1; i < Math.min(6, matches.length); i++) offer(matches[i]);
      for (const r of local) {
        if (left < limit * 0.45) break;
        offer(r);
      }
      for (const r of matches) {
        if (left < limit * 0.2) break;
        offer(r);
        for (const n of [d.rows[r.pos - 1], d.rows[r.pos + 1]]) {
          if (n && n.p === r.p) offer(n);
        }
      }
    }
    if (left > 0) {
      // Sample at even intervals, including the end on long readings.
      const important = highlights(groups, Math.max(1, Math.floor(left / 165)));
      let a = 0, b = important.length - 1;
      while (a <= b && left > 0) {
        offer(important[a++], !out.length);
        if (a <= b) offer(important[b--]);
      }
    }
    if (left > 20) {
      for (const r of (req.local ? d.byPage[here] : d.rows)) {
        if (left < 20) break;
        offer(r);
      }
    }
    return out.join('\n\n');
  }

  function conditional(text) {
    // Restrict the split to unambiguous “if … then …” constructions.
    // Never infer the converse or drop a qualification in a trailing clause.
    if (/\b(?:only if|if and only if|unless|even if|as if)\b/i.test(text)) return null;
    const v = text.match(/^(?:(?:theorem|lemma|proposition|corollary|claim)(?:\s+[\d.]+)?[.:]?\s+)?if\s+(.+?)\s+then\s+(.+)$/i);
    if (!v || /\b(?:if|then)\b/i.test(v[1] + ' ' + v[2])) return null;
    return {condition: v[1].replace(/,$/, ''), claim: v[2]};
  }

  function answer(pages, index, question) {
    const req = intent(pages, index, question);
    if (req.p < 0 || req.p >= pages.length) return 'That page is outside this reading. Try a page from 1 to ' + pages.length + '.';
    const d = prepare(pages);
    if (!d.rows.length) return unavailable;
    if (req.overview) {
      if (req.local) return highlights([d.byPage[req.p]], 4).map(quoted).join('\n\n') || unavailable;
      return summary(pages);
    }
    const matches = relevance(d, req);
    if (!matches.length) {
      if (!req.keys.length) return unavailable;
      return 'I couldn’t find that in ' + (req.local ? 'this page' : 'the saved reading') + '. Try the exact wording or add the page that covers it.';
    }
    const r = matches[0];
    const sources = [r];
    const page = d.byPage[r.p];
    const related = page.filter(t => t.id !== r.id && Math.abs(t.pos - r.pos) <= 3);
    const role = req.example ? example : req.proof ? reasoning : req.theorem ? consequence : null;
    const supporting = role && related.find(t => role.test(t.text));
    const next = related.find(t => t.pos === r.pos + 1);
    const previous = related.find(t => t.pos === r.pos - 1);
    const relevantNext = next && (premise.test(r.text) || next.keys.some(k => r.keys.includes(k)) || consequence.test(next.text));
    const extra = supporting || ((consequence.test(r.text) || reasoning.test(r.text)) && previous) ||
      (relevantNext && next) ||
      (matches.find(t => t.id !== r.id && req.keys.length && t.keys.some(k => req.keys.includes(k))));
    if (extra) sources.push(extra);
    sources.sort((a, b) => a.pos - b.pos);

    const pair = conditional(r.text);
    if (pair && !req.example && !req.proof) {
      return 'What you must establish ' + cite(r.p) + '\n' + pair.condition +
        '\n\nWhat follows ' + cite(r.p) + '\n' + pair.claim +
        '\n\nCheck your reasoning. Can you verify the condition in your problem? Reversing the implication would need a separate argument.';
    }
    let out = sources.map(quoted).join('\n\n');
    const notation = new Set(sources.flatMap(t => t.keys).filter(k => symbols.has(k)));
    if (notation.size) {
      const focus = req.keys.filter(k => notation.has(k));
      const keys = focus.length ? focus : Array.from(notation).slice(0, 5);
      out += '\n\nCommon notation\n' + keys.map(k => k + ' means “' + symbols.get(k) + '”').join('\n');
    }
    if (req.proof && !sources.some(t => reasoning.test(t.text))) {
      out += '\n\nThese lines don’t supply a proof. Start by separating the assumptions from the statement you need to establish.';
    } else if (req.example && !sources.some(t => example.test(t.text))) {
      out += '\n\nI didn’t identify a worked example in these lines. Try a small case that satisfies every stated condition.';
    } else if (req.theorem || theorem.test(r.text)) {
      out += '\n\nTry this check. Which assumptions have to hold, and what exactly can you conclude when they do?';
    }
    return out;
  }

  function quiz(pages, index) {
    const d = prepare(pages), p = valid(pages, index);
    const rows = d.byPage[p] || [];
    const choices = highlights([rows], Math.min(4, new Set(rows.map(r => r.id)).size));
    if (!choices.length) return {question: 'Can you add readable text to this page?', answer: unavailable};
    const r = choices[d.turn++ % choices.length];
    const pair = conditional(r.text);
    if (pair) return {question: 'Suppose ' + pair.condition + '. What follows?', answer: pair.claim + ' ' + cite(p)};
    let best = null;
    const candidates = r.text.match(word) || [];
    for (const token of candidates) {
      const k = stem(token);
      if (k.length < 3 || k.length > 40 || stop.has(k) || stop.has(token.toLowerCase()) || generic.has(k) || requests.has(k)) continue;
      const value = Math.min(k.length, 11) + Math.log2((d.df.get(k) || 0) + 1) - (/ing$|ly$/i.test(k) ? 2 : 0);
      if (!best || value > best.value) best = {token, k, value};
    }
    if (!best || candidates.length < 3) {
      return {question: 'What does the passage on page ' + (p + 1) + ' say?', answer: quoted(r)};
    }
    const masked = r.text.replace(word, t => stem(t) === best.k ? '____' : t);
    return {question: 'Fill in the blank.\n\n' + masked, answer: best.token + '\n\n' + quoted(r)};
  }

  // Answer only a complete two-integer question. Never evaluate code or run
  // calculations on a reading, a selected passage or an imported table cell.
  function arithmetic(question) {
    if (typeof question !== 'string' || question.length > 100 || typeof BigInt !== 'function') return null;
    const match = /^(?:(?:what is|what's|compute|calculate|evaluate)\s+)?([+-]?\d{1,18})\s*([+*/×÷-]|plus|minus|times|divided by|multiplied by)\s*([+-]?\d{1,18})\s*[?.]?$/i.exec(
      question.trim().replace(/−/g, '-')
    );
    if (!match) return null;
    const a = BigInt(match[1]), b = BigInt(match[3]);
    const group = x => x < 0n ? '(' + x + ')' : String(x);
    const x = group(a), y = group(b);
    switch (match[2].toLowerCase()) {
      case '+': case 'plus':
        return x+' + '+y+' = '+(a+b)+'. Check by subtracting '+y+' from '+(a+b)+' to get '+a+'.';
      case '-': case 'minus':
        return x+' − '+y+' = '+(a-b)+'. Check by adding '+y+' to '+(a-b)+' to get '+a+'.';
      case '*': case '×': case 'times': case 'multiplied by':
        return x+' × '+y+' = '+(a*b)+'. '+(b === 0n ? 'Any integer times zero is zero.' :
          'Check by dividing '+(a*b)+' by '+y+' to get '+a+'.');
      case '/': case '÷': case 'divided by': {
        if (b === 0n) return 'Division by zero is undefined. '+(a === 0n ?
          'Every number times zero equals zero, so there is no unique quotient.' :
          'No number times zero equals '+a+'.');
        let n = a < 0n ? -a : a, d = b < 0n ? -b : b;
        while (d) [n,d] = [d,n%d];
        const factor = b < 0n ? -n : n;
        const value = b === factor ? String(a/factor) : (a/factor)+'/'+(b/factor);
        return x+' ÷ '+y+' = '+value+'. Check by multiplying '+value+' by '+y+' to get '+a+'.';
      }
    }
    return null;
  }

  const api = Object.freeze({split, summary, context, answer, quiz, arithmetic, clear: () => { last = null; }});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Engine = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
