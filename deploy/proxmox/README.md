# Proxmox VE LXC Autodeployer (WireGuard + Nginx Proxy Manager)

Community-script-style autodeployment for running **LKSS Internwebb** in an unprivileged Debian 12 LXC container behind **WireGuard + Nginx Proxy Manager (NPM)** for pre-release choir testing.

---

## Option A: One-Step Deploy From Proxmox VE Host

Run as `root` on your Proxmox VE host (either from a local clone or via `curl`):

```bash
DOMAIN="internt.lkss.test" PROTOCOL="https" SEED_MOCK_DATA="1" \
  bash deploy/proxmox/create-lkss-lxc.sh
```

Or directly from GitHub:
```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/kriita/lkss-internal-pages/main/deploy/proxmox/create-lkss-lxc.sh)"
```

### Common Overrides
| Variable | Default | Description |
|---|---|---|
| `CTID` | Auto (`pvesh get /cluster/nextid`) | Specific Proxmox Container ID |
| `DOMAIN` | `lkss.internal` | DNS hostname configured in NPM |
| `PROTOCOL` | `https` | Set `http` if testers use plain HTTP over WireGuard without NPM TLS |
| `IP` | `dhcp` | Static CIDR e.g. `10.10.20.50/24` |
| `GATEWAY` | *(empty)* | Required if `IP` is static |
| `SEED_MODE` | `demo` | `demo` (`seed_demo` full-semester mock), `dev` (`seed_dev`), or `none` |
| `SEED_MOCK_DATA` | `1` | Legacy alias: set `0` to force `SEED_MODE=none` |
| `DEMO_MODE` | `1` | Set `1` to show the demo banner & test-account picker on `/logga-in` |
| `DEMO_PASSWORD` | *(auto-generated)* | Shared password for seeded `seed_demo` accounts |
| `SHOW_DEMO_PASSWORD` | `0` | Set `1` to also display `DEMO_PASSWORD` on `/logga-in` (only for trusted VPN) |

### Standalone VPS `seed_demo` Usage
To re-seed or load custom local photos on any VPS (`DEBUG=False`):
```bash
uv run python manage.py seed_demo --reset --confirm-demo --password "<shared-password>"
# Optional: import real/stock photos from portraits/ and albums/ subdirectories:
uv run python manage.py seed_demo --reset --confirm-demo --password "<shared-password>" --photos-dir /path/to/demo-photos
```

---

## Option B: Inside an Existing Fresh Debian 12 / Ubuntu 24.04 LXC

```bash
DOMAIN="internt.lkss.test" PROTOCOL="https" SEED_MOCK_DATA="1" \
  bash install-in-lxc.sh
```

---

## Nginx Proxy Manager (NPM) Configuration

1. Create a **Proxy Host** in NPM:
   - **Domain Names:** `lkss.internal` (matching `DOMAIN`)
   - **Scheme:** `http`
   - **Forward Hostname / IP:** `<LXC_IP>`
   - **Forward Port:** `80`
   - **Block Common Exploits:** `ON`
   - **Websockets Support:** `ON`
2. **TLS / Cookies:**
   - **HTTPS in NPM (recommended, even with an internal/self-signed/DNS-01 cert):** Enable SSL in NPM (`Force SSL: ON`) and keep `DJANGO_SECURE_COOKIES=True`.
   - **Plain HTTP over WireGuard:** Set `PROTOCOL=http` when creating the LXC (sets `DJANGO_SECURE_COOKIES=False` in `/opt/lkss-internal-pages/.env`), otherwise browsers will not send `Secure` session/CSRF cookies over HTTP.
3. **DNS & WireGuard:** Point your WireGuard DNS entry for `DOMAIN` to your NPM IP, and restrict NPM / the LXC firewall to your WireGuard subnet.

---

## Updating the Container

From the Proxmox VE host:
```bash
pct exec <CTID> -- lkss-update
```
