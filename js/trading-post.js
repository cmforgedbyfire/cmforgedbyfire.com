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

(async () => {
  const status = document.querySelector('#catalog-status');
  status.textContent = 'Loading eBay listings…';
  let snapshot;
  try {
    const response = await fetch('https://trev.cmforgedbyfire.com/api/scotts-trading-post/inventory', {
      cache: 'no-store', credentials: 'omit', signal: AbortSignal.timeout(10000)
    });
    if (!response.ok) throw new Error('Inventory unavailable');
    snapshot = await response.json();
  } catch {
    status.textContent = 'The catalog is temporarily unavailable. Use “View Current Listings on eBay” above.';
    return;
  }
  if (!Array.isArray(snapshot?.items)) {
    status.textContent = 'Shop on eBay to see the current listings.';
    return;
  }
  if (snapshot.unavailable) {
    status.textContent = 'Visit the seller on eBay for current listings.';
    return;
  }
  const catalog = document.querySelector('#catalog');
  const search = document.querySelector('#catalog-search');
  const category = document.querySelector('#catalog-category');
  const subcategory = document.querySelector('#catalog-subcategory');
  const inventory = snapshot.items.map(item => ({
    ...item, browsing: window.scottsTradingPostCategory(item)
  }));
  // Jewelry has its own category and remains part of all non-card Storage Finds.
  const browsingPaths = item => item.browsing[0] === 'Jewelry'
    ? [item.browsing, ['Storage Finds', 'Jewelry']] : [item.browsing];
  const groups = new Map();
  for (const item of inventory) {
    for (const [parent, child] of browsingPaths(item)) {
      if (!groups.has(parent)) groups.set(parent, new Map());
      const children = groups.get(parent);
      children.set(child, (children.get(child) || 0) + 1);
    }
  }
  const sorted = map => [...map.keys()].sort((a, b) => a.localeCompare(b));
  const option = (value, label) => new Option(label, value);
  category.replaceChildren(option('', `All categories (${inventory.length})`),
    ...sorted(groups).map(parent => option(parent,
      `${parent} (${[...groups.get(parent).values()].reduce((sum, count) => sum + count, 0)})`)));

  function updateSubcategories() {
    const children = groups.get(category.value);
    subcategory.disabled = !children;
    subcategory.replaceChildren(option('', children ? 'All subcategories' : 'Choose a category first'),
      ...(children ? sorted(children).map(child => option(child, `${child} (${children.get(child)})`)) : []));
  }
  const updated = new Date(snapshot.updatedAt);
  const date = updated.toLocaleString([], { dateStyle: 'short', timeStyle: 'short' });
  const stale = !Number.isFinite(updated.getTime()) || Date.now() - updated.getTime() > 30 * 60 * 1000;
  const price = item => new Intl.NumberFormat('en-US', {
    style: 'currency', currency: item.currency
  }).format(Number(item.price));

  function render() {
    const query = search.value.trim().toLowerCase();
    const items = inventory.filter(item =>
      browsingPaths(item).some(([parent, child]) =>
        (!category.value || parent === category.value) &&
        (!subcategory.value || child === subcategory.value)) &&
      [item.title, item.category, item.condition, ...browsingPaths(item).flat()].some(value => (value || '').toLowerCase().includes(query))
    );
    const path = [category.value, subcategory.value].filter(Boolean).join(' / ');
    status.textContent = `${items.length} of ${inventory.length} listings${path ? ` · ${path}` : ''} · Updated ${date}${stale ? ' · Update delayed; check eBay for current availability.' : ''}`;
    document.querySelector('#catalog-empty').hidden = items.length > 0;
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
      const trail = document.createElement('p');
      trail.className = 'listing-category';
      trail.textContent = item.browsing.join(' / ');
      card.append(trail, title, details);
      return card;
    });
    catalog.replaceChildren(...cards);
  }

  document.querySelector('#catalog-tools').hidden = false;
  search.addEventListener('input', render);
  category.addEventListener('change', () => { updateSubcategories(); render(); });
  subcategory.addEventListener('change', render);
  document.querySelector('#catalog-reset').addEventListener('click', () => {
    category.value = '';
    search.value = '';
    updateSubcategories();
    render();
  });
  render();
})();
