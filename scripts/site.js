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
