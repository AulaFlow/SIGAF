#!/usr/bin/env bash
# =====================================================================
# SIGAF · infra/https/generar_certificado_api.sh  (D14, HTTPS de la API)
# Crea el certificado HTTPS de la API, firmado por la MISMA CA del
# proyecto que firma los certificados de PostgreSQL (infra/postgres).
#
#   SIGAF_API_NOMBRES="localhost,127.0.0.1,10.0.2.2,192.168.1.50" \
#       ./generar_certificado_api.sh <carpeta_ca> <carpeta_salida>
#
#   <carpeta_ca>      tiene ca.crt y ca.key (el volumen "certs")
#   <carpeta_salida>  recibe api.crt y api.pem (certificado + llave, para HAProxy)
#
# Lo corre el servicio "certificados" del docker-compose en cada arranque.
# Solo vuelve a firmar si cambió la lista de nombres, si el certificado
# vence en menos de 30 días o si ya no lo firmó la CA actual. Como la app
# confía en la CA (no en este certificado), volver a firmarlo con otra IP
# NO obliga a recompilar la app.
# =====================================================================
set -euo pipefail

CA_DIR="${1:?Uso: $0 carpeta_ca carpeta_salida}"
SALIDA="${2:?Uso: $0 carpeta_ca carpeta_salida}"
NOMBRES="${SIGAF_API_NOMBRES:-localhost,127.0.0.1,10.0.2.2}"
DIAS=365
GRUPO_HAPROXY=99   # la imagen oficial haproxy:2.8 corre como el usuario haproxy (uid/gid 99)

# --- 1. Lista de nombres -> subjectAltName (DNS:... o IP:...) ---------
# El cliente (navegador, app) compara la URL que usa contra esta lista:
#   localhost / 127.0.0.1 -> Windows y Web en la misma PC
#   10.0.2.2              -> el emulador de Android (así ve a la PC)
#   IP de la red o la VPN -> un celular físico u otra máquina
SAN=""
IFS=',' read -ra LISTA <<< "$NOMBRES"
for N in "${LISTA[@]}"; do
    N="${N//[[:space:]]/}"
    [ -z "$N" ] && continue
    if [[ "$N" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        SAN+="IP:$N,"
    else
        SAN+="DNS:$N,"
    fi
done
SAN="${SAN%,}"
if [ -z "$SAN" ]; then
    echo "SIGAF_API_NOMBRES está vacío" >&2
    exit 1
fi

mkdir -p "$SALIDA"

# --- 2. ¿Ya hay uno vigente con los mismos nombres y de esta CA? --------
if [ -f "$SALIDA/api.pem" ] && [ -f "$SALIDA/api.crt" ] \
   && [ "$(cat "$SALIDA/nombres" 2>/dev/null)" = "$SAN" ] \
   && openssl x509 -in "$SALIDA/api.crt" -noout -checkend 2592000 >/dev/null \
   && openssl verify -CAfile "$CA_DIR/ca.crt" "$SALIDA/api.crt" >/dev/null 2>&1; then
    echo "certificado de la API ya existe ($SAN)"
    exit 0
fi

# --- 3. Llave ECDSA P-256 + certificado firmado por la CA ---------------
# P-256: más corta y rápida que RSA con la misma seguridad; la aceptan
# Android, Windows, Chrome, Edge y Firefox.
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
    -keyout "$TMP/api.key" -out "$TMP/api.csr" \
    -subj "/O=SIGAF/CN=SIGAF API" 2>/dev/null
openssl x509 -req -in "$TMP/api.csr" -days "$DIAS" \
    -CA "$CA_DIR/ca.crt" -CAkey "$CA_DIR/ca.key" -CAcreateserial \
    -extfile <(printf '%s\n' \
        "subjectAltName=$SAN" \
        "basicConstraints=critical,CA:FALSE" \
        "keyUsage=critical,digitalSignature" \
        "extendedKeyUsage=serverAuth") \
    -out "$TMP/api.crt" 2>/dev/null

# HAProxy quiere certificado y llave en un solo archivo .pem.
# Solo root y el grupo de haproxy lo pueden leer (tiene la llave privada).
cat "$TMP/api.crt" "$TMP/api.key" > "$SALIDA/api.pem"
chown "0:$GRUPO_HAPROXY" "$SALIDA/api.pem"
chmod 640 "$SALIDA/api.pem"
install -m 644 "$TMP/api.crt" "$SALIDA/api.crt"
printf '%s' "$SAN" > "$SALIDA/nombres"
echo "[ok] certificado de la API ($SAN), vence en $DIAS días"
