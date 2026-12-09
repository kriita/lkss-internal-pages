# LKSS Internwebb — Agent Instructions (`AGENTS.md`)

New internal member portal (`internt.lkss.se`) for **Linköpings Studentsångare (LKSS)**, replacing the 2004 PHP `legacyweb` on Heroku.

> **Primary goal:** Ship a clean, maintainable, zero-slop v1 by **March–April 2027** that any future student *Webbmästare* (*efterträdare*) can understand and maintain in an afternoon.

## 1. Tech Stack & Architecture
- **Framework:** Fullstack **Python 3.15 / Django 6.1** (server-rendered templates + **HTMX** + **Tailwind CSS v4** via `django-tailwind-cli`). Target **Django 6.2 LTS** at release in April 2027. No split SPA/React frontend.
- **Package Manager:** `uv` (`pyproject.toml` + `uv.lock`).
- **Database:** **PostgreSQL** (`compose.yaml` locally; Heroku Postgres in production; SQLite fallback in dev/tests when `DATABASE_URL` is unset).
- **Auth:** `django-allauth` (Email + Password with Argon2 + `django-axes`; password-reset onboarding for migrated members — never port legacy SHA1 hashes).
  - **Allauth gotcha:** Keep `ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]` in `config/settings.py` (without `password1*`, allauth drops the password field and redirects logins to `/accounts/login/code/confirm/`). Keep `templates/allauth/layouts/base.html` styled.
- **Tailwind CSS:** Source is `assets/css/input.css` (outside `STATICFILES_DIRS`); compiled output is `static/css/output.css` (gitignored). Theme is **"Konserthus & Frack"** (warm parchment/ivory light mode + concert-hall dark mode via `.dark` class and `localStorage["lkss-theme"]`). To rebuild offline without network DNS, run `.\.django_tailwind_cli\tailwindcss-windows-x64-4.3.5.exe -i assets\css\input.css -o static\css\output.css`.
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
  1. **Login wall at `/`** (Django `LoginRequiredMiddleware`; login allowed for `ACTIVE`, `ON_LEAVE`, `ALUMNUS`, `HONORARY` with email).
  2. **Medlemsmatrikel & Kjamiz-style Profiles:** HTMX live search, collapsible sections, Swish deep-links, GDPR-gated private fields, self-service edit.
  3. **Poster (Funktionärer & Vakanser):** View of Styrelse, VU, etc., and vacant (*vakant*) roles (diffed against *Arbetsordning 2027*), with inline `✎` pen assignment/ending for `styrelse`/`valberedning`/`webbgrupp`.
  4. **Startsida & Anslagstavla:** High-priority `Obesvarade anmälningar` (with >5 overflow support for Nolle-P), `Kommande händelser`, and `Anslagstavla` (`Announcement`) with inline admin controls.
  5. **Kalendarium & Anmälningslistor:** Categories (`Rep`, `Sjungning`, `Fest`, `Resa`, `Övrigt`), `SignupMode` (`NONE`, `RSVP` with snapshotted per-member `Registration` rows & `(ersätter ...)` substitutes, `SLOTS` with VVP-style `EventSlot` per-voice booking), Månadskalender grid (`vy=manad`), and month/week list grouping. No *sittningsanmälan* in v1.
  6. **Calendar Feed:** Per-user token-authenticated `.ics` feed (`/kalender/prenumerera/<token>/lkss.ics` + legacy `/icalendar.php/<legacy_id>/<token>/lkss.ics`).
  7. **Inline Admin + CSV Exports:** Inline `✎` / `+ Ny` controls on Startsida, Kalendarium, Poster, Matrikel, and Profiles (no separate `/hantera` route); UTF-8 BOM CSV exports (including Google Groups bulk-import CSV); Django `/admin/` reserved for superusers.
  8. **Legacy MySQL Migration:** `import_legacy_mysql` management command (`--dry-run` + idempotent re-runs).
- **Parked in `BACKLOG.md` (do NOT build in v1):**
  - Utmärkelser, Citatbok, attendance stats, Google Groups API sync, Shared Drive integration, public pages, Google OAuth.

## 3. Reference Repositories (Read-Only)
- Legacy LKSS PHP site, MySQL schema & group audit: `../internwebb/legacyweb/config/schema.sql`, `../internwebb/befintliga grupper.md`, `../internwebb/mailhook/`
- Scrapped FastAPI attempt (domain reference only): `../backend/`
- UI/UX inspiration for Matrikel & Member Profiles: `../../vvp/frontend/src/App/Views/Matrikel/` & `Kjamiz/`

## 4. Coding, Testing & Maintenance Rules
- Prefer Django built-ins and boring, explicit code over premature abstractions or extra dependencies.
- Keep models, views, and templates organized cleanly by domain app (`members`, `groups`, `events`, `migration`).
- **Update `AGENTS.md` and workspace skills (`.agents/skills/`)** whenever architectural patterns, tooling, or gotchas change.
- **Write focused, non-bloaty `pytest` tests (`pytest-django` + `factory_boy`) along the way:** every bug fix starts with a failing test; every feature includes model/view/permission/GDPR tests.
- Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run python manage.py check`, `uv run python manage.py makemigrations --check --dry-run`, and `uv run pytest` before considering any slice done.
- Document architectural decisions in `docs/decisions.md` and keep `docs/handoff.md` updated for the next *Webbmästare*.

## 5. Strict Privacy (GDPR) & Secret Hygiene
- **Never commit real member data (PII)** — no SQL dumps, real names, emails, phone numbers, or *personnummer* in Git or test fixtures. Use synthetic `@lkss.test` data (`factory_boy` / `Faker('sv_SE')`) for dev and tests.
- **Never commit secrets:** `.env`, AWS keys, Resend keys, Heroku tokens, or `SECRET_KEY` must stay gitignored; maintain `.env.example` with placeholders.
- **Never run commands against production Heroku/AWS** without explicit user confirmation.
