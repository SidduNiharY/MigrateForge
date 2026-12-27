---
name: migrate-html-to-react
description: Modernize multi-page Vanilla HTML/CSS/JS apps into side-by-side React + Vite + TypeScript + Tailwind CSS with behavioral parity.
track: framework_modernization
preset_id: html-to-react-vite
languages: [html, css, js, ts, tsx]
---

# Skill: Modernize HTML/CSS/JS → React + Vite + TypeScript + Tailwind

## Wave Order (Side-by-Side into `modernized/`)
1. **Wave 1 (`scaffold`):** `package.json`, `vite.config.ts`, `tsconfig.json`, `index.html`, Tailwind v4 tokens extracted from legacy `styles.css`, and base layout shell.
2. **Wave 2 (`logic_state`):** Typed domain models, storage/API adapters, and `CartContext` / hooks decoupled from DOM APIs.
3. **Wave 3 (`components`):** Reusable typed components (`Navbar`, `ProductCard`, `CartSummary`, `Footer`) with semantic accessibility attributes and `data-testid` parity.
4. **Wave 4 (`pages_routes`):** `HomePage`, `ProductsPage`, `CartPage` wired via client routing and shared context.
5. **Optional Wave 5 (`cutover`):** Promote `modernized/` cleanly only if `include_cutover_wave=true` and explicitly approved.

## Hard Guardrails
- **Zero Raw DOM Leaks:** No `document.getElementById`, `document.querySelector`, `innerHTML`, `dangerouslySetInnerHTML`, or inline `onclick=` handlers inside `modernized/src/`.
- **Zero Suppressions:** No `@ts-ignore`, `@ts-expect-error`, or `eslint-disable`.
- **3-Layer Gate:** Must pass `tsc --noEmit`, ESLint, `vite build`, zero-AST-leak scan, Playwright E2E parity with zero console errors, and generate desktop + mobile screenshots.
