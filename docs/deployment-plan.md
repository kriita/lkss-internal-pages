# LKSS Internwebb — Production Deployment Plan (`docs/deployment-plan.md`)

A concrete, security-audited deployment plan for moving **LKSS Internwebb** (`internt.lkss.se`) from pre-release WireGuard/Proxmox testing to production in **March–April 2027** — replacing the legacy ~\$50/month Heroku + AWS mail setup.

---

## 1. Hosting Comparison & Security Audit Decision

Application-layer security (~80% of our posture: Argon2 password hashing, `HttpOnly`/`SameSite=Lax` session cookies, CSRF enforcement, server-side GDPR field stripping, Pillow WebP re-encoding + EXIF GPS stripping, CSV formula sanitization, and `django-axes` brute-force protection) is identical across all hosting options. The remaining ~20% differs at **four infrastructure boundaries**:

| Boundary | **Railway (`europe-west4`)** *(Recommended PaaS)* | **Hetzner Cloud VPS (`CX22`, EU)** | **Heroku (Scaled-Down)** | **Proxmox LXC + WireGuard + NPM** *(Pre-Release Staging)* |
|---|---|---|---|---|
| **Est. Monthly Cost** | **~\$5–10/mo** (Hobby + Postgres) | **~€4.50/mo** | **~\$12/mo** (`Basic` + `Essential-0`) | **\$0/mo** (self-hosted) |
| **Jurisdiction / GDPR** | EU region (`europe-west4`) | 100% EU-owned (DE/FI) | US-owned company, EU region | Self-hosted |
| **Proxy Trust (`X-Forwarded-*`)** | Managed edge (`TRUSTED_PROXY_COUNT=1`) | Self-managed Caddy/NPM (`127.0.0.1` / Docker bridge) | Managed router (`TRUSTED_PROXY_COUNT=1`) | NPM → LXC Nginx (`127.0.0.1` socket) |
| **Media Isolation** | **Cloudflare R2** (\$0, pre-signed URLs, separate origin) | Local disk (needs `nosniff` + CSP sandbox) **or** R2 | **Cloudflare R2** (ephemeral dyno disk) | Local Nginx `/media/` (`nosniff` + CSP sandbox) |
| **Handoff to Future *Webbmästare*** | **Easiest** (Git push auto-deploy, managed Postgres backups) | Harder (requires Linux/OS/backup maintenance) | Easy (familiar, pricier) | Staging / internal only |

### Decision
1. **Now (Testing Phase):** Use **[deploy/proxmox/](../deploy/proxmox/README.md)** on Proxmox VE behind **WireGuard + Nginx Proxy Manager** with synthetic `seed_dev` data (`\$0/mo`).
2. **Production (April 2027):** Deploy on **Railway (`europe-west4`) + Cloudflare R2** (~\$5–10/mo, zero Linux maintenance for future *Webbmästare*), **or** **Hetzner Cloud CX22 + Docker/Caddy + Cloudflare R2** (~€4.50/mo) if you prefer 100% EU-owned infrastructure.

---

## 2. Pre-Release Staging Runbook (Proxmox LXC + WireGuard + NPM)

1. Run [deploy/proxmox/create-lkss-lxc.sh](../deploy/proxmox/create-lkss-lxc.sh) as `root` on your Proxmox VE host:
   ```bash
   DOMAIN="internt.lkss.test" PROTOCOL="https" SEED_MOCK_DATA="1" \
     bash deploy/proxmox/create-lkss-lxc.sh
   ```
   *(Set `PROTOCOL="http"` if testers connect over plain HTTP on WireGuard without TLS in NPM; this sets `DJANGO_SECURE_COOKIES=False` in `.env`.)*
2. Configure **Nginx Proxy Manager (NPM)** to forward `DOMAIN` → `http://<LXC_IP>:80` with **Block Common Exploits** and **Websockets Support** enabled.
3. Restrict access to the NPM staging host to your **WireGuard** subnet/DNS.
4. Update anytime from Proxmox: `pct exec <CTID> -- lkss-update`.

---

## 3. External Services Cutover (Retiring AWS Mail & \$50/mo Heroku)

| Service | Replacement | Cost | Setup Reference |
|---|---|---|---|
| **AWS Mail Server** (`@lkss.se` lists) | **Google Workspace for Nonprofits + Google Groups** (`sync_google_groups`) | **\$0/mo** | [docs/google-groups-setup.md](google-groups-setup.md) |
| **Transactional Email** (password resets) | **Resend** (`django-anymail`, 3,000/mo free) or Google SMTP relay | **\$0/mo** | `RESEND_API_KEY` in `.env.example` |
| **Portrait & Gallery Media** | **Cloudflare R2** (`django-storages` S3, `querystring_auth=True`, 10 GB free) | **\$0/mo** | `AWS_STORAGE_BUCKET_NAME` + R2 endpoint |

### DNS Checklist Before Cutover
- Point `internt.lkss.se` (`CNAME` / `A`) to the new host (and configure SSL).
- Update **MX**, **SPF** (`include:_spf.google.com` + Resend if used), **DKIM**, and **DMARC** records for `lkss.se` per Google Workspace & Resend verification.

---

## 4. Legacy `legacyweb` MySQL Migration & Onboarding

1. Export the production `legacyweb` MySQL database (`dump.sql.gz`) locally — **never commit SQL dumps to Git**.
2. Run a dry-run first against a local/staging database:
   ```bash
   uv run python manage.py import_legacy_mysql path/to/dump.sql.gz --dry-run
   ```
3. Run the live import on the production database:
   ```bash
   uv run python manage.py import_legacy_mysql path/to/dump.sql.gz
   ```
4. **Member Onboarding:** Legacy SHA1 hashes are intentionally never imported. Members click **"Glömt lösenord?"** on `/logga-in` (powered by `allauth.account.forms.ResetPasswordForm`, which supports unusable passwords) to set their new Argon2 password.

---

## 5. Production Environment Variables & Go-Live Checklist

Required in production (`DJANGO_DEBUG=False` fails closed if `DJANGO_SECRET_KEY` is missing):
```env
DJANGO_SECRET_KEY=<64-char random hex>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=internt.lkss.se
DJANGO_CSRF_TRUSTED_ORIGINS=https://internt.lkss.se
DJANGO_SECURE_COOKIES=True
DJANGO_SSL_REDIRECT=True
DJANGO_TRUSTED_PROXY_COUNT=1
DATABASE_URL=postgres://...
DB_SSL_REQUIRE=True
RESEND_API_KEY=re_...
DEFAULT_FROM_EMAIL=LKSS Internwebb <no-reply@lkss.se>
AWS_STORAGE_BUCKET_NAME=lkss-internwebb-media
AWS_S3_REGION_NAME=auto
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
```

### Go-Live & Rollback
1. Enable maintenance notice on `legacyweb` and take a final MySQL backup.
2. Run `import_legacy_mysql`, `sync_google_groups --dry-run` → live sync, and verify `GET /healthz/` returns `{"status": "ok"}`.
3. Verify login, password reset email delivery, `.ics` feed (`/kalender/prenumerera/<token>/lkss.ics`), and a test photo upload to R2.
4. **April 2027 Upgrade:** Bump `django>=6.2,<6.3` in `pyproject.toml` once **Django 6.2 LTS** releases.
5. **Rollback:** Because `legacyweb` and its MySQL dump remain untouched during cutover, DNS can be repointed back to `legacyweb` at any time if a critical blocker appears.
