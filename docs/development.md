# Developer Documentation (`docs/development.md`)

Technical reference for developing, testing, and deploying **LKSS Internwebb** (`internt.lkss.se`).

For visual system & ERD diagrams, see **[Architecture Overview (`docs/architecture.md`)](architecture.md)**.

---

## 1. Tech Stack & Architecture

- **Runtime & Framework:** Python **3.15** + **Django 6.1** + **Django Ninja** (`/api/`, OpenAPI docs at `/api/docs` when `DEBUG=True`; targeting **Django 6.2 LTS** in April 2027).
- **Package Managers:** `uv` (`pyproject.toml` + `uv.lock`) and `pnpm` (`frontend/package.json`).
- **Frontend:** **React 19 + TypeScript 7 + Material UI (MUI v9) + React Router v8** SPA built with Vite 8 into `static/spa/` and served by Django / WhiteNoise (same origin). Uses MUI v9 `cssVariables` + `colorSchemes` (`useColorScheme` for Light / Dark / System).
- **Auth & Security:** Same-origin **Django session cookies** (`HttpOnly`, `SameSite=Lax`, `Secure` in prod) + Django CSRF (`X-CSRFToken`), `django-allauth` password reset, `django-axes` brute-force protection, and `ApiAwareLoginRequiredMiddleware` (returns `401` JSON on `/api/`).
- **Storage & Email:** AWS S3 / R2 (`django-storages`) for portrait and `gallery` uploads (local `./media/` in dev); Resend (`django-anymail`) for transactional email (console backend in dev).
- **Deployment:** Heroku (`Procfile` with `release: python manage.py migrate --noinput`, `gunicorn config.wsgi`, `whitenoise`, `dj-database-url`).

---

## 2. Repository Layout

```text
lkss-internal-pages/
├── api/                         # Django Ninja typed JSON API (/api/auth, /home, /events, /positions, /members, /gallery)
├── config/                      # Django settings, ApiAwareLoginRequiredMiddleware, root urls.py (SPA catch-all + /healthz/), csv_utils.py
├── frontend/                    # React 19 + TypeScript 7 + MUI v9 + React Router v8 + Vite 8 + Vitest 5 SPA
├── members/                     # Member AUTH_USER_MODEL, directory/search helpers, CSV & Google Groups exports
├── groups/                      # Role, time-bounded RoleAssignment, Group (SystemRule + additive derivation), /poster/ builder
├── events/                      # EventType, Event, Reglist, Registration, EventSlot, Announcement, .ics feed
├── gallery/                     # PhotoAlbum, Photo, Pillow image validation
├── migration/                   # Management commands: seed_dev (synthetic data + PNGs) & import_legacy_mysql
├── templates/                   # Minimal base.html + styled allauth password-reset templates
├── static/                      # images/ (lkss_logo_white.png) and gitignored spa/ Vite build output
├── docs/                        # development.md, architecture.md, decisions.md, handoff.md, mailhook-compatibility.md
├── TODO.md                      # Deferred legacyweb & v2 features
├── compose.yaml                 # Local PostgreSQL 17 service
├── Procfile                     # Heroku release + web processes
└── pyproject.toml               # Dependencies, ruff config, pytest-django config
```

---

## 3. Domain Model Overview

### `members`
- **`Member(AbstractBaseUser, PermissionsMixin)`** (`AUTH_USER_MODEL = "members.Member"`):
  - Nullable unique `email` (`""` normalized to `None` in `MemberManager`).
  - `membership_status`: `ACTIVE`, `ON_LEAVE`, `ALUMNUS`, `HONORARY`, `FRIEND`.
  - Orthogonal `deceased_date` (`is_deceased` property; automatically sets `is_active=False` on deceased members while preserving whether they were `ALUMNUS`/`HONORARY`).
  - `voice_part`: `T1`, `T2`, `B1`, `B2`, `DIR`.
  - `musicum_card_type` (`NONE`, `PERSONAL`, `CHOIR_ISSUED`) + `musicum_card_number`, `receives_fracktuellt`, `personal_number` (GDPR-gated), `calendar_token` (per-user `.ics` feed token).

### `groups`
- **`Role`** & **`RoleAssignment(member, role, start_date, end_date)`**:
  - Supports *Arbetsordning 2027* metadata (`short_code`, `primary_organ`, `expected_seats`, `is_active_role`, `vu_contact`).
  - Constraint `role_assignment_end_after_start`: `end_date IS NULL OR end_date >= start_date`.
- **`Group`** (`MANUAL`, `TOUR`, `CONTRACT_CHOIR`, `DERIVED`):
  - Derived groups are **purely additive** (no legacy subtraction rules): `SystemRule` (`koren`, `aktiva`, `stamma-*`, `tjanstlediga`, `gamlingar`, `hedersmedlemmar`, `fracktuelltmottagare`) plus `included_roles` and `included_groups`.
  - `groups/services.py` handles cycle-safe resolution (`resolve_group_member_ids`), mailing-list recipient resolution (`resolve_mailing_list_recipients`), `is_known_sender`, contract-choir helpers, and `/poster/` overview building (`build_positions_overview`).

### `events`
- **`EventType`**: Canonical 5 categories seeded by `seed_dev` — `Rep` (`rep`), `Sjungning` (`sjungning`), `Fest` (`fest`), `Resa` (`resa`), `Övrigt` (`ovrigt`).
- **`Event`**: Has `signup_mode` (`SignupMode.NONE`, `RSVP`, `SLOTS`), `visibility` (`ALL_MEMBERS`, `GROUPS`), `audience_groups`, optional `tour_group` (links `Resa` events to `GroupKind.TOUR` badges on member profiles), and `ical_sequence`.
- **`Reglist` + `Registration`** (`SignupMode.RSVP`):
  - `snapshot_reglist_invitees(reglist, groups)` snapshots individual `Registration(status=PENDING, expected=True, voice_part_snapshot=...)` rows when an event/reglist is saved. This prevents newer members from retroactively appearing as unanswered on historical lists.
  - `Registration.replacing_member` supports stepping in as a substitute (`Hoppa in (ersätter ...)`).
- **`EventSlot`** (`SignupMode.SLOTS`, inspired by VVP's `Shift` model):
  - Individual per-voice slots (`event`, `voice_part`, `member`, `expected_member`, `note`).
  - Unique constraint `unique_member_per_event_slot` guarantees at most one claimed slot per member per event.
  - `member_can_claim_slot(member, slot)` enforces strict own-`voice_part` matching in v1.
  - `is_substitute` is `True` when `member` != `expected_member`, displaying `(ersätter <FirstName>)`.
- **`Announcement`**: Bulletin-board posts on `/` (`title`, `body`, `is_pinned`, `author`).

### `gallery`
- **`PhotoAlbum`** & **`Photo`**: Event/tour-linked photo albums with `cover_photo`, multi-photo upload, and `gallery.services.validate_uploaded_image` (Pillow verification + size limits for portraits and album photos).

---

## 4. Permissions & Authorization Matrix

Inline `✎` and `+ Ny ...` controls replace a separate `/hantera` route. Raw Django `/admin/` is reserved for superusers (footer link only for `is_superuser`).

| Capability | Helper | Who has access |
|---|---|---|
| Create / edit / delete Events & manage `EventSlot`s | `events.services.can_manage_events` | `is_superuser`, `is_staff`, `kalendarieadministratorer` |
| Edit RSVP past deadline | `events.services.can_manage_reglist` | `is_superuser`, `is_staff`, `anmalningslisteadm`, or `reglist.admin_group` |
| Create / edit / pin / delete `Announcement`s | `events.services.can_manage_announcements` | `is_superuser`, `is_staff`, `styrelse`, `verkstallande-utskott`, `webbgrupp` |
| Assign / end mandates on `/poster/` | `groups.services.can_manage_positions` | `is_superuser`, `is_staff`, `styrelse`, `valberedning`, `webbgrupp` |
| Create / edit members & export CSVs on `/matrikel` | `members.views.can_manage_members` | `is_superuser`, `is_staff`, `matrikeladministratorer` |
| Create / edit / delete photo albums | `gallery.services.can_manage_gallery` | `is_superuser`, `is_staff`, `webbgrupp`, `pmg` |
| View GDPR private profile fields | `is_own_profile or request.user.is_staff` | Member themselves or `is_staff` |

---

## 5. Frontend, MUI v9 Theming & API Security Conventions

- **Theme ("Konserthus & Frack"):** Defined in `frontend/src/theme.ts` using MUI v9 `cssVariables: { colorSchemeSelector: "data-mui-color-scheme" }`, `colorSchemes: { light, dark }`, and `theme.applyStyles("dark", ...)`.
- **Zero-FOUC Light / Dark / System Mode:** `frontend/index.html` sets `data-mui-color-scheme` synchronously in `<head>` before first paint; `ThemeModeProvider` wraps `<ThemeProvider theme={lkssTheme} defaultMode="system" noSsr disableTransitionOnChange>` and `AppShell.tsx` exposes a *Ljust läge / Mörkt läge / Följ systemet* switcher via `useColorScheme()`.
- **MUI v9 & React Router v8 APIs:** Use native `Grid` (not `Grid2`), `slotProps` (not `InputProps`/`InputLabelProps`/`primaryTypographyProps`/`ModalProps`), `sx={{ ... }}` for all layout/system props on `Stack`/`Typography`/`Grid`/`Box`, `useFlexGap` on wrapping `Stack` rows, and `"react-router"` (not `"react-router-dom"`).
- **Build & Dev Proxy:** `pnpm run build` compiles the SPA into `static/spa/` (served by Django/WhiteNoise). During active frontend work, `pnpm dev` runs Vite 8 on `:5173` and proxies `/api`, `/media`, `/admin`, and `.ics`/CSV routes to Django on `:8000`.
- **Single-Origin Session & CSRF Security:** `frontend/src/api/client.ts` (`apiRequest`) sends `credentials: "same-origin"` and `X-CSRFToken` from the `csrftoken` cookie on state-changing requests. No JWTs in `localStorage`. `ApiAwareLoginRequiredMiddleware` returns `401` JSON on unauthenticated `/api/` requests.

---

## 6. Auth & Environment Gotchas

- **`django-allauth` password login:** Keep `ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]` in `config/settings.py`. Omitting `"password1*"` causes allauth 65.x to drop the password field on `LoginForm` and redirect logins to `/accounts/login/code/confirm/`.
- **Legacy MySQL import:** Never port legacy SHA1 password hashes; migrated members receive an unusable password and onboard via *"Glömt / nytt lösenord?"*.
  ```bash
  uv run python manage.py import_legacy_mysql path/to/dump.sql.gz --dry-run
  uv run python manage.py import_legacy_mysql path/to/dump.sql.gz
  ```
- **PostgreSQL in local dev:** Start `docker compose up -d`, copy `.env.example` to `.env` (setting `DATABASE_URL=postgres://lkss:lkss@127.0.0.1:5432/lkss_dev`), and run `uv run python manage.py migrate`.

---

## 7. Testing & Quality Bar

All checks must pass before committing:

```bash
# Backend
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest -v

# Frontend (in frontend/)
pnpm run typecheck
pnpm run test
pnpm run build
```

- Backend tests live in `api/tests/` and per app (`members/tests/`, `groups/tests/`, `events/tests/`, `migration/tests/`) using `pytest-django` and `factory_boy` (`members/tests/factories.py`).
- Frontend tests live in `frontend/src/__tests__/` using `vitest` 5, `@testing-library/react`, and `jsdom` 31.
- `conftest.py` sets `STORAGES["staticfiles"]` to `StaticFilesStorage` during tests so `DEBUG=False` tests don't require a manifest file.
- Never put real PII in tests or fixtures; use `@lkss.test`.

---

## 8. Production Deployment (Heroku)

- `Procfile`:
  - `release: python manage.py migrate --noinput`
  - `web: gunicorn config.wsgi --log-file -`
- **Frontend build on Heroku:** Configure the `heroku/nodejs` buildpack before `heroku/python` (or build `frontend/` into `static/spa/` during the build step) so `collectstatic` picks up the compiled SPA bundle.
- Required production environment variables (see `.env.example`):
  - `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`
  - `DATABASE_URL`, `DB_SSL_REQUIRE=True`
  - `RESEND_API_KEY`, `DEFAULT_FROM_EMAIL`
  - `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_REGION_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`
- Health check endpoint: `GET /healthz/` (exempt from login wall, verifies DB `SELECT 1`).
