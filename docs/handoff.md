# Handbok för Webbmästare (`docs/handoff.md`)

Välkommen till **LKSS Internwebb** (`internt.lkss.se`)! Detta repo är byggt med **Django 6.1**, **Django Ninja** (typat JSON-API) och en **React 19 + TypeScript 7 + MUI v9 + React Router v8**-SPA (`frontend/`, byggd med Vite 8 och `pnpm` in i `static/spa/`) för att vara lätt att förstå och underhålla på en eftermiddag.

Se även:
- **[README.md](../README.md)** — Snabbstart på 60 sekunder och testguide för att utvärdera appen.
- **[docs/architecture.md](architecture.md)** — Arkitekturöversikt och datamodell.
- **[docs/development.md](development.md)** — Teknisk utvecklardokumentation (datamodell, behörigheter, MUI v9-tema, säkerhet, driftsättning).
- **[docs/decisions.md](decisions.md)** — Arkitekturella beslut (ADR).
- **[TODO.md](../TODO.md)** — Kvarvarande funktioner från `legacyweb` och v2-idéer.

## Lokal utvecklingsmiljö

Krav: [`uv`](https://docs.astral.sh/uv/), Node.js 22+ med `pnpm`, och Docker (valfritt — SQLite används automatiskt om `DATABASE_URL` inte är satt).

```powershell
# 1. Kopiera miljövariabler
copy .env.example .env

# 2. (Valfritt men rekommenderat) Starta lokal PostgreSQL
docker compose up -d

# 3. Installera Python- och frontendberoenden
uv sync
cd frontend; pnpm install; pnpm run build; cd ..

# 4. Kör databasmigreringar och ladda syntetisk testdata (ingen riktig PII)
$env:DJANGO_DEBUG = "True"
uv run python manage.py migrate
uv run python manage.py seed_dev --reset

# 5. Starta utvecklingsservern (serverar både /api/ och byggda static/spa/)
uv run python manage.py runserver
```

Vill du ha snabb HMR vid frontendutveckling? Låt Django köra på `:8000` och kör `pnpm dev` i `frontend/` (`http://localhost:5173/`, Vite proxar `/api`, `/media`, `/admin` och `.ics`/CSV till `:8000`).

Testkonton skapade av `seed_dev` (lösenord `devpass123`):
- `webbmaster@lkss.test` — Superadmin + Webbmästare (`T2`)
- `sangare@lkss.test` — Aktiv sångare (`T1`)
- `gamling@lkss.test` — Gamling / Alumn (`B1`)

## Kvalitet & Tester

Kör alltid dessa innan commit:

```powershell
# Backend
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest -v

# Frontend (i frontend/)
pnpm run typecheck
pnpm run test
pnpm run build
```

## App-struktur

- `api/` — Django Ninja-API (`/api/auth`, `/home`, `/announcements`, `/events`, `/positions`, `/members`, `/gallery`; OpenAPI-docs på `/api/docs` när `DEBUG=True`).
- `config/` — Django-inställningar, `ApiAwareLoginRequiredMiddleware`, URL:er (SPA catch-all, `/healthz/`, `.ics`-flöden, CSV-exporter), WSGI/ASGI.
- `frontend/` — React 19 + TypeScript 7 + MUI v9 + React Router v8 + Vite 8 + Vitest 5-SPA.
- `members/` — `Member` (användarmodell), Matrikel-sök/statistik, Kjamiz-data, CSV-/Google Groups-export och stängd självregistrering.
- `groups/` — `Role`, tidsbestämda `RoleAssignment`, `Group` (manuella, resor, avtalskörer, additiva härledda grupper), `services.py` (medlemsberäkning, e-postlistor & Arbetsordning 2027-översikt).
- `events/` — `EventType` (`Rep`, `Sjungning`, `Fest`, `Resa`, `Övrigt`), `Event`, `Reglist` + ögonblicksbildade `Registration`-rader, VVP-inspirerade `EventSlot`-platser för sjungningar (inkl. `(ersätter ...)`), `Announcement` (Anslagstavla på `/`) och personligt `.ics`-flöde.
- `gallery/` — `PhotoAlbum`, `Photo` och Pillow-validering för bilduppladdningar.
- `migration/` — Management-kommandon (`seed_dev` för syntetisk devdata + PNG-bilder och `import_legacy_mysql` för idempotent import från `legacyweb`-dumpar).

## Migrering från `legacyweb` (MySQL-dump)

```powershell
# Torr körning först (rullar tillbaka transaktionen, visar antal och varningar)
uv run python manage.py import_legacy_mysql path/to/dump.sql.gz --dry-run

# Skarp import (idempotent — kan köras om utan att skriva över nya lösenord)
uv run python manage.py import_legacy_mysql path/to/dump.sql.gz
```

## Styrelseexport (Matrikel & Django Admin)

Behöriga funktionärer (`Matrikeladministratörer` / `is_staff`) kan exportera CSV direkt från `/matrikel` (*Exportera CSV* och *Exportera Google Groups-CSV*). I Django `/admin/` (endast superusers) finns dessutom åtgärder (*Actions*) för UTF-8 BOM-CSV på:
- **Medlemmar:** *Exportera valda medlemmar till CSV*
- **Grupper:** *Exportera lösta gruppmedlemmar till CSV* och *Exportera för Google Groups-import (CSV)*
- **Anmälningslistor:** *Exportera anmälningslista till CSV* (inkluderar `Ej svarat`, ersättare och specialkost)
