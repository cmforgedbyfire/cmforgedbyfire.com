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
