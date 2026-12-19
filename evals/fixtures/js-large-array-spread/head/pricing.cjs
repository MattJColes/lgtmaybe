'use strict';

// Imports may contain hundreds of thousands of items. Empty input returns null.
function cheapestUnitCents(items) {
  if (!items.length) return null;
  return Math.min(...items.map(item => item.unitCents));
}

module.exports = { cheapestUnitCents };
