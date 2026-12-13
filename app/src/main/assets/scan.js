/* SolveAloud page rectification and local contrast filters. All pixel data stays in this WebView. */
(() => {
  'use strict';
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const context = c => c.getContext('2d', { willReadFrequently: true });
  function surface(w, h) {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    return c;
  }

  // The corners are image *edges* in clockwise order. Sample pixel centers inside them.
  function geometry(source, corners, cap) {
    const invalid = () => { throw new Error('Move the four corners around the page without crossing the edges.'); };
    if (!Array.isArray(corners) || corners.length !== 4 || !source.width || !source.height) invalid();
    const p = corners.map(pt => {
      if (!pt || !Number.isFinite(pt.x) || !Number.isFinite(pt.y)) invalid();
      return { x: clamp(pt.x, 0, 1) * source.width, y: clamp(pt.y, 0, 1) * source.height };
    });
    const sides = [];
    for (let j = 0; j < 4; j++) {
      const a = p[j], b = p[(j + 1) % 4], c = p[(j + 2) % 4];
      const dx = b.x - a.x, dy = b.y - a.y;
      if (dx * (c.y - b.y) - dy * (c.x - b.x) < 1 || Math.hypot(dx, dy) < 2) invalid();
      sides.push(Math.hypot(dx, dy));
    }
    const w = Math.max(sides[0], sides[2]), h = Math.max(sides[1], sides[3]);
    const limit = Number.isFinite(cap) ? clamp(Math.floor(cap), 2, 4096) : 2400;
    const scale = Math.min(1, limit / Math.max(w, h));
    return { p, width: Math.max(2, Math.round(w * scale)), height: Math.max(2, Math.round(h * scale)) };
  }

  // Restrict readback to the crop and prefilter large image imports before warping.
  function pixels(source, p, width, height) {
    const xs = p.map(pt => pt.x), ys = p.map(pt => pt.y);
    const left = Math.floor(Math.min(...xs)), top = Math.floor(Math.min(...ys));
    const w = Math.ceil(Math.max(...xs)) - left, h = Math.ceil(Math.max(...ys)) - top;
    const ratio = Math.min(1, 1.6 * Math.max(width, height) / Math.max(w, h), 3072 / Math.max(w, h));
    const sw = Math.max(2, Math.round(w * ratio)), sh = Math.max(2, Math.round(h * ratio));
    p.forEach(pt => {
      pt.x = (pt.x - left) * sw / w;
      pt.y = (pt.y - top) * sh / h;
    });
    if (sw === w && sh === h) return context(source).getImageData(left, top, w, h);
    const temp = surface(sw, sh), ctx = context(temp);
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(source, left, top, w, h, 0, 0, sw, sh);
    const image = ctx.getImageData(0, 0, sw, sh);
    temp.width = 0;
    return image;
  }

  // Projective transform from the unit square to a convex quadrilateral.
  function warp(image, corners, out, gray, w, h) {
    const [a, b, c, d] = corners;
    const ex = b.x - c.x, ey = b.y - c.y, fx = d.x - c.x, fy = d.y - c.y;
    const tx = a.x - b.x + c.x - d.x, ty = a.y - b.y + c.y - d.y;
    const determinant = ex * fy - fx * ey;
    const g = (tx * fy - fx * ty) / determinant, k = (ex * ty - tx * ey) / determinant;
    const ax = ((1 + g) * b.x - a.x) / w, bx = ((1 + k) * d.x - a.x) / h;
    const ay = ((1 + g) * b.y - a.y) / w, by = ((1 + k) * d.y - a.y) / h;
    const step = g / w;
    const sw = image.width, sh = image.height, src = image.data, stride = sw * 4;
    for (let y = 0; y < h; y++) {
      let nx = a.x + ax * 0.5 + bx * (y + 0.5);
      let ny = a.y + ay * 0.5 + by * (y + 0.5);
      let denominator = 1 + step * 0.5 + k * (y + 0.5) / h;
      for (let x = 0, i = y * w; x < w; x++, i++, nx += ax, ny += ay, denominator += step) {
        const z = 1 / denominator;
        const sx = Math.min(sw - 1, Math.max(0, nx * z - 0.5));
        const sy = Math.min(sh - 1, Math.max(0, ny * z - 0.5));
        const ix = Math.min(sw - 2, sx | 0), iy = Math.min(sh - 2, sy | 0);
        const u = sx - ix, v = sy - iy, p = (iy * sw + ix) * 4, q = p + stride;
        const m = (1 - u) * (1 - v), n = u * (1 - v), r = v * (1 - u), s = u * v;
        const red = m * src[p] + n * src[p + 4] + r * src[q] + s * src[q + 4];
        const green = m * src[p + 1] + n * src[p + 5] + r * src[q + 1] + s * src[q + 5];
        const blue = m * src[p + 2] + n * src[p + 6] + r * src[q + 2] + s * src[q + 6];
        const alpha = m * src[p + 3] + n * src[p + 7] + r * src[q + 3] + s * src[q + 7];
        if (gray) {
          const luminance = (77 * red + 150 * green + 29 * blue) / 256;
          gray[i] = (255 - (255 - luminance) * (alpha / 255) + 0.5) | 0;
        } else {
          const j = i * 4;
          out[j] = red; out[j + 1] = green; out[j + 2] = blue; out[j + 3] = alpha;
        }
      }
    }
  }

  function percentile(hist, count, fraction) {
    const target = Math.ceil(count * fraction);
    let n = 0;
    for (let i = 0; i < 256; i++) if ((n += hist[i]) >= target) return i;
    return 255;
  }

  function enhance(a, out, w, h, ink) {
    // A dark screenshot with light text needs dark ink on white for recognition.
    const hist = new Uint32Array(256);
    for (let i = 0; i < a.length; i++) hist[a[i]]++;
    const mid = percentile(hist, a.length, 0.5);
    if (mid < 115 && percentile(hist, a.length, 0.99) - mid >
        1.4 * (mid - percentile(hist, a.length, 0.01)) + 15) {
      for (let i = 0; i < a.length; i++) a[i] = 255 - a[i];
    }
    // Sliding sums keep working memory proportional to page width, even for a full page.
    const columns = new Int32Array(w), squares = new Int32Array(w);
    const radius = clamp(Math.round(Math.max(w, h) / 55), 10, 44);
    function addRow(y, direction) {
      for (let x = 0, i = y * w; x < w; x++, i++) {
        const v = a[i];
        columns[x] += direction * v;
        squares[x] += direction * v * v;
      }
    }
    for (let y = 0; y < Math.min(radius, h); y++) addRow(y, 1);
    for (let y = 0; y < h; y++) {
      if (y + radius < h) addRow(y + radius, 1);
      if (y > radius) addRow(y - radius - 1, -1);
      const rows = Math.min(h, y + radius + 1) - Math.max(0, y - radius);
      let sum = 0, sq = 0;
      for (let x = 0; x < Math.min(radius, w); x++) { sum += columns[x]; sq += squares[x]; }
      for (let x = 0, i = y * w; x < w; x++, i++) {
        if (x + radius < w) { sum += columns[x + radius]; sq += squares[x + radius]; }
        if (x > radius) { sum -= columns[x - radius - 1]; sq -= squares[x - radius - 1]; }
        const area = rows * (Math.min(w, x + radius + 1) - Math.max(0, x - radius));
        const mean = sum / area, sd = Math.sqrt(Math.max(0, sq / area - mean * mean));
        let value = a[i];
        if (x > 0 && y > 0 && x < w - 1 && y < h - 1) {
          const high = value - (a[i - 1] + a[i + 1] + a[i - w] + a[i + w]) * 0.25;
          value += clamp(high * 0.36, -24, 24);
        }
        let tone;
        if (ink) {
          const threshold = mean - Math.max(7, Math.min(0.18 * mean, 6 + 0.32 * sd));
          tone = value < threshold ? 0 : 255;
        } else {
          const paper = Math.min(255, mean + 0.23 * sd);
          const contrast = clamp(89 / Math.max(1, sd), 1.35, 2.85);
          tone = 249 - (paper - value) * contrast;
        }
        const j = 4 * i;
        out[j] = tone; out[j + 1] = tone; out[j + 2] = tone; out[j + 3] = 255;
      }
    }
  }

  function process(canvas, points, mode = 'paper', cap = 2400) {
    const { p, width, height } = geometry(canvas, points, cap);
    const src = pixels(canvas, p, width, height);
    const result = surface(width, height), ctx = context(result);
    const dst = ctx.createImageData(width, height);
    const gray = mode === 'original' ? null : new Uint8Array(width * height);
    warp(src, p, dst.data, gray, width, height);
    if (gray) enhance(gray, dst.data, width, height, mode === 'ink');
    ctx.putImageData(dst, 0, 0);
    return result;
  }

  function quality(canvas) {
    const w = canvas.width, h = canvas.height;
    if (Math.max(w, h) < 640 || Math.min(w, h) < 180) return 'Small scan. Fill more of the frame with the text.';
    // Native-resolution samples preserve edge sharpness. Ignore the frame's outer margins.
    const sw = Math.min(960, Math.floor(w * 0.86)), sh = Math.min(960, Math.floor(h * 0.86));
    const data = context(canvas).getImageData((w - sw) >> 1, (h - sh) >> 1, sw, sh).data;
    const luma = new Uint8Array(sw * sh), hist = new Uint32Array(256);
    for (let i = 0, j = 0; i < luma.length; i++, j += 4) {
      luma[i] = (77 * data[j] + 150 * data[j + 1] + 29 * data[j + 2]) >> 8;
      hist[luma[i]]++;
    }
    const low = percentile(hist, luma.length, 0.01), high = percentile(hist, luma.length, 0.99);
    if (high < 78) return 'Too dark. Add even light and avoid casting a shadow.';
    if (low > 239) return 'Bright or blank page. Tilt the page away from glare.';
    if (high - low < 42) return 'Low contrast. Try Ink or use more even lighting.';
    let edges = 0, curvature = 0, gradient = 0;
    for (let y = 1; y < sh - 1; y++) {
      for (let i = y * sw + 1, stop = (y + 1) * sw - 1; i < stop; i++) {
        const dx = luma[i - 1] - luma[i + 1], dy = luma[i - sw] - luma[i + sw];
        const slope = dx * dx + dy * dy;
        if (slope < 196) continue;
        const xx = luma[i - 1] + luma[i + 1] - 2 * luma[i];
        const yy = luma[i - sw] + luma[i + sw] - 2 * luma[i];
        curvature += xx * xx + yy * yy;
        gradient += slope;
        edges++;
      }
    }
    if (edges < luma.length * 0.002 || curvature < 0.052 * gradient) {
      return 'Soft text. Hold steady and move closer before retaking.';
    }
    return '';
  }
  window.Scan = Object.freeze({ process, quality });
})();
