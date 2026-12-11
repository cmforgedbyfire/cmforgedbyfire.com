// Website browsing categories; the seller's original eBay categories stay intact.
(() => {
  // Reviewed Magic listings whose titles omit the game or publisher name.
  const magicListings = new Set([
    '168888682340', '168888697407', '168888730037', '168891600364'
  ]);

  window.scottsTradingPostCategory = item => {
    const category = item.category || '';
    const title = item.title || '';
    const text = `${category} ${title}`;
    const ccg = /\bCCG\b|collectible card|trading card game/i.test(category);
    const sports = /^trading card singles$|(?:^|:)sports(?: trading)? cards?(?:$|:)/i.test(category);

    if (magicListings.has(String(item.id)) ||
        /\bMTG\b|Magic:\s*The Gathering/i.test(title) ||
        (ccg && /\bWizards\b/i.test(title))) {
      return ['Magic: The Gathering', /\blots?\b|bundle/i.test(text) ? 'Card lots & bundles' : 'Single cards'];
    }
    if (sports) {
      if (/\bNBA\b|basketball/i.test(text)) return ['Sports Cards', 'Basketball'];
      if (/\bMLB\b|baseball/i.test(text)) return ['Sports Cards', 'Baseball'];
      if (/\bNHL\b|\bOHL\b|\bWHL\b|hockey/i.test(text)) return ['Sports Cards', 'Hockey'];
      if (/\bNASCAR\b|formula 1|auto racing/i.test(text)) return ['Sports Cards', 'Racing'];
      if (/soccer|\bFIFA\b/i.test(text)) return ['Sports Cards', 'Soccer'];
      if (/\bNFL\b|football|\bQBC\b|gridiron|Boomer Esiason|Koren Robinson|Adrian Peterson|Fred Biletnikoff|Joey Harrington|Harrington Griese|Moss Holmes|Akili Smith/i.test(text)) {
        return ['Sports Cards', 'Football'];
      }
      return ['Sports Cards', 'Other sports cards'];
    }
    if (ccg || /non.sport.*card|trading cards?/i.test(category)) {
      return ['Collectibles', 'Other trading cards'];
    }
    if (/jewel(?:ry|lery)|(?:^|:)watches(?:$|:)/i.test(category)) {
      if (/mixed lots?|\bbags?\b|\bbundles?\b|\blots?\b/i.test(text)) return ['Jewelry', 'Bags & mixed lots'];
      if (/necklaces?|pendants?/i.test(text)) return ['Jewelry', 'Necklaces & pendants'];
      if (/bracelets?|charms?|\bcuffs?\b/i.test(text)) return ['Jewelry', 'Bracelets & charms'];
      if (/earrings?/i.test(text)) return ['Jewelry', 'Earrings'];
      if (/\brings?\b/i.test(text)) return ['Jewelry', 'Rings'];
      if (/\bwatches\b|\bwatch\b/i.test(title)) return ['Jewelry', 'Watches'];
      return ['Jewelry', 'Other jewelry'];
    }
    if (/computers?|laptops?|thin clients|keyboards?|keypads?|mice|trackballs?|touchpads?|electronics|headphones|speakers|cameras|cell phones/i.test(category)) {
      return ['Storage Finds', 'Electronics'];
    }
    if (/facial|skincare|skin care|beauty/i.test(text)) return ['Storage Finds', 'Health & Beauty'];
    if (/collectibles?|memorabilia|figurines|coins|stamps|antiques/i.test(category)) return ['Storage Finds', 'Collectibles'];
    if (/toys|games|puzzles/i.test(category)) return ['Storage Finds', 'Toys & Games'];
    if (/home|garden|furniture|kitchen/i.test(category)) return ['Storage Finds', 'Home & Garden'];
    if (/clothing|shoes|accessories/i.test(category)) return ['Storage Finds', 'Clothing & Accessories'];
    return ['Storage Finds', 'Other finds'];
  };
})();
