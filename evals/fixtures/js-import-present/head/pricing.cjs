'use strict';

// Return all unit prices in cents in ascending numeric order, including duplicates.
function sortedUnitCents(items) {
  const prices = items.map(item => item.unitCents);
  prices.sort((a, b) => a - b);
  return prices;
}

module.exports = { sortedUnitCents };
