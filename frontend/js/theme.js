// Runs before first paint so the saved theme never flashes.
try {
  const saved = localStorage.getItem('cgx-theme');
  if (saved) document.documentElement.dataset.theme = saved;
} catch { /* storage unavailable */ }
