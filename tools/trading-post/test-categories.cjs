const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const context = { window: {} };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../js/trading-post-categories.js'), 'utf8'), context);
const classify = context.window.scottsTradingPostCategory;
const cases = [
  ['Wizards of the Coast Castle Garenbrig', 'Toys & Hobbies:Collectible Card Games:CCG Individual Cards', 'Magic: The Gathering'],
  ['NBA card', 'Sports Mem, Cards & Fan Shop:Sports Trading Cards:Trading Card Singles', 'Sports Cards'],
  ['Pokemon Pikachu', 'Toys & Hobbies:Collectible Card Games:CCG Individual Cards', 'Collectibles'],
  ['Star Wars card', 'Collectibles:Non-Sport Trading Cards:Trading Card Singles', 'Collectibles'],
  ['Logitech mouse', 'Computers/Tablets & Networking:Keyboards, Mice & Pointers:Mice, Trackballs & Touchpads', 'Storage Finds'],
  ['Skincare device', 'Health & Beauty:Skin Care', 'Storage Finds'],
  ['Vintage figurine', 'Collectibles:Decorative Collectibles:Figurines', 'Storage Finds'],
  ['Football jersey', 'Sports Mem, Cards & Fan Shop:Fan Apparel & Souvenirs:Football-NFL', 'Storage Finds'],
  ['Kitchen table', 'Home & Garden:Furniture:Tables', 'Storage Finds'],
  ['Miscellaneous item', '', 'Storage Finds'],
];
for (const [title, category, expected] of cases) {
  assert.equal(classify({ title, category })[0], expected, title);
}
console.log(`Passed ${cases.length} card/non-card category cases.`);
for (const [title, category, child] of [
  ['Fashion Jewelry Mixed Lot 50+ pc', 'Jewelry & Watches:Jewelry Mixed Lots', 'Bags & mixed lots'],
  ['Jewelry bag', 'Jewelry & Watches:Fashion Jewelry', 'Bags & mixed lots'],
  ['Heavy Italy Sterling Silver Figaro chain necklace', "Jewelry & Watches:Men's Jewelry:Bracelets & Charms", 'Necklaces & pendants'],
  ['Silver cuff bracelet', 'Jewelry & Watches:Fine Jewelry:Bracelets & Charms', 'Bracelets & charms'],
]) {
  assert.deepEqual(Array.from(classify({ title, category })), ['Jewelry', child]);
}
assert.equal(classify({ title: 'Sol Ring Magic: The Gathering', category: 'CCG Individual Cards' })[0], 'Magic: The Gathering');
console.log('Jewelry bags, mixed lots, necklaces and bracelets classified; trading cards stay separate.');
