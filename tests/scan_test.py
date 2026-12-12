"""Exercise the real Canvas API with Python Playwright and Chromium."""
import os
import statistics
from pathlib import Path
from playwright.sync_api import sync_playwright

def scan_checks():
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE"))
        page = browser.new_page()
        page.add_script_tag(path=str(Path(__file__).resolve().parents[1]/"app/src/main/assets/scan.js"))
        result = page.evaluate("""() => {
          const create = (width = 1100, height = 840) => {
            const c = document.createElement('canvas');
            c.width = width; c.height = height;
            return c;
          };
          const page = create(), g = page.getContext('2d', { willReadFrequently: true });
          const full = [{x:0, y:0}, {x:1, y:0}, {x:1,y:1}, {x:0,y:1}];
          const shade = g.createLinearGradient(0,0,page.width,0);
          shade.addColorStop(0,'#898989'); shade.addColorStop(1,'#ffffff');
          g.fillStyle = shade; g.fillRect(0,0,1100,840); g.fillStyle = '#333333';
          g.font = '28px serif';
          for(let i=0; i<17; i++) g.fillText('Every differentiable function is continuous at the point of differentiation.', 72, 60+i*44);
          const copy = Scan.process(page,full,'original');
          const get = c => c.getContext('2d').getImageData(0,0,c.width,c.height).data;
          const px = get(copy);
          if(!get(page).every((v,i)=>v===px[i])) throw Error('Lossy copy');
          const scaled = Scan.process(page, full, 'original', 550);
          if(scaled.width !== 550 || scaled.height !== 420) throw Error('Bad resize');
          const q = {normal: Scan.quality(page), small:Scan.quality(scaled)};
          const blurred = create(), b = blurred.getContext('2d');
          b.filter = 'blur(3px)'; b.drawImage(page,0,0); q.soft = Scan.quality(blurred);
          const blank = create(), f = blank.getContext('2d');
          for(const [key,bg] of Object.entries({dark:'#101010',bright:'#ffffff',flat:'#898989'})){
            f.fillStyle=bg; f.fillRect(0,0,1100,840); q[key]=Scan.quality(blank);
          }
          const c = create(400,400), d = c.getContext('2d');
          const corners = [{x:0.15,y:0.2},{x:0.87,y:0.11},{x:0.78,y:0.84},{x:0.2,y:0.9}];
          ['#f00','#0f0','#00f','#fff'].forEach((color,i)=>{
            d.fillStyle=color;
            d.fillRect(corners[i].x*400-15,corners[i].y*400-15,30,30);
          });
          const rect = Scan.process(c,corners,'original');
          const raw=get(rect);
          const hits=[0,rect.width-1,rect.width*rect.height-1,rect.width*(rect.height-1)]
                     .map(idx=>[raw[idx*4],raw[idx*4+1],raw[idx*4+2]]);
          let caught = false;
          try { Scan.process(page,[full[0],full[2],full[1],full[3]],'paper'); }
          catch { caught = true; }
          const times = [];
          const large = create(1728,1728);
          large.getContext('2d').drawImage(page,0,0,1728,1728);
          for(let i=0;i<4;i++){
            const start = performance.now(); Scan.process(large,full,'paper');
            times.push(performance.now()-start);
          }
          const paper = get(Scan.process(page,full,'paper'));
          const ink = get(Scan.process(page,full,'ink'));
          let dark = 0, nonbinary = 0;
          for(let i=0;i<ink.length;i+=4) {
            if(!ink[i]) dark++;
            if(ink[i] !== 0 && ink[i] !== 255) nonbinary++;
          }
          f.fillStyle='#121212'; f.fillRect(0,0,1100,840);
          f.fillStyle='white'; f.fillRect(150,100,38,650);
          const inverted = get(Scan.process(blank,full,'ink'));
          return {q, hits, times, caught, dark, nonbinary, left:paper[0], right:paper[1099*4],
                  inverse:[inverted[0],inverted[4*(200*1100+168)]]};
        }""")
        browser.close()
    print(result)
    assert result["q"]["normal"] == ""
    for flag in ["small","soft","dark","bright","flat"]:
        assert result["q"][flag], flag
    assert result["caught"]
    assert result["hits"] == [[255,0,0],[0,255,0],[0,0,255],[255,255,255]]
    assert result["nonbinary"] == 0 and 15000 < result["dark"] < 240000
    assert result["left"] > 235 and result["right"] > 235
    assert result["inverse"] == [255,0]
    print("Median 1728 x 1728 paper pass in host Chromium: %.0f ms" % statistics.median(result["times"]))

if __name__ == "__main__":
    scan_checks()
