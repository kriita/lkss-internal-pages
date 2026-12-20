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

## Pre-v1 Production Cleanup

1. **Remove VVP / Kjamiz references before v1 prod handoff:**
   - Kept intentionally during development as design reference. Before handing the repo/app over to choir members for v1 production, scrub/rephrase leftover VVP & Kjamiz mentions in `README.md`, `TODO.md`, `BACKLOG.md`, `docs/`, and code comments (optionally keeping historical ADR context only in `docs/decisions.md` and deciding whether to keep the *"Vårsittning på VilleValla"* seed event in `migration/management/commands/seed_dev.py`).

## Deployment & Operations (See `docs/deployment-plan.md`)

1. **Pre-release Staging (Proxmox LXC + WireGuard + NPM):**
   - Autodeployer scripts (`deploy/proxmox/create-lkss-lxc.sh`, `install-in-lxc.sh`) and `DJANGO_SECURE_COOKIES` / `DJANGO_CSRF_TRUSTED_ORIGINS` / `DJANGO_TRUSTED_PROXY_COUNT` env support are implemented. Next: run `create-lkss-lxc.sh` on Proxmox host and configure NPM + WireGuard.

2. **Google Groups Live Cutover:**
   - `sync_google_groups --dry-run` is implemented (`groups/google_sync.py`); next: create GCP Service Account + Domain-Wide Delegation per `docs/google-groups-setup.md`.

3. **Production Hosting Cutover (replacing ~\$50/mo Heroku):**
   - Choose **Railway (`europe-west4`)** (~\$5–10/mo) or **Hetzner Cloud CX22** (~€4.50/mo) + **Cloudflare R2** (\$0 free tier) + **Resend** (\$0 free tier) per `docs/deployment-plan.md`.
