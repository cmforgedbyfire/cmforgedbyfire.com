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
    const sports = /^trading card singles$|^sports.*cards?/i.test(category);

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
    if (ccg || /non.sport.*card/i.test(category)) {
      return ['Collectibles', 'Other trading cards'];
    }
    if (/keyboards?|keypads?/i.test(category)) return ['Electronics', 'Keyboards & keypads'];
    if (/mice|trackballs?|touchpads?/i.test(category)) return ['Electronics', 'Mice & pointing devices'];
    if (/\bdock(?:ing)?\b/i.test(title) && /thin clients|computers|accessories/i.test(category)) {
      return ['Electronics', 'Docks & adapters'];
    }
    if (/computers?|laptops?|thin clients/i.test(category)) return ['Electronics', 'Computers & accessories'];
    if (/electronics|headphones|speakers|cameras|cell phones/i.test(category)) return ['Electronics', category];
    if (/facial|skincare|skin care|beauty/i.test(text)) return ['Health & Beauty', 'Skincare & beauty equipment'];
    if (/collectibles?|memorabilia|figurines|coins|stamps|antiques/i.test(category)) return ['Collectibles', category];
    if (/toys|games|puzzles/i.test(category)) return ['Toys & Games', category];
    if (/home|garden|furniture|kitchen/i.test(category)) return ['Home & Garden', category];
    if (/clothing|shoes|accessories/i.test(category)) return ['Clothing & Accessories', category];
    return ['Other Finds', category || 'General'];
  };
})();
