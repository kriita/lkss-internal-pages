# Handbok för Webbmästare (`docs/handoff.md`)

Välkommen till **LKSS Internwebb** (`internt.lkss.se`)! Detta repo är byggt med Django, HTMX och Tailwind CSS för att vara lätt att förstå och underhålla på en eftermiddag.

Se även:
- **[README.md](../README.md)** — Snabbstart på 60 sekunder och testguide för att utvärdera appen.
- **[docs/architecture.md](architecture.md)** — Arkitekturöversikt och datamodelldiagram.
- **[docs/development.md](development.md)** — Teknisk utvecklardokumentation (datamodell, behörigheter, tema, driftsättning).
- **[docs/decisions.md](decisions.md)** — Arkitekturella beslut (ADR).

## Lokal utvecklingsmiljö

Krav: [`uv`](https://docs.astral.sh/uv/) och Docker (valfritt — SQLite används automatiskt om `DATABASE_URL` inte är satt).

```powershell
# 1. Kopiera miljövariabler
copy .env.example .env

# 2. (Valfritt men rekommenderat) Starta lokal PostgreSQL
docker compose up -d

# 3. Installera beroenden (laddar ner Python 3.15 automatiskt vid behov)
uv sync

# 4. Kör databasmigreringar och ladda syntetisk testdata (ingen riktig PII)
$env:DJANGO_DEBUG = "True"
uv run python manage.py migrate
uv run python manage.py seed_dev --reset

# 5. Starta utvecklingsservern (inkl. Tailwind-kompilering)
uv run python manage.py tailwind runserver
```

Testkonton skapade av `seed_dev` (lösenord `devpass123`):
- `webbmaster@lkss.test` — Superadmin + Webbmästare (`T2`)
- `sangare@lkss.test` — Aktiv sångare (`T1`)
- `gamling@lkss.test` — Gamling / Alumn (`B1`)

## Kvalitet & Tester

Kör alltid dessa innan commit:

```powershell
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest
```

## App-struktur

- `config/` — Django-inställningar, URL:er (inkl. Startsida `/` och `/healthz/`), WSGI/ASGI.
- `members/` — `Member` (användarmodell), Matrikel (`/matrikel/`), Kjamiz-inspirerade profilsidor, direktredigering (`+ Ny medlem`, `✎ Redigera medlem`), CSV-/Google Groups-export och stängd självregistrering.
- `groups/` — `Role`, tidsbestämda `RoleAssignment`, `Group` (manuella, resor, avtalskörer, additiva härledda grupper), `services.py` (medlemsberäkning & e-postlistor) och `/poster/` (Arbetsordning 2027 + direktredigering via `✎`).
- `events/` — `EventType` (`Rep`, `Sjungning`, `Fest`, `Resa`, `Övrigt`), `Event`, `Reglist` + ögonblicksbildade `Registration`-rader, VVP-inspirerade `EventSlot`-platser för sjungningar (inkl. `(ersätter ...)`), `Announcement` (Anslagstavla på `/`), månadskalender och personligt `.ics`-flöde.
- `migration/` — Management-kommandon (`seed_dev` för syntetisk devdata och `import_legacy_mysql` för idempotent import från `legacyweb`-dumpar).

## Migrering från `legacyweb` (MySQL-dump)

```powershell
# Torr körning först (rullar tillbaka transaktionen, visar antal och varningar)
uv run python manage.py import_legacy_mysql path/to/dump.sql.gz --dry-run

# Skarp import (idempotent — kan köras om utan att skriva över nya lösenord)
uv run python manage.py import_legacy_mysql path/to/dump.sql.gz
```

## Styrelseexport (Matrikel & Django Admin)

Behöriga funktionärer (`Matrikeladministratörer` / `is_staff`) kan exportera CSV direkt från `/matrikel/` (*Exportera CSV* och *Exportera Google Groups-CSV*). I Django `/admin/` (endast superusers) finns dessutom åtgärder (*Actions*) för UTF-8 BOM-CSV på:
- **Medlemmar:** *Exportera valda medlemmar till CSV*
- **Grupper:** *Exportera lösta gruppmedlemmar till CSV* och *Exportera för Google Groups-import (CSV)*
- **Anmälningslistor:** *Exportera anmälningslista till CSV* (inkluderar `Ej svarat`, ersättare och specialkost)
