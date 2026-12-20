# Google Workspace & Google Groups Sync Setup (`docs/google-groups-setup.md`)

This guide explains how to retire LKSS's legacy AWS mail server in favor of **Google Workspace for Nonprofits + Google Groups**, synced automatically from LKSS Internwebb via `manage.py sync_google_groups` (replacing the pattern from `vvp/backend/app/models/google_group.rb`).

---

## 1. Day-1 Option: Manual Bulk-Import CSV (No API Setup)

Even before enabling the Admin SDK API, authorized members (`Matrikeladministratörer` / `is_staff`) can download:
- `GET /matrikel/export/google-groups/` (from **Matrikel**)
- Or Django `/admin/` → **Grupper** → *Exportera för Google Groups-import (CSV)*

Upload the generated CSV directly in **Google Admin Console → Directory → Groups → Bulk update group members**.

---

## 2. Automated Sync Setup (`sync_google_groups`)

### Step A: Google Cloud Service Account
1. In [Google Cloud Console](https://console.cloud.google.com/), create a project (e.g., `lkss-internwebb`) under the LKSS Google Workspace organization.
2. Enable the **Admin SDK API** (`admin.googleapis.com`).
3. Create a **Service Account** (e.g., `lkss-groups-sync@lkss-internwebb.iam.gserviceaccount.com`) and generate a JSON key (or store it in `GOOGLE_WORKSPACE_SERVICE_ACCOUNT_JSON`).
4. Note the Service Account's **Unique ID** (Client ID).

### Step B: Domain-Wide Delegation in Google Admin
1. Open [admin.google.com](https://admin.google.com/) → **Security → Access and data control → API controls → Manage Domain Wide Delegation**.
2. Click **Add new**, enter the Service Account's **Client ID**, and authorize these exact OAuth scopes:
   - `https://www.googleapis.com/auth/admin.directory.group`
   - `https://www.googleapis.com/auth/admin.directory.group.member`
3. Set `GOOGLE_WORKSPACE_ADMIN_EMAIL` to a super-admin / groups-admin Workspace user (e.g., `webbmaster@lkss.se`) for impersonation.

### Step C: Environment Variables
```env
GOOGLE_WORKSPACE_ADMIN_EMAIL=webbmaster@lkss.se
GOOGLE_WORKSPACE_SERVICE_ACCOUNT_FILE=/etc/lkss/google-sa.json
# Or paste the single-line JSON directly for PaaS (Railway/Heroku):
# GOOGLE_WORKSPACE_SERVICE_ACCOUNT_JSON={"type":"service_account",...}
```

---

## 3. Running & Scheduling the Sync

Always test with `--dry-run` first:
```bash
uv run python manage.py sync_google_groups --dry-run
```

Create any missing `@lkss.se` groups and apply changes:
```bash
uv run python manage.py sync_google_groups --create-missing-groups
```

### Safety Brakes Built Into `sync_google_groups`
- **Gmail dot-insensitivity:** `kalle.tenor@gmail.com` and `kalletenor@gmail.com` are treated as identical so Gmail dot-variants never cause add/remove churn.
- **Role/Type preservation:** Only `USER` entries with role `MEMBER` are synced; nested `GROUP` members or manual `OWNER`/`MANAGER` entries are left untouched.
- **Removal limit (`--max-removals 15`):** If a group would lose more than 15 members in one run (e.g., due to a misconfigured derived rule), removals are halted with a warning unless `--force-removals` is passed.
