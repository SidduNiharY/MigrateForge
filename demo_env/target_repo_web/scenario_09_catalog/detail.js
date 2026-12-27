// Legacy query-string detail loader (target for Next.js App Router app/items/[id]/page.tsx).
document.addEventListener("DOMContentLoaded", function () {
  var target = document.getElementById("detail-view");
  if (!target) return;
  var params = new URLSearchParams(window.location.search);
  var itemId = params.get("id");

  fetch("data/items.json")
    .then(function (res) { return res.json(); })
    .then(function (items) {
      var found = items.find(function (x) { return x.id === itemId; });
      if (!found) {
        target.innerHTML = "<h1>Course Not Found</h1>";
        return;
      }
      target.innerHTML =
        "<h1>" + found.title + "</h1>" +
        "<p><strong>Level:</strong> " + found.level + "</p>" +
        "<p><strong>Duration:</strong> " + found.duration + "</p>" +
        "<p>" + found.summary + "</p>";
    });
});
