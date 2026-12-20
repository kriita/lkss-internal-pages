---
name: lkss-verify
description: >-
  Run backend lint/checks/pytest, frontend typecheck/Vitest/Vite 8 build,
  and local dev server workflows for LKSS Internwebb.
---

# LKSS Internwebb Verification & Local Dev

All backend commands run from `c:\Users\Filip\git\lkss\lkss-internal-pages`.

## 1. Backend Verification Suite
```powershell
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest -v
```

## 2. Frontend Verification & Build (`frontend/`)
On Windows, ensure Node 26 and `pnpm` on `F:\antigravity-tmp` are on PATH, and always pass `--store-dir F:\antigravity-tmp\pnpm-store` when installing packages so `C:` stays clean:
```powershell
$env:Path = "C:\Program Files\nodejs;" + $env:Path
cd frontend
F:\antigravity-tmp\pnpm-home\pnpm.cmd run typecheck
F:\antigravity-tmp\pnpm-home\pnpm.cmd run test
F:\antigravity-tmp\pnpm-home\pnpm.cmd run build
```
`pnpm run build` outputs the production SPA bundle into `static/spa/` (gitignored).

## 3. Local Dev Server with Mock Data
```powershell
$env:DJANGO_DEBUG='True'
uv run python manage.py migrate --noinput
uv run python manage.py seed_dev --reset
uv run python manage.py runserver 127.0.0.1:8000 --noreload
```
- **Single-origin built SPA:** Open `http://127.0.0.1:8000/` (after `pnpm run build`).
- **Live HMR dev mode:** Keep Django running on `:8000`, run `pnpm dev` in `frontend/`, and open `http://localhost:5173/` (Vite proxies `/api`, `/media`, `/admin`, and `.ics`/CSV routes to `:8000`).

Seeded test logins (password `devpass123`):
- `webbmaster@lkss.test` (Superadmin + Webbmästare, `T2`)
- `sangare@lkss.test` (Aktiv sångare, `T1`)
- `gamling@lkss.test` (Gamling / Alumn, `B1`)
