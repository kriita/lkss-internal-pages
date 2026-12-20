# Project Status & Session Handoff (`docs/STATUS.md`)

> **Living status snapshot for continuing work across machines/sessions (e.g. resuming on MacBook while travelling).**
> Last updated: **2026-12-20** (on `main`).

---

## 1. Current State (What Is Built & Verified)

LKSS Internwebb (`internt.lkss.se`) has completed its **full-stack v1 foundation and React + MUI v9 frontend cutover**:

- **Backend:** Python **3.15** + **Django 6.1** (targeting Django 6.2 LTS in April 2027) + **Django Ninja** typed JSON API (`/api/*`, OpenAPI at `/api/docs` when `DEBUG=True`).
- **Frontend:** **React 19.3** + **TypeScript 7.1** + **MUI v9.6** (`cssVariables`, `colorSchemes`, `useColorScheme` Light/Dark/System, `slotProps`, native `Grid`, `sx`-only layout props, `useFlexGap`) + **React Router 8.5** + **TanStack Query 5.108**, built with **Vite 8.4** (`pnpm`) into `static/spa/` and served single-origin by Django/WhiteNoise.
- **Core Modules Implemented:**
  - `members`: `Member` auth model (nullable unique email, orthogonal `deceased_date`, `musicum_card_type`, `receives_fracktuellt`), Matrikel directory (`Lista` + `Porträtt` grid toggle), Kjamiz-style profiles, GDPR server-side `private` field stripping, self-edit + Pillow-validated portrait upload, CSV & Google Groups bulk-import CSV exports.
  - `groups`: `Role`, time-bounded `RoleAssignment`, purely additive derived `Group`s (`SystemRule` + `included_roles`/`included_groups`), mailing-list recipient resolution, and `/poster` (*Arbetsordning 2027* with inline `✎` editing).
  - `events`: `EventType` (`Rep`, `Sjungning`, `Fest`, `Resa`, `Övrigt`), `Event`, `Reglist` + snapshotted `Registration` rows (preventing the 10-year ghost bug) + `(ersätter ...)` substitutes, VVP-style `EventSlot` per-voice booking, `Announcement` bulletin board on `/` (with >5 pending overflow), Kalendarium list + `Månadskalender` grid, and per-user RFC 5545 `.ics` feeds.
  - `gallery`: `PhotoAlbum` + `Photo` (`/fotogalleri`, multi-upload, cover photo selection, Lightbox, Pillow image validation).
  - `migration`: `seed_dev` (100% synthetic `@lkss.test` data + Pillow PNGs) and `import_legacy_mysql` (`--dry-run` + idempotent importer).
- **Verification Status:**
  - Backend: `uv run ruff check .`, `uv run ruff format --check .`, `uv run python manage.py check`, `uv run python manage.py makemigrations --check --dry-run`, and `uv run pytest -v` (**34/34 passing**).
  - Frontend: `pnpm run typecheck`, `pnpm run test` (**5/5 Vitest suites passing**, zero MUI/Router warnings), and `pnpm run build` (passing).
  - Browser QA: Verified end-to-end across all routes and Light/Dark/System theme switching with zero 404/500 responses or JS console errors.

---

## 2. Key Architectural & Operational Decisions

- **Single-Origin Session & CSRF Auth (ADR-009):** `HttpOnly` Django session cookies (`SameSite=Lax`, `Secure` in prod) + `X-CSRFToken` via `apiRequest` (`frontend/src/api/client.ts`). No JWTs in `localStorage`. `ApiAwareLoginRequiredMiddleware` returns `401` JSON on `/api/`.
- **MUI v9 CSS Variables & Zero-FOUC Dark Mode (ADR-010):** Synchronous pre-paint script in `frontend/index.html` sets `data-mui-color-scheme`; `AppShell.tsx` exposes *Ljust läge / Mörkt läge / Följ systemet*.
- **Email Cutover Target:** Retire legacy AWS mail server in favor of **Google Workspace for Nonprofits / Google Groups** for `@lkss.se` mailing lists, plus **Resend** (`django-anymail`) or Google SMTP relay for transactional portal emails.
- **Hosting Cost Target:** Replace the current ~\$50/mo Heroku setup with a cheaper host (Railway ~\$5–10/mo, Hetzner VPS ~€4–5/mo, or scaled-down Heroku ~\$10–12/mo) + Cloudflare R2 (\$0 tier) for media.
- **Strict Privacy:** Zero real PII in Git, tests, or staging (`seed_dev` uses `@lkss.test`).

---

## 3. Next Steps (Project Roadmap)

See **[TODO.md](../TODO.md)** and **[BACKLOG.md](../BACKLOG.md)** for full details. Immediate priorities:

1. **Pre-release LXC + VPN Staging (`deploy/proxmox/` — Ready to Deploy!):**
   - `DJANGO_SECURE_COOKIES`, `DJANGO_SSL_REDIRECT`, `DJANGO_TRUSTED_PROXY_COUNT`, and `DJANGO_CSRF_TRUSTED_ORIGINS` are now supported in `config/settings.py`.
   - Proxmox community-style autodeployer scripts (`deploy/proxmox/create-lkss-lxc.sh` & `install-in-lxc.sh`) and `docs/deployment-plan.md` are ready to run on your Proxmox host behind WireGuard + NPM.
2. **Choir Tester Feedback:**
   - Share staging LXC access with choir programmer friends using [README.md](../README.md) walkthrough and gather UX/feature feedback.
3. **Google Groups Live Cutover:**
   - `sync_google_groups --dry-run` is implemented (`groups/google_sync.py`); follow `docs/google-groups-setup.md` to create the GCP Service Account and test against `@lkss.se`.
4. **Legacy MySQL Migration Dry-Run:**
   - Run `import_legacy_mysql <dump.sql.gz> --dry-run` locally against a real `legacyweb` MySQL dump (never commit the dump) to verify edge cases in legacy member/group/event rows.
5. **Production Cutover & Django 6.2 LTS (April 2027):**
   - Follow `docs/deployment-plan.md` (Railway `europe-west4` or Hetzner CX22 + Cloudflare R2 + Resend) and upgrade `django>=6.2,<6.3` when Django 6.2 LTS ships.

---

## 4. Resuming on MacBook (Train / Quickstart)

```bash
git pull origin main
uv sync
cd frontend && pnpm install && pnpm run build && cd ..
DJANGO_DEBUG=True uv run python manage.py migrate
DJANGO_DEBUG=True uv run python manage.py seed_dev --reset
DJANGO_DEBUG=True uv run python manage.py runserver
```

*(Note: macOS does not need the Windows `F:\antigravity-tmp` pnpm store path.)*

**Tip when starting a fresh AI agent session on your MacBook:**
> *"Read `AGENTS.md` and `docs/STATUS.md` so you have the full project context, then let's work on [next item]."*
