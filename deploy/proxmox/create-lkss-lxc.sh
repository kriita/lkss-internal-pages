#!/usr/bin/env bash
# Proxmox VE Community-Style LXC Autodeployer for LKSS Internwebb
# Run on the Proxmox VE host as root:
#   bash create-lkss-lxc.sh
# Or override defaults via environment variables:
#   DOMAIN=lkss.internal PROTOCOL=http SEED_MOCK_DATA=1 bash create-lkss-lxc.sh
set -euo pipefail

CTID="${CTID:-}"
HOSTNAME="${HOSTNAME:-lkss-internwebb}"
MEMORY="${MEMORY:-2048}"
SWAP="${SWAP:-512}"
CORES="${CORES:-2}"
DISK_SIZE="${DISK_SIZE:-10}"
STORAGE="${STORAGE:-}"
TEMPLATE_STORAGE="${TEMPLATE_STORAGE:-local}"
BRIDGE="${BRIDGE:-vmbr0}"
IP="${IP:-dhcp}"
GATEWAY="${GATEWAY:-}"
VLAN="${VLAN:-}"

DOMAIN="${DOMAIN:-lkss.internal}"
PROTOCOL="${PROTOCOL:-https}"
REPO_URL="${REPO_URL:-https://github.com/kriita/lkss-internal-pages.git}"
BRANCH="${BRANCH:-main}"
SEED_MOCK_DATA="${SEED_MOCK_DATA:-1}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

info()  { printf "\033[1;34m[INFO]\033[0m %s\n" "$*"; }
ok()    { printf "\033[1;32m[OK]\033[0m   %s\n" "$*"; }
err()   { printf "\033[1;31m[ERR]\033[0m  %s\n" "$*" >&2; exit 1; }

command -v pct >/dev/null 2>&1 || err "Run this script on a Proxmox VE host (pct not found)."
command -v pveam >/dev/null 2>&1 || err "pveam not found."
command -v pvesh >/dev/null 2>&1 || err "pvesh not found."
[[ "$EUID" -eq 0 ]] || err "Run as root on the Proxmox VE host."

if [[ -z "$CTID" ]]; then
  CTID="$(pvesh get /cluster/nextid)"
fi

if [[ -z "$STORAGE" ]]; then
  STORAGE="$(pvesm status -content rootdir | awk 'NR==2 {print $1}')"
  [[ -n "$STORAGE" ]] || err "Could not auto-detect rootdir storage. Set STORAGE=..."
fi

info "Updating Proxmox template index..."
pveam update >/dev/null
TEMPLATE_NAME="$(pveam available -section system | awk '/debian-12-standard_.*_amd64\.tar\.zst/ {print $2}' | sort -V | tail -n1)"
[[ -n "$TEMPLATE_NAME" ]] || err "Could not find Debian 12 LXC template in pveam."

if ! pveam list "$TEMPLATE_STORAGE" | grep -q "$TEMPLATE_NAME"; then
  info "Downloading $TEMPLATE_NAME to $TEMPLATE_STORAGE..."
  pveam download "$TEMPLATE_STORAGE" "$TEMPLATE_NAME"
fi

NET_OPT="name=eth0,bridge=${BRIDGE},ip=${IP},firewall=1"
if [[ -n "$GATEWAY" ]]; then
  NET_OPT="${NET_OPT},gw=${GATEWAY}"
fi
if [[ -n "$VLAN" ]]; then
  NET_OPT="${NET_OPT},tag=${VLAN}"
fi

info "Creating unprivileged Debian 12 LXC CTID=$CTID ($HOSTNAME, ${CORES}c, ${MEMORY}MB RAM, ${DISK_SIZE}GB on $STORAGE)..."
pct create "$CTID" "${TEMPLATE_STORAGE}:vztmpl/${TEMPLATE_NAME}" \
  --hostname "$HOSTNAME" \
  --ostype debian \
  --arch amd64 \
  --cores "$CORES" \
  --memory "$MEMORY" \
  --swap "$SWAP" \
  --rootfs "${STORAGE}:${DISK_SIZE}" \
  --net0 "$NET_OPT" \
  --unprivileged 1 \
  --features nesting=1 \
  --onboot 1 \
  --start 1

info "Waiting for container network & IPv4 address..."
LXC_IP=""
for _ in $(seq 1 30); do
  LXC_IP="$(pct exec "$CTID" -- hostname -I 2>/dev/null | awk '{print $1}' || true)"
  if [[ -n "$LXC_IP" ]]; then
    break
  fi
  sleep 2
done
[[ -n "$LXC_IP" ]] || err "Container did not obtain an IPv4 address within 60s."
ok "Container $CTID is up at $LXC_IP"

INSTALLER_LOCAL="${SCRIPT_DIR}/install-in-lxc.sh"
if [[ -f "$INSTALLER_LOCAL" ]]; then
  pct push "$CTID" "$INSTALLER_LOCAL" /root/install-in-lxc.sh -perms 755
else
  RAW_BASE="${REPO_URL%.git}"
  RAW_BASE="${RAW_BASE/https:\/\/github.com\//https://raw.githubusercontent.com/}/${BRANCH}/deploy/proxmox/install-in-lxc.sh"
  pct exec "$CTID" -- bash -c "apt-get update -qq && apt-get install -y -qq curl && curl -fsSL '$RAW_BASE' -o /root/install-in-lxc.sh && chmod +x /root/install-in-lxc.sh"
fi

info "Running inside-LXC installer..."
pct exec "$CTID" -- env \
  DOMAIN="$DOMAIN" \
  PROTOCOL="$PROTOCOL" \
  LXC_IP="$LXC_IP" \
  REPO_URL="$REPO_URL" \
  BRANCH="$BRANCH" \
  SEED_MOCK_DATA="$SEED_MOCK_DATA" \
  bash /root/install-in-lxc.sh

echo ""
echo "========================================================================"
echo " LKSS Internwebb LXC Ready! (CTID: $CTID | IP: $LXC_IP)"
echo "========================================================================"
echo " Nginx Proxy Manager (NPM) Proxy Host settings:"
echo "   Domain Names       : $DOMAIN"
echo "   Scheme             : http"
echo "   Forward Hostname/IP: $LXC_IP"
echo "   Forward Port       : 80"
echo "   Block Exploits     : ON  | Websockets Support: ON"
if [[ "$PROTOCOL" == "https" ]]; then
  echo "   SSL Tab            : Enable SSL (Force SSL ON)"
else
  echo "   Note               : HTTP mode enabled (DJANGO_SECURE_COOKIES=False)"
fi
echo ""
if [[ "$SEED_MOCK_DATA" == "1" ]]; then
  echo " Seeded test accounts (password: devpass123):"
  echo "   - webbmaster@lkss.test (Superadmin + Webbmästare)"
  echo "   - sangare@lkss.test    (Aktiv sångare T1)"
  echo "   - gamling@lkss.test    (Gamling)"
fi
echo ""
echo " Update anytime from Proxmox host:"
echo "   pct exec $CTID -- lkss-update"
echo "========================================================================"
