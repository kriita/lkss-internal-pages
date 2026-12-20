# Architecture Overview (`docs/architecture.md`)

A high-level guide to how **LKSS Internwebb** (`internt.lkss.se`) is structured, how its domain models fit together, and how requests flow through the system.

---

## 1. System & App Architecture

![LKSS Internwebb App Architecture](images/app-architecture.png)

> *Note:* The Excalidraw PNGs in `docs/images/` were generated before the ADR-009/010 SPA + `gallery` cutover; the text below describes the current architecture.

### Request Pipeline & Single-Origin SPA Structure
LKSS Internwebb is a **single-origin Django 6.1 + Django Ninja API** serving a **React 19 + TypeScript 7 + MUI v9 + React Router v8** SPA (`frontend/`, built with Vite 8 into `static/spa/`):

1. **Ingress & Static Assets (`Gunicorn` + `WhiteNoise`):**
   - `Procfile` runs `release: python manage.py migrate --noinput` and serves `config.wsgi` via `gunicorn`.
   - `WhiteNoise` serves compiled static files (including `static/spa/` and `static/images/lkss_logo_white.png`).
2. **Middleware Stack & Security (`config/settings.py`):**
   - `ApiAwareLoginRequiredMiddleware` returns `401` JSON for unauthenticated `/api/` requests while allowing the SPA shell and `@login_not_required` endpoints (`/healthz/`, `.ics` feeds, `/accounts/reset/...`) to load.
   - Same-origin **Django session cookies** (`HttpOnly`, `SameSite=Lax`, `Secure` in prod) + Django CSRF (`X-CSRFToken`) protect all authenticated API requests and mutations.
   - `allauth.account.middleware.AccountMiddleware` supports password-reset email links (public signup is closed via `NoSignupAccountAdapter`).
   - `axes.middleware.AxesMiddleware` enforces brute-force lockout protection.
3. **Domain Apps & Typed API (`api/`):**
   - **`api/`:** Django Ninja routers (`/api/auth`, `/api/home`, `/api/announcements`, `/api/events`, `/api/positions`, `/api/members`, `/api/gallery`) with Pydantic schemas and OpenAPI docs at `/api/docs` in `DEBUG` mode.
   - **`members`:** Custom `AUTH_USER_MODEL` (`Member`), Matrikel search/stats helpers, server-side GDPR-gated private fields, and CSV / Google Groups CSV exports.
   - **`groups`:** `Role`, time-bounded `RoleAssignment`, `Group` (`MANUAL`, `TOUR`, `CONTRACT_CHOIR`, `DERIVED`), cycle-safe additive group & mailing-list resolution (`groups/services.py`), and *Arbetsordning 2027* organ/vacancy builder.
   - **`events`:** `EventType`, `Event`, `Reglist` + snapshotted `Registration`, VVP-inspired `EventSlot` booking, `Announcement` (Startsida bulletin board), and per-user RFC 5545 `.ics` feeds.
   - **`gallery`:** `PhotoAlbum` & `Photo` with Pillow image validation (`validate_uploaded_image`) and album cover/multi-upload support.
   - **`migration`:** `seed_dev` (synthetic zero-PII dev data + generated Pillow PNGs) and `import_legacy_mysql` (zero-dependency idempotent importer for 2004 PHP `legacyweb` MySQL dumps).
4. **External Services & Storage:**
   - **PostgreSQL** in production & local Docker (`compose.yaml`), with automatic **SQLite** fallback when `DATABASE_URL` is unset.
   - **AWS S3 / R2** (`django-storages`) for member portrait uploads (`./media/` locally).
   - **Resend** (`django-anymail`) for transactional email (console backend in dev).
   - **Google Workspace / Google Groups** for `@lkss.se` mailing lists, fed via bulk-import CSV exports.

---

## 2. Domain Model Structure

![LKSS Internwebb Domain Model Structure](images/model-structure.png)

### Key Design Invariants

1. **Single `Member` Model with Nullable Unique Email & Orthogonal `deceased_date`:**
   - `Member` serves as both auth user and choir profile (`AUTH_USER_MODEL = "members.Member"`).
   - `email` is nullable and unique (`""` normalized to `None`), allowing historical/deceased members without email addresses to exist without fake placeholders.
   - `deceased_date` is orthogonal to `membership_status` (`ACTIVE`, `ON_LEAVE`, `ALUMNUS`, `HONORARY`, `FRIEND`), preserving whether a deceased member was an alumnus or honorary member while automatically setting `is_active = False`.

2. **Purely Additive Derived Groups (Zero Subtraction Rules):**
   - Legacy `legacyweb` relied on ordered `add`/`subtract` group rules. In the new schema, status/opt-out filters live on `Member` (`membership_status`, `receives_fracktuellt`, `musicum_card_type`), so derived `Group`s (`SystemRule` + `included_roles` + `included_groups`) are pure additive unions resolved safely against cycles in `groups/services.py`.

3. **Snapshotted `Registration` Rows (Fixing the 10-Year Ghost Bug):**
   - In `SignupMode.RSVP`, saving an event calls `snapshot_reglist_invitees()`, creating individual `Registration(status=PENDING, expected=True, voice_part_snapshot=...)` rows for the current target group members.
   - `Reglist.voice_part_summary()` counts snapshotted `PENDING` rows instead of dynamically querying `Kören` years later—preventing new choir members from appearing as "unanswered" on historical events.
   - `replacing_member` tracks when a same-voice member steps in (`Hoppa in (ersätter ...)`).

4. **VVP-Inspired `EventSlot` for *Sjungningar*:**
   - In `SignupMode.SLOTS` (inspired by VilleValla Pub's `Shift` model), each singing spot is an explicit `EventSlot(event, voice_part, member, expected_member)` row.
   - A DB unique constraint (`unique_member_per_event_slot`) ensures a singer holds at most one slot per event, and `member_can_claim_slot()` enforces strict own-`voice_part` matching in v1.
   - When `member` differs from `expected_member` (e.g. a substitute taking a *brödsjungning* spot), the UI renders `(ersätter <FirstName>)`.

5. **Photo Gallery (`gallery`) & Image Validation:**
   - `PhotoAlbum` (optionally linked to an `Event` or `GroupKind.TOUR`) + `Photo` (`uploaded_by`, `cover_photo`) are served via `/api/gallery/*`.
   - `validate_uploaded_image()` verifies uploaded portraits and album photos with Pillow and enforces size limits before storage.

---

## 3. Key Runtime Flows

- **Typed JSON API & Single-Origin Session/CSRF Flow:** The React 19 + MUI v9 SPA (`frontend/`, built into `static/spa/`) communicates exclusively with Django Ninja (`/api/*`) on the same origin using `HttpOnly` session cookies (`SameSite=Lax`, `Secure` in prod) and `X-CSRFToken` headers. `ApiAwareLoginRequiredMiddleware` returns `401` JSON on unauthenticated `/api/` requests while serving the SPA shell on browser routes.
- **Per-User `.ics` Calendar Feed:** `GET /kalender/prenumerera/<token>/lkss.ics` (and legacy `GET /icalendar.php/<legacy_id>/<token>/lkss.ics`) authenticates by `Member.calendar_token` (with `@login_not_required`), filters to visible events, and includes the member's `EventSlot` or `Registration` status in the `VEVENT` description.
- **Legacy MySQL Migration:** `import_legacy_mysql` parses `.sql`/`.sql.gz` dumps in Python without needing a MySQL server, preserves `legacy_id` and `calendar_token`, and never imports legacy SHA1 password hashes.
