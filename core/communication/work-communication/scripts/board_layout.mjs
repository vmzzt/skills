// Pure parts of board.mjs: no file, no browser. tests/test_board_layout.py runs them with node alone.
export const OUTLINE = '#e11d48';
export const CUT_WIDTH = 380;
export const WHOLE_WIDTH = 560;

export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// Where the cut sits on the whole capture (percent of its size) and how the zoomed cut is drawn.
// x, y, w, h are pixels of the capture file (a 2x capture counts its own pixels, not CSS pixels).
export function cropLayout(W, H, crop, cutWidth = CUT_WIDTH) {
  const [x, y, w, h] = crop;
  if (x + w > W || y + h > H) throw new Error(`crop ${crop.join(',')} is outside the capture (${W}x${H})`);
  const zoom = cutWidth / w;
  return {
    box: { left: x / W * 100, top: y / H * 100, width: w / W * 100, height: h / H * 100 },
    cut: {
      width: cutWidth, height: Math.round(h * zoom), bgWidth: Math.round(W * zoom), bgHeight: Math.round(H * zoom),
      bgX: -Math.round(x * zoom), bgY: -Math.round(y * zoom),
    },
    zoom,
  };
}

// The boards to write: one, or one per theme when the panels are chosen by name.
export function boardJobs({ out, title, left, right, leftName, rightName, themes }) {
  if (!leftName) return [{ out, heading: title, left, right, suffix: '' }];
  return themes.map((t) => ({
    out: out.replace(/(\.[^./]+)?$/, (ext) => `-${t}${ext || '.png'}`),
    heading: `${title} [${t}]`,
    left: `${leftName}-${t}.png`,
    right: rightName ? `${rightName}-${t}.png` : undefined,
    suffix: ` (${t})`,
  }));
}

// Paths (already resolved) that a board would write over: any output equal to a protected path.
export function collisions(outputs, protectedPaths) {
  const keep = new Set(protectedPaths);
  return outputs.filter((o) => keep.has(o));
}

// One panel. `png` is {src, W, H} of the capture; `crop` is null or [x, y, w, h].
export function panelHtml({ file, sha, label, color, suffix, caption, src, W, H, crop }) {
  const cap = String(caption || '').split('|').slice(0, 2).map(esc).join('<br>');
  const foot = `<div class="sha">${esc(file)} sha256 ${sha}</div>`;
  let shown = `<img src="${src}">`;
  let width = 720;
  if (crop) {
    const { box, cut } = cropLayout(W, H, crop);
    width = 980;
    shown = `<div class="pair"><div class="whole" style="width:${WHOLE_WIDTH}px"><img src="${src}"><div class="box" style="left:${box.left}%;top:${box.top}%;`
      + `width:${box.width}%;height:${box.height}%"></div></div>`
      + `<div class="cut" style="width:${cut.width}px;height:${cut.height}px;background-image:url(${src});`
      + `background-size:${cut.bgWidth}px ${cut.bgHeight}px;background-position:${cut.bgX}px ${cut.bgY}px"></div></div>`;
  }
  return { width, html: `<figure style="width:${width}px"><div class="bar" style="background:${color}">${esc(label)}${suffix}</div>${shown}`
    + `<figcaption>${cap}</figcaption>${foot}</figure>` };
}

export function boardHtml(panels, heading) {
  return `<!doctype html><meta charset="utf-8"><style>
body{margin:0;padding:28px;background:#fff;font-family:system-ui,sans-serif;color:#111;width:${panels.reduce((a, p) => a + p.width + 28, 32)}px}
h1{font-size:32px;margin:0 0 24px}.row{display:flex;gap:28px;align-items:flex-start}
figure{margin:0}.bar{color:#fff;font-weight:700;font-size:24px;padding:8px 12px;text-transform:uppercase}
img{display:block;width:100%;border:2px solid #9ca3af;box-sizing:border-box}
.pair{display:flex;gap:20px;align-items:flex-start}.whole{position:relative}
.box{position:absolute;border:4px solid ${OUTLINE};box-sizing:border-box;pointer-events:none}
.cut{border:4px solid ${OUTLINE};box-sizing:content-box;background-repeat:no-repeat}
figcaption{font-size:19px;line-height:1.45;margin-top:10px}.sha{font:12px monospace;color:#374151;margin-top:6px;word-break:break-all}</style>
<h1>${esc(heading)}</h1><div class="row">${panels.map((p) => p.html).join('')}</div>`;
}
