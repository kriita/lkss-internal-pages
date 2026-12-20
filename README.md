# LKSS Internwebb

New internal member portal (`internt.lkss.se`) for **Linköpings Studentsångare (LKSS)**, replacing the 2004 PHP `legacyweb`.

Built with **Python 3.15**, **Django 6.1** (targeting Django 6.2 LTS), **Django Ninja**, and **React 19 + TypeScript 7 + Material UI (MUI v9) + React Router v8** — designed so any future student *Webbmästare* can understand, run, and maintain it in an afternoon.

> **Zero real PII:** Development and test data is 100% synthetic (`@lkss.test`) via `seed_dev`.

---

## Try the App (60-Second Quickstart)

### Prerequisites
- **[`uv`](https://docs.astral.sh/uv/getting-started/installation/)** (automatically downloads Python 3.15 if not installed)
- **Node.js 22+ & `pnpm`** (only needed to build/develop `frontend/`, or use `pnpm dev` for Vite HMR on `:5173`)
- No Docker required for local dev! (SQLite is used automatically when `DATABASE_URL` is unset.)

### 1. Install, Seed & Run

**macOS / Linux:**
```bash
git clone <repo-url> lkss-internal-pages
cd lkss-internal-pages
uv sync
(cd frontend && pnpm install && pnpm run build)
DJANGO_DEBUG=True uv run python manage.py migrate
DJANGO_DEBUG=True uv run python manage.py seed_dev --reset
DJANGO_DEBUG=True uv run python manage.py runserver
```

**Windows (PowerShell):**
```powershell
git clone <repo-url> lkss-internal-pages
cd lkss-internal-pages
uv sync
cd frontend; pnpm install; pnpm run build; cd ..
$env:DJANGO_DEBUG = "True"
uv run python manage.py migrate
uv run python manage.py seed_dev --reset
uv run python manage.py runserver
```

> Want local PostgreSQL instead of SQLite? Copy `.env.example` to `.env`, run `docker compose up -d`, and run the same commands above.

Open **http://127.0.0.1:8000/** in your browser.

---

### 2. Test Accounts

All seeded accounts use the password **`devpass123`**:

| Email | Role / Status | Voice Part | What it lets you test |
|---|---|---|---|
| `webbmaster@lkss.test` | Superadmin + Webbmästare (`Styrelse` / `Webbgrupp`) | `T2` | Full inline `✎` editing across Startsida, Kalendarium, Poster, Matrikel, plus `/admin/` |
| `sangare@lkss.test` | Active singer (`Aktiva` / `Kören`) | `T1` | Standard choir singer view, 7+ pending signups (Nolle-P overflow), `T1` slot booking |
| `gamling@lkss.test` | Alumnus (`Gamlingar`) | `B1` | Alumni view, historical roles & past tour links (`Island 2016`, `Wales 2019`, `NSSS2020`) |

---

### 3. Guided Walkthrough ("What to Try")

Log in first as **`sangare@lkss.test`** (`devpass123`), then switch to **`webbmaster@lkss.test`** to compare admin controls:

1. **Startsida (`/`):**
   - **Obesvarade anmälningar:** Shows unanswered expected events at the top with one-click **`Anmäl`** / **`Avanmäl`** buttons. Notice how >5 pending items collapse cleanly into *"Visa alla X obesvarade"* so Nolle-P weeks don't flood the page.
   - **Open *Sjungning* slots:** Below pending RSVPs, see upcoming *Sjungningar* with open **`T1`** slots you can claim in one click.
   - **Kommande händelser & Anslagstavla:** Expected events are highlighted; pinned/recent announcements sit alongside.
   - **Light / Dark / System Mode:** Use the theme menu in the top-right AppBar (*Ljust läge / Mörkt läge / Följ systemet*, *Konserthus & Frack* palette).

2. **Kalendarium (`/kalender/`):**
   - **Filters:** Filter by `Kommande` / `Tidigare`, `Endast förväntade`, `Obesvarade`, and category (`Rep`, `Sjungning`, `Fest`, `Resa`, `Övrigt`).
   - **Månadskalender:** Click **Månadskalender** (`vy=manad`) to switch to a Monday–Sunday monthly grid.
   - **VVP-style *Sjungning* Slots:** Open any *Nolle-P-sjungning* or *Brödsjungning*. Try clicking **`Anmäl`** on a `T1` slot vs. a `B2` slot (strict own-`voice_part` matching is enforced in v1). Look at the *Brödsjungning* to see the **`(ersätter ...)`** substitute indicator.
   - **Calendar Subscription:** Expand *"Prenumerera i din kalender (.ics)"* for the per-user RFC 5545 `.ics` feed.

3. **Poster (`/poster`):**
   - View the choir's organs and positions per *Arbetsordning 2027*, filter by `Endast vakanta`, and notice the calm gray **`Vakant`** pills.
   - Log in as `webbmaster@lkss.test` and click **`✎`** on any role to assign a member or end a mandate inline.

4. **Matrikel (`/matrikel`) & Profiles (`/medlemmar/<id>`):**
   - Try live search (`t1`, `Uppsala`, names, nicknames), collapsible voice-part sections, and the **`Lista` / `Porträtt`** view toggle.
   - Open a member profile to see the Kjamiz-inspired layout, Swish button, and **Resor & turnéer** pills linking directly to `Resa` events (e.g. `Uppsalaturné 2027 →`).
   - Notice the GDPR *"Privat & administrativ info"* box is visible only on your own profile or to staff.
   - As `webbmaster@lkss.test`, try **`+ Ny medlem`**, **`✎ Redigera medlem`**, **`Exportera CSV`**, and **`Exportera Google Groups-CSV`**.

5. **Fotogalleri (`/fotogalleri`):**
   - Browse seeded photo albums, open an album's Lightbox, or upload new photos.

---

### 4. Things We'd Love Your Feedback On

- **Sjungningar vs. Kalendarium:** Should *Sjungningar* (Nolle-P & brödsjungningar) stay in Kalendariet with a filter pill, or get their own dedicated top-level tab?
- **Voice-part slot flexibility:** Right now `EventSlot` restricts booking to your own `voice_part`. How important is per-singer multi-voice eligibility (e.g., singing both `T1` and `T2`)?
- **Inline `✎` editing vs. dedicated admin views:** Does editing directly on `/`, `/kalender/`, `/poster/`, and `/matrikel/` feel intuitive?
- **Visual design:** How does *Konserthus & Frack* (light + dark mode) feel on desktop and mobile?

---

## Documentation

- **[Architecture Overview (`docs/architecture.md`)](docs/architecture.md)** — System architecture & domain model diagrams (Excalidraw).
- **[Developer Documentation (`docs/development.md`)](docs/development.md)** — Architecture, models, permissions matrix, theming, testing, and deployment.
- **[Architectural Decisions (`docs/decisions.md`)](docs/decisions.md)** — ADRs explaining key design choices.
- **[Webbmästare Handoff (`docs/handoff.md`)](docs/handoff.md)** — Swedish operational handoff guide.
- **[Deployment Plan (`docs/deployment-plan.md`)](docs/deployment-plan.md)** — Hosting comparison, security boundaries, & April 2027 go-live checklist.
- **[Proxmox LXC Autodeployer (`deploy/proxmox/README.md`)](deploy/proxmox/README.md)** — Community-style LXC + WireGuard + NPM staging installer.
- **[Google Groups Setup (`docs/google-groups-setup.md`)](docs/google-groups-setup.md)** — Automated `sync_google_groups` Admin SDK guide.
- **[Mailhook Compatibility (`docs/mailhook-compatibility.md`)](docs/mailhook-compatibility.md)** — `@lkss.se` mailing list & Google Groups cutover notes.
- **[TODO (`TODO.md`)](TODO.md)** — Deferred `legacyweb` features & deployment notes.
- **[Backlog (`BACKLOG.md`)](BACKLOG.md)** — Features intentionally deferred to v2.
