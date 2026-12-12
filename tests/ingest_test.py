"""Host smoke tests for local PDF, plain text and OCR. Needs playwright, reportlab and Pillow.

Run CHROMIUM_EXECUTABLE=/path/to/chrome python3 tests/ingest_test.py
"""
import base64
import io
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ASSETS = Path(__file__).resolve().parents[1] / 'app/src/main/assets'


class Local(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/':
            data = b'<!doctype html><script src="/engine.js"></script><script src="/ingest.js"></script>'
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; "
                             "img-src 'self' data: blob:; font-src 'self' blob: data:; connect-src 'self'; "
                             "worker-src 'self' blob:; style-src 'self' 'unsafe-inline'")
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()


def pdf_bytes(password=None, num_pages=4):
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=(612, 792), encrypt=password)
    pdf.drawString(64, 696, 'A derivative is the limit of a difference quotient.')
    pdf.showPage()
    if num_pages == 4:
        pdf.showPage()
        image = Image.new('RGB', (1200, 1500), 'white')
        font = ImageFont.truetype(str(ASSETS / 'vendor/standard_fonts/LiberationSans-Regular.ttf'), 48)
        ImageDraw.Draw(image).multiline_text((55, 100), 'The area of a circle depends on its radius.\n'
                                            'A probability lies between zero and one.', font=font,
                                            fill='black', spacing=24)
        pdf.drawImage(ImageReader(image), 6, 35, 600, 750)
        pdf.drawString(300, 26, '3')
        pdf.showPage()
        pdf.drawString(60, 650, 'The last page.')
        pdf.showPage()
    else:
        for _ in range(num_pages - 1):
            pdf.showPage()
    pdf.save()
    return base64.b64encode(out.getvalue()).decode()


def test_ingest():
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Local, directory=ASSETS))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = 'http://127.0.0.1:%d/' % server.server_port
    requests, failures = [], []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'))
            page = browser.new_page()
            page.on('pageerror', lambda e: failures.append(str(e)))
            page.on('request', lambda r: requests.append(r.url))
            page.on('console', lambda m: print('Console:', m.text) if m.type == 'error' else None)
            page.goto(origin)
            result = page.evaluate('''async ([source, password, tooLong]) => {
              const file = (data, name) => new File([data], name);
              const pdf = s => file(Uint8Array.from(atob(s), c => c.charCodeAt(0)), 'reading.PDF');
              const err = async p => {try { await p; return 'unexpected success'; } catch (e) { return e.name + ' ' + e.message; }};
              const progress = [];
              const md = '# Theorem\\n\\n' + 'Differentiability implies continuity. '.repeat(180);
              const raw = await Ingest.read(file(md, 'example.md'));
              const doc = await Ingest.read(pdf(source), s => progress.push(s));
              const image = document.createElement('canvas');
              image.width = 1200; image.height = 550;
              const ctx = image.getContext('2d');
              ctx.fillStyle = 'white';ctx.fillRect(0,0,1200,550);
              ctx.fillStyle = 'black';ctx.font = '48px sans-serif';
              ctx.fillText('Every square has four equal sides.', 70, 130);
              ctx.fillText('The sun rises in the east.', 70, 230);
              const quit = new AbortController(), quitPdf = new AbortController(), quitRead = new AbortController();
              quitRead.abort();
              const stopped = await err(Ingest.read(file(md,'page.txt'), null, quitRead.signal));
              const stoppedPDF = await err(Ingest.read(pdf(source), s => {
                if(s.includes('page 2')) quitPdf.abort();
              }, quitPdf.signal));
              const stoppedScan = await err(Ingest.ocr(image, s => {
                if(s.includes('Recognizing')) setTimeout(()=>quit.abort(), 0);
              }, quit.signal));
              const during = new AbortController();
              const busyStop = await err(Ingest.ocr(image, s => {
                if(s.startsWith('Reading text')) during.abort();
              }, during.signal));
              const ocr = await Ingest.ocr(image, s=>progress.push(s));
              return {doc, ocr, progress:progress.length, md:raw.pages.join('')===md && raw.pages.length>1,
                stopped, stoppedPDF, stoppedScan, busyStop, locked:await err(Ingest.read(pdf(password))),
                invalid:await err(Ingest.read(file('Damaged','x.pdf'))), oversized:await err(Ingest.read(pdf(tooLong))),
                textLimit:await err(Ingest.read(file('x'.repeat(2000001), 'over.txt'))),
                badType:await err(Ingest.read(file('data','foo.zip')))};
            }''', [pdf_bytes(), pdf_bytes('locked', 1), pdf_bytes(None, 601)])
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print(result)
    assert not failures, failures
    assert all(url.startswith(origin) for url in requests), requests
    for expected in ['pdf.worker.min.mjs', 'eng.traineddata.gz', 'worker.min.js', 'lstm.wasm.js']:
        assert any(url.endswith(expected) for url in requests), requests
    pages = result['doc']['pages']
    assert len(pages) == 4 and 'derivative' in pages[0] and pages[1] == ''
    assert 'circle' in pages[2] and 'probability' in pages[2] and 'last page' in pages[3]
    assert result['doc']['warnings'] and result['md'] and result['progress'] > 5
    assert 'square' in result['ocr']['text'] and result['ocr']['confidence'] > 60
    assert all('AbortError' in result[k] for k in ['stopped', 'stoppedPDF', 'stoppedScan', 'busyStop'])
    for k, term in [('locked', 'password'), ('invalid', 'damaged'), ('oversized', '600'), ('textLimit', 'million'), ('badType', 'Markdown')]:
        assert term in result[k], result[k]
    print('Local text, PDF, OCR, cancellation, recovery and import limits passed.')


if __name__ == '__main__':
    test_ingest()
