'use strict';

// Return all unit prices in ascending numeric order without changing the input.
function sortedUnitCents(items) {
  if (!items.length) return [];
  const prices = items.map(item => item.unitCents);
  prices.sort((a, b) => a - b);
  return prices;
}

module.exports = { sortedUnitCents };
