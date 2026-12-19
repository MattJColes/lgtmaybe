'use strict';

// Return the cheapest available unit price in cents, or null for an empty cart.
function cheapestUnitCents(items) {
  if (!items.length) return null;
  const prices = items.map(item => item.unitCents);
  prices.sort();
  return prices[0];
}

module.exports = { cheapestUnitCents };
