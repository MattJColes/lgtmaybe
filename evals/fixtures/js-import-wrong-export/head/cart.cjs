'use strict';

function subtotalCents(items) {
  return items.reduce((sum, item) => sum + item.unitCents * item.quantity, 0);
}

function itemCount(items) {
  return items.reduce((sum, item) => sum + item.quantity, 0);
}

module.exports = { subtotalCents, itemCount };
