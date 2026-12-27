---
name: migrate-html-to-nextjs
description: Modernize multi-page HTML/CSS/JS catalogs with query routes and fetches into Next.js App Router + TypeScript + CSS Modules.
track: framework_modernization
preset_id: html-to-nextjs-app
languages: [html, css, js, ts, tsx]
---

# Skill: Modernize HTML/CSS/JS → Next.js App Router + TS + CSS Modules

## Wave Order (Side-by-Side into `modernized/`)
1. **Wave 1 (`scaffold`):** `next.config.ts`, `tsconfig.json`, `app/layout.tsx`, `app/globals.css`, and design-token CSS Modules.
2. **Wave 2 (`logic_state`):** Shared typed data loaders (`lib/catalog.ts`), types, and API fetch helpers with explicit return types.
3. **Wave 3 (`components`):** Keep components as **Server Components by default**; add `"use client"` strictly at leaf interactive boundaries (filters, cart/bookmark buttons, search inputs).
4. **Wave 4 (`pages_routes`):** Map legacy `index.html` → `app/page.tsx`, `catalog.html` → `app/catalog/page.tsx`, and `detail.html?id=...` → `app/items/[id]/page.tsx` with `generateMetadata` and `notFound()`.
5. **Optional Wave 5 (`cutover`):** Only when requested and approved.

## Hard Guardrails
- No raw DOM APIs (`document.getElementById`, `innerHTML`) or inline event strings.
- Zero hydration mismatches and zero browser console errors under Playwright.
- No `@ts-ignore`, `@ts-expect-error`, or `eslint-disable`.
