// The one authored motion: strikes draw (the hero's insertion is shown at once), and sheet insertions appear after. Without JS or with reduced motion, everything is already marked.
// ?still also skips it, for screenshots.
const still = matchMedia('(prefers-reduced-motion: reduce)').matches || new URLSearchParams(location.search).has('still');
if (!still && 'IntersectionObserver' in window) {
  document.documentElement.classList.add('js');
  const title = document.querySelector('.hero-title');
  title.classList.add('pending');
  void title.offsetWidth; // commit the pending state so the transition runs
  setTimeout(() => title.classList.remove('pending'), 80); // a timer, not rAF: rAF never fires in a background tab

  const sheets = document.querySelectorAll('[data-reveal]');
  const watcher = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.remove('pending');
      watcher.unobserve(entry.target);
    }
  }, { threshold: 0.2 });
  for (const sheet of sheets) {
    if (sheet.getBoundingClientRect().top < innerHeight * 0.8) continue;
    sheet.classList.add('pending');
    watcher.observe(sheet);
  }
}
