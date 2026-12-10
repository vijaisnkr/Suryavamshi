/* Solar Library: search with suggestions, link previews, contents highlighting,
   glossary filter, article of the day, "did you know" and random article.
   Works on /library/ pages and on any page with a [data-lib-search] box. */
(function () {
  'use strict';

  var script = document.currentScript;
  var BASE = new URL('../library/', script ? script.src : location.href);
  var data = null, loading = null;

  function load() {
    if (data) return Promise.resolve(data);
    if (!loading) {
      loading = fetch(new URL('search-index.json', BASE), { credentials: 'same-origin' })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (d) { data = d; return d; })
        .catch(function () { loading = null; return null; });
    }
    return loading;
  }
  function abs(u) { return new URL(u, BASE).href; }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function norm(s) { return String(s || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9₹%.\s/-]/g, ' '); }
  var reduceMotion = function () { return document.documentElement.getAttribute('data-sv-motion') === 'off'; };

  /* ---------- Search ---------- */
  function search(q, limit) {
    if (!data) return [];
    var terms = norm(q).split(/\s+/).filter(function (t) { return t.length > 0; });
    if (!terms.length) return [];
    var out = [];
    data.idx.forEach(function (e) {
      var t = norm(e.t), a = norm(e.a), s = norm(e.s), score = 0;
      for (var i = 0; i < terms.length; i++) {
        var w = terms[i], hit = 0;
        if (t.indexOf(w) === 0) hit = 12;
        else if ((' ' + t).indexOf(' ' + w) > -1) hit = 9;
        else if (t.indexOf(w) > -1) hit = 6;
        else if ((' ' + a).indexOf(' ' + w) > -1) hit = 5;
        else if (a.indexOf(w) > -1) hit = 3;
        else if ((' ' + s).indexOf(' ' + w) > -1) hit = 2;
        else if (w.length > 3 && s.indexOf(w) > -1) hit = 1;
        if (!hit) return;
        score += hit;
      }
      if (norm(q).trim() === t.trim()) score += 20;
      score += { Article: 3, Guide: 3, Tool: 2 }[e.k] || 0;
      out.push({ e: e, s: score });
    });
    out.sort(function (x, y) { return y.s - x.s || x.e.t.localeCompare(y.e.t); });
    return out.slice(0, limit || 50).map(function (o) { return o.e; });
  }
  function mark(text, q) {
    var html = esc(text);
    norm(q).split(/\s+/).filter(function (t) { return t.length > 1; }).forEach(function (t) {
      var re = new RegExp('(' + t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'ig');
      html = html.replace(re, '<mark>$1</mark>');
    });
    return html;
  }

  function hubUrl(q) { var u = new URL('./', BASE); if (q) u.searchParams.set('q', q); return u.href; }

  function initSearchBox(form) {
    var input = form.querySelector('input[data-lib-search]');
    var box = form.querySelector('.lib-suggest');
    if (!input || !box) return;
    var sel = -1, items = [];
    var onHub = !!document.querySelector('.lib-hub');

    function close() { box.hidden = true; sel = -1; input.setAttribute('aria-expanded', 'false'); }
    function render() {
      var q = input.value.trim();
      if (!q) { close(); return; }
      load().then(function () {
        if (input.value.trim() !== q) return;
        items = search(q, 7);
        var html = items.map(function (e, i) {
          return '<a role="option" id="' + input.id + '-o' + i + '" href="' + esc(abs(e.u)) + '"><span class="k">' + esc(e.k) + '</span><strong>' + mark(e.t, q) + '</strong><span class="s">' + esc(e.s) + '</span></a>';
        }).join('');
        html += '<a class="all" href="' + esc(hubUrl(q)) + '">' + (items.length ? 'See all results for “' + esc(q) + '”' : 'No quick matches. Search the whole library for “' + esc(q) + '”') + '</a>';
        box.innerHTML = html;
        box.hidden = false; sel = -1;
        input.setAttribute('aria-expanded', 'true');
      });
    }
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-expanded', 'false');
    box.id = input.id + '-list';
    input.setAttribute('aria-controls', box.id);

    input.addEventListener('focus', function () { load(); if (input.value.trim()) render(); });
    input.addEventListener('input', render);
    input.addEventListener('keydown', function (ev) {
      var opts = box.querySelectorAll('a');
      if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
        if (box.hidden || !opts.length) return;
        ev.preventDefault();
        sel = ev.key === 'ArrowDown' ? (sel + 1) % opts.length : (sel - 1 + opts.length) % opts.length;
        opts.forEach(function (o, i) { o.setAttribute('aria-selected', i === sel ? 'true' : 'false'); });
        input.setAttribute('aria-activedescendant', opts[sel].id || '');
        opts[sel].scrollIntoView({ block: 'nearest' });
      } else if (ev.key === 'Enter' && sel > -1 && opts[sel]) {
        ev.preventDefault(); location.href = opts[sel].href;
      } else if (ev.key === 'Escape') { close(); }
    });
    document.addEventListener('click', function (ev) { if (!form.contains(ev.target)) close(); });
    form.addEventListener('submit', function (ev) {
      var q = input.value.trim();
      if (!q) { ev.preventDefault(); input.focus(); return; }
      if (onHub) { ev.preventDefault(); close(); showResults(q, true); }
      else { ev.preventDefault(); location.href = hubUrl(q); }
    });
  }

  /* Results section on the hub page */
  function showResults(q, push) {
    var sec = document.getElementById('results');
    if (!sec) return;
    load().then(function () {
      var list = sec.querySelector('.lib-results');
      var res = search(q, 60);
      sec.hidden = false;
      document.getElementById('results-title').textContent = res.length ? res.length + (res.length === 1 ? ' result' : ' results') + ' for “' + q + '”' : 'No results for “' + q + '”';
      list.innerHTML = res.length ? res.map(function (e) {
        return '<a class="card lib-card" href="' + esc(abs(e.u)) + '"><span class="lc-k">' + esc(e.k) + (e.c && e.c !== e.k ? ' · ' + esc(e.c) : '') + '</span><strong>' + mark(e.t, q) + '</strong><span>' + mark(e.s, q) + '</span></a>';
      }).join('') : '<p class="empty">Try a simpler word, such as “battery”, “subsidy” or “inverter”, or browse the topics below. You can also <a href="../contact.html">ask our engineers</a>.</p>';
      document.querySelectorAll('input[data-lib-search]').forEach(function (i) { i.value = q; });
      if (push) {
        var u = new URL(location.href); u.searchParams.set('q', q); u.hash = '';
        history.replaceState(null, '', u.href);
      }
      sec.scrollIntoView({ behavior: reduceMotion() ? 'auto' : 'smooth', block: 'start' });
    });
  }
  function clearResults() {
    var sec = document.getElementById('results');
    if (!sec) return;
    sec.hidden = true;
    var u = new URL(location.href); u.searchParams.delete('q'); history.replaceState(null, '', u.href);
    document.querySelectorAll('input[data-lib-search]').forEach(function (i) { i.value = ''; });
    var first = document.querySelector('input[data-lib-search]'); if (first) first.focus();
  }

  /* ---------- Link previews ---------- */
  function initPreviews() {
    if (!window.matchMedia || !matchMedia('(hover: hover) and (pointer: fine)').matches) return;
    var pop = document.createElement('div');
    pop.className = 'lib-pop'; pop.setAttribute('role', 'tooltip'); pop.id = 'lib-pop'; pop.hidden = true;
    document.body.appendChild(pop);
    var showT, hideT, current = null;

    function place(a) {
      var r = a.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
      var left = Math.min(Math.max(12, r.left + window.scrollX), window.scrollX + document.documentElement.clientWidth - pw - 12);
      var below = r.bottom + 10 + ph < window.innerHeight;
      var top = below ? r.bottom + window.scrollY + 10 : r.top + window.scrollY - ph - 10;
      pop.style.left = left + 'px'; pop.style.top = top + 'px';
    }
    function show(a) {
      clearTimeout(hideT);
      if (current === a && !pop.hidden) return;
      current = a;
      pop.innerHTML = '<span class="k">' + esc(a.getAttribute('data-pk') || '') + '</span><strong>' + esc(a.getAttribute('data-pt') || a.textContent) + '</strong><p>' + esc(a.getAttribute('data-pv') || '') + '</p><a href="' + esc(a.href) + '">' + (a.getAttribute('data-pk') === 'Glossary' ? 'Open in glossary' : 'Read') + '</a>';
      pop.hidden = false; pop.classList.remove('on');
      place(a);
      requestAnimationFrame(function () { pop.classList.add('on'); });
      a.setAttribute('aria-describedby', 'lib-pop');
    }
    function hide() {
      pop.classList.remove('on');
      if (current) current.removeAttribute('aria-describedby');
      current = null;
      hideT = setTimeout(function () { if (!current) pop.hidden = true; }, 180);
    }
    document.addEventListener('mouseover', function (ev) {
      var a = ev.target.closest && ev.target.closest('a.wl[data-pv]');
      if (a) { clearTimeout(hideT); clearTimeout(showT); showT = setTimeout(function () { show(a); }, 320); }
      else if (pop.contains(ev.target)) { clearTimeout(hideT); }
    });
    document.addEventListener('mouseout', function (ev) {
      var a = ev.target.closest && ev.target.closest('a.wl[data-pv]');
      if (a || pop.contains(ev.target)) { clearTimeout(showT); hideT = setTimeout(hide, 220); }
    });
    document.addEventListener('focusin', function (ev) { var a = ev.target.closest && ev.target.closest('a.wl[data-pv]'); if (a) show(a); });
    document.addEventListener('focusout', function (ev) { if (ev.target.closest && ev.target.closest('a.wl[data-pv]')) hide(); });
    document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape' && !pop.hidden) hide(); });
    window.addEventListener('scroll', function () { if (current && !pop.hidden) place(current); }, { passive: true });
  }

  /* ---------- Contents highlighting ---------- */
  function initToc() {
    var toc = document.querySelector('.lib-toc');
    if (!toc) return;
    var det = toc.querySelector('details');
    if (det && window.innerWidth < 900) det.open = false;
    if (!('IntersectionObserver' in window)) return;
    var links = {}; toc.querySelectorAll('a[href^="#"]').forEach(function (a) { links[a.getAttribute('href').slice(1)] = a; });
    var heads = Array.prototype.slice.call(document.querySelectorAll('.lib-prose h2[id]'));
    var visible = {};
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { visible[en.target.id] = en.isIntersecting; });
      var active = null;
      for (var i = 0; i < heads.length; i++) { if (heads[i].getBoundingClientRect().top < window.innerHeight * 0.35) active = heads[i].id; }
      if (!active && heads[0]) active = heads[0].id;
      Object.keys(links).forEach(function (id) { links[id].classList.toggle('on', id === active); });
    }, { rootMargin: '-80px 0px -55% 0px', threshold: [0, 1] });
    heads.forEach(function (h) { io.observe(h); });
    toc.addEventListener('click', function (ev) { if (ev.target.closest('a') && det && window.innerWidth < 900) det.open = false; });
  }

  /* ---------- Glossary filter ---------- */
  function initGlossary() {
    var input = document.querySelector('[data-g-filter]');
    if (!input) return;
    var items = Array.prototype.slice.call(document.querySelectorAll('.g-item'));
    var letters = Array.prototype.slice.call(document.querySelectorAll('.g-letter'));
    var empty = document.querySelector('.g-empty');
    items.forEach(function (it) { it._t = norm(it.textContent); });
    input.addEventListener('input', function () {
      var q = norm(input.value).trim(), any = false;
      items.forEach(function (it) { var ok = !q || q.split(/\s+/).every(function (w) { return it._t.indexOf(w) > -1; }); it.hidden = !ok; if (ok) any = true; });
      letters.forEach(function (l) { l.hidden = !l.querySelector('.g-item:not([hidden])'); });
      if (empty) empty.hidden = any;
    });
  }

  /* ---------- Hub extras ---------- */
  function shuffle(a) { a = a.slice(); for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = a[i]; a[i] = a[j]; a[j] = t; } return a; }
  function initHub() {
    var hub = document.querySelector('.lib-hub');
    if (!hub) return;
    var q = new URLSearchParams(location.search).get('q');
    if (q) showResults(q, false);
    var clear = hub.querySelector('[data-lib-clear]'); if (clear) clear.addEventListener('click', clearResults);
    load().then(function (d) {
      if (!d) return;
      // article of the day: the same pick for everyone on a given day
      var box = hub.querySelector('[data-lib-aotd]');
      if (box && d.feat && d.feat.length) {
        var day = Math.floor((Date.now() + 19800000) / 86400000); // days in India time
        var f = d.feat[day % d.feat.length];
        var link = box.querySelector('.lib-aotd-link');
        link.href = abs(f.u);
        link.innerHTML = '<span class="lc-k">' + esc(f.c) + '</span><strong>' + esc(f.t) + '</strong><span>' + esc(f.s) + '</span>';
        box.querySelector('.btn').href = abs(f.u);
      }
      var ul = hub.querySelector('[data-lib-dyk]'), more = hub.querySelector('[data-lib-more-dyk]');
      function facts() {
        if (!ul || !d.dyk) return;
        ul.classList.remove('swap'); void ul.offsetWidth;
        ul.innerHTML = shuffle(d.dyk).slice(0, 4).map(function (x) { return '<li>…' + esc(x.t) + ' <a href="' + esc(abs(x.u)) + '">Read more</a></li>'; }).join('');
        ul.classList.add('swap');
      }
      facts();
      if (more) more.addEventListener('click', facts);
    });
  }

  function initRandom() {
    document.querySelectorAll('[data-lib-random]').forEach(function (b) {
      b.addEventListener('click', function () {
        load().then(function (d) {
          if (!d) { location.href = hubUrl(); return; }
          var arts = d.idx.filter(function (e) { return e.k === 'Article' && abs(e.u) !== location.href.split('#')[0]; });
          location.href = abs(arts[Math.floor(Math.random() * arts.length)].u);
        });
      });
    });
  }

  /* "/" focuses the search box, as on many documentation sites */
  document.addEventListener('keydown', function (ev) {
    if (ev.key !== '/' || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    var t = ev.target; if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
    var input = document.querySelector('input[data-lib-search], [data-g-filter]');
    if (input) { ev.preventDefault(); input.focus(); }
  });

  function init() {
    document.querySelectorAll('form.lib-search').forEach(initSearchBox);
    initPreviews(); initToc(); initGlossary(); initHub(); initRandom();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
