'use strict';

// Return SKU strings in UTF-16 code unit order, preserving the input order.
function sortedSkus(items) {
  const skus = items.map(item => item.sku);
  skus.sort();
  return skus;
}

module.exports = { sortedSkus };
