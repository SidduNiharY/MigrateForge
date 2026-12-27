// Legacy imperative DOM / jQuery-style dashboard (Scenario 10).
// Target: React + Vite + TypeScript + Zustand store with zero raw DOM leaks.
var globalTickets = [
  { id: 1, title: "Upgrade Pydantic V1 validators", status: "open" },
  { id: 2, title: "Audit FalkorDB wave edges", status: "resolved" },
  { id: 3, title: "Enable Presidio cloud redaction", status: "open" }
];
var nextTicketId = 4;

function loadRemoteTickets() {
  if (typeof $ !== "undefined" && $.ajax) {
    $.ajax({
      url: "/api/tickets",
      method: "GET",
      success: function (rows) {
        if (Array.isArray(rows) && rows.length > 0) {
          globalTickets = rows;
          renderTickets();
        }
      }
    });
  }
}

function renderTickets() {
  var tbody = document.getElementById("ticket-tbody");
  var filterEl = document.getElementById("status-filter");
  var openCountEl = document.getElementById("open-count");
  if (!tbody) return;

  var filter = filterEl ? filterEl.value : "all";
  var visible = globalTickets.filter(function (t) {
    return filter === "all" || t.status === filter;
  });

  tbody.innerHTML = "";
  visible.forEach(function (ticket) {
    var tr = document.createElement("tr");
    tr.setAttribute("data-testid", "ticket-row-" + ticket.id);
    tr.innerHTML =
      "<td>" + ticket.id + "</td>" +
      "<td>" + ticket.title + "</td>" +
      "<td>" + ticket.status + "</td>" +
      '<td><button onclick="toggleTicket(' + ticket.id + ')">Toggle</button> ' +
      '<button onclick="deleteTicket(' + ticket.id + ')">Delete</button></td>';
    tbody.appendChild(tr);
  });

  if (openCountEl) {
    var openCount = globalTickets.filter(function (t) {
      return t.status === "open";
    }).length;
    openCountEl.textContent = "Open: " + openCount;
  }
}

function createTicket() {
  var input = document.getElementById("ticket-title");
  if (!input || !input.value.trim()) return;
  globalTickets.push({
    id: nextTicketId++,
    title: input.value.trim(),
    status: "open"
  });
  input.value = "";
  renderTickets();
}

function toggleTicket(id) {
  for (var i = 0; i < globalTickets.length; i++) {
    if (globalTickets[i].id === id) {
      globalTickets[i].status = globalTickets[i].status === "open" ? "resolved" : "open";
      break;
    }
  }
  renderTickets();
}

function deleteTicket(id) {
  globalTickets = globalTickets.filter(function (t) {
    return t.id !== id;
  });
  renderTickets();
}

function filterTickets() {
  renderTickets();
}

document.addEventListener("DOMContentLoaded", function () {
  loadRemoteTickets();
  renderTickets();
});
