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
