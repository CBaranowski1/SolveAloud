/*! SolveAloud offline voice. Bundles meSpeak 1.9.6 © Norbert Landsteiner 2011–2014, its CommonJS wrapper by Mikola Lysenko and eSpeak. GNU GPL. Sources and notices in speech-source/. */
if (typeof window === 'undefined') {
  // Generate a single utterance per message. The reader queues just one ahead.
  try {
    const speech = require('./mespeak/src/index.js');
    speech.loadConfig(require('./mespeak/src/mespeak_config.json'));
    speech.loadVoice(require('./mespeak/voices/en/en-us.json'));
    self.onmessage = event => {
      const { serial, phrase, speed } = event.data;
      try {
        // Prefix a space so a leading dash in a book is never a command option.
        const wav = speech.speak(' ' + phrase, { speed, amplitude: 92, rawdata: true });
        if (!wav || wav.byteLength <= 44) throw new Error();
        self.postMessage({ serial, wav }, [wav]);
      } catch {
        self.postMessage({ serial, error: 'The offline voice could not read this passage.' });
      }
    };
  } catch {
    self.postMessage({ error: 'The offline voice could not load.' });
  }
} else {
  const url = document.currentScript.src;
  let audio, worker, serial = 0, active = null, idleTimer, submitted = 0;
  function dispose() {
    clearTimeout(idleTimer);
    if (worker) worker.terminate();
    worker = null;
    if (audio && audio.state !== 'closed') audio.close().catch(() => {});
    audio = null;
  }
  function releaseSoon() {
    clearTimeout(idleTimer);
    idleTimer = setTimeout(dispose, 30000);
  }
  function stop() {
    const job = active;
    active = null;
    if (job?.source) {
      job.source.onended = null;
      try { job.source.stop(); } catch { /* already ended */ }
      job.source.disconnect();
    }
    releaseSoon();
  }
  function fail(job, detail) {
    if (!job || active !== job) return;
    stop();
    dispose();
    if (typeof job.onError === 'function') job.onError(detail);
  }
  // Break at sentence boundaries, with a word or token fallback for long equations.
  function* chunks(text) {
    text = String(text || '').replace(/[\x00-\x1F\x7F\s]+/g, ' ').trim();
    for (let start = 0; start < text.length;) {
      const end = Math.min(start + 175, text.length);
      let cut = end;
      if (end < text.length) {
        let split = text.lastIndexOf(' ', end);
        if (split <= start) split = end;
        cut = split;
        for (let i = split; i > start + 52; i--) {
          if (text[i] === ' ' && /[.!?]/.test(text[i - 1])) { cut = i; break; }
        }
        if (/[\uD800-\uDBFF]/.test(text[cut - 1])) cut--;
      }
      const phrase = text.slice(start, cut).trim();
      if (phrase) yield phrase;
      start = cut;
      while (text[start] === ' ') start++;
    }
  }
  function next(job) {
    if (job !== active) return;
    const part = job.parts.next();
    if (part.done) {
      job.done = true;
      play(job);
      return;
    }
    // The legacy eSpeak virtual file system can corrupt its dictionary after
    // about 80 calls. Rebuild it early while the previous chunk plays.
    if (!worker || submitted >= 40) {
      if (worker) worker.terminate();
      const fresh = worker = new Worker(url);
      submitted = 0;
      fresh.onmessage = event => { if (worker === fresh) receive(event); };
      fresh.onerror = fresh.onmessageerror = () => {
        if (worker === fresh) fail(active, 'The offline voice could not start.');
      };
    }
    submitted++;
    worker.postMessage({ serial: job.serial, phrase: part.value, speed: job.speed });
  }
  function play(job) {
    if (active !== job || job.source) return;
    if (!job.buffer) {
      if (job.done) {
        active = null;
        releaseSoon();
        if (typeof job.onEnd === 'function') job.onEnd();
      }
      return;
    }
    const source = audio.createBufferSource();
    source.buffer = job.buffer;
    job.buffer = null;
    job.source = source;
    source.connect(audio.destination);
    source.onended = () => {
      source.disconnect();
      if (active !== job) return;
      job.source = null;
      try { play(job); } catch { fail(job, 'Audio playback failed. Try again.'); }
    };
    source.start();
    next(job);
  }
  async function receive({ data }) {
    const job = active;
    if (!job || (data.serial != null && data.serial !== job.serial)) return;
    if (data.error) return fail(job, data.error);
    try {
      job.buffer = await audio.decodeAudioData(data.wav);
      play(job);
    } catch { fail(job, 'Audio playback failed. Try again.'); }
  }
  function speak(text, rate, onEnd, onError) {
    stop();
    clearTimeout(idleTimer);
    const speed = Math.round(164 * Math.max(0.75, Math.min(1.5, Number(rate) || 1)));
    const job = active = { serial: ++serial, speed, parts: chunks(text), onEnd, onError };
    try {
      if (!audio || audio.state === 'closed') audio = new AudioContext();
      const wake = setTimeout(() => fail(job, 'Tap Read again to enable audio.'), 4000);
      audio.resume().then(() => {
        clearTimeout(wake);
        next(job);
      }).catch(() => {
        clearTimeout(wake);
        fail(job, 'Tap Read again to enable audio.');
      });
    } catch { fail(job, 'The offline voice is unavailable.'); }
  }
  window.addEventListener('pagehide', () => { stop(); dispose(); });
  window.Fallback = Object.freeze({ speak, stop });
}
