#!/bin/bash
# =====================================================================
# SIGAF · respaldo de los fragmentos A y B con pg_dump (issue #26)
# Corre DENTRO del contenedor "respaldos" (ver docker-compose.yml).
#
#   respaldar.sh          cada INTERVALO segundos, para siempre (lo que usa Docker)
#   respaldar.sh una      un solo respaldo y termina:
#                         docker compose exec respaldos respaldar.sh una
#
# - Se conecta a la RÉPLICA de cada fragmento (así no carga al primario);
#   si no hay réplica, usa el primario.
# - TLS obligatorio con verify-full: comprueba que el certificado del nodo
#   lo firmó la CA del proyecto y que es de ese nodo (decisión del equipo).
# - Usuario sigaf_respaldo: solo lectura (mínimo privilegio).
# - Archivo: /respaldos/sigaf_<a|b>_<AAAAMMDD_HHMMSS>.dump (formato custom
#   de pg_dump: comprimido y se puede restaurar por partes con pg_restore).
# - Junto a cada .dump deja su .sha256 y la FIRMA Ed25519 de ese .sha256
#   (.sha256.sig) con la llave privada del secreto firma_respaldos. Se verifica
#   con respaldos/verificar_respaldo.sh y la llave pública de PUBLICA_FIRMA.
#   Al arrancar revisa que la privada y esa pública sean pareja (D16).
# - Guarda los últimos GUARDAR respaldos de cada fragmento y borra los viejos.
# =====================================================================
set -uo pipefail

DESTINO="${DESTINO:-/respaldos}"
INTERVALO="${INTERVALO:-86400}"   # 24 h
GUARDAR="${GUARDAR:-7}"
REINTENTO="${REINTENTO:-300}"  # si falla, reintenta en 5 min (no espera 24 h)
LLAVE_FIRMA="${LLAVE_FIRMA:-/run/secrets/firma_respaldos}"
PUBLICA_FIRMA="${PUBLICA_FIRMA:-/scripts/firma_respaldos.pub}"
umask 077                         # los respaldos solo los lee el dueño: traen datos de alumnos
export PGUSER=sigaf_respaldo PGDATABASE=postgres PGPASSWORD="${SIGAF_PASS_RESPALDO:?falta}"
export PGSSLMODE=verify-full PGSSLROOTCERT=/certs/ca.crt PGCONNECT_TIMEOUT=5

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" | tee -a "$DESTINO/respaldos.log"; }

# Elige el nodo: la réplica (pg_is_in_recovery = t); si no hay, el primario.
# Si un nodo no contesta, deja en el log el motivo que da psql (contraseña,
# TLS, tiempo agotado...) en vez de esconderlo: así un sigaf_respaldo con otra
# contraseña que la de .env no queda como "ningún nodo responde" sin más.
# El aviso va a stderr porque la salida de esta función es el nombre del nodo.
elegir_nodo() {
    local f="$1" n en_recuperacion primario="" err
    err="$(mktemp)"
    for n in "pg-${f}1" "pg-${f}2"; do
        if ! en_recuperacion="$(psql -h "$n" -AtqX -c "SELECT pg_is_in_recovery()" 2>"$err")"; then
            log "AVISO fragmento ${f^^}: $n no contesta: $(tr -s '\n\t ' ' ' <"$err" | sed 's/ $//')" >&2
            continue
        fi
        [ "$en_recuperacion" = "t" ] && { rm -f "$err"; echo "$n"; return 0; }
        primario="$n"
    done
    rm -f "$err"
    [ -n "$primario" ] && { echo "$primario"; return 0; }
    return 1
}

respaldar_fragmento() {
    local f="$1" nodo archivo tmp
    if ! nodo="$(elegir_nodo "$f")"; then
        log "ERROR fragmento ${f^^}: ningún nodo responde (motivo de cada uno arriba)"
        return 1
    fi
    archivo="$DESTINO/sigaf_${f}_$(date '+%Y%m%d_%H%M%S').dump"
    tmp="$archivo.parcial"           # si se corta a la mitad no queda un .dump roto
    if pg_dump -h "$nodo" -Fc -f "$tmp" 2>>"$DESTINO/respaldos.log"; then
        mv "$tmp" "$archivo"
        sha256sum "$archivo" | sed "s|$DESTINO/||" > "$archivo.sha256"
        if ! openssl pkeyutl -sign -inkey "$LLAVE_FIRMA" -rawin \
                -in "$archivo.sha256" -out "$archivo.sha256.sig" 2>>"$DESTINO/respaldos.log"; then
            rm -f "$archivo.sha256.sig"
            log "ERROR fragmento ${f^^}: no se pudo firmar $(basename "$archivo") (¿falta el secreto firma_respaldos?)"
            return 1
        fi
        log "OK fragmento ${f^^} desde $nodo -> $(basename "$archivo") ($(du -h "$archivo" | cut -f1)), firmado"
    else
        rm -f "$tmp"
        log "ERROR fragmento ${f^^}: pg_dump falló en $nodo (detalle arriba)"
        return 1
    fi
    # Rotación: deja los últimos $GUARDAR
    ls -1t "$DESTINO"/sigaf_"${f}"_*.dump 2>/dev/null | tail -n +"$((GUARDAR + 1))" | while read -r viejo; do
        rm -f "$viejo" "$viejo.sha256" "$viejo.sha256.sig"
        log "borrado por rotación: $(basename "$viejo")"
    done
}

una_vez() {
    local errores=0
    respaldar_fragmento a || errores=1
    respaldar_fragmento b || errores=1
    return "$errores"
}

# Si la privada no es pareja de la pública, los respaldos se firman igual
# (un respaldo sin verificar es mejor que ninguno), pero se avisa desde el
# arranque en vez de descubrirlo al querer restaurar.
revisar_llaves() {
    if ! openssl pkey -in "$LLAVE_FIRMA" -pubout 2>/dev/null | cmp -s - "$PUBLICA_FIRMA"; then
        log "ERROR llaves: la privada ($LLAVE_FIRMA) no es pareja de $PUBLICA_FIRMA; los respaldos NO van a pasar verificar_respaldo.sh. Revisa SIGAF_PUB_FIRMA_RESPALDOS en db/.env"
        return 1
    fi
}

mkdir -p "$DESTINO"
revisar_llaves || true
if [ "${1:-}" = "una" ]; then
    una_vez
    exit $?
fi

log "servicio de respaldos iniciado: cada ${INTERVALO}s, guarda ${GUARDAR} por fragmento"
sleep 30   # da tiempo a que Patroni elija primarios al arrancar todo junto
while true; do
    if una_vez; then
        sleep "$INTERVALO"
    else
        log "hubo errores; se reintenta en ${REINTENTO}s"
        sleep "$REINTENTO"
    fi
done
