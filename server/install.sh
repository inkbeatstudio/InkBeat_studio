#!/bin/bash
set -euo pipefail

PORT="${PORT:-8790}"
IP="${IP:-}"
RAW="https://raw.githubusercontent.com/inkbeatstudio/InkBeat_studio/main/server"
APP=/opt/inkbeat-registry
DATA=/var/lib/inkbeat-registry
NAME=inkbeat-registry

say() { echo -e "\n\033[1;33m$*\033[0m"; }
die() { echo -e "\n\033[1;31m$*\033[0m" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "Запустіть від root: додайте sudo перед bash."
command -v systemctl >/dev/null || die "Потрібен сервер із systemd (Ubuntu або Debian)."

need=()
command -v python3 >/dev/null || need+=(python3)
command -v openssl >/dev/null || need+=(openssl)
command -v curl >/dev/null || need+=(curl)
command -v ss >/dev/null || need+=(iproute2)
if [ ${#need[@]} -gt 0 ]; then
  say "Встановлюю: ${need[*]}"
  apt-get update -q
  apt-get install -y -q "${need[@]}"
fi

[ -n "$IP" ] || IP="$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n 1)"
[ -n "$IP" ] || die "Не вдалося визначити IP-адресу. Запустіть так: IP=ваша.адреса bash install.sh"

systemctl stop "$NAME" 2>/dev/null || true
if ss -Hltn "sport = :$PORT" | grep -q .; then
  systemctl start "$NAME" 2>/dev/null || true
  die "Порт $PORT уже зайнятий іншою програмою. Нічого не змінено. Виберіть інший, наприклад PORT=8791."
fi

say "Ставлю базу мелодій на $IP:$PORT"
id "$NAME" >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin "$NAME"
install -d -m 755 "$APP"
install -d -m 700 -o "$NAME" -g "$NAME" "$DATA" "$DATA/backup"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-/nonexistent/x}")" 2>/dev/null && pwd || true)"
if [ -n "$HERE" ] && [ -f "$HERE/registry.py" ]; then
  [ "$HERE" = "$APP" ] || install -m 644 "$HERE/registry.py" "$APP/registry.py"
else
  curl -fsSL "$RAW/registry.py" -o "$APP/registry.new"
  install -m 644 "$APP/registry.new" "$APP/registry.py"
  rm -f "$APP/registry.new"
fi

if [ ! -f "$DATA/cert.pem" ] || ! openssl x509 -in "$DATA/cert.pem" -noout -ext subjectAltName | grep -qF "IP Address:$IP"; then
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 7300 -subj "/CN=InkBeat Registry" \
    -addext "subjectAltName=IP:$IP" -addext "keyUsage=critical,digitalSignature,keyCertSign" \
    -keyout "$DATA/key.pem" -out "$DATA/cert.pem" 2>/dev/null
fi
[ -s "$DATA/teacher.key" ] || (umask 077; openssl rand -hex 20 > "$DATA/teacher.key")
chown "$NAME:$NAME" "$DATA/teacher.key"
chmod 600 "$DATA/teacher.key"
chown "$NAME:$NAME" "$DATA/key.pem" "$DATA/cert.pem"
chmod 600 "$DATA/key.pem"

cat > "/etc/systemd/system/$NAME.service" <<UNIT
[Unit]
Description=InkBeat melody registry
After=network-online.target
Wants=network-online.target

[Service]
User=$NAME
ExecStart=/usr/bin/env python3 $APP/registry.py --db $DATA/registry.db --port $PORT --cert $DATA/cert.pem --key $DATA/key.pem
Restart=always
RestartSec=5
MemoryMax=400M
CPUQuota=60%
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=$DATA

[Install]
WantedBy=multi-user.target
UNIT

cat > "/etc/systemd/system/$NAME-backup.service" <<UNIT
[Unit]
Description=InkBeat melody registry backup

[Service]
Type=oneshot
User=$NAME
ExecStart=/usr/bin/env python3 $APP/registry.py --db $DATA/registry.db --backup $DATA/backup
UNIT

cat > "/etc/systemd/system/$NAME-backup.timer" <<UNIT
[Unit]
Description=InkBeat melody registry daily backup

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable -q "$NAME" "$NAME-backup.timer"
systemctl restart "$NAME"
systemctl start "$NAME-backup.timer"

if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow "$PORT/tcp" >/dev/null
fi

ok=
for _ in 1 2 3 4 5 6 7 8 9 10; do
  if curl -fs --noproxy "*" --cacert "$DATA/cert.pem" --connect-to "$IP:$PORT:127.0.0.1:$PORT" "https://$IP:$PORT/v1/health" >/dev/null; then ok=1; break; fi
  sleep 1
done
[ -n "$ok" ] || die "Служба не відповідає. Подивіться причину: journalctl -u $NAME -n 30"

CODE="$(python3 -c 'import base64,json,sys; print(base64.b64encode(json.dumps({"url": sys.argv[1], "cert": open(sys.argv[2]).read()}).encode()).decode())' "https://$IP:$PORT" "$DATA/cert.pem")"
say "Готово. База працює."
echo "Скопіюйте весь код нижче. Паролів у ньому немає."
echo
echo "INKBEAT:$CODE"
echo
echo "Ключ наставника. Нікому його не показуйте й не надсилайте: вставте лише у свій InkBeat,"
echo "Головна → Більше налаштувань → Мій стиль → Спільні знання."
echo
cat "$DATA/teacher.key"
echo
