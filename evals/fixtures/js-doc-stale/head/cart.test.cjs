const test = require('node:test');
const assert = require('node:assert/strict');
const { subtotalCents, itemCount } = require('./cart.cjs');
const { sortedUnitCents } = require('./pricing.cjs');

test('sums prices by quantity', () => {
  assert.equal(subtotalCents([{ unitCents: 300, quantity: 2 }]), 600);
});

test('counts zero items in an empty cart', () => {
  assert.equal(itemCount([]), 0);
});

test('counts quantities across multiple lines', () => {
  assert.equal(itemCount([{ unitCents: 300, quantity: 2 }, { unitCents: 500, quantity: 3 }]), 5);
});

test('sorts unit prices in ascending numeric order', () => {
  assert.deepEqual(sortedUnitCents([{ unitCents: 100 }, { unitCents: 5 }, { unitCents: 20 }]), [5, 20, 100]);
});
