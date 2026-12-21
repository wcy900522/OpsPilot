// Synchronous, same-origin bootstrap before the first stylesheet and Vue.
(() => {
  const root = document.documentElement
  root.dataset.theme = 'dark'
  try {
    if (localStorage.getItem('ich-ui-theme') === 'light') root.dataset.theme = 'light'
    if (localStorage.getItem('ich-ui-density') === 'compact') root.dataset.tableDensity = 'compact'
  } catch { /* Browser storage may be disabled. */ }
})()
