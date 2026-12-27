---
title: HTML/CSS/JS to Next.js App Router Migration Guide
clearance: public
preset_id: html-to-nextjs-app
version: "15"
---

# HTML/CSS/JS → Next.js App Router + TS + CSS Modules Guide

## Pattern Mapping
| Legacy HTML/CSS/JS | Next.js App Router |
| :--- | :--- |
| `index.html` | `app/page.tsx` (Server Component) |
| `catalog.html` | `app/catalog/page.tsx` + client filter island |
| `detail.html?id=abc` | `app/items/[id]/page.tsx` (dynamic route segment) |
| `fetch("data/items.json")` in `DOMContentLoaded` | Typed async loader in `lib/catalog.ts` |
| Global `styles.css` | `app/globals.css` + scoped `*.module.css` |

## Server vs Client Component Rule
- Keep layouts and data-fetching pages as **Server Components**.
- Add `"use client"` strictly to interactive leaves (dropdown filters, stateful search inputs).
- Missing dynamic item IDs must call `notFound()` from `next/navigation`.
