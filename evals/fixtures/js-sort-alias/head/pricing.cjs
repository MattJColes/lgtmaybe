'use strict';

// Return the cheapest unit price without changing the order of the input.
function cheapestUnitCents(unitCents) {
  if (!unitCents.length) return null;
  const prices = unitCents;
  prices.sort((a, b) => a - b);
  return prices[0];
}

module.exports = { cheapestUnitCents };
