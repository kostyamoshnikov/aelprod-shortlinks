// Keep the development credit in the current interface language.
(() => {
  'use strict';
  function update() {
    const en = /^en(?:-|$)/i.test(document.documentElement.lang || 'ru');
    const label = en ? 'Developed by ' : 'Разработка — ';
    const name = en ? 'Organized Culturality' : 'Организованная Культурность';
    const href = en ? 'https://orgculture.ru/en/' : 'https://orgculture.ru/';
    for (const credit of document.querySelectorAll('[data-orgculture-credit]')) {
      const caption = credit.querySelector('[data-credit-label]');
      const link = credit.querySelector('a[data-credit-link]');
      if (caption && caption.textContent !== label) caption.textContent = label;
      if (link) {
        if (link.textContent !== name) link.textContent = name;
        if (link.getAttribute('href') !== href) link.setAttribute('href', href);
      }
      if (credit.lang !== (en ? 'en' : 'ru')) credit.lang = en ? 'en' : 'ru';
    }
  }
  function start() {
    update();
    new MutationObserver(update).observe(document.documentElement, {
      attributes: true, attributeFilter: ['lang']
    });
    window.addEventListener('aelita-locale', update);
    window.addEventListener('popstate', update);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once: true});
  else start();
})();
