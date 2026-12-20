# LKSS Internwebb — Agent Instructions (`AGENTS.md`)

New internal member portal (`internt.lkss.se`) for **Linköpings Studentsångare (LKSS)**, replacing the 2004 PHP `legacyweb` on Heroku.

> **Primary goal:** Ship a clean, maintainable, zero-slop v1 by **March–April 2027** that any future student *Webbmästare* (*efterträdare*) can understand and maintain in an afternoon.
> **Live Project Status & Roadmap:** Always check [`docs/STATUS.md`](docs/STATUS.md) and [`TODO.md`](TODO.md) for current state and next steps when starting a new session.

## 1. Tech Stack & Architecture
- **Framework:** Single-origin **Python 3.15 / Django 6.1** backend + **Django Ninja** typed JSON API (`/api/`, OpenAPI docs at `/api/docs` when `DEBUG=True`) + **React 19 + TypeScript 7 + Material UI (MUI v9) + React Router v8** SPA (`frontend/`, built with Vite 8 + `pnpm` into `static/spa/` and served by Django/WhiteNoise). Target **Django 6.2 LTS** at release in April 2027.
- **Package Managers:** `uv` (`pyproject.toml` + `uv.lock`) for Python; `pnpm` (`frontend/package.json` + `frontend/pnpm-lock.yaml`) for the frontend. On low-disk dev machines, keep pnpm store outside `C:` (`--store-dir F:\antigravity-tmp\pnpm-store`).
- **Database:** **PostgreSQL** (`compose.yaml` locally; Heroku Postgres in production; SQLite fallback in dev/tests when `DATABASE_URL` is unset).
- **Auth & Security:** Same-origin **Django session cookies** (`HttpOnly`, `SameSite=Lax`, `Secure` in prod) + Django CSRF (`X-CSRFToken`) + `django-allauth` password reset + `django-axes` brute-force protection. No JWT tokens in `localStorage`. `ApiAwareLoginRequiredMiddleware` returns `401` JSON on `/api/` while leaving SPA routes servable.
  - **Allauth gotcha:** Keep `ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]` in `config/settings.py` (without `password1*`, allauth drops the password field). Keep `templates/base.html` and `templates/account/*.html` styled for password-reset email links.
- **Theme:** MUI v9 **"Konserthus & Frack"** CSS-variable theme (`frontend/src/theme.ts`, `cssVariables` + `colorSchemes` with Light / Dark / System via `useColorScheme` and zero-FOUC pre-paint script in `frontend/index.html`). No Tailwind CSS or HTMX.
- **Storage:** **AWS S3 / R2** via `django-storages` for member portrait photos (Heroku disk is ephemeral; do not use Google Drive for app image hosting). Google Shared Drives can be linked for sheet music/minutes.
- **Email:** **Resend** (`django-anymail`) for transactional portal emails; **Google Workspace for Nonprofits + Google Groups** is the target for `@lkss.se` mailing lists (with Admin CSV export and documented legacy `mailhook` contract in `docs/mailhook-compatibility.md`).
- **Deployment:** **Heroku** (`Procfile`, `gunicorn`, `whitenoise`, `dj-database-url`).
- **Locale:** Swedish UI (`sv`), timezone `Europe/Stockholm`.

## 2. Domain Model & Scope (v1 vs. v2)
- **Single `Member` auth model (`AUTH_USER_MODEL = "members.Member"`):**
  - Nullable unique `email` (`""` normalized to `None`), `membership_status` (`ACTIVE`, `ON_LEAVE`, `ALUMNUS`, `HONORARY`, `FRIEND`), orthogonal `deceased_date` (`is_deceased` property; auto-sets `is_active=False`), `receives_fracktuellt`, `musicum_card_type` (`NONE`/`PERSONAL`/`CHOIR_ISSUED`) + `musicum_card_number`, `personal_number` (admin/self-only), `calendar_token`.
- **Roles & Pure Additive Derived Groups (`groups`):**
  - Time-bounded `RoleAssignment(start_date, end_date)` on `Role`; zero subtraction rules on derived `Group`s (`SystemRule` + additive `included_roles`/`included_groups`).
- **Strictly in v1:**
  1. **Login wall & Single-Origin Auth:** React `/logga-in` authenticates against `/api/auth/login`; all `/api/` endpoints require `django_auth`; login allowed for `ACTIVE`, `ON_LEAVE`, `ALUMNUS`, `HONORARY` with email.
  2. **Medlemsmatrikel & Kjamiz-style Profiles:** Live search, collapsible voice-part sections, **Lista / Porträtt** toggle, Swish deep-links, server-side GDPR-gated private fields, self-service edit & Pillow-validated portrait upload.
  3. **Fotogalleri (`/fotogalleri`):** `PhotoAlbum` & `Photo` (`gallery` app) with album cover management, multi-photo upload, and Lightbox viewer.
  4. **Poster (Funktionärer & Vakanser):** View of Styrelse, VU, etc., and vacant (*vakant*) roles (diffed against *Arbetsordning 2027*), with inline `✎` pen assignment/ending for `styrelse`/`valberedning`/`webbgrupp`.
  5. **Startsida & Anslagstavla:** High-priority `Obesvarade anmälningar` (with >5 overflow support for Nolle-P), `Kommande händelser`, and `Anslagstavla` (`Announcement`) with inline admin dialogs.
  6. **Kalendarium & Anmälningslistor:** Categories (`Rep`, `Sjungning`, `Fest`, `Resa`, `Övrigt`), `SignupMode` (`NONE`, `RSVP` with snapshotted per-member `Registration` rows & `(ersätter ...)` substitutes, `SLOTS` with VVP-style `EventSlot` per-voice booking), Månadskalender grid, and month/week list grouping. No *sittningsanmälan* in v1.
  7. **Calendar Feed:** Per-user token-authenticated `.ics` feed (`/kalender/prenumerera/<token>/lkss.ics` + legacy `/icalendar.php/<legacy_id>/<token>/lkss.ics`).
  8. **Inline Admin + CSV Exports:** Inline `✎` / `+ Ny` controls on Startsida, Kalendarium, Poster, Matrikel, Profiles, and Fotogalleri; UTF-8 BOM CSV exports (including Google Groups bulk-import CSV); Django `/admin/` reserved for superusers.
  9. **Legacy MySQL Migration:** `import_legacy_mysql` management command (`--dry-run` + idempotent re-runs).
- **Deferred in `TODO.md` / `BACKLOG.md` (do NOT build in v1):**
  - `dokument/` wiki pages, `grupp/` editable group pages, `utskick.php` broadcasts, Shared Drive / `filestore`, Utmärkelser, Citatbok, attendance stats, Google Groups API sync, Google OAuth.

## 3. Reference Repositories (Read-Only)
- Legacy LKSS PHP site, MySQL schema & group audit: `../internwebb/legacyweb/config/schema.sql`, `../internwebb/befintliga grupper.md`, `../internwebb/mailhook/`
- Scrapped FastAPI attempt (domain reference only): `../backend/`
- UI/UX inspiration for Matrikel & Member Profiles: `../../vvp/frontend/src/App/Views/Matrikel/` & `Kjamiz/`

## 4. Coding, Testing & Maintenance Rules
- Prefer Django built-ins and boring, explicit code over premature abstractions or extra dependencies.
- Keep backend code organized cleanly by domain app (`members`, `groups`, `events`, `gallery`, `migration`, `api`) and frontend code under `frontend/src/`.
- **Update `AGENTS.md` and workspace skills (`.agents/skills/`)** whenever architectural patterns, tooling, or gotchas change.
- **Write focused, non-bloaty tests along the way:** backend `pytest` (`pytest-django` + `factory_boy`) and frontend `vitest` (`@testing-library/react`). Every bug fix starts with a failing test; every feature includes model/API/permission/GDPR/UI tests.
- Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run python manage.py check`, `uv run python manage.py makemigrations --check --dry-run`, `uv run pytest`, and in `frontend/`: `pnpm run typecheck`, `pnpm run test`, `pnpm run build` before considering any slice done.
- Document architectural decisions in `docs/decisions.md` and keep `docs/handoff.md` updated for the next *Webbmästare*.
- **Context hygiene & `/compact`:** Agents cannot invoke `/compact` themselves (it is a user-only command). When a session grows long or right after finishing a major milestone, proactively remind the user to run `/compact` (or start a fresh conversation). Before recommending `/compact` or wrapping up a milestone, persist any important decisions, current status, and next steps into `docs/STATUS.md`, `TODO.md`, and/or `docs/decisions.md` so no context is lost.

## 5. Workspace Skills (`.agents/skills/`)
- **[`.agents/skills/lkss-verify/SKILL.md`](.agents/skills/lkss-verify/SKILL.md)** — Backend + frontend verification suite, Vite 8 build, and local dev server workflows.
- **[`.agents/skills/lkss-testing/SKILL.md`](.agents/skills/lkss-testing/SKILL.md)** — `pytest`/`pytest-django` + `Vitest`/`Testing Library` conventions, GDPR/CSRF/Pillow assertions, and `setupTests.ts` shims.
- **[`.agents/skills/lkss-frontend/SKILL.md`](.agents/skills/lkss-frontend/SKILL.md)** — MUI v9 (`cssVariables`, `colorSchemes`, `slotProps`, native `Grid`, `sx`-only layout props, `useFlexGap`), React Router v8 (`"react-router"`), and single-origin CSRF API client rules.

## 6. Strict Privacy (GDPR) & Secret Hygiene
- **Never commit real member data (PII)** — no SQL dumps, real names, emails, phone numbers, or *personnummer* in Git or test fixtures. Use synthetic `@lkss.test` data (`factory_boy` / `Faker('sv_SE')`) for dev and tests.
- **Never commit secrets:** `.env`, AWS keys, Resend keys, Heroku tokens, or `SECRET_KEY` must stay gitignored; maintain `.env.example` with placeholders.
- **Never run commands against production Heroku/AWS** without explicit user confirmation.
