#!/usr/bin/env bash
# Idempotent inside-LXC installer for LKSS Internwebb (Debian 12 / Ubuntu 24.04)
set -euo pipefail

DOMAIN="${DOMAIN:-lkss.internal}"
PROTOCOL="${PROTOCOL:-https}"
LXC_IP="${LXC_IP:-$(hostname -I | awk '{print $1}')}"
REPO_URL="${REPO_URL:-https://github.com/kriita/lkss-internal-pages.git}"
BRANCH="${BRANCH:-main}"
SEED_MOCK_DATA="${SEED_MOCK_DATA:-1}"
SEED_MODE="${SEED_MODE:-demo}"
if [[ "$SEED_MOCK_DATA" == "0" ]]; then
  SEED_MODE="none"
fi
DEMO_MODE="${DEMO_MODE:-1}"
DEMO_PASSWORD="${DEMO_PASSWORD:-}"
SHOW_DEMO_PASSWORD="${SHOW_DEMO_PASSWORD:-0}"
APP_DIR="/opt/lkss-internal-pages"
APP_USER="lkss"

export DEBIAN_FRONTEND=noninteractive

echo "[1/7] Installing system packages (PostgreSQL, Nginx, Node 22, uv)..."
apt-get update -qq
apt-get install -y -qq \
  ca-certificates curl git gnupg openssl postgresql postgresql-contrib nginx

if ! command -v node >/dev/null 2>&1 || [[ "$(node -v | sed 's/v\([0-9]*\).*/\1/')" -lt 22 ]]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
  apt-get install -y -qq nodejs
fi

if ! command -v pnpm >/dev/null 2>&1; then
  npm install -g pnpm@latest
fi

if [[ ! -x /usr/local/bin/uv ]]; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh
fi

echo "[2/7] Creating system user and PostgreSQL database..."
if ! id -u "$APP_USER" >/dev/null 2>&1; then
  useradd --system --create-home --home-dir "/home/${APP_USER}" --shell /bin/bash "$APP_USER"
fi

su - postgres -c "psql -tAc \"SELECT 1 FROM pg_roles WHERE rolname='${APP_USER}'\" | grep -q 1 || createuser ${APP_USER}"
su - postgres -c "psql -tAc \"SELECT 1 FROM pg_database WHERE datname='lkss'\" | grep -q 1 || createdb -O ${APP_USER} lkss"

echo "[3/7] Cloning/updating repository at $APP_DIR..."
if [[ ! -d "${APP_DIR}/.git" ]]; then
  git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
else
  git -C "$APP_DIR" fetch origin "$BRANCH"
  git -C "$APP_DIR" checkout "$BRANCH"
  git -C "$APP_DIR" pull --ff-only origin "$BRANCH"
fi
chown -R "${APP_USER}:${APP_USER}" "$APP_DIR"

ENV_FILE="${APP_DIR}/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  SECRET_KEY="$(openssl rand -hex 32)"
  SECURE_COOKIES="True"
  if [[ "$PROTOCOL" != "https" ]]; then
    SECURE_COOKIES="False"
  fi
  DEMO_MODE_VALUE="False"
  if [[ "$DEMO_MODE" == "1" ]]; then
    DEMO_MODE_VALUE="True"
  fi
  if [[ "$SEED_MODE" == "demo" && -z "$DEMO_PASSWORD" ]]; then
    DEMO_PASSWORD="$(openssl rand -base64 16 | tr -dc 'A-Za-z0-9' | head -c 14)"
  fi
  DEMO_LOGIN_PW_VALUE=""
  if [[ "$SHOW_DEMO_PASSWORD" == "1" && -n "$DEMO_PASSWORD" ]]; then
    DEMO_LOGIN_PW_VALUE="$DEMO_PASSWORD"
  fi
  cat >"$ENV_FILE" <<EOF
DJANGO_SECRET_KEY=${SECRET_KEY}
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=${DOMAIN},${LXC_IP},localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=https://${DOMAIN},http://${DOMAIN},http://${LXC_IP}
DJANGO_SECURE_COOKIES=${SECURE_COOKIES}
DJANGO_SSL_REDIRECT=False
DJANGO_TRUSTED_PROXY_COUNT=1

DEMO_MODE=${DEMO_MODE_VALUE}
DEMO_LOGIN_PASSWORD=${DEMO_LOGIN_PW_VALUE}

DATABASE_URL=postgresql:///lkss?host=/var/run/postgresql
DB_SSL_REQUIRE=False

DEFAULT_FROM_EMAIL=LKSS Internwebb <no-reply@lkss.se>
EOF
  chown "${APP_USER}:${APP_USER}" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
fi

echo "[4/7] Installing Python & frontend dependencies and building SPA..."
su - "$APP_USER" -c "cd '$APP_DIR' && uv sync --frozen"
su - "$APP_USER" -c "cd '${APP_DIR}/frontend' && pnpm install --frozen-lockfile && pnpm run build"

echo "[5/7] Running migrations, optional mock seed (${SEED_MODE}), and collectstatic..."
su - "$APP_USER" -c "cd '$APP_DIR' && uv run python manage.py migrate --noinput"
if [[ "$SEED_MODE" == "demo" ]]; then
  if [[ -z "$DEMO_PASSWORD" ]]; then
    DEMO_PASSWORD="$(openssl rand -base64 16 | tr -dc 'A-Za-z0-9' | head -c 14)"
  fi
  su - "$APP_USER" -c "cd '$APP_DIR' && SEED_PASSWORD='${DEMO_PASSWORD}' uv run python manage.py seed_demo --reset --confirm-demo"
elif [[ "$SEED_MODE" == "dev" ]]; then
  su - "$APP_USER" -c "cd '$APP_DIR' && DJANGO_DEBUG=True uv run python manage.py seed_dev --reset"
fi
su - "$APP_USER" -c "cd '$APP_DIR' && uv run python manage.py collectstatic --noinput"

echo "[6/7] Configuring systemd service & Nginx reverse proxy..."
cat >/etc/systemd/system/lkss-internwebb.service <<EOF
[Unit]
Description=LKSS Internwebb (Django + Gunicorn)
After=network.target postgresql.service
Requires=postgresql.service

[Service]
Type=simple
User=${APP_USER}
Group=${APP_USER}
WorkingDirectory=${APP_DIR}
EnvironmentFile=${ENV_FILE}
RuntimeDirectory=lkss
ExecStart=${APP_DIR}/.venv/bin/gunicorn config.wsgi:application --bind unix:/run/lkss/gunicorn.sock --workers 3 --timeout 60
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

cat >/etc/nginx/sites-available/lkss-internwebb <<EOF
server {
    listen 80 default_server;
    server_name ${DOMAIN} ${LXC_IP} _;

    client_max_body_size 25M;

    location /static/ {
        alias ${APP_DIR}/staticfiles/;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    location /media/ {
        alias ${APP_DIR}/media/;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Content-Security-Policy "default-src 'none'; sandbox" always;
        types {
            image/webp webp;
            image/jpeg jpg jpeg;
            image/png  png;
        }
        default_type application/octet-stream;
    }

    location / {
        proxy_pass http://unix:/run/lkss/gunicorn.sock;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$http_x_forwarded_proto;
    }
}
EOF

rm -f /etc/nginx/sites-enabled/default
ln -sf /etc/nginx/sites-available/lkss-internwebb /etc/nginx/sites-enabled/lkss-internwebb
nginx -t

systemctl daemon-reload
systemctl enable --now lkss-internwebb
systemctl reload nginx

echo "[7/7] Installing /usr/local/bin/lkss-update helper..."
cat >/usr/local/bin/lkss-update <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
APP_DIR="/opt/lkss-internal-pages"
su - lkss -c "cd '$APP_DIR' && git pull --ff-only && uv sync --frozen && cd frontend && pnpm install --frozen-lockfile && pnpm run build && cd .. && uv run python manage.py migrate --noinput && uv run python manage.py collectstatic --noinput"
systemctl restart lkss-internwebb
echo "LKSS Internwebb updated and restarted."
EOF
chmod 755 /usr/local/bin/lkss-update
echo "Done! Service status: $(systemctl is-active lkss-internwebb)"
if [[ "$SEED_MODE" == "demo" && -n "$DEMO_PASSWORD" ]]; then
  echo "Demo accounts seeded (webbmaster@lkss.test, sangare@lkss.test, gamling@lkss.test)"
  echo "Demo password: ${DEMO_PASSWORD}"
fi
