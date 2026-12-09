# Handbok för Webbmästare (`docs/handoff.md`)

Välkommen till **LKSS Internwebb** (`internt.lkss.se`)! Detta repo är byggt med Django, HTMX och Tailwind CSS för att vara lätt att förstå och underhålla på en eftermiddag.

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
uv run python manage.py migrate
uv run python manage.py seed_dev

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

- `config/` — Django-inställningar, URL:er, WSGI/ASGI, `/healthz/`.
- `members/` — `Member` (användarmodell), inloggningsadapter (stängd självregistrering), admin.
- `groups/` — `Role`, tidsbestämda `RoleAssignment`, `Group` (manuella, resor, avtalskörer, additiva härledda grupper) och `services.py` (medlemsberäkning & e-postlistor).
- `events/` — `EventType`, `Event`, `Reglist` (anmälningslistor med stämstatistik), `Registration`.
- `migration/` — Management-kommandon (`seed_dev` i fas 1; legacy MySQL-import i senare fas).
