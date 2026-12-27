---
title: jQuery and Imperative DOM to React + Zustand Migration Guide
clearance: public
preset_id: jquery-dom-to-react-zustand
version: "5"
---

# jQuery / Imperative DOM → React + Vite + TS + Zustand Guide

## Old → New API Table
| Legacy jQuery / DOM | React + Zustand |
| :--- | :--- |
| `var globalTickets = [...]` | `create<DashboardState>()(...)` Zustand store |
| `$.ajax({ url, method, success })` | `async` store action using `fetch()` with error state |
| `document.getElementById("tbody").innerHTML = ...` | Declarative `<tbody>{visible.map(...)}</tbody>` |
| `<button onclick="toggleTicket(1)">` | `<button onClick={() => toggleTicket(ticket.id)}>` |
| `<select onchange="filterTickets()">` | Controlled `<select value={filter} onChange={...}>` |
| `nextTicketId++` global counter | Immutable state update inside Zustand action |

## Guardrails
- Zero `$`, `jQuery`, `$.ajax`, `var`, `innerHTML`, or inline `onclick=`/`onchange=` in `modernized/src/`.
- Must pass Playwright parity with zero browser console errors.
