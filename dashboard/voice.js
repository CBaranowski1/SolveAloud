// Speech stays on the computer. Never leave voice selection to a browser
// default that might send text or audio to an online service.
(() => {
  'use strict';
  const synth = window.speechSynthesis;
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const canListen = !!Recognition?.available && 'processLocally' in Recognition.prototype;
  const rates = [0.75, 1, 1.15, 1.25, 1.5];
  const storageKey = 'solvealoud.voice';
  let selected = '', rate = 1, active = null, loading;
  try {
    const prefs = JSON.parse(localStorage.getItem(storageKey));
    if (typeof prefs?.selected === 'string') selected = prefs.selected;
    if (rates.includes(prefs?.rate)) rate = prefs.rate;
  } catch { /* Preferences are optional in private browsing. */ }

  function save() {
    try { localStorage.setItem(storageKey, JSON.stringify({selected, rate})); } catch {}
  }
  function voices() {
    try { return synth.getVoices().filter(v => v.localService === true); }
    catch { return []; }
  }
  function notify(message) { window.SolveAloudToast?.(message); }
  function changed() { window.dispatchEvent(new Event('solvealoudvoicechange')); }
  function finish(job, error) {
    if (job !== active) return;
    active = null;
    changed();
    if (error) notify(error);
  }
  function stop() {
    const job = active;
    if (!job) return;
    active = null;
    if (job.mic) {
      try { job.mic.abort(); } catch { /* May still be checking the language pack. */ }
    }
    if (job.utterance) synth.cancel();
    if (job.bundled) window.Fallback?.stop();
    changed();
  }

  // The APK bundles the English voice, its worker and Web Audio playback.
  async function bundled(job, text) {
    if (active !== job || job.bundled) return;
    job.bundled = true;
    try {
      if (!window.Fallback) {
        if (!loading) loading = new Promise((resolve, reject) => {
          const script = document.createElement('script');
          script.src = '/fallback.js';
          script.onload = resolve;
          script.onerror = reject;
          document.head.append(script);
        });
        await loading;
      }
      if (job === active) {
        window.Fallback.speak(text, job.rate, () => finish(job), msg => finish(job, msg));
      }
    } catch {
      loading = null;
      finish(job, 'The bundled voice could not start. Check your audio output.');
    }
  }
  function speak(input) {
    stop();
    const text = String(input || '').replace(/\s+/g, ' ').trim();
    if (!text) return notify('Select some text to read aloud.');
    const local = voices();
    const voice = selected ? local.find(v => 'os:' + v.voiceURI === selected) :
      local.find(v => v.default) || local.find(v => /^en(-|$)/i.test(v.lang)) || local[0];
    const job = active = {rate};
    changed();
    if (!voice || !window.SpeechSynthesisUtterance) return bundled(job, text);
    // Short phrases reduce interruptions on engines with utterance limits.
    function next(start) {
      if (active !== job || job.bundled) return;
      if (start >= text.length) return finish(job);
      let end = Math.min(start + 150, text.length);
      if (end < text.length) {
        const space = text.lastIndexOf(' ', end);
        if (space > start) end = space;
        for (let i = end; i > start + 40; --i) {
          if (text[i] === ' ' && /[.!?]/.test(text[i - 1])) { end = i; break; }
        }
        if (/[\uD800-\uDBFF]/.test(text[end - 1])) --end;
      }
      try {
        const part = job.utterance = new SpeechSynthesisUtterance(text.slice(start, end));
        part.voice = voice;
        part.lang = voice.lang;
        part.rate = job.rate;
        part.onend = () => { if (part === job.utterance) next(end + (text[end] === ' ' ? 1 : 0)); };
        part.onerror = event => {
          if (part !== job.utterance || active !== job) return;
          if (['canceled', 'interrupted', 'not-allowed'].includes(event.error)) finish(job);
          else bundled(job, text.slice(start));
        };
        synth.speak(part);
      } catch { bundled(job, text.slice(start)); }
    }
    next(0);
  }

  async function listen(onTranscript) {
    stop();
    const unavailable = 'Local dictation is unavailable. Type your question or use system dictation.';
    if (!canListen) return notify(unavailable);
    const job = active = {listening:true};
    changed();
    try {
      const lang = navigator.language || 'en-US';
      const state = await Recognition.available({langs:[lang], processLocally:true});
      if (active !== job) return;
      if (state !== 'available') return finish(job, unavailable);
      const mic = job.mic = new Recognition();
      mic.lang = lang;
      mic.processLocally = true;
      if (mic.processLocally !== true) return finish(job, unavailable);
      mic.onresult = event => {
        if (active !== job) return;
        const text = event.results[0][0].transcript.trim();
        stop();
        if (text) onTranscript(text);
      };
      mic.onerror = event => finish(job, event.error === 'not-allowed' ?
        'Allow microphone access to dictate a question.' : 'Could not hear a question. Try again or type it.');
      mic.onend = () => finish(job);
      mic.start();
    } catch { finish(job, unavailable); }
  }

  function mount(container) {
    container.innerHTML = `
      <div class="voice-fields">
        <label><span>Reading voice</span><select></select></label>
        <label><span>Speed</span><select></select></label>
      </div>
      <div class="voice-actions">
        <button type="button">Test voice</button><button type="button">Stop</button>
      </div>
      <p class="voice-note">Audio follows your system output. Select your glasses in sound settings.
      Only local voices are listed. The bundled English voice also works offline.</p>`;
    const [voice, speed] = container.querySelectorAll('select');
    const [test, cancel] = container.querySelectorAll('button');
    function refresh() {
      voice.replaceChildren(new Option('Automatic · local only', ''), new Option('SolveAloud · English (US)', 'bundled'));
      for (const v of voices()) voice.add(new Option(v.name + ' · ' + v.lang, 'os:' + v.voiceURI));
      voice.value = selected;
      if (voice.selectedIndex < 0) voice.value = 'bundled';
    }
    refresh();
    synth?.addEventListener('voiceschanged', refresh);
    for (const n of rates) speed.add(new Option(n + '×', String(n)));
    speed.value = String(rate);
    voice.onchange = () => { stop(); selected = voice.value; save(); };
    speed.onchange = () => { stop(); rate = Number(speed.value); save(); };
    test.onclick = () => speak('Welcome to SolveAloud. I can read your notes and explain a new idea.');
    cancel.onclick = stop;
    return () => { synth?.removeEventListener('voiceschanged', refresh); stop(); };
  }

  window.addEventListener('pagehide', stop);
  window.SolveAloudVoice = Object.freeze({
    mount, speak, stop, listen, canListen,
    get speaking() { return !!active && !active.listening; },
    get listening() { return !!active?.listening; },
  });
})();
