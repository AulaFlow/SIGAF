#!/usr/bin/env bash
# =====================================================================
# SIGAF · prueba de partición de red (issue #27)
#
#   cd db && bash patroni/prueba_particion.sh primario     (escenario 1)
#   cd db && bash patroni/prueba_particion.sh replica      (escenario 2)
#   cd db && bash patroni/prueba_particion.sh fragmento    (escenario 3)
#   cd db && bash patroni/prueba_particion.sh todos        (los 3 seguidos)
#   Para el fragmento B, agrega "b" al final:  ... primario b
#
# A diferencia de prueba_caida.sh (#9), aquí NO se apaga ningún nodo:
# se le quita la red con "docker network disconnect". El nodo sigue vivo,
# pero ya no ve a etcd ni a su compañero. Es el caso del "split brain":
# ¿quedan dos primarios? (No: el aislado se baja solo.)
#
#   1. primario  : se aísla el primario. Se baja solo a réplica, la otra
#                  réplica se vuelve primario y, como no tiene réplica,
#                  no confirma escrituras (CP estricto). Al volver, si se queda
#                  atorado, el script corre "patronictl reinit" (limitación conocida).
#   2. replica   : se aísla la réplica. El primario sigue, pero no confirma
#                  escrituras hasta que la réplica regrese.
#   3. fragmento : se aíslan los dos nodos de A. A no tiene primario,
#                  pero B sigue aceptando escrituras (fragmentos independientes).
#
# En cada uno: conteo de filas antes y después (cero pérdida).
# Solo necesita Docker (no hace falta psql en tu compu).
# =====================================================================
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

ESCENARIO="${1:-todos}"
F="${2:-a}"
RED="sigaf_default"      # red que crea docker compose (proyecto "sigaf")

# ---------- ayudantes ----------
lista() { docker compose exec -T "$1" patronictl -c /etc/patroni.yml list -f tsv 2>/dev/null; }
lider_desde() { lista "$1" | awk -F'\t' '$4=="Leader" && $5=="running" {print $2}'; }
sql() { docker compose exec -T -u postgres "$1" psql -U postgres -d postgres -Atq -v ON_ERROR_STOP=1 -c "$2"; }
# Escribe con límite de tiempo: si no se confirma en $3 s, se rinde (código 1).
escribe() {
    docker compose exec -T -u postgres "$1" timeout "${3:-8}" psql -U postgres -d postgres -Atq \
        -c "INSERT INTO public.prueba_particion (momento) VALUES ('$2')" >/dev/null 2>&1
}
# ¿El nodo es primario según PostgreSQL mismo? (no depende de la red)
es_primario() { [ "$(sql "$1" "SELECT NOT pg_is_in_recovery()" 2>/dev/null)" = "t" ]; }
contenedor() { docker compose ps -q "$1"; }
aislar() { docker network disconnect "$RED" "$(contenedor "$1")"; echo "   ✂ $1 sin red"; }
# Al reconectar hay que volver a darle su nombre (alias), si no nadie lo encuentra.
reconectar() { docker network connect --alias "$1" "$RED" "$(contenedor "$1")"; echo "   🔌 $1 con red otra vez"; }
# Filas en todas las tablas de sigaf + las de esta prueba
conteo() {
    sql "$1" "SELECT coalesce(sum((xpath('/row/c/text()',
                 query_to_xml('SELECT count(*) AS c FROM sigaf.' || quote_ident(tablename), false, true, '')))[1]::text::bigint), 0)
              FROM pg_tables WHERE schemaname = 'sigaf'"
}
pruebas() { sql "$1" "SELECT count(*) FROM public.prueba_particion WHERE momento = '$2'"; }
espera_sync() {   # espera hasta $3 s (120 si no se dice) a que $2 sea réplica síncrona (lo pregunta a $1)
    for _ in $(seq 1 "${3:-120}"); do
        lista "$1" | awk -F'\t' -v n="$2" '$2==n && $4=="Sync Standby" && $5=="streaming" {ok=1} END {exit !ok}' && return 0
        sleep 1
    done
    return 1
}
tablero() {   # cómo ve HAProxy cada puerto (lo mismo que http://localhost:7000); se pregunta desde un nodo con red
    docker compose exec -T "$1" bash -c 'exec 3<>/dev/tcp/haproxy/7000 && printf "GET /;csv HTTP/1.0\r\n\r\n" >&3 && cat <&3' 2>/dev/null \
      | awk -F, '$2 ~ /^pg-/ {printf "   %-11s %-6s %s\n", $1, $2, $18}' || echo "   (no se pudo leer el tablero)"
}
quien_es() {
    PRIMARIO="$(lider_desde "pg-${1}1" || true)"
    [ -n "$PRIMARIO" ] || PRIMARIO="$(lider_desde "pg-${1}2" || true)"
    [ -n "$PRIMARIO" ] || { echo "No hay primario en el fragmento ${1^^}. ¿Está arriba el Docker?"; exit 1; }
    if [ "$PRIMARIO" = "pg-${1}1" ]; then REPLICA="pg-${1}2"; else REPLICA="pg-${1}1"; fi
}
preparar() {
    sql "$1" "CREATE TABLE IF NOT EXISTS public.prueba_particion (
                id serial PRIMARY KEY, momento text, guardada_en timestamptz DEFAULT now())" 2>/dev/null
    sql "$1" "TRUNCATE public.prueba_particion"   # cada corrida empieza en limpio
}

# Regresa un nodo al clúster: espera 45 s a que se vuelva réplica síncrona solo;
# si no, es la limitación conocida (ver docs/prueba_caida.md): el nodo quedó en
# una "línea de tiempo" (TL) vieja y Patroni no puede revisar al primario, porque
# lo intenta como postgres y pg_hba no deja entrar a postgres por la red.
# Entonces se corre "patronictl reinit" (decisión de alex, 29 nov 2026).
REINIT="no"
reincorporar() {   # $1 = primario actual, $2 = nodo que regresa
    if espera_sync "$1" "$2" 45; then echo "   ✔ $2 volvió solo como réplica síncrona"; return 0; fi
    echo "   ⚠ $2 se quedó atorado (TL vieja, no copia nada):"
    lista "$1"
    echo "   → patronictl reinit: borra la copia de $2 y la vuelve a copiar del primario $1"
    docker compose exec -T "$1" patronictl -c /etc/patroni.yml reinit "sigaf-$F" "$2" --force >/dev/null
    REINIT="sí"
    if espera_sync "$1" "$2"; then echo "   ✔ $2 volvió como réplica síncrona después del reinit"
    else echo "   ✘ $2 no volvió ni con reinit"; exit 1; fi
}

# ---------- escenario 1: se aísla el primario ----------
escenario_primario() {
    quien_es "$F"; local P="$PRIMARIO" R="$REPLICA"
    echo "======== Escenario 1: se aísla el PRIMARIO del fragmento ${F^^} ($P)"
    lista "$P"; preparar "$P"
    escribe "$P" "1 antes" || { echo "   ✘ no se pudo escribir antes de empezar"; exit 1; }
    local ANTES; ANTES="$(conteo "$P")"
    echo "   Antes: $ANTES filas en sigaf, y la fila '1 antes' ya está en $R: $(pruebas "$R" "1 antes")"

    echo; echo "== Corto la red de $P (sigue prendido)"
    aislar "$P"; local INICIO; INICIO=$(date +%s)

    echo "== Intento escribir en $P (aislado)..."
    if escribe "$P" "1 en el aislado" 6; then echo "   (se confirmó: algo anda mal)"
    else echo "   ✔ No se confirma: $P ya no tiene a su réplica."; fi

    echo "== Esperando a que $R tome el lugar..."
    local NUEVO=""
    for _ in $(seq 1 90); do NUEVO="$(lider_desde "$R" || true)"; [ "$NUEVO" = "$R" ] && break; sleep 1; done
    [ "$NUEVO" = "$R" ] || { echo "   ✘ no hubo cambio de primario en 90 s"; reconectar "$P"; exit 1; }
    local TARDO=$(( $(date +%s) - INICIO ))
    echo "   ✔ $R es el nuevo primario. Tardó $TARDO s."
    for _ in $(seq 1 30); do es_primario "$P" || break; sleep 1; done
    if es_primario "$P"; then echo "   ✘ $P SIGUE de primario: ¡dos primarios!"
    else echo "   ✔ $P se bajó solo a réplica (perdió etcd): NO hay dos primarios."; fi
    lista "$R"
    echo "   HAProxy ahora:"; tablero "$R"

    echo "== Intento escribir en $R (nuevo primario, pero sin réplica)..."
    if escribe "$R" "1 sin replica" 6; then echo "   (se confirmó: el modo estricto no está activo)"
    else echo "   ✔ Se queda esperando: sin réplica no se confirma (CP estricto)."; fi

    echo; echo "== Regreso la red de $P"
    reconectar "$P"
    reincorporar "$R" "$P"
    lista "$R"
    if escribe "$R" "1 despues" 15; then echo "   ✔ Ya se puede escribir otra vez."
    else echo "   ✘ todavía no se puede escribir"; fi

    local DESPUES; DESPUES="$(conteo "$R")"
    echo; echo "== Resultado escenario 1"
    echo "   Filas en sigaf: antes $ANTES, después $DESPUES (en $R) y $(conteo "$P") (en $P)"
    echo "   '1 antes'          : $(pruebas "$R" "1 antes")  (confirmada antes del corte: debe ser 1)"
    echo "   '1 en el aislado'  : $(pruebas "$R" "1 en el aislado")  (nunca se confirmó: se descarta)"
    echo "   '1 sin replica'    : $(pruebas "$R" "1 sin replica")  (esperó a la réplica y se guardó al volver)"
    echo "   '1 despues'        : $(pruebas "$R" "1 despues")"
    echo "   Cambio de primario en $TARDO s. Primario ahora: $R. ¿Hizo falta reinit?: $REINIT"; REINIT="no"
    [ "$(pruebas "$R" "1 antes")" = "1" ] && [ "$ANTES" = "$DESPUES" ] && echo "   ✔ CERO PÉRDIDA" || echo "   ✘ REVISAR"
}

# ---------- escenario 2: se aísla la réplica ----------
escenario_replica() {
    quien_es "$F"; local P="$PRIMARIO" R="$REPLICA"
    echo "======== Escenario 2: se aísla la RÉPLICA del fragmento ${F^^} ($R)"
    lista "$P"; preparar "$P"
    escribe "$P" "2 antes"; local ANTES; ANTES="$(conteo "$P")"
    echo "   Antes: $ANTES filas en sigaf"

    echo; echo "== Corto la red de $R"
    aislar "$R"; sleep 3
    echo "== Intento escribir en $P (sigue de primario, pero ya no ve a su réplica)..."
    if escribe "$P" "2 sin replica" 6; then echo "   (se confirmó: el modo estricto no está activo)"
    else echo "   ✔ Se queda esperando (CP estricto)."; fi
    sleep 20   # más que el ttl de Patroni: ¿cambia algo?
    if [ "$(lider_desde "$P")" = "$P" ]; then echo "   ✔ Pasaron 20 s y $P sigue de primario (no hay cambio: la réplica es la que se fue)."; fi
    lista "$P"

    echo; echo "== Regreso la red de $R"
    reconectar "$R"
    reincorporar "$P" "$R"
    sleep 2
    if escribe "$P" "2 despues" 15; then echo "   ✔ Ya se puede escribir otra vez."; else echo "   ✘ todavía no se puede escribir"; fi

    echo; echo "== Resultado escenario 2"
    echo "   Filas en sigaf: antes $ANTES, después $(conteo "$P") (en $P) y $(conteo "$R") (en $R)"
    echo "   '2 antes': $(pruebas "$R" "2 antes")   '2 sin replica': $(pruebas "$R" "2 sin replica") (se guardó al volver)   '2 despues': $(pruebas "$R" "2 despues")"
    [ "$(pruebas "$R" "2 antes")" = "1" ] && echo "   ✔ CERO PÉRDIDA" || echo "   ✘ REVISAR"
}

# ---------- escenario 3: se aísla el fragmento completo ----------
escenario_fragmento() {
    REINIT="no"
    local O="b"; [ "$F" = "b" ] && O="a"     # el "otro" fragmento
    quien_es "$O"; local OP="$PRIMARIO"
    quien_es "$F"; local P="$PRIMARIO"
    echo "======== Escenario 3: se aísla TODO el fragmento ${F^^} (pg-${F}1 y pg-${F}2)"
    preparar "$P"; preparar "$OP"
    local ANTES ANTES_O; ANTES="$(conteo "$P")"; ANTES_O="$(conteo "$OP")"

    echo; echo "== Corto la red de los dos nodos de ${F^^}"
    aislar "pg-${F}1"; aislar "pg-${F}2"
    for _ in $(seq 1 40); do es_primario "pg-${F}1" || es_primario "pg-${F}2" || break; sleep 1; done
    if es_primario "pg-${F}1" || es_primario "pg-${F}2"; then echo "   ✘ alguien sigue de primario en ${F^^}"
    else echo "   ✔ ${F^^} se quedó sin primario: nadie acepta escrituras en ${F^^} (los dos perdieron etcd)."; fi
    echo "   HAProxy ahora:"; tablero "$OP"
    echo "== Y el fragmento ${O^^}, ¿sigue?"
    if escribe "$OP" "3 ${O} durante el corte" 8; then echo "   ✔ ${O^^} acepta escrituras normal: un fragmento caído no tumba al otro."
    else echo "   ✘ ${O^^} tampoco escribe"; fi

    # El "candado" de primario en etcd dura ttl (20 s): se espera a que venza,
    # si no al regresar todos creerían que el primario sigue siendo el de antes.
    echo "== Espero a que venza en etcd el candado del primario de ${F^^} (ttl = 20 s)..."
    for _ in $(seq 1 40); do
        docker compose exec -T "$OP" patronictl -c /etc/patroni.yml list "sigaf-$F" -f tsv 2>/dev/null \
            | awk -F'\t' '$4=="Leader" {l=1} END {exit l}' && break
        sleep 1
    done
    echo "   ✔ etcd ya no tiene primario para ${F^^}"

    echo; echo "== Regreso la red de ${F^^}"
    reconectar "pg-${F}1"; reconectar "pg-${F}2"
    local L=""
    for _ in $(seq 1 90); do
        L="$(docker compose exec -T "$OP" patronictl -c /etc/patroni.yml list "sigaf-$F" -f tsv 2>/dev/null \
             | awk -F'\t' '$4=="Leader" && $5=="running" {print $2}')"
        [ -n "$L" ] && es_primario "$L" && break
        sleep 1
    done
    local S="pg-${F}1"; [ "$L" = "pg-${F}1" ] && S="pg-${F}2"
    echo "   ✔ ${F^^} eligió primario: $L"
    reincorporar "$L" "$S"
    lista "$L"
    if escribe "$L" "3 ${F} despues" 15; then echo "   ✔ ${F^^} ya acepta escrituras."; else echo "   ✘ ${F^^} todavía no escribe"; fi

    echo; echo "== Resultado escenario 3"
    echo "   ${F^^}: filas en sigaf antes $ANTES, después $(conteo "$L"). ¿Hizo falta reinit?: $REINIT"
    echo "   ${O^^}: filas en sigaf antes $ANTES_O, después $(conteo "$OP"); escrituras durante el corte: $(pruebas "$OP" "3 ${O} durante el corte")"
    [ "$ANTES" = "$(conteo "$L")" ] && echo "   ✔ CERO PÉRDIDA" || echo "   ✘ REVISAR"
}

case "$ESCENARIO" in
    primario)  escenario_primario ;;
    replica)   escenario_replica ;;
    fragmento) escenario_fragmento ;;
    todos)     escenario_primario; echo; escenario_replica; echo; escenario_fragmento ;;
    *) echo "Uso: bash patroni/prueba_particion.sh primario|replica|fragmento|todos [a|b]"; exit 1 ;;
esac
