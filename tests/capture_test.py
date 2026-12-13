"""Run CHROMIUM_EXECUTABLE=/path/to/chrome python3 tests/capture_test.py.

Requires Playwright and reportlab. Uses the actual PDF and OCR workers and a
synthetic video track. Uses a temporary vault, no physical camera or model.
"""
import base64
import io
import os
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dashboard_server

HTML = b"""<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/capture.css">
<script defer src="/engine.js"></script><script defer src="/scan.js"></script><script defer src="/ingest.js"></script>
<script defer src="/capture.js"></script><main></main>"""

FAKE_CAMERA = r"""
window.calls = [];
window.tracks = [];
const sheet = document.createElement('canvas');
sheet.width = 1280; sheet.height = 720;
function paint() {
  const ctx = sheet.getContext('2d');
  ctx.fillStyle = '#fff'; ctx.fillRect(0,0,1280,720);
  ctx.fillStyle = '#000'; ctx.font = '52px sans-serif';
  ctx.fillText('Calculus and algebra', 100, 180);
  ctx.fillText('The area of a circle depends on its radius.', 100, 300);
}
paint();
window.example = sheet.toDataURL('image/jpeg', .98);
navigator.mediaDevices.getUserMedia = async opts => {
  calls.push(opts);
  if (window.deny) throw new DOMException('Denied', 'NotAllowedError');
  if (window.late) await new Promise(resolve => { window.grant = resolve; });
  const stream = sheet.captureStream(10);
  const track = stream.getVideoTracks()[0];
  tracks.push(track);
  setTimeout(paint, 10);
  return stream;
};
navigator.mediaDevices.enumerateDevices = async () => [
  {kind:'videoinput', deviceId:'a', label:'Desktop'},
  {kind:'videoinput', deviceId:'b', label:'Glasses'},
  {kind:'audioinput', deviceId:'ignore', label:'Mic'},
];
window.draft = initial => {
  window.saved = null;
  window.disposed = false;
  window.cleanup = SolveAloudCapture.mount(document.querySelector('main'), {
    initial,
    onClose: () => { window.disposed = true; },
    onSave: async data => {
      if (window.failure) throw new Error('Save failed');
      window.saved = data;
    }
  });
};
"""


def test_capture():
    with TemporaryDirectory() as folder, patch.dict(os.environ, SOLVEALOUD_HOME=folder):
        exercise_capture()


def exercise_capture():
    server = dashboard_server.Dashboard()
    # Use the real desktop server, CSP, packaged workers and authenticated API,
    # but mount the editor by itself so page navigation is independent of the app.
    server.files['/'] = HTML
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = server.origin + '/'
    errors, requests = [], []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None)
            page = browser.new_page()
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.on('request', lambda req: requests.append(req.url))
            page.on('console', lambda msg: errors.append(msg.text) if 'Content Security Policy' in msg.text else None)
            page.goto(origin)
            page.evaluate(FAKE_CAMERA)
            page.on('dialog', lambda box: box.accept())
            el = lambda key: page.locator('[data-lc="' + key + '"]')
            click = lambda key: el(key).click()

            def wait_for(predicate, timeout=10000):
                end = time.monotonic() + timeout / 1000
                while not page.evaluate(predicate):
                    assert time.monotonic() < end, (predicate, errors, page.locator('body').inner_text())
                    page.wait_for_timeout(80)

            def file(name, mime, data):
                el('file').set_input_files({'name': name, 'mimeType': mime, 'buffer': data})
                wait_for("!document.querySelector('[data-lc=save]').disabled")

            page.evaluate('draft()')
            assert page.evaluate('calls.length') == 0
            for width in (320, 768, 1280):
                page.set_viewport_size({'width': width, 'height': 800})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth && '
                                     '[...document.querySelectorAll(".lc-capture")].every(e => e.scrollWidth <= e.clientWidth)')
            click('save')
            assert page.evaluate('saved') is None
            el('title').fill('Notes')
            el('subject').fill('Math')
            el('text').fill('One')
            click('add')
            el('text').fill('Two')
            click('remove')
            assert el('text').input_value() == 'One'
            page.evaluate('window.failure = true')
            click('save')
            assert el('notice').inner_text() == 'Save failed'
            page.evaluate('window.failure = false')
            click('save')
            assert page.evaluate('saved') == {'title': 'Notes', 'pages': ['One'], 'images': [],
                                               'source': 'text', 'subject': 'Math'}
            assert page.evaluate('disposed')

            page.evaluate('draft()')
            file('course.md', 'text/markdown', b'# Review')
            file('extra.txt', 'text/plain', b'Extra notes')
            click('prev')
            assert el('text').input_value() == '# Review'
            click('save')
            assert page.evaluate('saved.pages') == ['# Review', 'Extra notes']
            page.evaluate('draft()')
            file('example.csv', 'text/csv', b'x,y\n1,2\n')
            click('save')
            assert page.evaluate('saved.source') == 'table'
            assert '["1","2"]' in page.evaluate('saved.pages[0]')
            page.evaluate('draft()')
            pdf = io.BytesIO()
            writer = canvas.Canvas(pdf)
            writer.drawString(60, 600, 'A derivative measures the rate of change.')
            writer.showPage()
            writer.drawString(60, 600, 'A second page.')
            writer.save()
            file('derivatives.pdf', 'application/pdf', pdf.getvalue())
            click('save')
            assert page.evaluate('saved.source') == 'pdf'
            assert len(page.evaluate('saved.pages')) == 2

            page.evaluate('draft()')
            file('invalid.jpg', 'image/jpeg', b'<svg></svg>')
            assert 'JPEG' in el('notice').inner_text()
            page.evaluate('window.deny = true')
            click('camera')
            assert 'denied' in el('notice').inner_text()
            page.evaluate('window.deny = false')
            click('camera')
            click('take')
            wait_for("!document.querySelector('[data-lc=save]').disabled", timeout=90000)
            assert 'algebra' in el('text').input_value().lower(), el('notice').inner_text()
            assert page.evaluate("tracks[0].readyState === 'ended' && calls.every(c => c.audio === false)")
            assert not el('keep').is_checked()
            click('zoom')
            assert el('frame').evaluate('e => e.scrollWidth > e.clientWidth')
            click('zoom')
            assert el('frame').evaluate('e => e.scrollWidth <= e.clientWidth')
            el('filter').select_option('paper')
            click('rotate')
            assert el('photo').evaluate('c => c.height > c.width')
            el('title').fill('Reading')
            el('text').fill('Corrected equation')
            click('save')
            assert page.evaluate('saved.images') == []
            assert page.evaluate('saved.pages') == ['Corrected equation']
            assert page.evaluate('saved.source') == 'camera'

            page.evaluate("draft({title:'From glasses', text:'Provided', image:example})")
            assert el('text').input_value() == 'Provided'
            el('keep').check()
            click('add')
            el('text').fill('Notes')
            click('prev')
            assert el('text').input_value() == 'Provided'
            click('save')
            assert page.evaluate('saved.source') == 'glasses'
            assert page.evaluate("saved.images.length === 1 && saved.images[0].page === 1 && "
                                 "saved.images[0].data.startsWith('data:image/jpeg;base64,') && "
                                 "saved.images[0].data !== example && saved.images[0].data.length <= 2000023")

            # Round-trip a normalized JPEG and its corrected text through the
            # dashboard API using the session's temporary vault.
            assert page.evaluate("""async Authorization => {
                const res = await fetch('/api/create', {
                    method: 'POST', headers: {Authorization, 'Content-Type':'application/json'},
                    body: JSON.stringify(saved)
                });
                if (!res.ok) return false;
                const {id} = await res.json();
                const book = await (await fetch('/api/book/' + id, {headers:{Authorization}})).json();
                const image = await fetch('/api/image/' + id + '/1', {headers:{Authorization}});
                return book.pages[0] === 'Provided' && book.pages[1] === 'Notes' &&
                  book.source === 'glasses' && image.ok && image.headers.get('Content-Type') === 'image/jpeg';
            }""", server.auth.decode())

            # Exercise the file path and another scan with the Ink filter.
            page.evaluate('draft()')
            jpeg = base64.b64decode(page.evaluate("example.split(',')[1]"))
            file('photo.jpg', 'image/jpeg', jpeg)
            assert 'algebra' in el('text').input_value().lower()
            el('filter').select_option('ink')
            click('read')
            wait_for("!document.querySelector('[data-lc=save]').disabled")
            assert 'algebra' in el('text').input_value().lower()
            click('save')
            assert page.evaluate('saved.source') == 'image'
            assert page.evaluate('saved.images') == []

            # A late scanner result cannot write over a fresh draft after close.
            page.evaluate('''() => {
                window.realIngest = Ingest;
                window.Ingest = {ocr: (_, notify, signal) => new Promise(resolve => {
                    window.scanning = true;
                    signal.addEventListener("abort", () => {
                        window.cancelled = true;
                        resolve({text:"late data",confidence:100});
                    });
                })};
                draft({title:"Awaiting scan", image:example});
            }''')
            wait_for('!!window.scanning')
            click('close')
            assert page.evaluate('cancelled && disposed')
            page.evaluate('window.Ingest = realIngest')
            page.evaluate('draft()')
            assert el('text').input_value() == ''
            click('camera')
            el('device').select_option('b')
            wait_for('tracks.length === 3')
            assert page.evaluate("tracks[1].readyState === 'ended' && calls.at(-1).video.deviceId.exact === 'b'")
            click('close')
            assert page.evaluate("tracks.every(t => t.readyState === 'ended') && disposed")
            page.evaluate('window.late = true; draft()')
            click('camera')
            wait_for('!!window.grant')
            page.evaluate('cleanup(); grant()')
            wait_for("tracks.length === 4 && tracks[3].readyState === 'ended'")
            assert not errors, errors
            assert all(url.startswith((origin, 'blob:' + origin, 'data:')) for url in requests)
            browser.close()
    finally:
        server.shutdown()


if __name__ == '__main__':
    test_capture()
    print('Desktop capture, local English OCR, camera lifecycle and document imports passed.')
