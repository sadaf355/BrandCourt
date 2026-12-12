(function () {
  try {
    var saved = localStorage.getItem('brandcourt-theme');
    var prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    var theme = saved || (prefersDark ? 'dark' : 'light');
    document.documentElement.dataset.theme = theme;
    document.documentElement.classList.toggle('dark', theme === 'dark');
  } catch {
    /* Storage may be unavailable in private browsing or sandboxed frames. */
  }
})();
