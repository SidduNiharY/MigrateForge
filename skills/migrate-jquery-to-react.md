---
name: migrate-jquery-to-react
description: Modernize imperative jQuery/DOM dashboards ($.ajax, getElementById, inline onclick, global var state) into React + Vite + TS + Zustand.
track: framework_modernization
preset_id: jquery-dom-to-react-zustand
languages: [html, css, js, ts, tsx]
---

# Skill: Modernize jQuery / Imperative DOM → React + Vite + TS + Zustand

## Wave Order (Side-by-Side into `modernized/`)
1. **Wave 1 (`scaffold`):** Vite + React + TS + Zustand setup, global tokens, and dashboard layout shell.
2. **Wave 2 (`logic_state`):** Replace global `var` state and `$.ajax(...)` callbacks with a typed Zustand store (`useDashboardStore`) and `fetch`-based async actions with explicit loading/error states.
3. **Wave 3 (`components`):** Extract `KpiBar`, `FilterControls`, `TicketTable`, `TicketModal`, and `StatusBadge` using declarative React props and event handlers (`onClick`, `onChange`).
4. **Wave 4 (`pages_routes`):** Wire `DashboardPage` to Zustand selectors and preserve all filter, sort, create, toggle-status, and delete workflows.

## Old → New Mapping
| Legacy jQuery / DOM | React + Zustand |
| :--- | :--- |
| `var tickets = [];` | `useDashboardStore` state slice |
| `$.ajax({ url, success })` | `async` store action using `fetch()` + `try/catch` |
| `document.getElementById("x").innerHTML = ...` | Declarative JSX rendered from state |
| `<button onclick="deleteRow(1)">` | `<button onClick={() => deleteTicket(id)}>` |
| `$(".row").hide()` | Derived filtered array in React/Zustand |

## Hard Guardrails
- Zero `$`, `jQuery`, `$.ajax`, `document.getElementById`, `innerHTML`, `var`, or inline `onclick=` remaining in `modernized/src/`.
- Must pass `tsc --noEmit`, ESLint, `vite build`, and Playwright interaction parity with zero console errors.
