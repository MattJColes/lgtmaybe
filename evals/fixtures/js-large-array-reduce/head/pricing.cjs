'use strict';

// Imports may contain hundreds of thousands of items. Empty input returns null.
function cheapestUnitCents(items) {
  if (!items.length) return null;
  return items.reduce((min, item) => Math.min(min, item.unitCents), Infinity);
}

module.exports = { cheapestUnitCents };
