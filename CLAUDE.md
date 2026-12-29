# CLAUDE.md

Pyxie Tarot: a tarot-reading diary app, built by a single developer.

- `backend/`: Python/FastAPI, managed with uv
- `frontend/`: pnpm workspace. `apps/app` (:5173) and `apps/admin` (:5174) share `@pyxie/api-client`, `@pyxie/providers`
  and `@pyxie/ui`; `e2e` is Playwright
- `infra/`: Terraform and deploy scripts

**No user-facing feature may call an LLM**, for cost and by design principle. Claude is for development only.

## Commands

Use the root `Makefile` (`dev`, `test`, `lint`, `test-e2e`, `test-a11y`, `db-seed`, ...). Before calling work done, also
run `pnpm build` in `frontend/` (includes `tsc`).

## Code style

- Linters and formatters are Ruff (backend) and oxlint/oxfmt (frontend), not Black/ESLint/Prettier.
- Descriptive names over shorthand (`prevPrompts`, not `prev` or `p`). `i` is fine for an index.
- Keep files to ~200-250 lines, splitting at natural seams. Data, config and generated files are exempt.
- Handle only cases that can really happen: no speculative validation, try/except or edge-case tests. Security checks
  are the exception; be paranoid and test their edge cases.

### Comments

Comments are at most 5% of a PR's added lines, excluding docstrings/JSDoc and SPDX headers. Prefer clearer code. Check
with `node frontend/scripts/check-comment-density.mjs origin/main` from the repo root (from `frontend/` it skips the
backend). The script counts JSDoc, so discount it.

### Frontend

- Build UI from `@pyxie/ui`'s `base-ui/*` (shadcn) components, not raw HTML. Keep styling bare unless a look is
  requested.
- Buttons pair an icon with their text (`data-icon="inline-start"`).
- Wrap `apps/app` API calls in `useLoading()`'s `withLoading()`, except the shared auth forms.
- UI strings go in `src/locales/`.
- Shared packages use their own import alias (`@ui/*`, `@api-client/*`), never `@/*`, which `tsc` would resolve against
  the consuming app. Add new ones to both apps' `tsconfig.json`.

## Testing

- **Backend**: endpoint tests use the real local dev DB and roll back, so nothing persists. Without `backend/.env` or
  Postgres they skip, which isn't a pass. Use the `client` fixture and `tests/factories.py`. The DB holds seeded data,
  so scope list assertions with a unique `search` term.
- **Frontend**: Vitest + RTL. Tests go in each package's `tests/`, mirroring `src/`, not beside the source.
- **E2E**: needs `make db-seed` once. `make test-e2e` kills whatever is on :8000. `make test-a11y` doesn't, so stop
  `make dev` first, or it reuses that backend with its real Resend key and normal rate limits. Chromium only runs tests
  tagged `@smoke`; Firefox runs everything.

## Dev environment

- Postgres and Redis run locally, without Docker. Check for running dev servers before starting any.
- Seeded logins (dev only): `admin` and 50 users, all with password `pyxie-tarot`.

## Auth

- Every `/api/v1/admin` route must depend on `require_admin`, and no other route may. The app won't start otherwise.
  Create admin routers only with `admin_router()`.
- Both apps share `/auth/login`, distinguished by the `client` field. Only `apps/app` gets refresh tokens.

## Database

- Leave migrations to the developer. Describe the schema change needed.
- Old code briefly runs against the new schema during a deploy, so migrations must be additive (expand/contract).
- Register new models in `migrations/env.py`.
- `dev_seed.py` is for dev databases only; never bypass its guard with `ALLOW_SEED`. `seed_decks.py` is safe on prod.
  System spreads are seeded in migrations.

### Diary entries

- Entries snapshot their spread and cards at creation, so later spread edits don't alter history. Don't add a `spread_id`
  or make the snapshot editable.
- One entry per user per `entry_date`; the calendar relies on it.
- Admin can only read and delete entries.

### Decks

- `user_id=None` means a system deck (same for spreads). There's no per-user deck editing.
- Creating a deck generates all 78 `DeckCard` rows. They can be updated, but never created or deleted individually.

## Git workflow

If instructed to work on a GitHub issue, create a linked branch before beginning work:
`make branch ISSUE=<issue> SLUG=<short-slug> [BASE=main]`. This writes to GitHub (`gh issue develop`) and is pre-approved.
`BASE` must already be pushed; set it only if asked to stack. If asked to work on multiple issues at once, use only a
single branch.

## Versioning & patch notes

The web app, Android shell and iOS shell have independent versions. Bump them only through `make patch` (usage in the
`Makefile`), never by hand.

- **Web** (`VER`): run a `patch` bump without asking. For minor/major, suggest the bump and a user-facing `MSG`; the
  developer decides.
- **Native** (`AND`/`IOS`): only for changes that need a store release. CI requires a bump when `android/`, `ios/` or
  `capacitor.config.ts` changes. `// version-guard: allow` only permits an intentional version name regression; the
  build number must still increase. The bump applies to the working tree's version, so compare with `origin/main` to
  avoid bumping twice.

## Mobile

`apps/app/android` and `apps/app/ios` are Capacitor shells that load the live site through `server.url`, so web changes
reach them on deploy. Only native changes (plugins, permissions, icons) need a store release.

- Run `pnpm cap:sync` from `apps/app` before any Gradle build; it generates gitignored files the build needs.
- To hot-reload on a device, point `server.url` at your LAN IP on :5173. Revert it before committing.
- Android: `android-apk.yml` publishes a sideload APK, signed from the `ANDROID_KEYSTORE_BASE64` (`base64 -w0` of the
  keystore), `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` and `ANDROID_KEY_PASSWORD` repo secrets. This key is
  deliberately not the Play upload key, and must never change: existing installs couldn't update.
- iOS: `codemagic.yaml` publishes to TestFlight, triggered manually.

## Dismissed security alerts

Revisit if the reasoning stops holding:

- **`ecdsa`, GHSA-wj6h-64fc-37mp**: auth is HS256 only, with no EC signing. Revisit before RS256/ES256.
- **CodeQL `py/clear-text-logging-sensitive-data` in `core/email.py`**: without a `RESEND_KEY`, emails are logged with
  their tokens so devs can use those flows. Never happens in prod.
