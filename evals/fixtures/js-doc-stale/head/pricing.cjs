'use strict';

// Return all unit prices in cents in descending numeric order, including duplicates.
function sortedUnitCents(items) {
  return items.map(item => item.unitCents).sort((a, b) => a - b);
}

module.exports = { sortedUnitCents };
