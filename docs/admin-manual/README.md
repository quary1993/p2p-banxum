# BANXUM Admin Console — Operations Manual

A visual, beginner-oriented training manual for new operations staff. It teaches
the BANXUM peer-to-peer lending model from zero and walks through every screen of
the internal admin console (`/admin`) with **annotated screenshots** (numbered
badges + arrows pointing at real UI elements), **end-to-end workflows**, and a
**glossary**.

- **Deliverable:** [`BANXUM-Admin-Manual.pdf`](BANXUM-Admin-Manual.pdf) (86 pages)
- **On-screen version:** `manual.html` (same content; annotations are live SVG)

## Status (2026-12-04)

The manual was written again on 4 December 2026, in simplified technical English (ASD-STE100 style), and checked
against the code of the branch `fix/qa-dec4-edit-forms`:

- All figures are new captures of the preview build (`capture.mjs`). A figure item is found by its text
  (`target`, with an optional `role` and `nth`), not by its index, so a new capture does not move the annotations.
  `render.mjs` stops with a list when an annotation finds no item.
- Each screen file in `content/` was written again from the current panels and services. New: `screen-qa.json`
  (QA mode), the task view, the IBAN verification card, failed returns, settlement calendars, the Swiss UID and
  creditor mode, the borrower story, the credit file, the preview as investor, all Manage actions of a direct loan,
  the Default declaration (never automatic), Late from day 15 and Default from day 60. Cards that show data only
  with live data are described as text parts (`textParts`).
- Removed because they are no longer true: the payout instruction form, the reminders on days 25/46/53/58/59/60,
  Late from day 5 and Default from day 16, the account access form on Compliance, the approval of secondary listings.
- `flows.json` has 19 procedures; `primer.json` and `glossary.json` were written again.
- Updated 7 December 2026 (QA): Credit file > Documents has "Upload document" (new figure `loans-credit-file-upload`) and the check of a document; the Swiss UID of a borrower with an open financing or external debt cannot be replaced or removed. All figures were captured again (89).
- Updated 7 December 2026 (owner decisions): "Create loan draft" and "Edit loan" show "Borrower success fee (%)" (0% to 10%, standard 2%, changeable while the loan is a draft). All figures were captured again (89).
- The PDF was built on Linux (`CHROME=/usr/bin/google-chrome bash scripts/build.sh`, `MANUAL_DATE="4 December
  2026"`). Liberation Sans has the same metrics as Helvetica, so the layout is the same as a build on a Mac.

The files `content/verify-*.json` and `scripts/author*.workflow.js` are from the first authoring of the manual
(November 2026). They do not describe the current content.

## What's inside the manual

1. Part 1 — The BANXUM model (the primer)
2. Part 2 — Getting into the console (sign-in, layout, preview and live data, how to read the figures)
3. Sections 3–11 — One section for each area of the console: Daily dashboard, Tasks, Users, Compliance,
   Finance ops, Loans, Reports, QA mode, Superadmin settings
4. Section 12 — Procedures (19 step-by-step procedures)
5. Section 13 — Glossary and quick reference (terms, statuses, dashboard queues)

## How it was built

The content is **grounded in the real codebase** (it was authored by reading the
actual backend services/models and frontend panels) and the screenshots are
**real captures of the running admin console in preview mode**, so arrows land on
the exact pixels of each element.

```
figures/                 captured screenshots + manifest.json (element coordinates)
figures/annotated/       flattened annotated figures (screenshot + arrows baked in)
content/                 authored content slices (JSON): primer, glossary,
                         screen-<key>, flows, plus accuracy verification notes
scripts/                 the build pipeline (see below)
manual.html              annotated HTML (live SVG overlays) — view in a browser
manual-print.html        print-safe HTML (SVGs replaced by flat PNGs) [regenerated]
BANXUM-Admin-Manual.pdf  the final manual
```

### Pipeline (`scripts/`)

| step | script | what it does |
|------|--------|--------------|
| capture | `capture.mjs` | drives the running admin console via Chrome DevTools, saves a screenshot per card **and** the exact CSS-pixel rect + text of every element (`figures/manifest.json`) |
| author | `author.workflow.js`, `author-fill.workflow.js` | multi-agent authoring of the content slices, grounded in the code, with an adversarial accuracy-verification pass |
| render | `render.mjs` | assembles `manual.html`: each figure gets an SVG overlay drawing a highlight box + numbered badge + arrow for every annotated element (positions come from the manifest) |
| rasterize | `rasterize.mjs` | screenshots each annotated figure to a flat PNG (`figures/annotated/`) — headless Chrome crashes when *printing* many inline SVGs |
| print-safe | `build-print.mjs` | rebuilds the HTML with `<img>` flats instead of SVG |
| split | `split-print.mjs` | splits into image-bounded chunks (Chrome also crashes printing too many images at once) |
| to-pdf | `to-pdf.mjs` | prints one chunk to PDF (Chrome `printToPDF`, custom page size) |
| merge | `merge.py` | concatenates the chunk PDFs and drops blank pages |

### Rebuild

Requires Google Chrome and [`uv`](https://docs.astral.sh/uv/). From this folder:

```bash
bash scripts/build.sh
```

This rebuilds `BANXUM-Admin-Manual.pdf` from the existing `figures/` and
`content/` (no running app needed). To re-capture screenshots or re-author
content, run `capture.mjs` against a running preview build
(`VITE_PREVIEW=true npm run dev` in `frontend/`, or a preview build served on a
port: `MANUAL_APP_URL=http://127.0.0.1:4173 node scripts/capture.mjs <browser websocket URL>`).

## Notes

- Screenshots are from **preview mode**, so every name, amount, IBAN and ID shown
  is invented demo data — safe to share for training.
- The content was checked against the code of 4 December 2026. When a panel or a rule changes, update the
  screen file and capture the figures again.
