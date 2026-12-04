#!/usr/bin/env bash
# =====================================================================
# SIGAF · prueba de la firma de respaldos (requisito 5 de Seguridad)
#
#   cd db && bash respaldos/probar_firma.sh        (fragmento A)
#   cd db && bash respaldos/probar_firma.sh b      (fragmento B)
#
# Trabaja sobre una COPIA del respaldo más nuevo (el original no se toca):
# 1. La copia intacta pasa la verificación.
# 2. Se cambia un byte del .dump: debe fallar (no coincide el sha256).
# 3. Además se recalcula el sha256 del .dump alterado, como haría un
#    atacante: debe fallar por la FIRMA. Esto es lo que el sha256 solo no detecta.
# Verifica con la llave pública de esta PC (PUBLICA_FIRMA del contenedor
# "respaldos", D16).
# =====================================================================
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

F="${1:-a}"
docker compose exec -T respaldos bash -s -- "$F" <<'DENTRO'
set -uo pipefail
F="$1"
verificar() { sed 's/\r$//' /scripts/verificar_respaldo.sh | bash -s -- "$1"; }
ORIGINAL="$(ls -1t /respaldos/sigaf_${F}_*.dump 2>/dev/null | head -1)"
[ -n "$ORIGINAL" ] || { echo "No hay respaldos de ${F^^}. Corre: docker compose exec respaldos respaldar.sh una"; exit 1; }
[ -f "$ORIGINAL.sha256.sig" ] || { echo "El respaldo más nuevo no tiene firma (¿es de antes de la firma?). Corre: docker compose exec respaldos respaldar.sh una"; exit 1; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
COPIA="$TMP/$(basename "$ORIGINAL")"
cp "$ORIGINAL" "$ORIGINAL.sha256" "$ORIGINAL.sha256.sig" "$TMP/"
errores=0
echo "Llave pública: ${PUBLICA_FIRMA:-/scripts/firma_respaldos.pub}"

echo "1. Copia intacta de $(basename "$ORIGINAL"):"
if verificar "$COPIA"; then echo "   -> aceptada (esperado)"; else echo "   -> RECHAZADA (no esperado)"; errores=1; fi

echo "2. Se cambia un byte del .dump:"
printf 'X' | dd of="$COPIA" bs=1 seek=200 conv=notrunc status=none
if verificar "$COPIA"; then echo "   -> ACEPTADA (no esperado)"; errores=1; else echo "   -> rechazada (esperado)"; fi

echo "3. Además se recalcula su sha256, como haría un atacante:"
(cd "$TMP" && sha256sum "$(basename "$COPIA")" > "$(basename "$COPIA").sha256")
if verificar "$COPIA"; then echo "   -> ACEPTADA (no esperado)"; errores=1; else echo "   -> rechazada por la firma (esperado)"; fi

if [ "$errores" -eq 0 ]; then echo "RESULTADO: OK, la firma detecta respaldos alterados."; else echo "RESULTADO: FALLA"; exit 1; fi
DENTRO
