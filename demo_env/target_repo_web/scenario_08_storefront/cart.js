// Legacy cart persistence module using localStorage and direct DOM updates.
var CART_STORAGE_KEY = "forgemart_cart";

function getCart() {
  try {
    var raw = localStorage.getItem(CART_STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch (err) {
    return [];
  }
}

function saveCart(items) {
  localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(items));
  updateCartBadge();
}

function addToCart(product) {
  var cart = getCart();
  var existing = null;
  for (var i = 0; i < cart.length; i++) {
    if (cart[i].id === product.id) {
      existing = cart[i];
      break;
    }
  }
  if (existing) {
    existing.qty += 1;
  } else {
    cart.push({ id: product.id, name: product.name, price: product.price, qty: 1 });
  }
  saveCart(cart);
}

function removeFromCart(productId) {
  var cart = getCart().filter(function (item) {
    return item.id !== productId;
  });
  saveCart(cart);
}

function clearCart() {
  saveCart([]);
}

function updateCartBadge() {
  var el = document.getElementById("cart-count");
  if (!el) return;
  var total = getCart().reduce(function (sum, item) {
    return sum + item.qty;
  }, 0);
  el.textContent = String(total);
}
