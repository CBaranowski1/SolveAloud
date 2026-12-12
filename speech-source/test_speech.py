"""Validate the isolated speech worker and Web Audio output using Python Playwright."""
import os
from playwright.sync_api import sync_playwright
from pathlib import Path

with sync_playwright() as driver:
    browser = driver.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE"),
                                     args=["--autoplay-policy=no-user-gesture-required"])
    page = browser.new_page()
    script = Path(__file__).resolve().parents[1] / "app/src/main/assets/fallback.js"
    policy = "default-src 'self'; worker-src 'self'; script-src 'self' 'wasm-unsafe-eval'; media-src 'self' blob: data:"

    def serve(route):
        if route.request.url.endswith("fallback.js"):
            route.fulfill(path=script, content_type="text/javascript", headers={"Content-Security-Policy": policy})
        else:
            route.fulfill(body='<!doctype html><script src="/fallback.js"></script>',
                          content_type="text/html", headers={"Content-Security-Policy": policy})

    page.route("https://example.test/**", serve)
    page.on("console", lambda m: print(m.type, m.text[:200]))
    page.on("pageerror", lambda m: print("pageerror", m))
    page.goto("https://example.test/")
    results = page.evaluate("""() => new Promise(resolve => {
      let completed = 0, failed = 0, played = 0, peak = 0;
      const start = AudioBufferSourceNode.prototype.start;
      AudioBufferSourceNode.prototype.start = function(...args) {
        played++;
        for (const value of this.buffer.getChannelData(0)) peak = Math.max(peak, Math.abs(value));
        start.apply(this,args);
      };
      const timeout = setTimeout(()=>resolve({error:'timeout'}), 20000);
      const fail = error => resolve({error});
      Fallback.speak('Cancel this recording.',0.75,()=>failed++,()=>failed++);
      Fallback.stop();
      Fallback.speak('One plus two equals three.',1.5,()=>{
        completed++;
        Fallback.speak('A.' + ' '.repeat(1) + 'B'.repeat(180), 1.5,()=>{
          completed++;
          clearTimeout(timeout);
          resolve({completed, failed, played, peak});
        },fail);
      }, fail);
    })""")
    print(results)
    assert results.get('completed') == 2 and results['failed'] == 0
    assert results['played'] >= 3 and results['peak'] > 0.015
    # Synthesize and decode enough consecutive passages to exceed the legacy
    # engine's virtual file limit. Skip audible duration for this stress test.
    stress = page.evaluate("""() => new Promise(resolve => {
      let decoded = 0;
      const timeout = setTimeout(()=>resolve({error:"timeout",decoded}), 30000);
      AudioBufferSourceNode.prototype.start = function() {
        if (!this.buffer || !this.buffer.length) return resolve({error:"empty buffer"});
        decoded++;
        queueMicrotask(()=>this.onended?.());
      };
      let remaining=90;
      const read=()=>{
        if (!remaining--) { clearTimeout(timeout); return resolve({decoded}); }
        Fallback.speak('The result is true.',1.5,read,error=>resolve({error,decoded}));
      };
      read();
    })""")
    print(stress)
    assert stress == {'decoded': 90}
    browser.close()
