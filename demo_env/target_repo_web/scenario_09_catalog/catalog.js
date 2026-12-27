// Legacy catalog loader using fetch() and direct DOM manipulation.
var catalogItems = [];

function renderCatalog(items) {
  var list = document.getElementById("catalog-list");
  if (!list) return;
  list.innerHTML = "";
  items.forEach(function (item) {
    var card = document.createElement("div");
    card.className = "card";
    card.innerHTML =
      "<h3>" + item.title + "</h3>" +
      "<p>Level: " + item.level + " | " + item.duration + "</p>" +
      '<a class="btn" href="detail.html?id=' + encodeURIComponent(item.id) + '" data-testid="detail-' + item.id + '">View Details</a>';
    list.appendChild(card);
  });
}

document.addEventListener("DOMContentLoaded", function () {
  var filter = document.getElementById("level-filter");
  fetch("data/items.json")
    .then(function (res) { return res.json(); })
    .then(function (data) {
      catalogItems = data;
      renderCatalog(catalogItems);
    });

  if (filter) {
    filter.addEventListener("change", function () {
      var level = filter.value;
      var filtered = catalogItems.filter(function (item) {
        return level === "all" || item.level === level;
      });
      renderCatalog(filtered);
    });
  }
});
