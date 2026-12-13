"""Browser smoke test for the full desktop dashboard and glasses adapter.

Run CHROMIUM_EXECUTABLE=/path/to/chrome python3 tests/dashboard_test.py with
Playwright installed. Uses temporary storage, ephemeral ports and a synthetic
photo. No model, headphones or physical camera required.
"""
import base64
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import threading
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dashboard_server
import glasses_port
from examples.glasses_client import Adapter


TITLE = 'Notes on "energy" & <mark data-import>motion</mark>'
SUBJECT = 'Physics & <mark data-import>motion</mark>'
PASSAGE = 'Kinetic energy depends on the mass and speed of a moving object.'
SECOND = 'Gravitational potential energy increases as an object rises to a greater height.'
TAG = '<mark data-import>lab</mark>'


def click(page, action, suffix=''):
    page.locator(f'[data-action="{action}"]{suffix}').click()


def go(page, view):
    page.locator(f'#sidebar [data-to="{view}"]').click()


def check_markup(page):
    # Verify escaped text made it to the page literally, independently of CSP.
    expect(page.locator('mark[data-import]')).to_have_count(0)


def reading_workflow(page):
    expect(page.locator('#main h1')).to_have_text('Study overview')
    expect(page.locator('.welcome')).to_be_visible()
    assert not page.evaluate('location.hash')
    page.locator('#bar [data-action="capture"]').click()
    editor = page.locator('#captureModal')
    expect(editor).to_be_visible()
    with page.expect_file_chooser() as picker:
        editor.locator('[data-lc="import"]').click()
    picker.value.set_files({'name': 'Energy.txt', 'mimeType': 'text/plain',
                            'buffer': (PASSAGE + ' ' + TAG).encode()})
    expect(editor.locator('textarea')).to_have_value(PASSAGE + ' ' + TAG)
    editor.locator('[data-lc="add"]').click()
    editor.locator('textarea').fill(SECOND)
    editor.locator('[data-lc="save"]').click()
    expect(editor).to_be_hidden()
    expect(page.locator('#main h1')).to_have_text('Energy')
    expect(page.locator('.readerPage')).to_contain_text(TAG)
    check_markup(page)
    click(page, 'next')
    expect(page.locator('.readerPage')).to_contain_text(SECOND)
    click(page, 'prev')

    click(page, 'edit')
    form = page.locator('#edit')
    form.locator('[name="title"]').fill(TITLE)
    form.locator('[name="subject"]').fill(SUBJECT)
    form.locator('[name="tags"]').fill('mechanics, ' + TAG)
    form.locator('button').click()
    expect(page.locator('#main h1')).to_have_text(TITLE)
    expect(page.locator('.heading p')).to_contain_text(SUBJECT)
    check_markup(page)
    click(page, 'edit')
    expect(form.locator('[name="title"]')).to_have_value(TITLE)
    expect(form.locator('[name="tags"]')).to_have_value('mechanics, ' + TAG)
    page.keyboard.press('Escape')

    click(page, 'summarize')
    answer = page.locator('#answerText')
    expect(answer).to_contain_text(SECOND)
    expect(answer).to_contain_text(PASSAGE)
    click(page, 'rate', '[data-value="4"]')
    expect(page.locator('[data-action="rate"][data-value="4"]')).to_have_attribute('aria-pressed', 'true')
    answer.locator('[data-action="cite"][data-page="1"]').first.click()
    expect(page.locator('#page')).to_have_value('2')
    expect(page.locator('.readerPage')).to_contain_text(SECOND)
    page.locator('#question').fill('gravitational potential energy')
    page.locator('#question').press('Enter')
    expect(page.locator('#result')).to_contain_text('Passage search')
    expect(answer).to_contain_text('Gravitational')
    click(page, 'saved')

    click(page, 'practice')
    expect(page.locator('#key')).to_be_hidden()
    click(page, 'reveal')
    expect(page.locator('#key')).to_contain_text(SECOND)
    click(page, 'mark', '[data-value="1"]')
    expect(page.locator('#toast')).to_contain_text('Practice result saved')
    click(page, 'score')
    score = page.locator('#score')
    score.locator('[name="correct"]').fill('4')
    score.locator('[name="total"]').fill('3')
    score.locator('button').click()
    expect(page.locator('#modal .error')).to_contain_text('cannot exceed')
    score.locator('[name="correct"]').fill('2')
    score.locator('button').click()
    expect(page.locator('#modal')).to_be_hidden()
    expect(page.locator('#toast')).to_have_text('Saved')


def check_insights(page):
    # An in-page accessibility fragment must not replace the private key on reload.
    page.evaluate("location.hash = 'main'")
    # Reload to verify persisted summaries, ratings and scores, with no key in the URL.
    page.reload()
    expect(page.locator('.donut strong')).to_have_text('1')
    expect(page.locator('.summaryCard')).to_contain_text('4/5')
    expect(page.locator('.summaryCard h3')).to_have_text(TITLE)
    expect(page.locator('.metrics strong')).to_have_text(['1', '0', '1', '75%'])
    page.locator('#period').select_option('7')
    expect(page.locator('.plot .point')).to_have_count(7)
    page.locator('.plot .point').last.focus()
    expect(page.locator('#tip')).to_contain_text('Practice answers 4')
    expect(page.locator('.plot .point[tabindex="0"]')).to_have_count(1)
    page.keyboard.press('ArrowLeft')
    expect(page.locator('#tip')).to_contain_text('Practice answers 0')
    page.set_viewport_size({'width': 390, 'height': 844})
    assert page.evaluate('document.body.scrollWidth <= innerWidth')
    page.get_by_label('Open menu').click()
    expect(page.locator('#sidebar')).to_be_visible()
    brand = page.locator('#sidebar .brand')
    expect(brand).to_have_text('SolveAloud')
    assert brand.locator('img').evaluate('image => image.naturalWidth > 0')
    close = brand.get_by_label('Close menu').bounding_box()
    assert close['width'] >= 44 and close['height'] >= 44
    assert brand.evaluate('row => row.scrollWidth <= row.clientWidth')
    page.keyboard.press('Escape')
    expect(page.locator('#sidebar')).to_be_hidden()
    page.set_viewport_size({'width': 1440, 'height': 950})
    check_markup(page)

    go(page, 'progress')
    expect(page.locator('.subjectLine')).to_contain_text('3/4')
    expect(page.locator('.subjectLine')).to_contain_text(SUBJECT)
    expect(page.locator('.metrics strong')).to_have_text(['1 / 7', '4', '75%', '— / 5'])
    expect(page.locator('.graph').first.locator('.plot .point').last).to_have_attribute(
        'data-tip', re.compile(r'Correct 75%$'))
    check_markup(page)
    go(page, 'summaries')
    expect(page.locator('.summaryCard h3')).to_have_text(TITLE)
    page.locator('#subject').select_option(SUBJECT)
    page.locator('#source').select_option('camera')
    expect(page.locator('.blank h3')).to_have_text('No matches')
    page.locator('#source').select_option('text')
    page.locator('.summaryCard').click()
    expect(page.locator('#answerText')).to_contain_text(SECOND)
    expect(page.locator('[data-action="rate"][aria-pressed="true"]')).to_have_attribute('data-value', '4')

    go(page, 'benchmarks')
    expect(page.locator('#main h1')).to_have_text('Benchmarks')
    worked = page.locator('.run').filter(has_text='Worked math')
    expect(worked.locator('.runScores strong')).to_have_text('21/32 · 65.6%')
    expect(worked.locator('dl')).to_contain_text('Answered32/32')
    expect(worked.locator('dl')).to_contain_text('First try correct19')
    expect(worked.locator('dl')).to_contain_text('Retried2')
    expect(worked.get_by_text('Published report')).to_have_attribute(
        'href', 'https://github.com/CBaranowski1/SolveAloud/blob/main/docs/RERUN.md#worked')
    paired = page.locator('.run').filter(has_text='Paired STEM')
    expect(paired.locator('.runScores strong')).to_have_text(['38/45 · 84.4%', '39/45 · 86.7%'])
    expect(paired.get_by_text('Worked solutions')).to_have_attribute(
        'href', 'https://github.com/CBaranowski1/SolveAloud/blob/main/docs/STEM-SOLUTIONS.md')
    paired.locator('summary').click()
    expect(paired.locator('details .between').first).to_contain_text('5/9 → 6/9')
    expect(paired.locator('details .between').first).to_be_visible()
    expect(page.locator('.run').filter(has_text='Graduate mathematics')).to_contain_text('Incomplete')
    screen = page.locator('.run').filter(has_text='Math screen')
    expect(screen).to_contain_text('3/32')
    expect(screen.locator('dl')).to_contain_text('Answered3/32')
    expect(screen).to_contain_text('Unanswered questions')
    page.locator('#search').fill('mechanics')
    expect(page.locator('.readingRow b')).to_have_text(TITLE)
    check_markup(page)
    page.locator('#search').fill('no such tag')
    expect(page.locator('.blank h3')).to_have_text('No matches')
    page.locator('.blank [data-action="clear"]').click()
    expect(page.locator('.readingRow')).to_have_count(1)


def glasses_workflow(page):
    # Pair using only what is displayed to the person at the computer.
    go(page, 'devices')
    click(page, 'enable')
    page.locator('#main details summary').click()
    key = page.locator('#main details code').inner_text()
    address = page.locator('#main code').first.inner_text()
    assert address.startswith('http://127.0.0.1:')
    adapter = Adapter(key, int(address.rsplit(':', 1)[1]))
    jpeg = page.evaluate("""() => {
        const canvas = document.createElement('canvas');
        canvas.width = 1280; canvas.height = 720;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = 'white'; ctx.fillRect(0, 0, 1280, 720);
        ctx.fillStyle = 'black'; ctx.font = '54px sans-serif';
        ctx.fillText('The area of a circle depends on its radius.', 70, 220);
        return canvas.toDataURL('image/jpeg', 0.98).split(',')[1];
    }""")
    receipt = adapter.capture(title='Circle geometry', jpeg=base64.b64decode(jpeg))
    page.locator('#main [data-action="incoming"]').click()
    editor = page.locator('#captureModal')
    expect(editor).to_be_visible()
    expect(editor.locator('[data-lc="save"]')).to_be_enabled(timeout=90000)
    assert 'circle' in editor.locator('textarea').input_value().lower()
    expect(editor.locator('[data-lc="keep"]')).not_to_be_checked()
    editor.locator('[data-lc="keep"]').check()
    editor.locator('[data-lc="save"]').click()
    expect(editor).to_be_hidden()
    expect(page.locator('#main h1')).to_have_text('Circle geometry')
    expect(page.locator('.readerPage img')).to_be_visible()
    click(page, 'summarize')
    expect(page.locator('#answerText')).to_contain_text('circle')
    assert adapter.answer(receipt) is None
    click(page, 'reply')
    expect(page.locator('#toast')).to_contain_text('Answer shared')
    assert 'circle' in adapter.answer(receipt).lower()

    go(page, 'images')
    expect(page.locator('.gallery .tile')).to_have_count(1)
    expect(page.locator('.gallery .tile img')).to_have_attribute('src', re.compile('^blob:'))
    page.locator('.gallery .tile').click()
    expect(page.locator('.readerPage img')).to_have_attribute('src', re.compile('^blob:'))
    click(page, 'zoom')
    expect(page.locator('#modal img')).to_be_visible()
    page.keyboard.press('Escape')
    go(page, 'devices')
    click(page, 'disable')
    expect(page.locator('[data-action="enable"]')).to_be_visible()
    assert key not in page.locator('body').text_content()


def cleanup_workflow(page):
    go(page, 'vault')
    for title in [TITLE, 'Circle geometry']:
        page.locator('.readingRow').filter(has_text=title).click()
        expect(page.locator('#main h1')).to_have_text(title)
        click(page, 'delete')
        expect(page.locator('#modal')).to_contain_text(title)
        check_markup(page)
        click(page, 'confirm')
        expect(page.locator('#main h1')).to_have_text('Knowledge vault')
    expect(page.locator('.blank h3')).to_have_text('Your vault is empty')
    page.reload()
    expect(page.locator('.welcome')).to_be_visible()
    go(page, 'progress')
    expect(page.locator('.metrics strong')).to_have_text(['0 / 30', '0', '—', '— / 5'])
    go(page, 'images')
    expect(page.locator('.blank h3')).to_have_text('No page photos yet')


def test_dashboard():
    with TemporaryDirectory() as folder, patch.dict(os.environ, SOLVEALOUD_HOME=folder), sync_playwright() as pw:
        server = dashboard_server.Dashboard()
        server.port = glasses_port.Port(port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None)
            page = browser.new_page(viewport={'width': 1440, 'height': 950})
            page.set_default_timeout(8000)
            errors, requests = [], []
            page.on('pageerror', lambda err: errors.append(str(err)))
            page.on('request', lambda req: requests.append(req.url))
            page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
            page.goto(server.url)
            reading_workflow(page)
            check_insights(page)
            glasses_workflow(page)
            cleanup_workflow(page)
            assert not errors, errors
            assert not any('/api/chat' in url for url in requests)
            assert all(url.startswith((server.origin + '/', 'data:', 'blob:' + server.origin + '/'))
                       for url in requests)
            browser.close()
        finally:
            server.shutdown()


if __name__ == '__main__':
    test_dashboard()
    print('Desktop UI, local study history, benchmarks, paired JPEG review and cleanup passed.')
