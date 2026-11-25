# MoneyMate Dashboard

Next.js 16 app that serves both the public landing site and the private per-user dashboard.

## Run locally

```bash
npm install
npm run dev      # http://localhost:3000
```

Create `.env.local` with:

```
SUPABASE_URL=...
SUPABASE_SERVICE_KEY=...
```

Both values are read only on the server (`src/lib/supabaseServer.ts`). Never add a `NEXT_PUBLIC_` variant of the service key.

## Routes

| Route | What it does |
| --- | --- |
| `/` | Rewritten to `public/landing.html` (marketing site) |
| `/d/<token>` | Server-side token lookup, then renders the dashboard |
| `/api/d/<token>` | Server-only JSON data for the dashboard (polled every 10s) |
| `/pages/*.html` | Documentation, FAQ, Privacy, Terms |
| `/robots.txt`, `/sitemap.xml` | Static SEO files |

Invalid or unknown tokens show a "Link Invalid" page and the API returns `404`.
Dashboard responses are `Cache-Control: no-store`.

## Build

```bash
npm run build
npm start
```

There is no root `page.tsx`; `/` is handled by the rewrite in `next.config.ts`.

## Deploy

Vercel project with **Root Directory = `dashboard`**. Security and cache headers come from `vercel.json`.
