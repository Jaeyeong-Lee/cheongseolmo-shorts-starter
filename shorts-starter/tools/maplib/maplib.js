/* HyperFrames용 IIFE. 제공한 timeline에만 tween을 추가한다. 출처: README.md */
(function (root) {
  "use strict";
  const SAMPLES = 400; // bogbogseon samplePath/getP의 길이 기준 샘플링.

  function timing(at, dur) {
    if (!Number.isFinite(at) || at < 0 || !Number.isFinite(dur) || dur < 0) {
      throw new RangeError("at/dur must be finite and nonnegative");
    }
  }

  function samplePath(path) {
    const length = path.getTotalLength();
    if (!Number.isFinite(length) || length < 0) throw new RangeError("Invalid path length");
    return Array.from({ length: SAMPLES + 1 }, (_, i) => {
      const p = path.getPointAtLength(length * i / SAMPLES);
      if (!Number.isFinite(p.x) || !Number.isFinite(p.y)) throw new RangeError("Invalid path point");
      return { x: p.x, y: p.y };
    });
  }

  function addMotion(tl, el, points, at, dur, extra = {}) {
    timing(at, dur);
    if (dur === 0) {
      tl.fromTo(el, { ...points[0], ...extra }, {
        ...points[points.length - 1], ...extra, duration: 0, immediateRender: false
      }, at);
      return;
    }
    for (let i = 1; i < points.length; i++) {
      tl.fromTo(el, { ...points[i - 1], ...extra }, {
        ...points[i], ...extra, duration: dur / (points.length - 1),
        ease: "none", immediateRender: false
      }, at + dur * (i - 1) / (points.length - 1));
    }
  }

  function drawRoute(tl, pathEl, { at, dur, ease = "none" }) {
    timing(at, dur);
    const length = pathEl.getTotalLength();
    if (!Number.isFinite(length) || length < 0) throw new RangeError("Invalid path length");
    const dash = `${length} ${length}`;
    tl.fromTo(pathEl, { strokeDasharray: dash, strokeDashoffset: length }, {
      strokeDasharray: dash, strokeDashoffset: 0, duration: dur, ease, immediateRender: false
    }, at);
    return tl;
  }

  function followHead(tl, pathEl, markerEl, { at, dur }) {
    addMotion(tl, markerEl, samplePath(pathEl), at, dur);
    return tl;
  }

  function cameraFollow(tl, groupEl, pathEl, { at, dur, zoom = 1, smooth = 0, anchor }) {
    timing(at, dur);
    if (!Number.isFinite(zoom) || zoom <= 0 || !Number.isFinite(smooth) || smooth < 0 || smooth > 1) {
      throw new RangeError("zoom > 0, smooth in [0,1] required");
    }
    if (anchor === undefined) {
      const box = pathEl.ownerSVGElement && pathEl.ownerSVGElement.viewBox.baseVal;
      if (!box || box.width <= 0 || box.height <= 0) throw new Error("SVG viewBox or anchor required");
      anchor = [box.x + box.width / 2, box.y + box.height / 2];
    }
    if (anchor.length !== 2 || !anchor.every(Number.isFinite)) throw new RangeError("Invalid anchor");
    const raw = samplePath(pathEl);
    const radius = Math.round(smooth * SAMPLES / 8);
    // 대칭 가중 평균을 미리 계산해 앞뒤 seek가 같은 좌표를 낸다. 끝점은 고정.
    const points = raw.map((p, i) => {
      let x = p.x, y = p.y;
      if (radius > 0 && i > 0 && i < SAMPLES) {
        let sx = 0, sy = 0, total = 0;
        for (let j = Math.max(0, i - radius); j <= Math.min(SAMPLES, i + radius); j++) {
          const weight = radius + 1 - Math.abs(j - i);
          sx += raw[j].x * weight; sy += raw[j].y * weight; total += weight;
        }
        const blend = Math.sin(Math.PI * i / SAMPLES);
        x += (sx / total - x) * blend;
        y += (sy / total - y) * blend;
      }
      return { x: anchor[0] - x * zoom, y: anchor[1] - y * zoom };
    });
    addMotion(tl, groupEl, points, at, dur, { scale: zoom, svgOrigin: "0 0" });
    return tl;
  }

  function popLabels(tl, els, { at, stagger, dur = 0, ease = "none", scale = 1 }) {
    timing(at, dur);
    if (!Number.isFinite(stagger) || stagger < 0 || !Number.isFinite(scale) || scale < 0) {
      throw new RangeError("stagger/scale must be finite and nonnegative");
    }
    Array.from(els).forEach((el, i) => {
      tl.fromTo(el, { opacity: 0, scale }, {
        opacity: 1, scale: 1, duration: dur, ease, immediateRender: false
      }, at + i * stagger);
    });
    return tl;
  }

  root.MapLib = Object.freeze({ drawRoute, followHead, cameraFollow, popLabels });
})(typeof window === "undefined" ? globalThis : window);
