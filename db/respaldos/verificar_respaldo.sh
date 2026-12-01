#!/usr/bin/env bash
# =====================================================================
# SIGAF · verifica un respaldo antes de usarlo (requisito 5 de Seguridad)
# Corre DENTRO del contenedor "respaldos":
#
#   docker compose exec respaldos bash /scripts/verificar_respaldo.sh /respaldos/sigaf_a_<fecha>.dump
#
# 1. Firma: el .sha256 lo firmó la llave privada del proyecto (Ed25519).
#    Sin esto, quien altere el .dump también puede recalcular su sha256.
# 2. Integridad: el .dump coincide con el sha256 firmado.
# Sale con 0 solo si pasan las dos.
# La llave pública es PUBLICA_FIRMA (el compose pone la .pub de esta PC, D16);
# sin la variable, la del repo.
# =====================================================================
set -uo pipefail

ARCHIVO="${1:?Uso: verificar_respaldo.sh RUTA_DEL_.dump}"
PUBLICA="${PUBLICA_FIRMA:-/scripts/firma_respaldos.pub}"

for f in "$ARCHIVO" "$ARCHIVO.sha256" "$ARCHIVO.sha256.sig" "$PUBLICA"; do
    [ -f "$f" ] || { echo "FALLA: no existe $f"; exit 1; }
done

if ! openssl pkeyutl -verify -pubin -inkey "$PUBLICA" -rawin \
        -in "$ARCHIVO.sha256" -sigfile "$ARCHIVO.sha256.sig" >/dev/null 2>&1; then
    echo "FALLA: la firma de $(basename "$ARCHIVO").sha256 no es válida con $PUBLICA (alterado o firmado con otra llave)"
    exit 1
fi
echo "OK firma: $(basename "$ARCHIVO").sha256 lo firmó la llave de $PUBLICA"

if ! (cd "$(dirname "$ARCHIVO")" && sha256sum --quiet -c "$(basename "$ARCHIVO").sha256" >/dev/null 2>&1); then
    echo "FALLA: $(basename "$ARCHIVO") no coincide con su sha256 firmado (el respaldo cambió)"
    exit 1
fi
echo "OK integridad: $(basename "$ARCHIVO") coincide con el sha256 firmado"
