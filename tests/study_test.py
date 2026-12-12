"""Local browser checks for feedback, plain-text table import, plan isolation and reset."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run():
    root = Path(__file__).resolve().parents[1]
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=root/'app/src/main/assets')) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'))
                t = browser.new_page(viewport={'width':1200, 'height':800})
                errors = []
                t.on('pageerror', lambda e:errors.append(str(e)))
                t.set_default_timeout(5000)
                t.add_init_script("window.calls=[];window.Quest={command(raw){calls.push(JSON.parse(raw))}}")
                t.goto('http://127.0.0.1:%s/'%server.server_port)
                t.wait_for_selector('#text h1')
                def click(name):
                    t.click('#'+name)
                def plan():
                    click('more')
                    click('plan')
                def rate(rating):
                    click('explain')
                    t.locator('.feedback .'+rating).last.click()
                assert t.evaluate('studyHint()') == ''
                click('next')
                rate('stuck')
                assert t.evaluate('studyHint()') == ''
                click('prev')
                plan()
                assert 'Revisit page 2' in t.inner_text('#planSteps')
                t.select_option('#planTime', '30')
                t.select_option('#planLevel', 'auto')
                t.select_option('#planStyle', 'proof')
                assert '12 min' in t.inner_text('#planSteps')
                for w in (320, 420, 810, 1200):
                    t.set_viewport_size({'width':w, 'height':720})
                    assert t.evaluate('$("body").scrollWidth <= $("body").clientWidth')
                click('planSave')
                assert 'Define unfamiliar terms' in t.evaluate('studyHint()')
                assert 'hypotheses' in t.evaluate('studyHint()')
                for i in range(3):
                    rate('got')
                assert 'precise notation' in t.evaluate('studyHint()')
                t.evaluate('persist()')
                t.reload()
                t.wait_for_selector('#text h1')
                assert t.evaluate('doc.plan.minutes===30 && doc.plan.style==="proof"')
                t.evaluate("onQuest('transcript','My study plan')")
                t.locator('#planSteps').get_by_role('button',name='Listen',exact=True).click()
                assert t.evaluate('calls.at(-1).op==="speak" && doc.index===1')
                click('talkstop')
                rate('got')
                plan()
                assert '0 pages to revisit' in t.inner_text('#planStats')
                click('planReset')
                click('yes')
                assert t.evaluate("!doc.plan && doc.chat.length===5 && !doc.chat.some(m=>m.rating)")
                t.set_input_files('#file', {'name':'Energies.csv','mimeType':'text/csv',
                     'buffer':b'Mass,Speed,Notes\n2,3,=2+2\n4,5,<script>window.xss=true</script>'})
                t.wait_for_selector('#text h1:has-text("Energies")')
                assert 'CSV' in t.inner_text('#text .byline')
                assert '=2+2' in t.inner_text('#text') and not t.locator('#text script').count()
                assert t.evaluate('!window.xss && !doc.plan && !doc.chat.length')
                t.evaluate("onQuest('transcript','Flash cards')")
                t.wait_for_selector('.fc')
                click('close')
                t.evaluate("storePages(Array(4000).fill('x'),'too long','test',true)")
                assert '4,000' in t.inner_text('#toast')
                assert not errors, errors
                print('Passed adaptive teaching, reset, timing, revisit, offline speech events, table import, injection and page limits.')
                browser.close()
        finally:
            server.shutdown()


if __name__ == '__main__':
    run()
