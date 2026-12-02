(() => {
  const links = [...document.querySelectorAll('.marketplaces a')];
  const panels = [...document.querySelectorAll('.marketplace-panel')];

  function showMarket(hash) {
    const active = links.find(link => link.hash === hash) ?? links[0];
    for (const link of links) {
      if (link === active) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
    for (const panel of panels) panel.hidden = '#' + panel.id !== active.hash;
  }

  for (const link of links) link.addEventListener('click', () => showMarket(link.hash));
  window.addEventListener('hashchange', () => showMarket(window.location.hash));
  showMarket(window.location.hash);
})();

(() => {
  const snapshot = window.scottsTradingPostInventory;
  const status = document.querySelector('#catalog-status');
  if (!Array.isArray(snapshot?.items)) {
    status.textContent = 'Shop on eBay to see the current listings.';
    return;
  }
  const catalog = document.querySelector('#catalog');
  const search = document.querySelector('#catalog-search');
  const date = new Date(snapshot.updatedAt).toLocaleDateString();
  const price = item => new Intl.NumberFormat('en-US', {
    style: 'currency', currency: item.currency
  }).format(Number(item.price));

  function render() {
    const query = search.value.trim().toLowerCase();
    const items = snapshot.items.filter(item =>
      [item.title, item.category, item.condition].some(value => value.toLowerCase().includes(query))
    );
    status.textContent = `${items.length} of ${snapshot.items.length} listings · Updated ${date}`;
    const cards = items.map(item => {
      const card = document.createElement('article');
      card.className = 'listing';
      if (item.image) {
        const image = document.createElement('img');
        image.src = item.image;
        image.alt = '';
        image.loading = 'lazy';
        card.append(image);
      }
      const title = document.createElement('h3');
      const link = document.createElement('a');
      link.href = `https://www.ebay.com/itm/${item.id}`;
      link.target = '_blank';
      link.rel = 'noopener';
      link.textContent = item.title;
      title.append(link);
      const details = document.createElement('p');
      details.textContent = [price(item), item.condition].filter(Boolean).join(' · ');
      card.append(title, details);
      return card;
    });
    catalog.replaceChildren(...cards);
  }

  document.querySelector('#catalog-tools').hidden = false;
  search.addEventListener('input', render);
  render();
})();
