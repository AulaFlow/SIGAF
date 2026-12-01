#!/usr/bin/env bash
# =====================================================================
# SIGAF · llave para firmar los respaldos (requisito 5 de Seguridad)
#
#   cd db && bash respaldos/generar_llave_firma.sh ../../sigaf-secretos/firma_respaldos.key
#
# Crea un par de llaves Ed25519:
# - La PRIVADA va a la ruta que le des, FUERA del repo (se niega a crearla
#   dentro). El compose la monta como secreto en el contenedor "respaldos"
#   (/run/secrets/firma_respaldos); pon esa misma ruta en
#   SIGAF_LLAVE_FIRMA_RESPALDOS de db/.env.
# - La PÚBLICA se escribe en db/respaldos/firma_respaldos.pub y sí va al
#   repo: con ella cualquiera verifica que un respaldo no se alteró.
# Usa openssl de la imagen sigaf-patroni:16 (el de macOS no genera Ed25519).
# No reemplaza una llave que ya existe: firmaría distinto que los respaldos viejos.
# =====================================================================
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

RUTA="${1:?Uso: bash respaldos/generar_llave_firma.sh RUTA_DE_LA_LLAVE_PRIVADA}"
DIR="$(mkdir -p "$(dirname "$RUTA")" && cd "$(dirname "$RUTA")" && pwd)"
NOMBRE="$(basename "$RUTA")"
REPO="$(git rev-parse --show-toplevel)"

case "$DIR/" in
    "$REPO"/*) echo "La llave privada no puede quedar dentro del repo ($REPO)." >&2; exit 1 ;;
esac
[ -e "$DIR/$NOMBRE" ] && { echo "Ya existe $DIR/$NOMBRE; no se reemplaza." >&2; exit 1; }

docker run --rm --user "$(id -u):$(id -g)" --entrypoint bash \
    -v "$DIR":/llave -v "$PWD/respaldos":/pub sigaf-patroni:16 -c \
    "umask 077 && openssl genpkey -algorithm ED25519 -out /llave/$NOMBRE \
     && openssl pkey -in /llave/$NOMBRE -pubout -out /pub/firma_respaldos.pub"
chmod 600 "$DIR/$NOMBRE"
chmod 644 respaldos/firma_respaldos.pub

echo "Llave privada: $DIR/$NOMBRE (no la subas ni la compartas)"
echo "Llave pública: db/respaldos/firma_respaldos.pub (esta sí va al repo)"
echo "En db/.env:    SIGAF_LLAVE_FIRMA_RESPALDOS=$DIR/$NOMBRE"
