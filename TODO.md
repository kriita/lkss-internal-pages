# LKSS Internwebb — TODO & Deferred Features

This file tracks features from `legacyweb` and v2 ideas that were intentionally **deferred** from the React + MUI + Django Ninja v1 cutover so we can ship a clean, testable release first.

## Deferred from `legacyweb`

1. **Dokument / Wiki pages (`legacyweb/dokument/`):**
   - Editable internal markdown/HTML knowledge-base pages (stadgar, arbetsordningar, sångarinstruktioner, traditioner) with role-based edit permissions and revision history.
2. **Group pages (`legacyweb/grupp/`):**
   - Dedicated per-group landing pages (beyond the Poster / organ overview) where each committee (*utskott*, *klubbmasteri*, *PMG*, etc.) can maintain its own info text, links, and member roster.
3. **Group email broadcasts (`legacyweb/utskick.php`):**
   - Web UI for sending targeted emails to a derived/manual group or event reglist via Resend (`django-anymail`) with reply-to and attachment support (note: `@lkss.se` mailing lists themselves are moving to Google Workspace / Google Groups).
4. **File archive & Google Shared Drive (`legacyweb/filestore/`):**
   - Browse/link sheet music (*noter*), meeting minutes (*protokoll*), and shared choir documents stored in Google Workspace Shared Drives rather than Heroku/S3.

## v2 Roadmap (from `BACKLOG.md` & choir feedback)

1. **Dual-voice-part slot eligibility:**
   - Allow designated singers (e.g. T1+T2) to claim *Sjungning* slots in multiple voice parts via an explicit member capability field.
2. **Split *Sjungningar* vs. general events:**
   - Optional separate overview/tab for commercial/gig *Sjungningar* if the choir prefers them separated from rehearsals and parties.
3. **VVP-style Matrikel extras:**
   - *Utmärkelser* (medals/awards), *Citatbok* (quote book), and attendance/singing statistics.
4. **Google Workspace automation & OAuth:**
   - Automated Google Groups Directory API sync (beyond CSV bulk export) and optional `@lkss.se` Google OAuth login.

## Deployment & Operations

1. **Pre-release Staging (LXC + VPN with Mock Data):**
   - **Container:** Unprivileged Debian 12 / Ubuntu 24.04 LXC (1–2 vCPU, 1 GB RAM, 8–10 GB disk) accessible over WireGuard/Tailscale VPN.
   - **Runtime:** Non-root `lkss` user at `/opt/lkss-internal-pages`, local PostgreSQL (`apt install postgresql`), `uv`, and Node 22+ / `pnpm` (`cd frontend && pnpm install --frozen-lockfile && pnpm run build`).
   - **Process & Proxy:** `gunicorn config.wsgi --bind 127.0.0.1:8000 --workers 3` managed by `systemd`, fronted by **Caddy** serving `/static/` and `/media/` directly and reverse-proxying app/API requests to `:8000`.
   - **Mock Data:** Run `DJANGO_DEBUG=True uv run python manage.py seed_dev --reset` once to populate synthetic `@lkss.test` members, events, and gallery PNGs, then run the service with `DJANGO_DEBUG=False`.
   - **Cookie/CSRF Env Support:** Add an optional `DJANGO_SECURE_COOKIES` env var (defaulting to `not DEBUG`) and `CSRF_TRUSTED_ORIGINS` env parsing in `config/settings.py` so staging works over plain HTTP on a private VPN IP/hostname if Caddy internal HTTPS isn't enabled, plus add sample `deploy/` files (`Caddyfile`, `lkss.service`).

2. **Production Hosting Cost Optimization (replacing ~\$50/mo Heroku):**
   - Evaluate **Railway** (~\$5–10/mo, GitHub auto-deploys + managed Postgres, easiest handoff for future *Webbmästare*) vs. **Hetzner Cloud VPS + Docker Compose/Caddy** (~\€4–5/mo, EU/GDPR-native) vs. **Heroku Basic + Essential-0 Postgres** (~\$10–12/mo, down from legacy Standard/higher tiers).
   - Pair with **Cloudflare R2** (\$0 free tier up to 10 GB) via `django-storages` for portrait and `gallery` media uploads.

3. **Google Groups Migration (replacing AWS mail server):**
   - **Day 1:** Export `@lkss.se` mailing lists using `/matrikel/export/google-groups/` (and Django Admin group actions) into Google Workspace for Nonprofits.
   - **Automated Sync (VVP-style):** Add a Google Workspace Service Account (Domain-Wide Delegation for `admin.directory.group.member`) and a `sync_google_groups --dry-run` management command to sync `groups.services.resolve_mailing_list_recipients()` directly via the Google Admin SDK.
   - **Transactional Emails:** Keep **Resend** (`django-anymail`, 3,000 free emails/month) or configure **Google Workspace SMTP Relay** (`smtp-relay.gmail.com`) for password resets (`noreply@lkss.se`).

4. **Heroku multi-buildpack (`heroku/nodejs` + `heroku/python`):**
   - If staying on Heroku, add `heroku/nodejs` before `heroku/python` (or stage `static/spa/` during release) so `pnpm --dir frontend run build` outputs `static/spa/` before `manage.py collectstatic` runs.
   - Ensure `AWS_STORAGE_BUCKET_NAME` (S3/R2) is configured in production for portrait photos and `gallery` album photos (Heroku filesystem is ephemeral).
