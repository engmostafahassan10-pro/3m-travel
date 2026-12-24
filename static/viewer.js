/* عارض زووم مشترك: يعمل على أي .zoom-wrap فيه .zoom-stage و صورة */
(function () {
  function init(wrap) {
    var stage = wrap.querySelector('.zoom-stage');
    if (!stage) return;
    var img = stage.querySelector('img');
    if (!img) return;
    var label = wrap.querySelector('.zoom-label');
    var scale = 1, tx = 0, ty = 0, MIN = 1, MAX = 8;
    var pts = new Map(), startDist = 0, startScale = 1, lastTap = 0, moved = false;

    function apply() {
      img.style.transform = 'translate(' + tx + 'px,' + ty + 'px) scale(' + scale + ')';
      if (label) label.textContent = Math.round(scale * 100) + '%';
    }
    function clamp() {
      var r = img.getBoundingClientRect();
      var maxX = Math.max(0, (r.width - stage.clientWidth) / 2 + 30);
      var maxY = Math.max(0, (r.height - stage.clientHeight) / 2 + 30);
      tx = Math.max(-maxX, Math.min(maxX, tx));
      ty = Math.max(-maxY, Math.min(maxY, ty));
    }
    function reset() { scale = 1; tx = 0; ty = 0; apply(); }
    function zoomAt(f, cx, cy) {
      var next = Math.max(MIN, Math.min(MAX, scale * f));
      if (next === scale) return;
      var rect = stage.getBoundingClientRect();
      var px = cx - rect.left - rect.width / 2;
      var py = cy - rect.top - rect.height / 2;
      var k = next / scale;
      tx = px - (px - tx) * k;
      ty = py - (py - ty) * k;
      scale = next;
      clamp(); apply();
    }
    function mid(list) {
      var x = 0, y = 0;
      list.forEach(function (p) { x += p.x; y += p.y; });
      return { x: x / list.length, y: y / list.length };
    }
    function dist(list) { return Math.hypot(list[0].x - list[1].x, list[0].y - list[1].y); }

    wrap.querySelectorAll('[data-zoom]').forEach(function (b) {
      b.addEventListener('click', function (e) {
        e.preventDefault();
        var r = stage.getBoundingClientRect();
        var act = b.getAttribute('data-zoom');
        if (act === 'in') zoomAt(1.5, r.left + r.width / 2, r.top + r.height / 2);
        else if (act === 'out') zoomAt(1 / 1.5, r.left + r.width / 2, r.top + r.height / 2);
        else reset();
      });
    });

    stage.addEventListener('wheel', function (e) {
      e.preventDefault();
      zoomAt(Math.exp(-e.deltaY * 0.0015), e.clientX, e.clientY);
    }, { passive: false });

    stage.addEventListener('gesturestart', function (e) { e.preventDefault(); });
    stage.addEventListener('gesturechange', function (e) { e.preventDefault(); });
    stage.addEventListener('gestureend', function (e) { e.preventDefault(); });

    stage.addEventListener('pointerdown', function (e) {
      try { stage.setPointerCapture(e.pointerId); } catch (err) { /* متصفحات قديمة */ }
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      moved = false;
      if (pts.size === 2) {
        var list = Array.from(pts.values());
        startDist = dist(list);
        startScale = scale;
      }
    });

    stage.addEventListener('pointermove', function (e) {
      if (!pts.has(e.pointerId)) return;
      var prev = pts.get(e.pointerId);
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pts.size === 1) {
        if (scale <= 1.001) return;
        tx += e.clientX - prev.x;
        ty += e.clientY - prev.y;
        moved = moved || (Math.abs(e.clientX - prev.x) + Math.abs(e.clientY - prev.y)) > 2;
        clamp(); apply();
      } else if (pts.size === 2 && startDist > 0) {
        var list = Array.from(pts.values());
        var target = Math.max(MIN, Math.min(MAX, startScale * (dist(list) / startDist)));
        var m = mid(list);
        var rect = stage.getBoundingClientRect();
        var cx = m.x - rect.left - rect.width / 2;
        var cy = m.y - rect.top - rect.height / 2;
        var k = target / scale;
        tx = cx - (cx - tx) * k;
        ty = cy - (cy - ty) * k;
        scale = target;
        moved = true;
        clamp(); apply();
      }
    });

    function end(e) {
      pts.delete(e.pointerId);
      if (pts.size < 2) startDist = 0;
      if (pts.size === 0 && !moved) {
        var now = Date.now();
        if (now - lastTap < 320) { reset(); lastTap = 0; } else { lastTap = now; }
      }
    }
    stage.addEventListener('pointerup', end);
    stage.addEventListener('pointercancel', end);
    stage.addEventListener('pointerleave', function (e) { if (pts.has(e.pointerId)) end(e); });
    stage.addEventListener('dblclick', function (e) { e.preventDefault(); reset(); });
    stage.addEventListener('touchmove', function (e) {
      if (e.touches && e.touches.length > 1) e.preventDefault();
    }, { passive: false });

    if (!window.PointerEvent) {
      var touchPts = {}, tStartDist = 0, tStartScale = 1, tLast = null;
      function tList() { return Object.keys(touchPts).map(function (k) { return touchPts[k]; }); }
      stage.addEventListener('touchstart', function (e) {
        for (var i = 0; i < e.touches.length; i++) {
          var t = e.touches[i];
          touchPts[t.identifier] = { x: t.clientX, y: t.clientY };
        }
        var l = tList();
        tLast = l.length === 1 ? { x: l[0].x, y: l[0].y } : null;
        if (l.length === 2) { tStartDist = dist(l); tStartScale = scale; }
      }, { passive: true });
      stage.addEventListener('touchmove', function (e) {
        if (e.touches.length > 1) e.preventDefault();
        for (var i = 0; i < e.touches.length; i++) {
          var t = e.touches[i];
          touchPts[t.identifier] = { x: t.clientX, y: t.clientY };
        }
        var l = tList();
        if (l.length === 1 && scale > 1.001) {
          if (tLast) { tx += l[0].x - tLast.x; ty += l[0].y - tLast.y; clamp(); apply(); }
          tLast = { x: l[0].x, y: l[0].y };
        } else if (l.length >= 2 && tStartDist > 0) {
          var target = Math.max(MIN, Math.min(MAX, tStartScale * (dist(l) / tStartDist)));
          var m = mid(l), rect = stage.getBoundingClientRect();
          var cx = m.x - rect.left - rect.width / 2;
          var cy = m.y - rect.top - rect.height / 2;
          var k = target / scale;
          tx = cx - (cx - tx) * k;
          ty = cy - (cy - ty) * k;
          scale = target;
          clamp(); apply();
        }
      }, { passive: false });
      stage.addEventListener('touchend', function (e) {
        for (var i = 0; i < e.changedTouches.length; i++) delete touchPts[e.changedTouches[i].identifier];
        if (tList().length < 2) tStartDist = 0;
        tLast = null;
      });
      stage.addEventListener('touchcancel', function () { touchPts = {}; tStartDist = 0; });
    }

    apply();
  }
  function boot() { document.querySelectorAll('.zoom-wrap').forEach(init); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
