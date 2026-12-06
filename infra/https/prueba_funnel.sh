#!/usr/bin/env bash
# =====================================================================
# SIGAF · prueba del HAProxy de "https" para el despliegue con Funnel (#90).
# No necesita Funnel: le habla directo al 8444, como lo haría tailscaled.
#
#   bash infra/https/prueba_funnel.sh              (en la Mac, con el stack arriba)
#   SIGAF_CORREO=tu@correo bash infra/https/prueba_funnel.sh
#       además prueba que un login correcto no gasta intentos (pide la contraseña)
#
# Usa IPs de documentación (203.0.113.0/24, 198.51.100.0/24): no son de nadie.
# Al final el 8443 queda bloqueado para logins ~1 min (llega al límite de 30).
# Compatible con el bash 3.2 de macOS.
# =====================================================================
set -o pipefail
cd "$(dirname "$0")/../../db" || exit 1
case "$(uname)" in
    Darwin) export COMPOSE_FILE=docker-compose.yml:docker-compose.mac.yml; FRAG=a ;;
    *)      export COMPOSE_FILE=docker-compose.yml:docker-compose.fedora.yml; FRAG=b ;;
esac
FUNNEL=http://127.0.0.1:8444
LAN=https://localhost:8443
FALLO=0
INICIO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

ok()  { echo "   ✔ $*"; }
mal() { echo "   ✘ $*"; FALLO=1; }
esperado() {   # descripción, obtenido, esperado
    if [ "$2" = "$3" ]; then ok "$1: $2"; else mal "$1: $2 (se esperaba $3)"; fi
}
codigo() { curl -sk -o /dev/null -w '%{http_code}' "$@"; }
login() {      # url, X-Forwarded-For (o ""), correo, contraseña
    local xff=()
    [ -n "$2" ] && xff=(-H "X-Forwarded-For: $2")
    curl -sk -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' "${xff[@]}" \
        -d "{\"correo\":\"$3\",\"contrasena\":\"$4\"}" "$1"
}
login_malo() { login "$1" "$2" nadie@sigaf.test no-es-la-buena; }
primario() {
    docker compose exec -T "pg-${FRAG}1" patronictl -c /etc/patroni.yml list -f tsv 2>/dev/null \
        | awk -F'\t' '$4=="Leader" {print $2}'
}
PRIMARIO="$(primario)"
ultima_ip() {
    docker compose exec -T -u postgres "$PRIMARIO" psql -d postgres -AtX \
        -c "SELECT host(ip) FROM sigaf.bitacora_acceso ORDER BY acceso_id DESC LIMIT 1"
}
ip_al_azar() { echo "$1.$(( (RANDOM % 250) + 2 ))"; }

echo "== 1. X-Forwarded-For: nadie puede inventar su IP"
login_malo "$LAN/auth/login" 1.2.3.4 >/dev/null
ip="$(ultima_ip)"
if [ "$ip" != "1.2.3.4" ]; then ok "8443 con X-Forwarded-For 1.2.3.4: en la bitácora quedó $ip"
else mal "8443: la bitácora guardó la IP inventada 1.2.3.4"; fi
login_malo "$FUNNEL/api/auth/login" 203.0.113.7 >/dev/null
esperado "8444 con una sola IP (como tailscaled)" "$(ultima_ip)" 203.0.113.7
login_malo "$FUNNEL/api/auth/login" "1.2.3.4, 203.0.113.7" >/dev/null
ip="$(ultima_ip)"
if [ "$ip" != "1.2.3.4" ] && [ "$ip" != "203.0.113.7" ]; then ok "8444 con dos IPs: se reemplazó por $ip"
else mal "8444 con dos IPs: quedó $ip"; fi
login_malo "$FUNNEL/api/auth/login" "no-es-una-ip" >/dev/null
ip="$(ultima_ip)"
[ -n "$ip" ] && ok "8444 con algo que no es IP: se reemplazó por $ip" || mal "8444 sin IP en la bitácora"

echo "== 2. Rutas: /api va a la API sin el prefijo; /docs no sale por Funnel"
esperado "8444 GET /api/health" "$(codigo $FUNNEL/api/health)" 200
for r in /api/docs /api/redoc /api/openapi.json /api/docs/oauth2-redirect /api/%64ocs /api//docs /api/noexiste /api; do
    esperado "8444 GET $r" "$(codigo "$FUNNEL$r")" 404
done
esperado "8443 GET /docs (LAN, tampoco se publica desde #88)" "$(codigo $LAN/docs)" 404
salida="$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' -H 'Host: sigaf-mac.ejemplo.ts.net' "$FUNNEL/api/alumno/materias/")"
esperado "8444 GET /api/alumno/materias/ (diagonal final)" "$salida" "307 https://sigaf-mac.ejemplo.ts.net/api/alumno/materias"
salida="$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' -X POST -H 'Host: sigaf-mac.ejemplo.ts.net' "$FUNNEL/api/auth/login/")"
esperado "8444 POST /api/auth/login/ (diagonal final)" "$salida" "307 https://sigaf-mac.ejemplo.ts.net/api/auth/login"
web="$(codigo $FUNNEL/)"
case "$web" in
    200) ok "8444 GET / (app web): 200" ;;
    503) echo "   · 8444 GET /: 503, el perfil \"web\" no está levantado" ;;
    *)   mal "8444 GET /: $web" ;;
esac

echo "== 3. Admin: por el 8444 solo con Tailscale-User-Login (lo pone tailscaled a la tailnet)"
admin() { codigo "$@" "$FUNNEL/api/admin/alumnos"; }
esperado "sin encabezados de Tailscale" "$(admin)" 403
esperado "desde Internet (Tailscale-Funnel-Request: ?1)" "$(admin -H 'Tailscale-Funnel-Request: ?1')" 403
esperado "ruta en %xx (/api/%61dmin/alumnos)" "$(codigo "$FUNNEL/api/%61dmin/alumnos")" 403
esperado "Tailscale-User-Login vacío" "$(admin -H 'Tailscale-User-Login;')" 403
esperado "Tailscale-User-Login y también ?1" "$(admin -H 'Tailscale-User-Login: x@ejemplo.com' -H 'Tailscale-Funnel-Request: ?1')" 403
esperado "desde la tailnet (pasa; la API pide token)" "$(admin -H 'Tailscale-User-Login: x@ejemplo.com')" 401
esperado "8443 /admin/alumnos (LAN, sigue)" "$(codigo $LAN/admin/alumnos)" 401

echo "== 4. Límite de intentos (8444: 10 fallidos por minuto por IP)"
IP="$(ip_al_azar 198.51.100)"
if [ -n "${SIGAF_CORREO:-}" ]; then
    printf "   Contraseña de %s: " "$SIGAF_CORREO"; read -rs CLAVE; echo
    for i in 1 2 3 4 5 6 7 8 9; do login_malo "$FUNNEL/api/auth/login" "$IP" >/dev/null; done
    esperado "login correcto después de 9 fallidos" "$(login "$FUNNEL/api/auth/login" "$IP" "$SIGAF_CORREO" "$CLAVE")" 200
    unset CLAVE
    esperado "10.º fallido (el correcto no gastó intento)" "$(login_malo "$FUNNEL/api/auth/login" "$IP")" 401
else
    echo "   · sin SIGAF_CORREO: no se prueba el login correcto"
    for i in 1 2 3 4 5 6 7 8 9; do login_malo "$FUNNEL/api/auth/login" "$IP" >/dev/null; done
    esperado "10.º fallido" "$(login_malo "$FUNNEL/api/auth/login" "$IP")" 401
fi
esperado "11.º intento, misma IP" "$(login_malo "$FUNNEL/api/auth/login" "$IP")" 429
esperado "11.º con la ruta en %xx (/api/auth/%6Cogin)" "$(login_malo "$FUNNEL/api/auth/%6Cogin" "$IP")" 429
esperado "otra IP no se ve afectada" "$(login_malo "$FUNNEL/api/auth/login" "$(ip_al_azar 203.0.113)")" 401
esperado "GET /api/health desde la IP bloqueada" "$(curl -s -o /dev/null -w '%{http_code}' -H "X-Forwarded-For: $IP" $FUNNEL/api/health)" 200
if docker compose logs --no-log-prefix --since "$INICIO" https 2>/dev/null \
    | grep -q "funnel .* 429 .*{$IP|"; then ok "el 429 quedó en el log de HAProxy con la IP $IP"
else mal "no encontré el 429 de $IP en el log de HAProxy"; fi

echo "== 5. Límite en el 8443 (30 por minuto por IP; en la Mac todos son 192.168.77.1)"
n=0; r=401
while [ "$r" = 401 ] && [ $n -lt 31 ]; do r="$(login_malo "$LAN/auth/login" "")"; n=$((n + 1)); done
esperado "8443: 429 a más tardar en el intento 31" "$r" 429

echo "== 6. El 8444 no se ve desde fuera de esta máquina"
lan_ip="$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')"
if ssh -o ConnectTimeout=5 -o BatchMode=yes fedora true 2>/dev/null; then
    for destino in "$lan_ip" sigaf-mac; do
        if ssh fedora "timeout 3 bash -c '</dev/tcp/$destino/8444'" 2>/dev/null; then
            mal "desde la Fedora el 8444 de la Mac ($destino) está abierto"
        else ok "desde la Fedora el 8444 de la Mac está cerrado ($destino)"; fi
    done
else echo "   · sin ssh a la Fedora: no se probó desde fuera"; fi

echo; [ $FALLO = 0 ] && echo "PRUEBA OK" || echo "PRUEBA CON FALLOS"
exit $FALLO
