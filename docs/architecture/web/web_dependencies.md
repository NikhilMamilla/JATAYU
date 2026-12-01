# Web dependencies (Rishith owns `web/package.json` and `web/package-lock.json`)
Checked live on **Tue 1 Dec 2026** with `npm view` inside the web container (Node v26.13.1, npm 11.20.0).
Rules: exact versions (no `^`/`~`), permissive licences only, no UI kits / CSS frameworks / state libraries / analytics,
`npm ci` after the lockfile exists, never `npm install <pkg>` to "try" something.
**Freshness rule (supply-chain caution):** pin the newest stable version that is **at least 14 days old** on the day of
choosing (published on or before 17 Nov 2026). The newest version on 1 Dec is listed so the gap is visible.

| Package | Pinned | Published | Licence | Newest on 1 Dec | Kind | Why |
|---|---|---|---|---|---|---|
| react | 19.3.1 | 2026-10-14 | MIT | 19.3.1 | runtime | UI library |
| react-dom | 19.3.1 | 2026-10-14 | MIT | 19.3.1 | runtime | DOM renderer (peer `react ^19.3.1`) |
| react-router-dom | 7.18.5 | 2026-10-27 | MIT | 7.18.7 (24 Nov, too new) | runtime | routing + protected routes |
| typescript | 5.9.3 | 2025-09-30 | Apache-2.0 | 7.0.2 | dev | type checking, `strict`. **Held on 5.x**: `openapi-typescript` 7.13.0 declares peer `typescript ^5.x`; 7.x would break `npm ci` |
| vite | 8.3.8 | 2026-11-11 | MIT | 8.4.0 (26 Nov, too new) | dev | dev server, `/api` proxy |
| @vitejs/plugin-react | 6.3.0 | 2026-11-09 | MIT | 6.3.0 | dev | JSX / React refresh (peer `vite ^8`) |
| vitest | 5.1.0 | 2026-11-02 | MIT | 5.1.2 (25 Nov, too new) | dev | unit tests (peer `vite ^6 or ^7 or ^8`) |
| jsdom | 31.0.1 | 2026-11-13 | MIT | 31.0.1 | dev | DOM for component tests (node `>=26` ok) |
| @testing-library/react | 16.3.3 | 2026-08-27 | MIT | 16.3.3 | dev | render components in tests |
| @testing-library/dom | 10.4.2 | 2026-09-13 | MIT | 10.4.2 | dev | **required peer** of @testing-library/react 16 (not in the original list) |
| @testing-library/user-event | 14.6.12 | 2026-11-16 | MIT | 14.6.13 (18 Nov, too new) | dev | realistic clicks/typing in tests |
| openapi-typescript | 7.13.0 | 2026-02-11 | MIT | 7.13.0 | dev | generates `src/api/schema.d.ts` from the API's OpenAPI snapshot |
| @types/react | 19.3.0 | 2026-09-09 | MIT | 19.3.3 (25 Nov, too new) | dev | React types for `strict` TS (not in the original list; needed) |
| @types/react-dom | 19.3.0 | 2026-09-09 | MIT | 19.3.0 | dev | react-dom types (not in the original list; needed) |

Deliberately NOT added: ESLint (optional in Week 1), `@types/node` (the Vite config reads env vars without it),
`@testing-library/jest-dom` (plain assertions are enough), any CSS framework or component kit.
Transitive dependencies are fixed by `package-lock.json`. `npm audit` result: see section below.

## npm audit
Tue 1 Dec 2026, right after `package-lock.json` was created (`npm install` once, then `npm ci`): **`found 0 vulnerabilities`**
(119 packages including transitive ones). Re-run before every checkpoint; findings are listed here and decided with Nikhil,
never "fixed" by blind upgrades.

## Lockfile check
Every pinned version resolved exactly in `package-lock.json` (lockfileVersion 3), checked by script on 1 Dec.
