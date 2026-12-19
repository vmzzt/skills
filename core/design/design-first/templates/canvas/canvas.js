// Canvas helpers for every artboard: ?theme=dark and ?redlines=1 (the viewer sets them).
(function () {
  var q = new URLSearchParams(location.search);
  var root = document.documentElement;
  root.setAttribute('data-theme', q.get('theme') || 'light');
  if (q.get('redlines') === '1') root.classList.add('redlines');
})();
