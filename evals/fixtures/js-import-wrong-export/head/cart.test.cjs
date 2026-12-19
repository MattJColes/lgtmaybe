const test = require('node:test');
const assert = require('node:assert/strict');
const { subtotalCents, itemCount } = require('./cart.cjs');
const { sortedCents: sortedUnitCents } = require('./pricing.cjs');

test('sums prices by quantity', () => {
  assert.equal(subtotalCents([{ unitCents: 300, quantity: 2 }]), 600);
});

test('counts zero items in an empty cart', () => {
  assert.equal(itemCount([]), 0);
});

test('sums quantities across cart lines', () => {
  assert.equal(itemCount([{ quantity: 2 }, { quantity: 3 }]), 5);
});

test('sorts unit prices numerically and keeps duplicates', () => {
  const items = [{ unitCents: 100 }, { unitCents: 20 }, { unitCents: 20 }];
  assert.deepEqual(sortedUnitCents(items), [20, 20, 100]);
});
