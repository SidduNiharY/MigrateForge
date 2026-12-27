---
title: HTML/CSS/JS to React + Vite + Tailwind Migration Guide
clearance: public
preset_id: html-to-react-vite
version: "19"
---

# HTML/CSS/JS → React + Vite + TypeScript + Tailwind Guide

## Pattern Mapping
| Legacy HTML/CSS/JS | React + Vite + TS + Tailwind |
| :--- | :--- |
| Duplicated `<header>` / `<footer>` across HTML files | Shared `Layout` / `Navbar` / `Footer` components |
| `styles.css` CSS variables | Tailwind v4 `@theme` tokens or utility classes |
| `localStorage` + `updateCartBadge()` | `CartContext` provider + `useCart()` hook |
| `document.getElementById("x").innerHTML = ...` | Declarative JSX list rendering with stable `key` |
| `element.addEventListener("click", ...)` | React `onClick={() => ...}` prop |
| `index.html` / `products.html` / `cart.html` | React Router `<Route>` pages |

## Verification Rules
- Zero `document.getElementById`, `document.querySelector`, `innerHTML`, or inline `onclick=` inside `modernized/src/`.
- Preserve `data-testid` attributes so Playwright behavioral parity specs pass unchanged.
