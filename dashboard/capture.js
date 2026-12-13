/* Local desktop capture. Image bytes stay in this draft until the user opts in. */
(() => {
  'use strict';

  const MAX_CHARS = 2_000_000, MAX_PAGES = 4000, MAX_ATTACHMENT = 1_500_000;
  const JPEG = 'data:image/jpeg;base64,';
  const corners = [{x: 0, y: 0}, {x: 1, y: 0}, {x: 1, y: 1}, {x: 0, y: 1}];
  const paths = {
    scan: 'M3 8V4h5 M16 4h5v4 M21 16v4h-5 M8 20H3v-4 M6 12h12 M8 8h8 M8 16h6',
    close: 'M6 6l12 12 M6 18L18 6',
    camera: 'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
    file: 'M12 16V3 M7 8l5-5 5 5 M4 14v6h16v-6',
    zoom: 'M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0 M6 10h8 M10 6v8',
    rotate: 'M20 4v6h-6 M20 10a8 8 0 1 0 0 5',
    left: 'M15 6l-6 6 6 6', right: 'M9 6l6 6-6 6', add: 'M5 12h14 M12 5v14',
    page: 'M4 3h10l6 6v12H4z M14 3v6h6 M8 13h8 M8 17h5',
    bin: 'M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7',
  };
  const icon = key => '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="' + paths[key] + '"/></svg>';

  function picture(source, width, height, rotate = false) {
    if (Math.min(width, height) < 2) throw new Error('Choose an image with a visible page.');
    const scale = Math.min(1, 2400 / Math.max(width, height), Math.sqrt(3800000 / (width * height)));
    const canvas = document.createElement('canvas');
    const w = Math.max(2, Math.round(width * scale)), h = Math.max(2, Math.round(height * scale));
    canvas.width = rotate ? h : w;
    canvas.height = rotate ? w : h;
    const ctx = canvas.getContext('2d', {alpha: false, willReadFrequently: true});
    ctx.fillStyle = 'white';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingQuality = 'high';
    if (rotate) { ctx.translate(h, 0); ctx.rotate(Math.PI / 2); }
    ctx.drawImage(source, 0, 0, w, h);
    return canvas;
  }

  async function decode(blob) {
    if (blob.size > 20 * 1024 * 1024) throw new Error('Choose a photo smaller than 20 MB.');
    // Never load a URL supplied by an adapter or file. Decode a still raster image only.
    const head = new Uint8Array(await blob.slice(0, 12).arrayBuffer());
    const starts = (...bytes) => bytes.every((n, i) => head[i] === n);
    const webp = String.fromCharCode(...head.slice(8)) === 'WEBP';
    if (!starts(255, 216, 255) && !starts(137, 80, 78, 71, 13, 10, 26, 10)
      && !(webp && starts(82, 73, 70, 70))) throw new Error('Choose a JPEG, PNG or WebP image.');
    const bitmap = await createImageBitmap(blob).catch(() => {
      throw new Error('Unable to open this photo. Export it as a JPEG and try again.');
    });
    try { return picture(bitmap, bitmap.width, bitmap.height); }
    finally { bitmap.close(); }
  }

  // Re-encoding through an opaque canvas removes EXIF and other source metadata.
  function encode(canvas) {
    for (const quality of [.91, .78, .60, .42, .24]) {
      const data = canvas.toDataURL('image/jpeg', quality);
      if (data.startsWith(JPEG) && data.length > JPEG.length &&
          (data.length - JPEG.length) * .75 <= MAX_ATTACHMENT) return data;
    }
    throw new Error('This photo is too large to keep. Try a smaller crop.');
  }

  function decodeJPEG(data) {
    if (typeof data !== 'string' || !data.startsWith(JPEG) || data.length > JPEG.length + 2_000_000) {
      throw new Error('Invalid JPEG photo.');
    }
    const bytes = Uint8Array.from(atob(data.slice(JPEG.length)), c => c.charCodeAt(0));
    return decode(new Blob([bytes], {type: 'image/jpeg'}));
  }

  function mount(root, {onSave, onClose, initial}) {
    const ui = document.createElement('section');
    ui.className = 'lc-capture';
    ui.setAttribute('aria-label', 'New reading');
    ui.innerHTML = [
      '<div class="lc-head"><span>' + icon('scan') + '</span><h2>New reading</h2>',
      '<button data-lc="close" aria-label="Close capture">' + icon('close') + '</button></div>',
      '<div class="lc-fields"><label>Title<input data-lc="title" maxlength="256" placeholder="Name this reading"></label>',
      '<label>Subject<input data-lc="subject" maxlength="80" placeholder="Optional"></label></div>',
      '<div class="lc-panels"><div class="lc-source">',
      '<input type="file" data-lc="file" hidden accept="image/jpeg,image/png,image/webp,.pdf,.txt,.md,.markdown,.csv,.tsv">',
      '<div class="lc-row" data-lc="actions"><button data-lc="camera">' + icon('camera') +
      'Use camera</button><button data-lc="import">' + icon('file') + 'Import file</button></div>',
      '<div class="lc-row" data-lc="devices" hidden><select aria-label="Camera" data-lc="device"></select>',
      '<button data-lc="stop">Stop</button></div>',
      '<div class="lc-frame" data-lc="frame">',
      '<div data-lc="empty">' + icon('page') + '<b>Drop a file here</b>' +
      '<span>JPG, PNG, WebP, PDF, TXT, Markdown, CSV or TSV</span></div>',
      '<video data-lc="preview" hidden muted playsinline></video>',
      '<canvas data-lc="photo" aria-label="Photographed page" hidden></canvas></div>',
      '<button data-lc="take" class="lc-primary" hidden>Take photo</button>',
      '<div class="lc-row" data-lc="tools" hidden><button data-lc="rotate" title="Rotate clockwise" aria-label="Rotate clockwise">' +
      icon('rotate') + '</button><button data-lc="zoom" aria-label="View actual size" aria-pressed="false" title="View actual size">' +
      icon('zoom') + '</button><select aria-label="Scan filter" data-lc="filter"><option value="original">Original</option>' +
      '<option value="paper">Paper</option><option value="ink">Ink</option></select>' +
      '<button data-lc="read">' + icon('scan') + 'Read again</button></div>',
      '<div data-lc="hint" class="lc-muted">Photos from glasses work here, too. English text recognition runs on this computer.</div></div>',
      '<div class="lc-editor"><div class="lc-row"><button data-lc="prev" aria-label="Previous page">' + icon('left') +
      '</button><span data-lc="count"></span><button data-lc="next" aria-label="Next page">' + icon('right') +
      '</button><button data-lc="add">' + icon('add') + 'Page</button>' +
      '<button data-lc="remove" aria-label="Remove page" title="Remove page">' + icon('bin') + '</button></div>',
      '<textarea data-lc="text" aria-label="Page text" placeholder="Paste text here or review a scan. Check equations, exponents and symbols before saving."></textarea>',
      '<div data-lc="notice" class="lc-muted" aria-live="polite"></div></div></div>',
      '<div class="lc-foot"><label data-lc="consent" hidden><input type="checkbox" data-lc="keep">' +
      '<span data-lc="keepLabel"></span></label><button data-lc="cancel" hidden>Cancel scan</button>',
      '<button class="lc-primary" data-lc="save">Save to vault</button></div>',
    ].join('');
    root.replaceChildren(ui);
    const dialog = ui.closest('dialog');
    const el = Object.fromEntries(Array.from(ui.querySelectorAll('[data-lc]'), item => [item.dataset.lc, item]));
    for (const button of ui.querySelectorAll('button')) button.type = 'button';
    const page = (text = '', image = '') => ({text, image, filter: 'original', hint: ''});
    const pages = [page()];
    let index = 0, source = initial ? 'glasses' : 'text';
    let stream, request = 0, startPending = false, deviceId = '', replacing = false;
    let closed = false, saving = false, job, original;
    const current = () => pages[index];
    const live = () => startPending || Boolean(stream);
    const photos = () => pages.filter(p => p.image);
    const stop = s => s?.getTracks().forEach(track => track.stop());
    const note = (message = '', problem = false) => {
      el.notice.textContent = message;
      el.notice.classList.toggle('lc-error', problem);
    };

    function controls() {
      const active = live(), locked = Boolean(job || saving || active);
      const hasPhoto = Boolean(current().image), n = photos().length;
      el.actions.hidden = active;
      el.devices.hidden = el.preview.hidden = el.take.hidden = !active;
      el.device.disabled = startPending || !el.device.options.length;
      el.take.disabled = !stream || el.preview.readyState < 2;
      el.empty.hidden = active || hasPhoto;
      el.photo.hidden = el.tools.hidden = active || !hasPhoto;
      el.hint.textContent = active ? 'Fill the frame with one page. Keep the camera steady.' :
        current().hint || 'Photos from glasses work here, too. English text recognition runs on this computer.';
      el.camera.disabled = el.import.disabled = el.text.readOnly = locked;
      el.prev.disabled = locked || !index;
      el.next.disabled = locked || index === pages.length - 1;
      el.add.disabled = locked || pages.length >= MAX_PAGES;
      el.remove.disabled = locked || (pages.length === 1 && !current().text && !hasPhoto);
      el.count.textContent = (index + 1) + ' / ' + pages.length;
      el.camera.innerHTML = icon('camera') + (hasPhoto && current().camera ? 'Retake' : 'Use camera');
      el.zoom.disabled = !original;
      el.rotate.disabled = el.filter.disabled = el.read.disabled = locked || !original;
      el.consent.hidden = !n;
      if (!n) el.keep.checked = false;
      el.keepLabel.textContent = 'Keep ' + n + (n === 1 ? ' photo' : ' photos') + ' in vault';
      el.cancel.hidden = !job;
      el.close.disabled = el.keep.disabled = el.title.disabled = el.subject.disabled = saving;
      el.save.disabled = locked;
      el.save.textContent = saving ? 'Saving…' : 'Save to vault';
    }

    function stopCamera() {
      ++request;
      stop(stream);
      stream = null;
      startPending = false;
      el.preview.srcObject = null;
      el.device.replaceChildren();
      controls();
    }

    function dispose() {
      if (closed) return;
      closed = true;
      job?.abort();
      stopCamera();
      window.removeEventListener('pagehide', dispose);
      dialog?.removeEventListener('close', dispose);
      pages.length = 0;
      original = null;
      el.photo.width = 0;
      el.text.value = '';
      ui.remove();
    }

    function close() {
      if (!closed && !saving) { dispose(); onClose(); }
    }

    // Only one decoder can update the draft at a time. Late permission grants
    // and decoder results must never resurrect a closed camera or draft.
    async function run(work) {
      if (job || closed || saving || live()) return;
      job = new AbortController();
      const signal = job.signal;
      const progress = message => { if (!signal.aborted) note(message); };
      controls();
      try { await work(signal, progress); }
      catch (err) {
        if (!closed) note(signal.aborted ? 'Scan cancelled.' : err.message || 'Unable to read this page.', !signal.aborted);
      } finally {
        job = null;
        if (!closed) controls();
      }
    }

    function zoom(actual = false) {
      el.frame.classList.toggle('lc-actual', actual);
      el.frame.scrollTop = el.frame.scrollLeft = 0;
      el.zoom.setAttribute('aria-pressed', String(actual));
      el.zoom.title = actual ? 'Fit photo' : 'View actual size';
    }

    function render() {
      zoom();
      const p = current(), canvas = el.photo;
      el.filter.value = p.filter;
      const output = p.filter === 'original' ? original : Scan.process(original, corners, p.filter);
      canvas.width = output.width;
      canvas.height = output.height;
      canvas.getContext('2d').drawImage(output, 0, 0);
      p.hint = Scan.quality(original) || 'Check equations and symbols against the photo. Filters affect text recognition only.';
    }

    async function show(signal) {
      zoom();
      original = null;
      el.photo.width = 0;
      el.text.value = current().text;
      if (current().image) {
        const canvas = await decodeJPEG(current().image);
        if (signal.aborted) return;
        original = canvas;
        render();
      }
    }

    function select(i) {
      run(async signal => { index = i; note(); await show(signal); });
    }

    function append(items, kind, replace = false) {
      const empty = !current().text.trim() && !current().image;
      const remove = Number(replace || empty);
      if (pages.length + items.length - remove > MAX_PAGES) throw new Error('Split this reading into files of up to 4,000 pages.');
      if (pages.length === 1 && remove && !initial) source = kind;
      if (!remove) index = pages.length;
      pages.splice(index, remove, ...items);
    }

    async function read(signal, progress) {
      const result = await Ingest.ocr(el.photo, progress, signal);
      if (signal.aborted) return;
      if (!result.text) { note('No text found. Try Paper or Ink, then Read again, or enter the text yourself.', true); return; }
      current().text = el.text.value = result.text;
      note('English OCR · ' + Math.round(result.confidence) + '% confidence. Check equations and symbols.', result.confidence < 70);
    }

    async function addPhoto(canvas, kind, signal, progress, replace = false) {
      if (signal.aborted) return;
      const p = page(replace && initial ? current().text : '', encode(canvas));
      p.camera = kind === 'camera';
      append([p], kind, replace);
      original = canvas;
      render();
      el.text.value = p.text;
      controls();
      if (!p.text.trim()) await read(signal, progress);
      else note('Review the supplied text or read the photo again.');
    }

    function importFile(file) {
      if (!file) return;
      run(async (signal, progress) => {
        progress('Opening file…');
        if (/\.(jpe?g|png|webp)$/i.test(file.name) || /^image\//.test(file.type)) {
          const canvas = await decode(file);
          if (signal.aborted) return;
          if (!el.title.value.trim()) el.title.value = file.name.replace(/\.[^.]+$/, '').slice(0, 256);
          await addPhoto(canvas, 'image', signal, progress);
        } else {
          const result = await Ingest.read(file, progress, signal);
          if (signal.aborted) return;
          const kind = result.source ? 'table' : /\.pdf$/i.test(file.name) || file.type === 'application/pdf' ? 'pdf' : 'text';
          append(result.pages.map(text => page(text)), kind);
          if (!el.title.value.trim()) el.title.value = file.name.replace(/\.[^.]+$/, '').slice(0, 256);
          await show(signal);
          progress(result.warnings.join(' ') || 'File imported. Review the text before saving.');
        }
      });
    }

    async function openCamera(id = '') {
      if (closed || job || saving) return;
      zoom();
      stopCamera();
      const ticket = request;
      startPending = true;
      replacing = Boolean(current().camera);
      controls();
      note('Allow camera access to preview this device.');
      try {
        const devices = navigator.mediaDevices;
        if (!devices?.getUserMedia) throw new Error('Camera unavailable');
        const video = {width: {ideal: 3840}, height: {ideal: 2160}};
        if (id) video.deviceId = {exact: id};
        else if (deviceId) video.deviceId = {ideal: deviceId};
        const opened = await devices.getUserMedia({video, audio: false});
        if (ticket !== request) { stop(opened); return; }
        stream = opened;
        const track = stream.getVideoTracks()[0];
        deviceId = track.getSettings().deviceId || '';
        track.addEventListener('ended', () => {
          if (ticket === request) { stopCamera(); note('Camera disconnected. Reconnect it or import a file.', true); }
        }, {once: true});
        el.preview.srcObject = stream;
        await el.preview.play();
        if (ticket !== request) return;
        startPending = false;
        controls();
        note([el.preview.videoWidth, el.preview.videoHeight].join(' × ') + ' · Camera preview');
        const inputs = await devices.enumerateDevices().catch(() => []);
        if (ticket !== request) return;
        inputs.filter(d => d.kind === 'videoinput').forEach((d, i) =>
          el.device.add(new Option(d.label || 'Camera ' + (i + 1), d.deviceId, false, d.deviceId === deviceId)));
        if (!el.device.options.length) el.device.add(new Option(track.label || 'Camera', deviceId));
        controls();
      } catch (err) {
        if (ticket !== request) return;
        stopCamera();
        note(err.name === 'NotAllowedError' ? 'Camera access denied. Check browser permissions or import a file.' :
          'No camera available. Check your connection and browser permissions, or import a file.', true);
      }
    }

    async function save() {
      if (saving || live() || job || closed) return;
      const title = el.title.value.trim();
      if (!title) { note('Give this reading a title.', true); el.title.focus(); return; }
      const texts = pages.map(p => p.text);
      const images = [];
      if (el.keep.checked) pages.forEach((p, i) => {
        if (p.image) images.push({page: i + 1, data: p.image});
      });
      if (!texts.some(t => t.trim()) && !images.length) {
        note('Add text or choose to keep a photo before saving.', true); el.text.focus(); return;
      }
      const body = {title, pages: texts, images, source, subject: el.subject.value.trim()};
      if (texts.reduce((n, t) => n + t.length, 0) > MAX_CHARS) {
        note('Split this reading into parts of at most 2 million characters.', true); return;
      }
      if (images.reduce((n, img) => n + (img.data.length - JPEG.length) * .75, 0) > 8_000_000 ||
          new Blob([JSON.stringify(body)]).size > 16_000_000) {
        note('Split this reading or uncheck the photo option. The saved file would be too large.', true); return;
      }
      saving = true;
      controls();
      try {
        await onSave(body);
        saving = false;
        close();
      } catch (err) {
        saving = false;
        if (!closed) { controls(); note(err.message || 'Could not save your reading. Try again.', true); }
      }
    }

    el.close.onclick = close;
    el.cancel.onclick = () => job?.abort();
    el.save.onclick = save;
    el.text.oninput = () => {
      current().text = el.text.value;
      el.remove.disabled = pages.length === 1 && !current().text && !current().image;
    };
    el.add.onclick = () => { pages.push(page()); select(pages.length - 1); el.text.focus(); };
    el.remove.onclick = () => {
      if ((current().text || current().image) && !confirm('Remove this page from the draft?')) return;
      pages.splice(index, 1);
      if (!pages.length) { pages.push(page()); source = 'text'; }
      index = Math.min(index, pages.length - 1);
      select(index);
    };
    el.next.onclick = () => select(index + 1);
    el.prev.onclick = () => select(index - 1);
    el.camera.onclick = () => openCamera();
    el.device.onchange = () => openCamera(el.device.value);
    el.stop.onclick = () => { stopCamera(); note(); };
    el.preview.onloadeddata = () => { if (!closed) controls(); };
    el.take.onclick = () => {
      if (!stream || (replacing && current().text && !confirm('Replace this page and its text with a new scan?'))) return;
      try {
        const image = picture(el.preview, el.preview.videoWidth, el.preview.videoHeight);
        stopCamera();
        run((signal, progress) => addPhoto(image, 'camera', signal, progress, replacing));
      } catch (err) { note(err.message, true); }
    };
    el.import.onclick = () => el.file.click();
    el.file.onchange = () => { importFile(el.file.files[0]); el.file.value = ''; };
    el.frame.ondragover = event => { event.preventDefault(); };
    el.frame.ondrop = event => {
      event.preventDefault();
      if (event.dataTransfer.files.length !== 1) note('Drop one file at a time.', true);
      else importFile(event.dataTransfer.files[0]);
    };
    el.filter.onchange = () => {
      current().filter = el.filter.value;
      render();
      note('Select Read again to recognize the filtered text.');
    };
    el.zoom.onclick = () => zoom(!el.frame.classList.contains('lc-actual'));
    el.rotate.onclick = () => {
      const rotated = picture(original, original.width, original.height, true);
      current().image = encode(rotated);
      original = rotated;
      render();
      note('Select Read again to recognize the rotated text.');
    };
    el.read.onclick = () => {
      if (!current().text || confirm('Replace this page’s text with a fresh scan?')) run(read);
    };
    window.addEventListener('pagehide', dispose, {once: true});
    dialog?.addEventListener('close', dispose, {once: true});
    if (initial) {
      el.title.value = String(initial.title || '').slice(0, 256);
      el.text.value = current().text = String(initial.text || '');
      if (initial.image) run(async (signal, progress) => {
        const canvas = await decodeJPEG(initial.image);
        await addPhoto(canvas, 'glasses', signal, progress, true);
      });
    }
    controls();
    return dispose;
  }

  window.SolveAloudCapture = Object.freeze({mount});
})();
