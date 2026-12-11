# PasalVA Frontend

The PasalVA legal intelligence workspace: React 19 + Vite + Tailwind CSS 4.

## Commands

```bash
npm install
npm run dev       # http://localhost:5190, proxies to http://127.0.0.1:8050
npm run build     # production build in dist/
npm run preview   # serve the production build
npm run test      # node:test checks for shared utilities/navigation
npm run lint
```

Set `VITE_BACKEND_ORIGIN` when the backend is not on port 8050 and
`VITE_API_BASE_URL` only when the API is not proxied by Vite/nginx.

## Structure

- `src/App.jsx` — application shell, theme resolution, responsive navigation,
  persistent preferences and voice drawer.
- `src/pages/` — Overview, Research, Documents, Graph, Compliance, History,
  Benchmark, Data Sources, Monitoring, Models, Settings, Documentation.
- `src/components/layout/` — sidebar, top bar and voice accessibility panel.
- `src/components/ui/` — design-system primitives, icon set, Markdown renderer
  and toast notifications.
- `src/lib/api.js` — the only place that knows API paths.
- `src/hooks/` — async data lifecycle, persistent local state and existing
  chat/voice hooks.

## UX contracts

- Loading, empty and error states are rendered for every data surface.
- Research answers keep statutory text and AI interpretation visually separate.
- Evidence shows provenance, legal status, retrieval channel and score; source
  classes distinguish primary legislation, implementing regulations, court
  decisions, secondary commentary and demonstration data.
- The sidebar, theme and research defaults persist per browser. The admin key is
  kept only in `sessionStorage` and cleared when the tab closes.
- Mobile uses a drawer and a compact bottom navigation; the evidence panel is
  full-width on small screens.

The production nginx config proxies `/chat`, `/legal`, `/api`, `/history`,
`/admin`, `/health` and `/ready` to the backend and serves the SPA fallback.