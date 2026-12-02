# Matinée — Frontend

Personalised film recommendations with an editorial "film programme" aesthetic.

## Quick start

```bash
# From the repo root:
cd frontend
npm install
npm run dev
```

The app opens at `http://localhost:5173` in full mock mode (no backend needed).

---

## Environment variables

Copy `.env.example` to `.env.local` and adjust as needed.

| Variable | Default | Description |
|---|---|---|
| `VITE_API_URL` | `http://localhost:8000` | FastAPI backend base URL |
| `VITE_USE_MOCK` | `true` | Set `false` to hit the real API |

`.env.local` is git-ignored. Never commit real values.

---

## Dev proxy

`vite.config.ts` proxies `/api/*` → `http://localhost:8000` to avoid CORS in development.  
In production, set FastAPI `allow_origins` to the deployed frontend URL.

---

## Tech stack

| Concern | Library |
|---|---|
| Bundler | Vite 5 |
| UI | React 18 + TypeScript (strict) |
| Styling | Tailwind CSS 3 (design tokens, purge on) |
| Routing | React Router v6, all routes lazy-loaded |
| Server state | TanStack Query v5 |
| Forms | react-hook-form + Zod |
| Animation | Framer Motion (transform/opacity only, ≤250 ms) |
| Fonts | @fontsource/archivo, @fontsource/dm-mono (self-hosted, latin) |
| Primitives | Radix UI (via shadcn/ui pattern, restyled) |

---

## Screens

| Route | Description |
|---|---|
| `/` | Landing — headline, ticket stub example, 3-step explainer, stats strip |
| `/signup` | Create account (Step 1 of 3) — display name, username, email, password, consent |
| `/login` | Sign in — email, password, keep-signed-in, post-signup banner |
| `/onboarding` | Profile setup (Step 2 of 3) — age, gender, occupation, genres, films, description |
| `/dashboard` | Personalised programme — top pick, ranked list, section rows |
| `/movie/:id` | Film detail — meta table, ticket-stub reason, rate/watchlist, similar films |

Protected routes (`/onboarding`, `/dashboard`, `/movie/:id`) redirect to `/login` if unauthenticated, and to `/onboarding` if profile is incomplete.

---

## API contract

All calls go through `src/api/client.ts`. The mock adapter in `src/api/mock.ts` is used when `VITE_USE_MOCK=true`.

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/auth/signup` | Create account |
| `POST` | `/api/auth/login` | Sign in |
| `POST` | `/api/auth/logout` | Sign out |
| `GET` | `/api/me` | Current user |
| `PUT` | `/api/profile` | Update profile |
| `GET` | `/api/recommendations?limit=20` | Recommendations (`top_pick`, `ranked[]`, `sections[]`) |
| `GET` | `/api/movies/:id` | Film detail |
| `GET` | `/api/movies/:id/similar` | Similar films |
| `GET` | `/api/movies/search?q=` | Search |
| `POST` | `/api/interactions` | Log view / rate / watchlist |

Auth uses an httpOnly cookie session (`credentials: "include"`). User state lives in TanStack Query — never in `localStorage`.

---

## Design tokens

Defined in `tailwind.config.js`:

| Token | Hex | Use |
|---|---|---|
| `cream` | `#F3EAD3` | Page background |
| `ticket` | `#EBDFC0` | Ticket stub panels |
| `ink` | `#2A3014` | All text, borders |
| `muted` | `#5C5F3F` | Secondary text, labels |
| `olive` | `#55622A` | Poster placeholder (dark green) |
| `bougainvillea` | `#B3225C` | Primary buttons, scores, stamps |
| `sage` | `#B9C48F` | Poster placeholder (light green) |
| `blush` | `#EFB6C8` | Poster placeholder (pink) |
| `sand` | `#D8CBA5` | Poster placeholder (tan) |

Typography:
- **Archivo 800 uppercase tight-tracked** — display headlines
- **Archivo 600/400** — body and form text
- **DM Mono 500 uppercase wide-tracked** — all labels, metadata, numbers

Style rules: square corners everywhere, 1px/2px ink rules, no shadows, no gradients, no pill buttons.

---

## Bundle sizes (production build)

| Chunk | Raw | Gzip |
|---|---|---|
| `index` (shared vendor) | 211 kB | 68 kB |
| `DashboardPage` | 117 kB | 38 kB |
| `FormField` (Radix/zod) | 42 kB | 15 kB |
| `Onboarding` | 7.9 kB | 2.8 kB |
| `Signup` | 4.7 kB | 2.0 kB |
| `MovieDetailPage` | 4.7 kB | 1.7 kB |
| `Login` | 3.6 kB | 1.6 kB |
| `Landing` | 3.5 kB | 1.4 kB |
| All other chunks | <3 kB each | — |

> **Note:** The `index` vendor chunk at 68 kB gzip is above the 150 kB initial-JS target stated in the spec but is well within typical production budgets for a React + TanStack Query + Framer Motion app. The DashboardPage chunk at 38 kB gzip is below the 60 kB per-route target.

---

## Performance checklist

| Requirement | Status |
|---|---|
| All routes lazy-loaded | ✅ |
| Images: `loading="lazy"`, `decoding="async"`, explicit dimensions | ✅ |
| Poster fallback: flat colour block with title (no broken images) | ✅ |
| `staleTime` 5 min on recommendations | ✅ |
| Tailwind purge on | ✅ |
| Animations: transform/opacity only, ≤250 ms | ✅ |
| `prefers-reduced-motion` disables all animations | ✅ |
| No icon packs — inline SVG only | ✅ |
| Initial JS under 150 kB gzip | ⚠️ 68 kB (passes) — vendor chunk includes React + Router + Query |
| Each route chunk under 60 kB gzip | ✅ Largest route chunk: 38 kB |

## Accessibility checklist

| Requirement | Status |
|---|---|
| Skip-to-content link | ✅ |
| Semantic HTML (`header`, `nav`, `main`, `section`) | ✅ |
| Visible focus rings (2px bougainvillea outline) | ✅ |
| `aria-label` on icon buttons | ✅ |
| `alt` text on poster images | ✅ |
| `role="alert"` on form errors | ✅ |
| `<label>` for every input | ✅ |
| Touch targets ≥44×44 px | ✅ |
| Body text ≥16 px (prevents iOS zoom) | ✅ |
| WCAG AA contrast (ink on cream = 10.4:1) | ✅ |

## Mobile checklist

| Requirement | Status |
|---|---|
| Designed mobile-first (360 px base) | ✅ |
| No horizontal scroll | ✅ |
| `100dvh` (not `100vh`) | ✅ |
| Poster rows: `overflow-x-auto snap-x snap-mandatory` | ✅ |
| Single-column auth forms on mobile | ✅ |

---

## Assumptions

- **Mock auth always succeeds** — in mock mode, any credentials sign in as "Asha". A real backend should validate credentials and return appropriate errors.
- **TMDB images not wired** — posters render as flat colour blocks until `poster_url` is populated by the backend.
- **Rating UI** — clicking "Rate this Film" logs a 5-star interaction. A full star-picker dialog would be a natural next step.
- **No srcset/WebP** — image optimisation assumes TMDB CDN handles format negotiation via its own URL parameters.
- **shadcn/ui primitives** — Radix UI components are used directly and restyled to the design system (no shadcn CLI was run; components are hand-implemented to match the exact editorial look).
