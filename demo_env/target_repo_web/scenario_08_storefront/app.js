// Legacy storefront DOM rendering logic (target for React + Vite + Tailwind migration).
var PRODUCTS = [
  { id: "kb-1", name: "Forge Mechanical 75%", category: "keyboards", price: 149, featured: true },
  { id: "au-1", name: "Studio Monitor Headphones", category: "audio", price: 199, featured: true },
  { id: "dk-1", name: "Walnut Desk Mat", category: "desk", price: 49, featured: true },
  { id: "kb-2", name: "Low-Profile Split Keyboard", category: "keyboards", price: 229, featured: false }
];

function renderProductCards(targetId, items) {
  var container = document.getElementById(targetId);
  if (!container) return;
  container.innerHTML = "";
  items.forEach(function (product) {
    var card = document.createElement("article");
    card.className = "card";
    card.innerHTML =
      "<h3>" + product.name + "</h3>" +
      "<p>$" + product.price.toFixed(2) + "</p>" +
      '<button class="btn-primary" data-testid="add-' + product.id + '">Add to Cart</button>';
    var btn = card.querySelector("button");
    btn.addEventListener("click", function () {
      addToCart(product);
    });
    container.appendChild(card);
  });
}

function wireProductFilters() {
  var search = document.getElementById("search-input");
  var category = document.getElementById("category-filter");
  if (!search || !category) return;

  function applyFilters() {
    var q = search.value.trim().toLowerCase();
    var cat = category.value;
    var filtered = PRODUCTS.filter(function (p) {
      var matchesCat = cat === "all" || p.category === cat;
      var matchesQuery = !q || p.name.toLowerCase().indexOf(q) !== -1;
      return matchesCat && matchesQuery;
    });
    renderProductCards("product-grid", filtered);
  }

  search.addEventListener("input", applyFilters);
  category.addEventListener("change", applyFilters);
  applyFilters();
}

function renderCartPage() {
  var list = document.getElementById("cart-items");
  var totalEl = document.getElementById("cart-total");
  var checkoutBtn = document.getElementById("checkout-btn");
  var messageEl = document.getElementById("checkout-message");
  if (!list || !totalEl) return;

  function draw() {
    var cart = getCart();
    list.innerHTML = "";
    var total = 0;
    if (cart.length === 0) {
      list.innerHTML = "<p>Your cart is empty.</p>";
    } else {
      cart.forEach(function (item) {
        total += item.price * item.qty;
        var row = document.createElement("div");
        row.className = "cart-row";
        row.innerHTML =
          "<span>" + item.name + " x " + item.qty + "</span>" +
          '<button class="btn-primary" data-testid="remove-' + item.id + '">Remove</button>';
        row.querySelector("button").addEventListener("click", function () {
          removeFromCart(item.id);
          draw();
        });
        list.appendChild(row);
      });
    }
    totalEl.textContent = "$" + total.toFixed(2);
  }

  if (checkoutBtn && messageEl) {
    checkoutBtn.addEventListener("click", function () {
      clearCart();
      draw();
      messageEl.textContent = "Order placed successfully!";
    });
  }
  draw();
}

document.addEventListener("DOMContentLoaded", function () {
  updateCartBadge();
  renderProductCards(
    "featured-grid",
    PRODUCTS.filter(function (p) { return p.featured; })
  );
  wireProductFilters();
  renderCartPage();
});
