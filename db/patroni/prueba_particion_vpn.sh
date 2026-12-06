#!/usr/bin/env bash
# =====================================================================
# SIGAF · prueba de partición de la VPN con un fragmento por máquina
# (issue #27, D20). Se corta la VPN apagando Tailscale en la Fedora.
#
#   cd db && bash patroni/prueba_particion_vpn.sh todo [segundos]   (en la Mac)
#
# "todo" lanza por ssh la parte de la Fedora (que corta la VPN, prueba su
# lado y la vuelve a levantar sola) y al mismo tiempo corre la de la Mac.
# También se pueden correr por separado, cada una en su máquina:
#   Fedora: bash patroni/prueba_particion_vpn.sh fedora [segundos]
#   Mac:    bash patroni/prueba_particion_vpn.sh mac [segundos]
#
# Qué se espera (D20):
#   1. Cada máquina sigue escribiendo SU fragmento (réplica síncrona local).
#   2. Leer en la API un dato del otro fragmento que está en la copia:
#      200 con X-SIGAF-Origen: copia y la hora de la última replicación.
#   3. Leer algo que no está en la copia: 503 dato_no_en_copia (no 404).
#   4. Escribir en el otro fragmento: 503 fragmento_no_disponible.
#   5. Las copias nunca se promueven (standby cluster).
#   6. Al volver la VPN, cada copia se pone al día sola (slot permanente):
#      lo que se escribió durante el corte llega, sin pérdida.
# Necesita, en la Fedora, ser operador de Tailscale (tailscale down/up sin
# sudo) y el alias ssh "fedora" en la Mac. Compatible con el bash 3.2 de macOS.
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

MODO="${1:-}"
SEG="${2:-90}"
EVIDENCIA_FEDORA="proyectofinal/sigaf-evidencias/27_d20"   # relativo al $HOME de la Fedora
# Carpeta del repo en la Fedora (relativa a su $HOME). Otra, p. ej. un worktree:
#   SIGAF_DIR_FEDORA=proyectofinal/wt-seguridad bash patroni/prueba_particion_vpn.sh todo
DIR_FEDORA="${SIGAF_DIR_FEDORA:-proyectofinal/SIGAF}"
REMOTO_DB="cd ~/$DIR_FEDORA/db && COMPOSE_FILE=docker-compose.yml:docker-compose.fedora.yml"

case "$MODO" in
    mac|todo) export COMPOSE_FILE=docker-compose.yml:docker-compose.mac.yml
              LOCAL=a; REMOTO=B; COPIA=pg-b-copia; MAQUINA=mac ;;
    fedora)   export COMPOSE_FILE=docker-compose.yml:docker-compose.fedora.yml
              LOCAL=b; REMOTO=A; COPIA=pg-a-copia; MAQUINA=fedora ;;
    *) echo "Uso: $0 todo|mac|fedora [segundos]"; exit 1 ;;
esac
FALLO=0
ESCRITAS=0

lista() { docker compose exec -T "$1" patronictl -c /etc/patroni.yml list -f tsv 2>/dev/null; }
sql() { docker compose exec -T -u postgres "$1" psql -d postgres -Atq -v ON_ERROR_STOP=1 -c "$2"; }
ahora() { date +%T; }
lider() { lista "pg-${LOCAL}1" | awk -F'\t' '$4=="Leader" {print $2}'; }
copia_en() { lista "$COPIA" | awk -F'\t' 'NR>1 {print $4" "$5}'; }   # rol y estado
sonda() { docker compose exec -T api python - "$REMOTO" "$1" < patroni/sonda_api.py; }
remoto_sql() { ssh fedora "$REMOTO_DB docker compose exec -T -u postgres $1 psql -d postgres -Atqc \"$2\""; }

preparar() {
    PRIMARIO="$(lider)"
    sql "$PRIMARIO" "CREATE TABLE IF NOT EXISTS public.prueba_particion_vpn (
        id serial PRIMARY KEY, maquina text, momento text, guardada_en timestamptz DEFAULT now())"
    echo "   $(ahora) primario local: $PRIMARIO; copia de $REMOTO: $(copia_en)"
}

# Durante el corte: escribe el fragmento local cada 10 s y revisa la copia.
durante() {
    local inicio=$SECONDS fin=$((SECONDS + $1)) sondeo=0
    while [ $SECONDS -lt $fin ]; do
        if docker compose exec -T -u postgres "$PRIMARIO" timeout 10 psql -d postgres -Atq -c \
            "INSERT INTO public.prueba_particion_vpn (maquina, momento) VALUES ('$MAQUINA', 'durante el corte')" \
            >/dev/null 2>&1; then
            ESCRITAS=$((ESCRITAS + 1))
            echo "   $(ahora) ✔ escritura $ESCRITAS en el fragmento local confirmada"
        else
            echo "   $(ahora) ✘ no se pudo escribir en el fragmento local"; FALLO=1
        fi
        echo "   $(ahora)   copia de $REMOTO: $(copia_en)"
        case "$(copia_en)" in "Standby Leader "*) ;; *) echo "   ✘ la copia cambió de rol"; FALLO=1 ;; esac
        if [ $sondeo = 0 ] && [ $((SECONDS - inicio)) -ge 15 ]; then
            sondeo=1; echo "   $(ahora) API de esta máquina, con $REMOTO caído:"
            sonda caido || FALLO=1
        fi
        sleep 10
    done
}

esperar_streaming() {
    local i
    for i in $(seq 1 60); do
        [ "$(copia_en)" = "Standby Leader streaming" ] && return 0
        sleep 3
    done
    return 1
}

fedora() {
    command -v tailscale >/dev/null || { echo "Falta tailscale"; exit 1; }
    echo "== 0. Antes del corte (Fedora)"; preparar
    sleep 5                                    # que la sesión ssh que lanzó esto se cierre
    echo "== 1. $(ahora) tailscale down por $SEG s"
    # Pase lo que pase (error, Ctrl+C), la VPN se vuelve a levantar: si no, nadie
    # entra a la Fedora por ssh. --accept-risk: lo lanzó una sesión ssh por Tailscale.
    trap 'tailscale up' EXIT
    tailscale down --accept-risk=lose-ssh
    durante "$SEG"
    echo "== 2. $(ahora) tailscale up"
    tailscale up && trap - EXIT
    if esperar_streaming; then echo "   $(ahora) ✔ copia de A de vuelta en streaming"
    else echo "   ✘ la copia de A no volvió a streaming"; FALLO=1; fi
    echo "RESULTADO (Fedora): $ESCRITAS escrituras en B durante el corte; fallos=$FALLO"
}

mac() {
    local i
    echo "== 0. Antes del corte (Mac)"; preparar
    echo "   $(ahora) esperando el corte (la copia de B deja de estar en streaming)..."
    for i in $(seq 1 30); do
        ! nc -z -G 2 sigaf-fedora 22 >/dev/null 2>&1 && break; sleep 2; done
    if nc -z -G 2 sigaf-fedora 22 >/dev/null 2>&1; then
        echo "   ✘ la VPN nunca se cortó (¿falló tailscale down en la Fedora?)"; FALLO=1; return
    fi
    echo "== 1. $(ahora) corte detectado: la Fedora no responde; copia de B $(copia_en)"
    durante $((SEG - 15))
    echo "== 2. $(ahora) esperando que vuelva la VPN y la copia de B se ponga al día"
    if esperar_streaming; then echo "   $(ahora) ✔ copia de B de vuelta en streaming"
    else echo "   ✘ la copia de B no volvió a streaming"; FALLO=1; fi
    echo "RESULTADO (Mac): $ESCRITAS escrituras en A durante el corte; fallos=$FALLO"
}

# Al final, desde la Mac: lo escrito durante el corte en cada fragmento llegó a su copia.
verificar() {
    local a b ca cb i
    echo "== 3. $(ahora) ¿Llegó todo a las copias? (cero pérdida)"
    for i in $(seq 1 20); do
        a="$(sql "$(lider)" "SELECT count(*) FROM public.prueba_particion_vpn WHERE maquina='mac'")"
        ca="$(remoto_sql pg-a-copia "SELECT count(*) FROM public.prueba_particion_vpn WHERE maquina='mac'")"
        b="$(remoto_sql pg-b1 "SELECT count(*) FROM public.prueba_particion_vpn WHERE maquina='fedora'")"
        cb="$(sql pg-b-copia "SELECT count(*) FROM public.prueba_particion_vpn WHERE maquina='fedora'")"
        [ "$a" = "$ca" ] && [ "$b" = "$cb" ] && break
        sleep 3
    done
    echo "   A (Mac): $a filas escritas por la Mac; copia de A (Fedora): $ca"
    echo "   B (Fedora): $b filas escritas por la Fedora; copia de B (Mac): $cb"
    if [ "$a" = "$ca" ] && [ "$b" = "$cb" ]; then echo "   ✔ Cero pérdida: las dos copias tienen todo"
    else echo "   ✘ Alguna copia no está al día"; FALLO=1; fi
    # El pool de la API reintenta con espera creciente: puede tardar en volver a B.
    local t0=$SECONDS salida
    echo "   $(ahora) API de la Mac con todo arriba (reintenta hasta 90 s):"
    while ! salida="$(sonda arriba 2>&1)"; do
        [ $((SECONDS - t0)) -ge 90 ] && break
        sleep 3
    done
    echo "$salida"
    if echo "$salida" | grep -q '✘'; then
        echo "   ✘ La API de la Mac no volvió a leer B del fragmento en 90 s"; FALLO=1
    else
        echo "   $(ahora) ✔ La API de la Mac volvió a leer B del fragmento en $((SECONDS - t0)) s"
    fi
}

case "$MODO" in
    fedora) fedora ;;
    mac) mac; verificar ;;
    todo)
        # En segundo plano: al caer la VPN esa sesión ssh se queda colgada, y la Mac
        # tiene que empezar a revisar desde el primer segundo del corte.
        ssh -n fedora "mkdir -p ~/$EVIDENCIA_FEDORA && cd ~/$DIR_FEDORA/db && nohup bash patroni/prueba_particion_vpn.sh fedora $SEG > ~/$EVIDENCIA_FEDORA/particion_fedora.log 2>&1 < /dev/null &" >/dev/null 2>&1 &
        mac
        verificar
        echo; echo "== Lo que vio la Fedora (su log):"
        ssh fedora "cat ~/$EVIDENCIA_FEDORA/particion_fedora.log"
        if ssh fedora "grep -q 'fallos=[1-9]' ~/$EVIDENCIA_FEDORA/particion_fedora.log"; then FALLO=1; fi
        ;;
esac
echo; [ $FALLO = 0 ] && echo "PRUEBA OK" || echo "PRUEBA CON FALLOS"
exit $FALLO
