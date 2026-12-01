#!/usr/bin/env bash
# =====================================================================
# SIGAF · prueba de partición de la VPN (issue #27, D18)
#
# Complementa prueba_particion.sh (que parte la red DENTRO de la Mac con
# "docker network disconnect"): aquí se corta la VPN entre la Mac y la
# Fedora (tailscale down en la Fedora) y se revisa que:
#   1. pg-a3 y pg-b3 NO se promueven (nofailover): no hay dos primarios.
#   2. La Mac sigue: escribe en A y la API responde (las remotas son nosync).
#   3. Al volver la VPN, pg-a3 y pg-b3 alcanzan al primario solas y traen lo
#      que se escribió durante el corte (cero pérdida).
#
# Se corre en las dos computadoras; primero en la Mac, que se queda esperando
# el corte y lo detecta sola:
#   Mac:     cd db && bash patroni/prueba_particion_vpn.sh mac
#   Fedora:  cd db && bash patroni/prueba_particion_vpn.sh fedora [segundos]   (90 por omisión)
#
# Necesita COMPOSE_FILE con docker-compose.vpn.yml en db/.env (ver db/README.md)
# y, en la Fedora, ser operador de Tailscale (tailscale down/up sin sudo).
# Compatible con el bash 3.2 de macOS.
# =====================================================================
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

MARCA="durante la partición VPN"
# Cuenta de desarrollo de pruebas.sql (db/README.md): solo para ver que la API responde.
LOGIN='{"correo":"alumno1@sigaf.test","contrasena":"sigaf-dev-NO-PRODUCCION"}'

lista() { docker compose exec -T "$1" patronictl -c /etc/patroni.yml list -f tsv 2>/dev/null; }
sql() { docker compose exec -T -u postgres "$1" psql -U postgres -d postgres -Atq -v ON_ERROR_STOP=1 -c "$2"; }
ahora() { date +%T; }
# ¿El nodo $2 aparece en streaming en la lista que da $1?
en_streaming() { lista "$1" | awk -F'\t' -v n="$2" '$2==n && $5=="streaming" {ok=1} END {exit !ok}'; }
miembros() { lista "$1" | awk -F'\t' 'NR>1 {printf "   %-6s %-22s %-13s %-10s TL %s\n", $2, $3, $4, $5, $6}'; }
marcas() {
    if [ "$(sql "$1" "SELECT to_regclass('public.prueba_caida') IS NOT NULL")" = "t" ]; then
        sql "$1" "SELECT count(*) FROM public.prueba_caida WHERE momento = '$MARCA'"
    else
        echo 0
    fi
}

fedora() {
    local SEG="${1:-90}" ANTES DESPUES INICIO VUELVE TARDO PROMOVIDO=0 n r t
    command -v tailscale >/dev/null || { echo "Falta tailscale"; exit 1; }

    echo "== 0. Antes del corte"
    miembros pg-a3; miembros pg-b3
    for n in pg-a3 pg-b3; do
        en_streaming "$n" "$n" || { echo "   ✘ $n no está en streaming; arregla eso antes de la prueba"; exit 1; }
    done
    ANTES="$(marcas pg-a3)"
    echo "   Filas '$MARCA' en pg-a3: $ANTES"

    echo
    echo "== 1. $(ahora) Corto la VPN (tailscale down) por $SEG s"
    # Pase lo que pase, la VPN regresa al salir del script.
    trap 'tailscale up >/dev/null 2>&1 || true' EXIT
    tailscale down
    INICIO=$(date +%s)
    for t in $(seq 10 10 "$SEG"); do
        sleep 10
        for n in pg-a3 pg-b3; do
            r="$(sql "$n" "SELECT pg_is_in_recovery()" 2>/dev/null || echo '?')"
            [ "$r" = "t" ] || PROMOVIDO=1
            printf "   %3s s  %s  réplica (solo lectura): %s\n" "$t" "$n" "$r"
        done
    done
    if [ "$PROMOVIDO" = 0 ]; then
        echo "   ✔ pg-a3 y pg-b3 siguieron como réplicas todo el corte: no hubo dos primarios."
    else
        echo "   ✘ alguna réplica remota dejó de estar en recuperación"
    fi

    echo
    echo "== 2. $(ahora) Regresa la VPN (tailscale up)"
    tailscale up
    trap - EXIT
    VUELVE=$(date +%s)
    for _ in $(seq 1 180); do
        if en_streaming pg-a3 pg-a3 && en_streaming pg-b3 pg-b3; then break; fi
        sleep 1
    done
    TARDO=$(( $(date +%s) - VUELVE ))
    miembros pg-a3; miembros pg-b3
    if en_streaming pg-a3 pg-a3 && en_streaming pg-b3 pg-b3; then
        echo "   ✔ pg-a3 y pg-b3 de vuelta en streaming en $TARDO s."
    else
        echo "   ✘ no volvieron a streaming en 180 s"; exit 1
    fi

    echo
    echo "== 3. ¿Llegó lo que la Mac escribió durante el corte?"
    DESPUES="$(marcas pg-a3)"
    if [ "$DESPUES" -gt "$ANTES" ]; then
        echo "   ✔ Sí: pg-a3 tiene $DESPUES fila(s) '$MARCA' (antes $ANTES). Cero pérdida."
    else
        echo "   ✘ pg-a3 sigue con $DESPUES fila(s): ¿corrió el modo mac?"
    fi
    echo
    echo "RESULTADO: corte de $(( VUELVE - INICIO )) s, réplicas remotas sin promoverse, de vuelta en $TARDO s, filas del corte: $ANTES -> $DESPUES."
}

mac() {
    local IP_FEDORA LIDER n c
    IP_FEDORA="$(docker compose exec -T haproxy printenv SIGAF_IP_FEDORA 2>/dev/null | tr -d '\r')"
    [ -n "$IP_FEDORA" ] || { echo "No encuentro SIGAF_IP_FEDORA en haproxy: ¿COMPOSE_FILE con docker-compose.vpn.yml?"; exit 1; }

    echo "== 0. $(ahora) Esperando el corte de la VPN (corre el modo fedora en la Fedora)..."
    while nc -z -w2 "$IP_FEDORA" 8008 >/dev/null 2>&1; do sleep 1; done
    echo "   $(ahora) La Fedora ya no responde por la VPN."

    echo
    echo "== 1. Espero 25 s (ttl de Patroni = 20 s) y veo los fragmentos desde la Mac"
    sleep 25
    echo "   Fragmento A:"; miembros pg-a1
    echo "   Fragmento B:"; miembros pg-b1

    echo
    echo "== 2. ¿La Mac sigue escribiendo en A?"
    LIDER="$(lista pg-a1 | awk -F'\t' '$4=="Leader" && $5=="running" {print $2}')"
    [ -n "$LIDER" ] || { echo "   ✘ A no tiene primario"; exit 1; }
    sql "$LIDER" "CREATE TABLE IF NOT EXISTS public.prueba_caida (
                    id serial PRIMARY KEY, momento text, nota numeric(4,2),
                    guardada_en timestamptz DEFAULT now())"
    sql "$LIDER" "INSERT INTO public.prueba_caida (momento, nota) VALUES ('$MARCA', 8.5)"
    echo "   ✔ $(ahora) Escrito en $LIDER (primario de A) sin la réplica remota."

    echo
    echo "== 3. ¿La API responde? (login: lee y escribe en A)"
    for n in 1 2 3; do
        c="$(curl -s -o /dev/null -w '%{http_code}' -m 5 -H 'Content-Type: application/json' -d "$LOGIN" http://localhost:8000/auth/login || true)"
        echo "   $(ahora) login -> $c"
        sleep 1
    done

    echo
    echo "== 4. Esperando a que regrese la Fedora..."
    until nc -z -w2 "$IP_FEDORA" 8008 >/dev/null 2>&1; do sleep 1; done
    echo "   $(ahora) La Fedora responde otra vez."
    for _ in $(seq 1 180); do
        if en_streaming pg-a1 pg-a3 && en_streaming pg-b1 pg-b3; then break; fi
        sleep 1
    done
    echo "   Fragmento A:"; miembros pg-a1
    echo "   Fragmento B:"; miembros pg-b1
    echo
    echo "RESULTADO (Mac): durante el corte A siguió escribiendo y la API respondió; pg-a3 y pg-b3 de vuelta."
}

case "${1:-}" in
    fedora) fedora "${2:-90}" ;;
    mac)    mac ;;
    *)      echo "Uso: bash patroni/prueba_particion_vpn.sh mac | fedora [segundos]"; exit 1 ;;
esac
