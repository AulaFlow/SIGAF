#!/usr/bin/env bash
# =====================================================================
# SIGAF · certificados de la Fedora (D20, issue #27). Se corre EN LA MAC.
#
#   cd db && bash patroni/certificados_fedora.sh <IP de la Fedora en la VPN> [host ssh]
#
# La CA (ca.key) vive solo en la Mac. Este script firma, con el script de
# siempre (infra/postgres/generar_certificados.sh), los certificados de lo
# que corre en la Fedora:
#   etcd, pg-b1, pg-b2, pg-a-copia  -> con la IP de la Fedora en el SAN
#   API (HTTPS)                      -> infra/https/generar_certificado_api.sh
# y los manda por ssh a los volúmenes certs y certs-api de la Fedora, sin
# ca.key. Nada se escribe en la carpeta del repo ni se muestra en pantalla:
# todo pasa por un volumen temporal de Docker que se borra al final.
# Nombres del HTTPS de la API: SIGAF_API_NOMBRES_FEDORA (por defecto
# localhost, 127.0.0.1, 10.0.2.2 y la IP de la Fedora en la VPN).
# =====================================================================
set -euo pipefail

IP="${1:?Uso: $0 <IP de la Fedora en la VPN> [host ssh]}"
HOST="${2:-fedora}"
NOMBRES="${SIGAF_API_NOMBRES_FEDORA:-localhost,127.0.0.1,10.0.2.2,$IP}"
RAIZ="$(cd "$(dirname "$0")/../.." && pwd)"
TMP=sigaf_certs-fedora-tmp

docker volume rm "$TMP" >/dev/null 2>&1 || true
trap 'docker volume rm "$TMP" >/dev/null 2>&1 || true' EXIT

# 1. Firmar en un contenedor con la CA de la Mac (solo lectura).
docker run --rm --entrypoint bash \
    -v sigaf_certs:/ca:ro -v "$TMP":/out \
    -v "$RAIZ/infra/postgres":/infra:ro -v "$RAIZ/infra/https":/https:ro \
    -e IP="$IP" -e NOMBRES="$NOMBRES" \
    sigaf-patroni:16 -c '
        set -euo pipefail
        mkdir -p /out/certs /out/certs-api
        cp /ca/ca.crt /ca/ca.key /out/certs/
        [ -f /ca/ca.srl ] && cp /ca/ca.srl /out/certs/
        sed "s/\r$//" /infra/generar_certificados.sh > /out/generar.sh
        SAN_EXTRA="IP:$IP" bash /out/generar.sh etcd pg-b1 pg-b2 pg-a-copia
        sed "s/\r$//" /https/generar_certificado_api.sh > /out/generar_api.sh
        SIGAF_API_NOMBRES="$NOMBRES" bash /out/generar_api.sh /out/certs /out/certs-api
        rm -f /out/certs/ca.key /out/certs/ca.srl /out/generar.sh /out/generar_api.sh
    '

# 2. Mandarlos a la Fedora (tar por ssh: conserva dueños y permisos).
docker run --rm -v "$TMP":/out:ro alpine tar -C /out -cf - certs certs-api \
    | ssh "$HOST" 'docker run --rm -i -v sigaf_certs:/d/certs -v sigaf_certs-api:/d/certs-api alpine tar -C /d -xf -'

ssh "$HOST" 'docker run --rm -v sigaf_certs:/c:ro -v sigaf_certs-api:/a:ro alpine sh -c "ls /c; ls /a; test ! -e /c/ca.key && echo sin ca.key"'
