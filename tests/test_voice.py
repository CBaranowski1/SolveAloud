"""Desktop audio contract and real offline speech, with no hardware permissions."""
import os
from pathlib import Path
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
POLICY = "default-src 'self'; worker-src 'self'; script-src 'self' 'wasm-unsafe-eval'"


@unittest.skipUnless(os.environ.get("CHROMIUM_EXECUTABLE"), "Browser checks run in reader CI")
class DesktopVoice(unittest.TestCase):
    def test_audio(self):
        from playwright.sync_api import sync_playwright

        requests, errors = [], []
        with ZipFile(ROOT / 'SolveAloud-Quest.apk') as apk:
            fallback = apk.read('assets/fallback.js')

        def serve(route):
            path = route.request.url.removeprefix('https://local.test')
            requests.append(path)
            files = {
                '/': ('text/html', '<!doctype html><script src="/voice.js"></script><div></div>'),
                '/voice.js': ('text/javascript', (ROOT / 'dashboard/voice.js').read_bytes()),
                '/fallback.js': ('text/javascript', fallback),
            }
            if path not in files:
                return route.abort()
            mime, data = files[path]
            route.fulfill(content_type=mime, body=data, headers={'Content-Security-Policy': POLICY})

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["CHROMIUM_EXECUTABLE"],
                                         args=['--autoplay-policy=no-user-gesture-required'])
            page = browser.new_page()
            page.route('**/*', serve)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.add_init_script("""
                window.heard = [];
                window.errors = [];
                window.SolveAloudToast = m => errors.push(m);
                window.parts = [];
                window.installed = true;
                window.starts = 0;
                class Recognition {
                    static async available(opts) {
                        if (!opts.processLocally) throw Error('remote recognition');
                        return installed ? 'available' : 'downloadable';
                    }
                    set processLocally(v) { this.local = v; }
                    get processLocally() { return this.local; }
                    start() {
                        if (!this.local) throw Error('remote recognition');
                        starts++;
                        this.onresult({results:[[{transcript:'A question'}]]});
                    }
                    abort() {}
                }
                Object.defineProperty(window, 'SpeechRecognition', {value:Recognition});
                Object.defineProperty(window, 'SpeechSynthesisUtterance', {
                    value:class { constructor(text) { this.text = text; } }
                });
                const fake = new EventTarget();
                fake.getVoices = () => [
                    {name:'Remote',lang:'en',localService:false,default:true,voiceURI:'net'},
                    {name:'Offline',lang:'en',localService:true,voiceURI:'local'}
                ];
                fake.cancel = () => {};
                fake.speak = part => parts.push(part);
                Object.defineProperty(window, 'speechSynthesis', {value:fake});
            """)
            page.goto('https://local.test/')
            page.evaluate("window.unmount = SolveAloudVoice.mount(document.querySelector('div'))")
            self.assertNotIn('Remote', page.locator('select').first.text_content())
            page.locator('select').first.select_option('os:local')
            page.locator('select').last.select_option('1.5')
            result = page.evaluate("""() => {
                const longText = 'Private'.repeat(21) + 'aa' + '📷' + ' Another sentence.'.repeat(20);
                SolveAloudVoice.speak(longText);
                for (let i = 0; i < parts.length && i < 20; ++i) parts[i].onend();
                return [!SolveAloudVoice.speaking, parts.length > 2,
                        parts.every(p => p.rate === 1.5 && p.voice.localService && p.text.isWellFormed()),
                        parts.map(p => p.text).join('').replaceAll(' ', '') === longText.replaceAll(' ', ''),
                        !JSON.stringify(localStorage).includes('Private')];
            }""")
            self.assertTrue(all(result), result)
            page.evaluate("""async () => {
                SolveAloudVoice.speak('Cancel '.repeat(100));
                const before = parts.length;
                SolveAloudVoice.stop();
                parts.at(-1).onend();
                if (parts.length !== before) throw Error('Interrupted playback resumed');
                SolveAloudVoice.speak('Interrupted');
                parts.at(-1).onerror({error:'interrupted'});
                if (SolveAloudVoice.speaking) throw Error('OS interruption ignored');
                const pending = SolveAloudVoice.listen(text => heard.push(text));
                SolveAloudVoice.stop();
                await pending;
                await SolveAloudVoice.listen(text => heard.push(text));
                installed = false;
                await SolveAloudVoice.listen(text => heard.push(text));
            }""")
            self.assertEqual(page.evaluate('[heard, starts, SolveAloudVoice.listening]'), [['A question'], 1, False])
            self.assertIn('dictation', page.evaluate('errors.pop()'))
            page.reload()
            page.evaluate("window.unmount = SolveAloudVoice.mount(document.querySelector('div'))")
            self.assertEqual(page.locator('select').last.input_value(), '1.5')
            self.assertEqual(page.locator('select').first.input_value(), 'os:local')
            page.locator('select').first.select_option('bundled')
            page.evaluate("""() => {
                window.peak = 0;
                const start = AudioBufferSourceNode.prototype.start;
                AudioBufferSourceNode.prototype.start = function(...args) {
                    for (const v of this.buffer.getChannelData(0)) peak = Math.max(peak, Math.abs(v));
                    return start.apply(this, args);
                };
                SolveAloudVoice.speak('One plus one.');
            }""")
            page.evaluate("""() => new Promise((resolve, reject) => {
                if (!SolveAloudVoice.speaking) return resolve();
                window.addEventListener('solvealoudvoicechange', () => resolve(), {once:true});
                setTimeout(() => reject('Playback timeout'), 10000);
            })""")
            self.assertGreater(page.evaluate('peak'), .015)
            self.assertEqual(page.evaluate('errors'), [])
            page.evaluate('unmount()')
            browser.close()
        self.assertFalse(errors, errors)
        self.assertTrue(set(requests) <= {'/', '/voice.js', '/fallback.js'}, requests)


if __name__ == '__main__':
    unittest.main()
