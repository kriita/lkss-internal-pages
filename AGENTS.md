# LKSS Internwebb — Agent Instructions (`AGENTS.md`)

New internal member portal (`internt.lkss.se`) for **Linköpings Studentsångare (LKSS)**, replacing the 2004 PHP `legacyweb` on Heroku.

> **Primary goal:** Ship a clean, maintainable, zero-slop v1 by **March–April 2027** that any future student *Webbmästare* (*efterträdare*) can understand and maintain in an afternoon.

## 1. Tech Stack & Architecture
- **Framework:** Fullstack **Python / Django** (server-rendered templates + **HTMX** + **Tailwind CSS**). No split SPA/React frontend.
- **Package Manager:** `uv` (`pyproject.toml` + `uv.lock`).
- **Database:** **PostgreSQL** (Docker Compose locally; Heroku Postgres in production).
- **Auth:** `django-allauth` (Email + Password with Argon2 + `django-axes`; password-reset onboarding for migrated members — never port legacy SHA1 hashes).
- **Storage:** **AWS S3** via `django-storages` (reusing LKSS's existing S3 setup; Heroku disk is ephemeral).
- **Email:** **Resend** (transactional emails: password resets, invites, event reminders).
- **Deployment:** **Heroku** (`Procfile`, `gunicorn`, `whitenoise`, `dj-database-url`).
- **Locale:** Swedish UI (`sv-SE`), timezone `Europe/Stockholm`.

## 2. Scope Discipline (v1 vs. v2)
- **Strictly in v1:**
  1. **Login wall at `/`** (internal portal only; no public pages).
  2. **Medlemsmatrikel & Rich Member Profiles (VVP-inspired):**
     - Searchable directory with collapsible role/stämma sections (`T1`, `T2`, `B1`, `B2`, `Dirigenter`, `Styrelse`, `Tjänstlediga`, `Gamlingar`, `Hedersmedlemmar`, etc.) and active counts.
     - Member profile page ("Kjamiz-style"): photo, contact info + Swish deep-link, voice part, `binder_number`, `start_term`, `notable_skills`, `wont_eat`, current & historical time-bounded roles (`start_date`/`end_date`), tours/groups, upcoming/past events, self-service edit.
     - Login allowed for `Aktiv`, `Tjänstledig`, and `Alumn/Gamling`.
  3. **Events & Anmälan (`Kalendarium` + `Anmälningslistor`):**
     - Event types (`Rep`, `Konsert`, `Alumnevent`, `Övrigt`) + audience targeting (e.g. `Kören`, `Aktiva`, `Alla inkl. Gamlingar`).
     - RSVP (`Kommer` / `Kan inte` / `Kanske`) + free-text comment + deadline + automatic T1/T2/B1/B2 headcounts.
     - **No sittningsanmälan / party forms in v1** (handled externally via Google Forms).
  4. **Calendar Feed:** Per-user token-authenticated `.ics` subscription feed (preserving existing `calendar_token` support).
  5. **Board Admin:** Customized Django Admin for members, roles/groups, events, signups, and CSV exports.
  6. **Legacy Data Migration:** Repeatable, idempotent management command importing from a `legacyweb` MySQL dump (users, groups/roles, events, reglists).
  7. **`mailhook` Compatibility Plan:** Account for LKSS's AWS Lambda `mailhook` (currently queries `legacyapi` for group/user emails) before production cutover.
- **Parked in `BACKLOG.md` (do NOT build in v1, but keep schema clean for them):**
  - Achievements / Utmärkelser, Citatbok (quotes), rich attendance statistics, sheet music/filestore migration, public pages, OAuth login.

## 3. Reference Repositories (Read-Only)
- Legacy LKSS PHP site, MySQL schema & group audit: `../internwebb/legacyweb/config/schema.sql`, `../internwebb/befintliga grupper.md`, `../internwebb/mailhook/`
- Scrapped FastAPI attempt (for domain reference only): `../backend/`
- UI/UX inspiration for Matrikel & Member Profiles: `../../vvp/frontend/src/App/Views/Matrikel/` & `Kjamiz/`

## 4. Coding & Anti-Slop Rules
- Prefer Django built-ins and boring, explicit code over premature abstractions or extra dependencies.
- Keep models, views, and templates organized cleanly by domain app (`members`, `events`, `groups`, `migration`).
- Every bug fix starts with a failing `pytest` test; every new feature includes model/view/permission tests.
- Run `uv run ruff check .`, `uv run ruff format --check .`, and `uv run pytest` before considering any slice done.
- Document architectural decisions in `docs/decisions.md` and keep `docs/handoff.md` updated for the next *Webbmästare*.

## 5. Strict Privacy (GDPR) & Secret Hygiene
- **Never commit real member data (PII)** — no SQL dumps, real names, emails, phone numbers, or *personnummer* in Git or test fixtures. Use synthetic Swedish seed data (`factory_boy` / `Faker('sv_SE')`) for dev and tests.
- **Never commit secrets:** `.env`, AWS keys, Resend keys, Heroku tokens, or `SECRET_KEY` must stay gitignored; maintain `.env.example` with placeholders.
- **Never run commands against production Heroku/AWS** without explicit user confirmation.
