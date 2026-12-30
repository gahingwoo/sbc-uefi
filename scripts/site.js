// Shell behaviour, from gahingwoo.com's site.js: theme toggle, sidebar,
// and the "On this page" rail with the section in view marked.
(function () {
  var root = document.documentElement;
  // From xl the page is PatternFly's app shell and the main area scrolls;
  // below that the document itself scrolls.
  var pageMain = document.querySelector('.pf-v6-c-page__main');
  var wide = window.matchMedia('(min-width: 75rem)');
  function scroller() { return (wide.matches && pageMain) ? pageMain : document.scrollingElement; }
  function viewportTop() { return (wide.matches && pageMain) ? pageMain.getBoundingClientRect().top : 0; }
  function onScroll(fn) { document.addEventListener('scroll', fn, { passive: true, capture: true }); }
  var lessMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  function withTransition(fn) {
    if (document.startViewTransition && !lessMotion.matches) document.startViewTransition(fn);
    else fn();
  }

  // 404.html holds both languages; show the one of the address, else of the browser.
  var lost = document.querySelectorAll('[data-notfound]');
  if (lost.length) {
    var zh = /^\/zh(\/|$)/.test(location.pathname) || (!/^\/zh/.test(location.pathname) && /^zh/i.test(navigator.language || ''));
    Array.prototype.forEach.call(lost, function (el) {
      var mine = (el.getAttribute('data-notfound') === 'zh') === zh;
      el.hidden = !mine;
      if (mine) root.lang = el.lang;
    });
  }

  // Theme: PatternFly 6 switches to dark with a class on <html>; the inline
  // script in <head> applies the saved choice before first paint.
  var toggle = document.getElementById('theme-toggle');
  if (toggle) {
    toggle.addEventListener('click', function () {
      withTransition(function () {
        var dark = root.classList.toggle('pf-v6-theme-dark');
        try { localStorage.setItem('theme', dark ? 'dark' : 'light'); } catch (e) {}
      });
    });
  }
  // With no saved choice the page follows the system setting, also when it
  // changes while the page is open.
  var systemDark = window.matchMedia('(prefers-color-scheme: dark)');
  systemDark.addEventListener('change', function (e) {
    var saved = null;
    try { saved = localStorage.getItem('theme'); } catch (err) {}
    if (!saved) root.classList.toggle('pf-v6-theme-dark', e.matches);
  });

  // Dialogs (the checksums of each release). Focus moves inside, Tab stays
  // inside, Escape and the backdrop close it, and focus goes back to the
  // button that opened it; the page behind is inert while it is open.
  var openDialog = null, opener = null;
  function background(off) {
    Array.prototype.forEach.call(document.body.children, function (el) {
      if (el.classList.contains('dialog-backdrop') || el.tagName === 'SCRIPT') return;
      if ('inert' in HTMLElement.prototype) el.inert = off;
      if (off) el.setAttribute('aria-hidden', 'true'); else el.removeAttribute('aria-hidden');
    });
  }
  function focusable(d) {
    return Array.prototype.filter.call(d.querySelectorAll('a[href], button:not([disabled]), [tabindex="0"]'),
      function (el) { return el.offsetParent !== null; });
  }
  function closeDialog() {
    var d = openDialog;
    if (!d) return;
    openDialog = null;
    d.classList.remove('is-open');
    window.setTimeout(function () { if (!d.classList.contains('is-open')) d.hidden = true; }, 250);
    background(false);
    if (opener && opener.focus) opener.focus();
    opener = null;
  }
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-dialog-open]');
    if (btn) {
      var d = document.getElementById(btn.getAttribute('data-dialog-open'));
      if (!d) return;
      opener = btn;
      openDialog = d;
      d.hidden = false;
      void d.offsetHeight;
      d.classList.add('is-open');
      background(true);
      var close = d.querySelector('[data-dialog-close]');
      if (close) close.focus();
      return;
    }
    if (!openDialog) return;
    if (e.target === openDialog || e.target.classList.contains('pf-v6-l-bullseye') || e.target.closest('[data-dialog-close]')) closeDialog();
    var copy = e.target.closest('[data-copy]');
    if (copy && navigator.clipboard) {
      var text = openDialog.querySelector('.sums').textContent;
      var label = copy.querySelector('.pf-v6-c-button__text');
      var was = label.textContent;
      navigator.clipboard.writeText(text).then(function () {
        // The words come from the page, in its language: data-copied.
        label.textContent = copy.getAttribute('data-copied') || was;
        window.setTimeout(function () { label.textContent = was; }, 1500);
      });
    }
  });
  document.addEventListener('keydown', function (e) {
    if (!openDialog) return;
    if (e.key === 'Escape') { closeDialog(); return; }
    if (e.key !== 'Tab') return;
    var items = focusable(openDialog);
    if (!items.length) return;
    var first = items[0], last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  // Sidebar: open from xl, slid in by the hamburger below that.
  var sidebar = document.getElementById('site-sidebar');
  var navToggle = document.getElementById('nav-toggle');
  var backdrop = document.getElementById('site-backdrop');
  var masthead = document.querySelector('.pf-v6-c-masthead');
  function syncMastheadHeight() {
    if (masthead) root.style.setProperty('--masthead-h', masthead.offsetHeight + 'px');
  }
  syncMastheadHeight();
  window.addEventListener('resize', syncMastheadHeight, { passive: true });
  function setSidebar(open) {
    sidebar.classList.toggle('pf-m-expanded', open);
    sidebar.classList.toggle('pf-m-collapsed', !open && wide.matches);
    navToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (!backdrop) return;
    if (open && !wide.matches) { backdrop.hidden = false; requestAnimationFrame(function () { backdrop.classList.add('is-on'); }); }
    else {
      backdrop.classList.remove('is-on');
      window.setTimeout(function () { if (!backdrop.classList.contains('is-on')) backdrop.hidden = true; }, 250);
    }
  }
  if (sidebar && navToggle) {
    setSidebar(wide.matches);
    wide.addEventListener('change', function (e) { setSidebar(e.matches); });
    navToggle.addEventListener('click', function () {
      var open = !sidebar.classList.contains('pf-m-expanded');
      if (wide.matches) withTransition(function () { setSidebar(open); });
      else setSidebar(open);
    });
    if (backdrop) backdrop.addEventListener('click', function () { setSidebar(false); });
    sidebar.addEventListener('click', function (e) { if (e.target.closest('a') && !wide.matches) setSidebar(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !wide.matches) setSidebar(false); });
  }

  // On this page: the toggle below xl, and the section in view marked.
  var jumpNav = document.getElementById('jump-nav');
  var jumpToggle = document.getElementById('jump-toggle');
  var jumpList = document.getElementById('jump-list');
  if (!jumpNav || !jumpToggle || !jumpList) return;
  jumpToggle.addEventListener('click', function () {
    var open = jumpNav.classList.toggle('pf-m-expanded');
    jumpToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
  jumpNav.addEventListener('click', function (e) {
    if (e.target.closest('a') && !wide.matches) {
      jumpNav.classList.remove('pf-m-expanded');
      jumpToggle.setAttribute('aria-expanded', 'false');
    }
  });
  var items = Array.prototype.slice.call(jumpList.querySelectorAll('.pf-v6-c-jump-links__item'));
  var targets = items.map(function (li) { return document.getElementById(li.querySelector('a').getAttribute('href').slice(1)); });
  var marker = document.createElement('span');
  marker.className = 'rail-marker';
  marker.setAttribute('aria-hidden', 'true');
  jumpList.appendChild(marker);
  jumpNav.classList.add('has-rail-marker');
  function placeMarker(li) {
    if (!li) { marker.classList.remove('is-on'); return; }
    var link = li.querySelector('.pf-v6-c-jump-links__link');
    marker.style.height = link.offsetHeight + 'px';
    marker.style.transform = 'translateY(' + link.offsetTop + 'px)';
    marker.classList.add('is-on');
  }
  var ticking = false;
  function spy() {
    ticking = false;
    var mark = viewportTop() + 96, current = 0;
    for (var i = 0; i < targets.length; i++) {
      if (targets[i] && targets[i].getBoundingClientRect().top <= mark) current = i;
    }
    var sc = scroller();
    if (sc.scrollTop > 0 && sc.scrollTop + sc.clientHeight >= sc.scrollHeight - 4) current = targets.length - 1;
    items.forEach(function (li, i) {
      li.classList.toggle('pf-m-current', i === current);
      if (i === current) li.setAttribute('aria-current', 'location'); else li.removeAttribute('aria-current');
    });
    placeMarker(items[current]);
  }
  onScroll(function () { if (!ticking) { ticking = true; window.requestAnimationFrame(spy); } });
  window.addEventListener('resize', spy, { passive: true });
  spy();
})();

// Display language: the masthead button is a link to this page in the other
// language, so it works without script; with script it opens the display
// language dialog, as on sbc-mainline.gahingwoo.com: choose, then Select.
(function () {
  var dlg = document.getElementById('lang-dialog');
  var open = document.getElementById('lang-open');
  if (!dlg || !open) return;
  var items = Array.prototype.slice.call(dlg.querySelectorAll('.pf-v6-c-menu__item'));
  var chosen = null, opener = null;
  var siblings = Array.prototype.filter.call(document.body.children, function (el) {
    return el !== dlg && el.tagName !== 'SCRIPT';
  });
  function background(off) {
    siblings.forEach(function (el) {
      if ('inert' in HTMLElement.prototype) el.inert = off;
      if (off) el.setAttribute('aria-hidden', 'true'); else el.removeAttribute('aria-hidden');
    });
  }
  function pick(item) {
    chosen = item;
    items.forEach(function (b) {
      var on = b === item;
      b.classList.toggle('pf-m-selected', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  }
  function focusable() {
    return Array.prototype.filter.call(dlg.querySelectorAll('button:not([disabled])'),
      function (el) { return el.offsetParent !== null; });
  }
  function close() {
    if (!dlg.classList.contains('is-open')) return;
    dlg.classList.remove('is-open');
    window.setTimeout(function () { if (!dlg.classList.contains('is-open')) dlg.hidden = true; }, 250);
    background(false);
    if (opener && opener.focus) opener.focus();
  }
  open.addEventListener('click', function (ev) {
    ev.preventDefault();
    opener = open;
    pick(dlg.querySelector('.pf-v6-c-menu__item[aria-selected="true"]') || items[0]);
    dlg.hidden = false;
    void dlg.offsetHeight;
    dlg.classList.add('is-open');
    background(true);
    if (chosen) chosen.focus();
  });
  // The other language's page has the same cards: go to the one being read,
  // and as far into it.
  function go(href) {
    var main = document.querySelector('.pf-v6-c-page__main');
    var top = main && main.scrollHeight > main.clientHeight + 1 ? main.getBoundingClientRect().top : 0;
    var here = null;
    Array.prototype.forEach.call(document.querySelectorAll('.pf-v6-c-card[id]'), function (sec) {
      if (sec.getBoundingClientRect().top - top <= 80) here = sec;
    });
    var url = href.split('#')[0];
    if (here) {
      try {
        sessionStorage.setItem('lang-pos', JSON.stringify({ to: href.split('#')[0], id: here.id, off: top - here.getBoundingClientRect().top }));
      } catch (e) {
        url += '#' + here.id;
      }
    }
    window.location.href = url;
  }
  items.forEach(function (b) {
    b.addEventListener('click', function () { pick(b); });
    b.addEventListener('dblclick', function () { go(b.getAttribute('data-href')); });
  });
  document.getElementById('lang-select').addEventListener('click', function () {
    if (!chosen || chosen.hasAttribute('data-current')) { close(); return; }
    go(chosen.getAttribute('data-href'));
  });
  dlg.addEventListener('click', function (e) {
    if (e.target === dlg || e.target.classList.contains('pf-v6-l-bullseye')) close();
  });
  Array.prototype.forEach.call(dlg.querySelectorAll('[data-dialog-close]'), function (b) {
    b.addEventListener('click', close);
  });
  document.addEventListener('keydown', function (e) {
    if (!dlg.classList.contains('is-open')) return;
    if (e.key === 'Escape') { close(); return; }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      var i = items.indexOf(document.activeElement);
      if (i >= 0) { e.preventDefault(); var n = items[(i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length]; pick(n); n.focus(); }
      return;
    }
    if (e.key !== 'Tab') return;
    var f = focusable(); if (!f.length) return;
    if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
  });
})();

// After a language switch: back to the same place on the page.
(function () {
  var pos = null;
  try { pos = JSON.parse(sessionStorage.getItem('lang-pos') || 'null'); sessionStorage.removeItem('lang-pos'); } catch (e) { return; }
  if (!pos) return;
  var strip = function (p) { return p.replace(/index\.html$/, ''); };
  if (strip(pos.to) !== strip(location.pathname)) return;
  var sec = document.getElementById(pos.id);
  if (!sec) return;
  window.requestAnimationFrame(function () {
    var main = document.querySelector('.pf-v6-c-page__main');
    var box = main && main.scrollHeight > main.clientHeight + 1 ? main : document.scrollingElement;
    var top = box === main ? main.getBoundingClientRect().top : 0;
    box.scrollTop += sec.getBoundingClientRect().top - top + pos.off;
  });
})();
