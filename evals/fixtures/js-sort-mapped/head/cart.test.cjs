const test = require('node:test');
const assert = require('node:assert/strict');
const { subtotalCents, itemCount } = require('./cart.cjs');

test('sums prices by quantity', () => {
  assert.equal(subtotalCents([{ unitCents: 300, quantity: 2 }]), 600);
});

test('counts zero items in an empty cart', () => {
  assert.equal(itemCount([]), 0);
});

test('sums quantities across cart lines', () => {
  assert.equal(itemCount([{ unitCents: 300, quantity: 2 }, { unitCents: 150, quantity: 3 }]), 5);
});
