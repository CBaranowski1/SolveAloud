"""Browser integration tests of the bundled Quest reader with mocked native events."""
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
import os,threading,io
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT/'app/src/main/assets'))
threading.Thread(target=s.serve_forever,daemon=True).start()
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'))
    t=b.new_page(viewport={'width':1200,'height':800})
    t.set_default_timeout(6000)
    errors=[]
    t.on('pageerror',lambda e:errors.append(str(e)))
    t.add_init_script("""window.sent=[];window.Quest={command(raw){const q=JSON.parse(raw);sent.push(q);
      const send=(type,detail='')=>setTimeout(()=>onQuest(type,detail),5);
      if(q.op==='sync')send('synced',JSON.stringify({id:q.id,text:'Saved on computer.'}));
      if(q.op==='ask'){
       send('delta',JSON.stringify({id:q.id,text:'One'}));send('done',JSON.stringify({id:q.id,text:'Model response [p. 1] $x^2$'}));
      }
      if(q.op==='listen'){send('listening');send('transcript','What is a derivative?')}
    }}""")
    t.goto('http://127.0.0.1:%d/'%s.server_port)
    def until(expression):
        for _ in range(100):
            if t.evaluate(expression):return
            t.wait_for_timeout(50)
        raise AssertionError((expression,errors))
    c=lambda x:t.click('#'+x)
    t.wait_for_selector('#text .katex')
    assert t.locator('.hit').count()==90
    c('next');assert 'Counting' in t.inner_text('#text')
    c('prev');c('quiz');t.get_by_text('Show answer',exact=True).click()
    c('summary');assert 'key sentences' in t.inner_text('#thread')
    c('add');t.fill('#name','<fake> title'); t.fill('#paste','If n is even, n² is even. The Pythagorean theorem states that a²+b²=c².\n\n<script>alert(1)</script>');c('savePaste')
    t.wait_for_selector('#text h1:has-text("title")');assert t.locator('#text script').count()==0
    c('explain');assert 'source notes' in t.inner_text('#thread')
    c('listen');assert t.evaluate('sent.at(-1).op')=='speak'; c('talkstop')
    t.reload();t.wait_for_selector('#text h1:has-text("title")')
    assert 'source notes' in t.inner_text('#thread')
    c('mode'); t.fill('#pair','123456781234');c('apply')
    until('document.querySelector("#mode").innerText.includes("Qwen")')
    c('more');c('guide');t.wait_for_selector('.reply .katex')
    assert t.evaluate("sent.filter(x=>x.op==='ask').at(-1).task")=='guide'
    c('more');t.fill('#lang','Spanish');c('translate')
    until("sent.filter(x=>x.op==='ask').at(-1).task==='translate'")
    c('mic');until("sent.at(-1).op==='speak'");c('talkstop')
    c('library');t.fill('#find','pythagorean');assert t.locator('.item').count()==1;c('close')
    im=Image.new('RGB',(1300,640),'white'); d=ImageDraw.Draw(im)
    font=ImageFont.truetype('DejaVuSans.ttf',42)
    for j,line in enumerate(['Theorem of the day','A right triangle has three sides.','The square of the longest side equals','the sum of the other two squares.']):d.text((65,65+110*j),line,font=font,fill='black')
    buf=io.BytesIO();im.save(buf,'PNG')
    t.set_input_files('#file',{'name':'test.png','mimeType':'image/png','buffer':buf.getvalue()})
    t.wait_for_selector('#crop')
    t.select_option('#filterType','ink');c('resetCrop');c('recognize')
    t.wait_for_selector('#scanText',timeout=30000)
    assert 'triangle' in t.input_value('#scanText').lower(),t.input_value('#scanText')
    t.fill('#scanTitle','A textbook scan');c('keep')
    t.wait_for_selector('#text h1:has-text("textbook")')
    assert t.evaluate("sent.filter(x=>x.op==='sync').at(-1).book.title")=='A textbook scan'
    c('library');t.fill('#find','A textbook scan');t.get_by_label('Delete reading').click();c('yes')
    until("sent.some(x=>x.op==='sync'&&x.book.deleted)")
    for w in (460,830,970,1080,1200,1440):
        t.set_viewport_size({'width':w,'height':720})
        assert t.evaluate("document.body.scrollWidth<=innerWidth"),w
    assert not errors,errors
    print('Reader, quiz, storage, HTML isolation, pairing, voice, guide, translation, camera transcription, deletion and panel checks passed.')
    b.close()
s.shutdown()
