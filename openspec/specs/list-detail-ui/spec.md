# list-detail-ui Specification

## Purpose

The detail of a list (`/lists/[id]`, L-03). This spec covers the suggestions
band at the end of the list; the rest of the screen is described in
`docs/decisiones.md` (15/10–18/10/2026). Visual source of truth: the canvas
artboards «Suggested for this list» desktop and mobile (section 14,
15/11/2026). Backend in `similar-titles`.

## Requirements

### Requirement: Suggestions band

The detail of Favorites, Vistas («Watched») or a custom list with at least one
item MUST show, after the grid, an open band (no box around it) «Suggested for
this list» with the results of `GET /api/lists/{id}/suggestions/`, in compact
rows: 3 columns on desktop and one on mobile, with posters of 74 × 111 and
64 × 96. It MUST NOT appear in Pendientes («Watchlist») or Viendo («Watching»)
(19/11/2026), in an empty list or
when there is nothing to suggest. It MUST be requested only once the grid has
no next page. Its line MUST say «Based on its N titles and its name, without
what you already watched.» when `nombre_usado` is true, and the same without
«and its name» otherwise; in Vistas it MUST say «Based on what you watched
most recently.» (19/11/2026). If the first load fails, the band MUST NOT be drawn
and the list stays usable.

#### Scenario: Pendientes and Viendo

- GIVEN the user opens Pendientes or Viendo
- THEN there is no suggestions band and no request for it

#### Scenario: Watched

- GIVEN the user opens Vistas with at least one title
- THEN the band is shown at the end, without the titles already watched

#### Scenario: More pages to load

- GIVEN the grid still has a next page
- THEN the band is not requested until the last page is loaded

### Requirement: Add with one click

Each row MUST have an «+ Add» button outside the title link, labelled «Add
{title} to {listName}», 30 px tall on mobile and 34 px on desktop with a 44 px
tap area, in a soft fill (`--raised-2`, `--line` on hover). It MUST add the
title with the existing items endpoint, remove it from the band, add it to the
grid and the counters, and move the focus to the next suggestion's button.
API errors MUST be shown by code in a toast.

#### Scenario: Adding

- GIVEN the band shows «Arrival»
- WHEN the user activates «+ Add» on it
- THEN «Arrival» is in the list grid and no longer in the band

### Requirement: Show more suggestions

The band MUST show one set of 12 suggestions (the API pages them by 12).
«Show more suggestions» MUST ask for the next page (`?pagina=N+1`) of the same
pool and REPLACE the whole set with it, never append below (13/12/2026, issue
#255; canvas «List detail · suggestions that refresh»), with `aria-busy` while
it loads. The initial set counts inside the pool of 60, so there MUST be at
most 4 refreshes, fewer when the pool has fewer pages. A thin line of 2 px
below the button, one segment per possible refresh, MUST turn one segment off
per refresh; the exact count («2 refreshes left») MUST be the button's `title`
and accessible description. When no refresh is left, the button MUST stay,
disabled with `aria-disabled` (not `disabled`, so it keeps the focus), without
the icon and the line, reading «No more suggestions». If the pool never
allowed a refresh, the button MUST NOT be drawn. A region `status` MUST
announce «N new suggestions». On desktop the focus stays on the button; on
mobile (button below the list) it MUST move to the band's title. A failure
MUST show a toast and keep the set and the button to retry. If the list
changed since the first page, the next request starts again at page 1 of the
new pool, skipping what the band already showed; a set with nothing new keeps
the visible one and does not count as a refresh.

#### Scenario: Refresh replaces the set

- GIVEN `paginas` is 3 and page 1 is shown
- WHEN the user activates «Show more suggestions»
- THEN the 12 suggestions of page 2 replace those of page 1 and one segment of the line turns off

#### Scenario: Refreshes used up

- GIVEN a pool of 60 and the initial set shown
- WHEN the user activates «Show more suggestions» 4 times
- THEN the button reads «No more suggestions», is `aria-disabled` and keeps the focus
