"""Exercise local, reading-specific flashcards in the Quest reader without a headset."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import threading

from playwright.sync_api import sync_playwright

ASSETS = Path(__file__).resolve().parents[1] / 'app/src/main/assets'


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run():
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Quiet, directory=ASSETS))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'))
            t = browser.new_page(viewport={'width': 1200, 'height': 800})
            t.set_default_timeout(5000)
            errors = []
            t.on('pageerror', lambda e: errors.append(str(e)))
            t.add_init_script("""window.calls=[];window.Quest={command(s){calls.push(JSON.parse(s))}}""")
            t.goto('http://127.0.0.1:%s/' % server.server_port)
            t.wait_for_selector('#text h1')
            click = lambda name: t.click('#' + name)
            stats = lambda: t.evaluate('cardStats()')
            def open_cards():
                click('more')
                click('cards')
                t.wait_for_selector('.fc')
            open_cards()
            initial = stats()
            assert initial['due'] == initial['total'] >= 3
            assert not t.locator('.fc-answer').count()
            click('fc-listen')
            assert t.evaluate('calls.at(-1).op') == 'speak'
            click('fc-reveal')
            assert t.evaluate('calls.at(-1).op') == 'quiet'
            assert t.inner_text('.fc-answer').strip()
            click('fc-good')
            assert stats()['due'] == initial['due'] - 1
            click('fc-undo')
            assert stats() == initial
            click('fc-again')
            assert t.evaluate('doc.cards.filter(c=>c.due>Date.now()&&c.due<Date.now()+310000).length') == 1
            click('close')
            t.evaluate("persist()")
            t.reload()
            t.wait_for_selector('#text h1')
            assert stats()['due'] == initial['due'] - 1
            open_cards()
            click('fc-add')
            click('fc-save')
            assert 'Enter both' in t.inner_text('.fc .error')
            t.fill('#fc-front','<img src=x onerror=alert(1)> '+('p'*160))
            t.fill('#fc-back','<script>alert(2)</script> $x^2$')
            t.fill('#fc-page','99')
            click('fc-save')
            assert 'existing page' in t.inner_text('.fc .error')
            t.fill('#fc-page','2')
            click('fc-save')
            click('fc-reveal')
            assert t.locator('.fc-answer .katex').count()
            assert not t.locator('.fc img,.fc script').count()
            for width in (320, 405, 460, 830, 1200):
                t.set_viewport_size({'width':width,'height':580})
                assert t.evaluate('document.querySelector("#body").scrollWidth<=document.querySelector("#body").clientWidth')
            click('fc-source')
            assert t.evaluate('doc.index===1 && !document.querySelector("dialog").open')
            t.set_viewport_size({'width':1200,'height':800})
            t.evaluate("""selectBook({id:'formula',title:'Energy',pages:['E=mc²'],index:0,chat:[]})""")
            assert stats()['total']==0
            open_cards()
            assert stats()['total']==1 and stats()['page']==1
            click('fc-generate')
            assert stats()['total']==1
            click('fc-reveal')
            assert t.inner_text('.fc-answer')=='mc²'
            for level in (1,2,3):
                click('fc-good')
                assert stats()['due']==0
                assert t.evaluate('doc.cards[0].level')==level
                if level!=3:
                    click('fc-practice')
                    click('fc-reveal')
            assert stats()['mastered']==1
            click('fc-practice')
            click('fc-reveal')
            click('fc-again')
            assert stats()['mastered']==0
            click('fc-undo')
            assert stats()['mastered']==1
            click('fc-edit')
            click('fc-delete')
            click('fc-confirm')
            assert stats()['total']==0
            click('close')
            t.evaluate("""selectBook({id:'blank',title:'Empty',pages:['','…','🧪'],index:0,chat:[]})""")
            open_cards()
            assert stats()['total']==0
            click('fc-add')
            t.fill('#fc-front','Which element is H?')
            t.fill('#fc-back','Hydrogen')
            click('fc-save')
            click('fc-reveal')
            click('fc-hard')
            assert 29*60*1000<t.evaluate('doc.cards[0].due-Date.now()')<=30*60*1000
            click('close')
            assert t.evaluate('dismiss===null && voice===null')
            assert not errors, errors
            print('Passed flashcard generation, scheduling, undo, storage, page links, markup and small screens.')
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    run()
