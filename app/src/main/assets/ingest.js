/* Local TXT, Markdown, CSV, TSV, PDF and scan import. Load large decoders only on demand. */
(() => {
  'use strict';
  const vendor = new URL('./vendor/', document.currentScript?.src || document.baseURI);
  const asset = path => new URL(path, vendor).href;
  const MI = 1024 * 1024, MAX_CHARS = 2000000, MAX_PDF_PAGES = 600, MAX_SCANS = 60;
  const noop = () => {};
  const abort = () => new DOMException('Import cancelled.', 'AbortError');
  const check = signal => { if (signal?.aborted) throw abort(); };
  const tooMuchText = () => new Error('Split this reading into files with up to 2 million characters each.');
  const report = (fn, signal, text) => { check(signal); fn(text); check(signal); };

  // Race long-running decoders against cancellation and clean up their event
  // listeners, including when an initialized worker is reused across many pages.
  function wait(work, signal, seconds = 0, message) {
    let timer;
    let cancel;
    const guard = new Promise((resolve, reject) => {
      cancel = () => reject(abort());
      if (signal?.aborted) cancel();
      else signal?.addEventListener('abort', cancel, {once: true});
      if (seconds) timer = setTimeout(() => reject(new Error(message)), seconds * 1000);
    });
    return Promise.race([work, guard]).finally(() => {
      clearTimeout(timer);
      signal?.removeEventListener('abort', cancel);
    });
  }

  let scriptLoad, worker, scanJob, idle;
  function loadOCR() {
    if (window.Tesseract) return Promise.resolve(window.Tesseract);
    if (!scriptLoad) {
      scriptLoad = new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = asset('ocr/tesseract.min.js');
        script.onload = () => window.Tesseract ? resolve(window.Tesseract) : script.onerror();
        script.onerror = () => {
          script.remove();
          scriptLoad = null;
          reject(new Error('The built-in scanner could not load. Reopen SolveAloud or paste the text.'));
        };
        document.head.appendChild(script);
      });
    }
    return scriptLoad;
  }

  function releaseOCR() {
    clearTimeout(idle);
    const previous = worker;
    worker = null;
    if (previous) previous.terminate().catch(noop);
  }

  async function startOCR(job, signal) {
    if (worker) return worker;
    report(job.notify, signal, 'Starting the English scanner…');
    const t = await wait(loadOCR(), signal, 20, 'The scanner did not start. Reopen SolveAloud and try again.');
    check(signal);
    const options = {
      corePath: asset('ocr/'), workerPath: asset('ocr/worker.min.js'),
      langPath: asset('ocr/'), workerBlobURL: false, cacheMethod: 'none', gzip: true,
      errorHandler: () => scanJob?.fail(new Error('The scanner could not read this image. Try a smaller crop.')),
      logger: data => {
        if (data.status !== 'recognizing text' || !scanJob || scanJob.signal?.aborted) return;
        const pct = Math.min(100, Math.max(0, Math.floor(data.progress * 100)));
        if (Number.isFinite(pct) && pct > scanJob.pct) {
          scanJob.pct = pct;
          scanJob.notify('Reading text · ' + pct + '%');
        }
      }
    };
    // createWorker resolves only once initialization finishes. A cancelled
    // startup must not install its worker over a newer scan.
    const starting = t.createWorker('eng', t.OEM.LSTM_ONLY, options).then(w => {
      if (scanJob !== job || signal?.aborted) { w.terminate().catch(noop); throw abort(); }
      worker = w;
      return w;
    });
    return wait(Promise.race([starting, job.failed]), signal, 45,
      'The scanner took too long to start. Reopen SolveAloud and try again.');
  }

  function fit(width, height, maxSide, maxPixels, maxScale = 1) {
    if (!(width > 0 && height > 0 && Number.isFinite(width * height))) {
      throw new Error('This page has no visible area. Choose another page.');
    }
    return Math.min(maxScale, maxSide / Math.max(width, height), Math.sqrt(maxPixels / (width * height)));
  }

  async function ocr(canvas, progress = noop, signal) {
    check(signal);
    if (scanJob) throw new Error('A scan is in progress. Stop it before starting another.');
    const scale = fit(canvas?.width, canvas?.height, 2400, 3800000);
    const job = {notify: progress || noop, signal, pct: -1};
    job.failed = new Promise((_, reject) => { job.fail = reject; });
    scanJob = job;
    clearTimeout(idle);
    let temp;
    try {
      const w = await startOCR(job, signal);
      check(signal);
      if (scale < 1) {
        temp = document.createElement('canvas');
        temp.width = Math.max(1, Math.round(canvas.width * scale));
        temp.height = Math.max(1, Math.round(canvas.height * scale));
        const ctx = temp.getContext('2d');
        ctx.imageSmoothingQuality = 'high';
        ctx.drawImage(canvas, 0, 0, temp.width, temp.height);
      }
      report(job.notify, signal, 'Recognizing English text…');
      // Encode outside Tesseract so cancellation during canvas.toBlob cannot
      // schedule a message to a worker we have already terminated.
      const png = await wait(new Promise(resolve => (temp || canvas).toBlob(resolve, 'image/png')),
        signal, 15, 'The scanner could not prepare this image. Try a smaller crop.');
      if (!png) throw new Error('The scanner could not prepare this image. Try a smaller crop.');
      const bytes = new Uint8Array(await wait(png.arrayBuffer(), signal));
      check(signal);
      const result = await wait(Promise.race([w.recognize(bytes), job.failed]), signal, 90,
        'Text recognition took too long. Try a smaller crop or a clearer image.');
      check(signal);
      const data = result.data;
      return {
        text: String(data.text || '').replace(/\r\n?/g, '\n').trim(),
        confidence: Math.min(100, Math.max(0, Number(data.confidence) || 0))
      };
    } catch (e) {
      releaseOCR(); // Terminates running recognition, not just the UI progress.
      check(signal);
      if (e instanceof Error && /scanner|recognition/i.test(e.message)) throw e;
      throw new Error('Could not read this scan. Retake the page with clear, level English text.');
    } finally {
      if (temp) temp.width = 0;
      scanJob = null;
      if (worker) idle = setTimeout(releaseOCR, 45000);
    }
  }

  function checkLength(n) { if (n > MAX_CHARS) throw tooMuchText(); }

  function decodeText(bytes) {
    const utf16 = bytes[0] === 0xff && bytes[1] === 0xfe ? 'utf-16le' :
      bytes[0] === 0xfe && bytes[1] === 0xff ? 'utf-16be' : null;
    let text;
    try { text = new TextDecoder(utf16 || 'utf-8', {fatal: true}).decode(bytes); }
    catch { throw new Error('Save the file as UTF-8 text and try again.'); }
    checkLength(text.length);
    if (!text.trim()) throw new Error('This file is empty. Choose a file that contains text.');
    if (text.includes('\0')) throw new Error('The file contains binary data. Choose a PDF, TXT, Markdown, CSV or TSV file.');
    return text;
  }

  // Quote every cell as a JSON string. This retains empty columns, leading
  // zeros, delimiters, multiline cells and literal formulas without evaluation.
  // The reader displays fenced text verbatim. Cells cannot close the fence.
  async function dataset(text, source, notify, signal) {
    const sep = source === 'TSV' ? '\t' : ',';
    const fence = '```', end = '\n' + fence;
    const pages = [];
    let header = '', page = '', width = 0, total = 0, record = 0;
    let row = [], start = 0, quoted = false, closed = false, i = 0, checkpoint = 0;
    const malformed = () => new Error('Check the quotation marks in ' + source + ' record ' + (record + 1) + '.');
    function finishCell() {
      if (row.length >= 256) throw new Error('Split the table into groups of up to 256 columns.');
      row.push(closed ? text.slice(start + 1, i - 1).replace(/""/g, '"') : text.slice(start, i));
      closed = false;
    }
    function finishPage() {
      if (pages.length >= 4000) throw new Error('Split this table into smaller files.');
      total += page.length + end.length;
      checkLength(total);
      pages.push(page + end);
    }
    function finishRow() {
      finishCell();
      const values = JSON.stringify(row).replace(/`/g, '\\u0060');
      if (!record) {
        width = row.length;
        header = fence + 'text\nColumns ' + values;
        page = header;
      } else {
        if (row.length !== width) {
          throw new Error(source + ' record ' + (record + 1) + ' has ' + row.length +
            ' columns. The header has ' + width + '. Check the delimiter and quotation marks.');
        }
        const line = '\nRow ' + record + ' ' + values;
        if (page !== header && page.length + line.length + end.length > 1800) {
          finishPage();
          page = header;
        }
        page += line;
      }
      if (page.length + end.length > 16000) {
        throw new Error('Shorten the column names or split long rows. Each row with headers must fit in 16,000 characters.');
      }
      row = [];
      record++;
    }
    while (i < text.length) {
      if (i >= checkpoint) {
        if (i) await new Promise(resolve => setTimeout(resolve, 0));
        report(notify, signal, 'Reading ' + source + ' · ' + Math.floor(i * 100 / text.length) + '%');
        checkpoint = i + 65536;
      }
      const c = text[i];
      if (quoted) {
        if (c === '"') {
          if (text[i + 1] === '"') i++;
          else { quoted = false; closed = true; }
        }
      } else if (c === sep) {
        finishCell();
        start = i + 1;
      } else if (c === '\r' || c === '\n') {
        if (row.length || i > start) finishRow(); // Ignore truly empty lines.
        if (c === '\r' && text[i + 1] === '\n') i++;
        start = i + 1;
      } else if (closed) throw malformed();
      else if (c === '"') {
        if (i !== start) throw malformed();
        quoted = true;
      }
      i++;
      if (i - start > 16000) throw new Error('Split cells longer than 16,000 characters.');
    }
    if (quoted) throw malformed();
    if (row.length || i > start) finishRow();
    finishPage();
    report(notify, signal, 'Read ' + (record - 1) + ' data rows and ' + width + ' columns.');
    return {pages, source, warnings: record === 1 ? ['The table contains a header only.'] : []};
  }

  function plain(text) {
    const pages = [];
    if (window.Engine?.split) return {pages: window.Engine.split(text), warnings: []};
    for (let i = 0; i < text.length;) {
      let end = Math.min(text.length, i + 1800);
      if (end < text.length) {
        const space = text.lastIndexOf(' ', end - 1);
        if (space > i + 1200) end = space + 1;
        if (/[\uDC00-\uDFFF]/.test(text[end])) end--;
      }
      pages.push(text.slice(i, end));
      i = end;
    }
    return {pages, warnings: []};
  }

  function pageText(items, remaining) {
    let text = '', prev;
    for (const item of items) {
      if (typeof item.str !== 'string') continue;
      const s = item.str;
      // PDF.js often emits individual glyphs. Insert whitespace only where
      // the layout shows a gap so decimal points and formulae stay intact.
      if (prev && s && !/\s$/.test(text) && !/^\s/.test(s)) {
        const x = item.transform[4], y = item.transform[5];
        const size = Math.max(1, Math.min(prev.height, item.height));
        if (Math.abs(prev.transform[5] - y) > size * 0.85) text += '\n';
        else if (x - (prev.transform[4] + prev.width) > size * 0.15) text += ' ';
      }
      text += s;
      if (item.hasEOL) text += '\n';
      if (s) prev = item;
      if (text.length > remaining) throw tooMuchText();
    }
    return text.replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
  }

  async function scanPage(page, pdf, progress, signal) {
    const base = page.getViewport({scale: 1});
    const viewport = page.getViewport({scale: fit(base.width, base.height, 2220, 3300000, 3.6)});
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.floor(viewport.width));
    canvas.height = Math.max(1, Math.floor(viewport.height));
    const ctx = canvas.getContext('2d', {alpha: false});
    try {
      const rendering = page.render({
        canvasContext: ctx, viewport, background: '#ffffff',
        annotationMode: pdf.AnnotationMode.DISABLE
      });
      try {
        await wait(rendering.promise, signal, 50, 'This PDF page is too complex to render. Try a smaller file.');
      } catch (e) { rendering.cancel(); throw e; }
      return await ocr(canvas, progress, signal);
    } finally {
      canvas.width = 0;
    }
  }

  function pagesLabel(numbers) {
    if (numbers.length === 1) return 'page ' + numbers[0];
    return 'pages ' + numbers.slice(0, 10).join(', ') + (numbers.length > 10 ? ' and ' + (numbers.length - 10) + ' more' : '');
  }

  async function pdfRead(data, progress, signal) {
    report(progress, signal, 'Opening PDF…');
    const pdf = await wait(import(asset('pdf.min.mjs')), signal);
    pdf.GlobalWorkerOptions.workerSrc = asset('pdf.worker.min.mjs');
    const task = pdf.getDocument({
      data, isEvalSupported: false, useWorkerFetch: false, useSystemFonts: false,
      standardFontDataUrl: asset('standard_fonts/'), maxImageSize: 20000000,
      canvasMaxAreaInBytes: 32000000, enableXfa: false, verbosity: pdf.VerbosityLevel.ERRORS
    });
    const pages = [], warnings = [], scans = [], scanned = [], uncertain = [], empty = [];
    let total = 0;
    try {
      const doc = await wait(task.promise, signal, 60, 'This PDF took too long to open. Try a smaller file.');
      const count = doc.numPages;
      if (count > MAX_PDF_PAGES) throw new Error('Split this PDF into files of up to 600 pages each.');
      // Read embedded text first. A sparse page may contain only a page
      // number above a full-page scan. Check its drawing operators as well.
      const imageOps = new Set([pdf.OPS.paintImageXObject, pdf.OPS.paintInlineImageXObject,
        pdf.OPS.paintImageMaskXObject, pdf.OPS.paintImageXObjectRepeat, pdf.OPS.paintInlineImageXObjectGroup,
        pdf.OPS.paintImageMaskXObjectRepeat, pdf.OPS.paintImageMaskXObjectGroup]);
      for (let n = 1; n <= count; n++) {
        report(progress, signal, 'Reading page ' + n + ' of ' + count + '…');
        const page = await wait(doc.getPage(n), signal);
        try {
          const content = await wait(page.getTextContent(), signal, 40,
            'Page ' + n + ' took too long to read. Try a smaller PDF.');
          const text = pageText(content.items, MAX_CHARS - total);
          pages.push(text);
          total += text.length;
          const broken = /[\uFFFD\uE000-\uF8FF]{3}/.test(text);
          if (broken || text.replace(/\s/g, '').length < 35) {
            const ops = await wait(page.getOperatorList({annotationMode: pdf.AnnotationMode.DISABLE}), signal,
              40, 'Page ' + n + ' took too long to inspect. Try a smaller PDF.');
            if (broken || ops.fnArray.some(op => imageOps.has(op)) ||
                (!text && ops.fnArray.includes(pdf.OPS.constructPath))) scans.push(n);
            if (scans.length > MAX_SCANS) throw new Error('Split this PDF into files with up to 60 scanned pages each.');
          }
        } finally { page.cleanup(); }
      }
      for (let i = 0; i < scans.length; i++) {
        const n = scans[i];
        const prefix = 'Scanning page ' + n + ' (' + (i + 1) + ' of ' + scans.length + ')';
        report(progress, signal, prefix + '…');
        const page = await wait(doc.getPage(n), signal);
        try {
          const result = await scanPage(page, pdf, s => progress(prefix + ' · ' + s), signal);
          const original = pages[n - 1];
          if (result.text && (!original || result.text.length > original.length || /\uFFFD/.test(original))) {
            total += result.text.length - original.length;
            checkLength(total);
            pages[n - 1] = result.text;
            scanned.push(n);
            if (result.confidence < 70) uncertain.push(n);
          } else if (original && !result.text) uncertain.push(n);
        } finally { page.cleanup(); }
      }
      check(signal);
      // Leave empty page slots in place so citations always refer to PDF page order.
      pages.forEach((text, i) => { if (!text) empty.push(i + 1); });
      if (empty.length === pages.length) throw new Error('No readable text was found in this PDF. Try a clearer scan or paste the text.');
      if (scanned.length) warnings.push('Check the English scan on ' + pagesLabel(scanned) + ', especially equations and tables.');
      if (uncertain.length) warnings.push('Some words may be incorrect on ' + pagesLabel(uncertain) + '.');
      if (empty.length) warnings.push('No text was detected on ' + pagesLabel(empty) + '.');
      return {pages, warnings};
    } catch (error) {
      check(signal);
      if (error?.name === 'PasswordException') throw new Error('This PDF needs a password. Choose an unlocked copy.');
      if (error?.name === 'InvalidPDFException') throw new Error('This PDF is damaged or incomplete. Try another copy.');
      throw error;
    } finally {
      await task.destroy().catch(noop);
    }
  }

  async function read(file, progress = noop, signal) {
    check(signal);
    if (!file || typeof file.arrayBuffer !== 'function') throw new Error('Choose a PDF, TXT, Markdown, CSV or TSV file.');
    if (!file.size) throw new Error('This file is empty.');
    if (file.size > 40 * MI) throw new Error('Choose a PDF smaller than 40 MB or split it into smaller files.');
    const name = String(file.name || '');
    const mime = String(file.type || '').split(';')[0].trim().toLowerCase();
    const table = /\.tsv$/i.test(name) ? 'TSV' : /\.csv$/i.test(name) ? 'CSV' :
      mime === 'text/tab-separated-values' ? 'TSV' : ['text/csv','application/csv'].includes(mime) ? 'CSV' : '';
    const textFile = table || /\.(txt|md|markdown)$/i.test(name) || /^text\/(plain|markdown|x-markdown)$/.test(mime);
    const pdfFile = /\.pdf$/i.test(name) || file.type === 'application/pdf';
    if (textFile && !pdfFile && file.size > 8 * MI) throw tooMuchText();
    const notify = progress || noop;
    report(notify, signal, 'Reading file…');
    const bytes = new Uint8Array(await wait(file.arrayBuffer(), signal));
    check(signal);
    if (table && !pdfFile) return dataset(decodeText(bytes), table, notify, signal);
    const magic = new TextDecoder().decode(bytes.subarray(0, 1024)).includes('%PDF-');
    if (magic || pdfFile) return pdfRead(bytes, notify, signal);
    if (!textFile) throw new Error('Choose a PDF, TXT, Markdown, CSV or TSV file. Use the scanner for images.');
    return plain(decodeText(bytes));
  }

  window.Ingest = Object.freeze({read, ocr});
})();
