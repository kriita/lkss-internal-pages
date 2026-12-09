---
name: lkss-verify
description: >-
  Run lint, formatting, Django system checks, migration checks, pytest, Tailwind CSS build,
  and local dev server workflows for LKSS Internwebb.
---

# LKSS Internwebb Verification & Local Dev

All commands run from `c:\Users\Filip\git\lkss\lkss-internal-pages`.

## 1. Pre-Commit Verification Suite
```powershell
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest
```

## 2. Local Tailwind CSS Rebuild
Source CSS is `assets/css/input.css`; output is `static/css/output.css` (gitignored).
If the Tailwind v4 binary is already cached in `.django_tailwind_cli/`:
```powershell
.\.django_tailwind_cli\tailwindcss-windows-x64-4.3.5.exe -i assets\css\input.css -o static\css\output.css
```
Otherwise run `uv run python manage.py tailwind build` (requires network on first download).

## 3. Local Dev Server with Mock Data
```powershell
$env:DJANGO_DEBUG='True'
uv run python manage.py migrate --noinput
uv run python manage.py seed_dev --reset
uv run python manage.py runserver 127.0.0.1:8000 --noreload
```
Seeded test logins (password `devpass123`):
- `webbmaster@lkss.test` (Superadmin + Webbmästare, `T2`)
- `sangare@lkss.test` (Aktiv sångare, `T1`)
- `gamling@lkss.test` (Gamling / Alumn, `B1`)
