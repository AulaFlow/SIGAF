#!/bin/bash
# Arranca un nodo: prepara certificados y datos, escribe la config de Patroni
# y lanza Patroni como usuario postgres. Variables: NODO, FRAGMENTO, contraseñas.
# Un fragmento por máquina (D20, issue #27), todas opcionales:
#   SIGAF_STANDBY_DE    IP:puerto del primario de otra máquina. Si está, el
#                       clúster nace como "standby cluster": copia de solo
#                       lectura que replica de ese primario y nunca se promueve
#                       sola. Lo usan las copias cruzadas (pg-a-copia, pg-b-copia)
#                       y, una sola vez, la migración de B a la Fedora.
#   SIGAF_STANDBY_SLOT  slot del primario remoto que usa esa copia
#   SIGAF_SLOT_COPIA    slot permanente que este clúster guarda para la copia
#                       de la otra máquina (al volver la VPN se pone al día sola)
# Solo cuentan al crear el clúster en etcd; después se cambian con
# "patronictl edit-config" (ver db/README.md).
set -euo pipefail
# Usuario con que las réplicas revisan al líder tras un failover (#64). Sin la
# variable, Patroni usa al superusuario por red y pg_hba lo rechaza: el nodo
# viejo no se recupera solo y hay que hacer patronictl reinit a mano.
REWIND_AUTH=""
if [ -n "${SIGAF_PASS_REWIND:-}" ]; then
    REWIND_AUTH="    rewind:
      username: sigaf_rewind
      password: \"${SIGAF_PASS_REWIND}\"
      sslmode: verify-full
      sslrootcert: /run/certs/ca.crt"
fi
STANDBY=""
if [ -n "${SIGAF_STANDBY_DE:-}" ]; then
    STANDBY="standby_cluster:
      host: ${SIGAF_STANDBY_DE%:*}
      port: ${SIGAF_STANDBY_DE##*:}
      create_replica_methods: [basebackup]"
    if [ -n "${SIGAF_STANDBY_SLOT:-}" ]; then
        STANDBY="$STANDBY
      primary_slot_name: ${SIGAF_STANDBY_SLOT}"
    fi
fi
SLOTS=""
if [ -n "${SIGAF_SLOT_COPIA:-}" ]; then
    SLOTS="slots:
      ${SIGAF_SLOT_COPIA}: {type: physical}"
fi

# 1. Certificados TLS (los genera el servicio "certificados"). PostgreSQL
#    exige que la llave sea del usuario postgres y no la lean otros.
install -d -o postgres -m 700 /run/certs
install -o postgres -m 644 /certs/ca.crt /run/certs/ca.crt
install -o postgres -m 644 "/certs/$NODO.crt" /run/certs/nodo.crt
install -o postgres -m 600 "/certs/$NODO.key" /run/certs/nodo.key

# 2. Carpeta de datos
install -d -o postgres -m 700 /var/lib/postgresql/data

# 3. Configuración de Patroni. TLS y pg_hba = infra/postgres de Ricardo.
cat > /etc/patroni.yml <<YAML
scope: sigaf-${FRAGMENTO}
name: ${NODO}
restapi:
  listen: 0.0.0.0:8008
  connect_address: ${NODO}:8008
# etcd con TLS mutuo (D18): el certificado del nodo también es su credencial.
# Cada máquina tiene su propio etcd y solo lo ven sus contenedores (D20).
etcd3:
  hosts: etcd:2379
  protocol: https
  cacert: /run/certs/ca.crt
  cert: /run/certs/nodo.crt
  key: /run/certs/nodo.key
  use_proxies: true
bootstrap:
  dcs:
    ttl: 20
    loop_wait: 5
    retry_timeout: 5
    maximum_lag_on_failover: 1048576
    ${STANDBY}
    ${SLOTS}
    # Decisión del equipo (CP en lo académico, CP estricto):
    # cada escritura espera a la réplica; sin réplica, no se escribe.
    synchronous_mode: true
    synchronous_mode_strict: true
    postgresql:
      use_pg_rewind: false
      parameters:
        wal_level: replica
        hot_standby: "on"
        max_wal_senders: 5
        max_replication_slots: 5
        # Commit en dos fases (2PC) de la API para las tablas replicadas (#62).
        # Patroni lo guarda en etcd: igual en primario y réplicas.
        max_prepared_transactions: 10
        # WAL que el primario guarda para una copia desconectada (D20): con
        # la VPN caída aguanta días; si se pasa, la copia se vuelve a clonar
        # en lugar de llenar el disco.
        max_slot_wal_keep_size: 2GB
  initdb:
    - encoding: UTF8
    - data-checksums
  post_bootstrap: /usr/local/bin/post_bootstrap.sh
postgresql:
  listen: 0.0.0.0:5432
  connect_address: ${NODO}:5432
  data_dir: /var/lib/postgresql/data/pgdata
  pgpass: /tmp/pgpass
  use_unix_socket: true          # Patroni entra por socket local: regla "local all postgres peer"
  use_unix_socket_repl: false
  remove_data_directory_on_diverged_timelines: true
  remove_data_directory_on_rewind_failure: true
  authentication:
    superuser:
      username: postgres
      password: "${SIGAF_PASS_SUPER}"
      sslmode: verify-full
      sslrootcert: /run/certs/ca.crt
    replication:
      username: sigaf_replicador
      password: "${SIGAF_PASS_REPL}"
      sslmode: verify-full
      sslrootcert: /run/certs/ca.crt
${REWIND_AUTH}
  parameters:
    unix_socket_directories: /var/run/postgresql
    ssl: "on"
    ssl_cert_file: /run/certs/nodo.crt
    ssl_key_file: /run/certs/nodo.key
    ssl_ca_file: /run/certs/ca.crt
    ssl_min_protocol_version: TLSv1.2
    password_encryption: scram-sha-256
    log_connections: "on"
    log_disconnections: "on"
    log_line_prefix: "%m [%p] %u@%d %h "
    log_statement: ddl
  pg_hba:
    - local all postgres peer
    - host all sigaf_dba 127.0.0.1/32 scram-sha-256
    # Patroni revisa su propia réplica por 127.0.0.1 (también con TLS)
    - hostssl replication sigaf_replicador 127.0.0.1/32 scram-sha-256
    # Solo la red de Docker del compose (issue #43, D19); antes 192.168.0.0/16
    # también cubría la LAN.
    - hostssl replication sigaf_replicador 192.168.77.0/24 scram-sha-256
    - hostssl all sigaf_api_svc 0.0.0.0/0 scram-sha-256
    - hostssl all sigaf_etl_svc 0.0.0.0/0 scram-sha-256
    - hostssl all sigaf_dba 0.0.0.0/0 scram-sha-256
    # Respaldos (issue #26): solo desde la red de Docker/LAN y solo con TLS
    - hostssl all sigaf_respaldo 192.168.77.0/24 scram-sha-256
    # Patroni de las réplicas revisa al líder tras un failover (#64): solo
    # la base postgres, solo la red de Docker y solo con TLS
    - hostssl postgres sigaf_rewind 192.168.77.0/24 scram-sha-256
    - hostnossl all all 0.0.0.0/0 reject
    - host all all 0.0.0.0/0 reject
YAML
chown postgres /etc/patroni.yml
chmod 600 /etc/patroni.yml

# libpq se rinde si en 10 s no termina de conectar (también la replicación). Sin
# esto, en un failover del otro lado la copia se quedó colgada a media conexión
# con el HAProxy de la otra máquina y no siguió al primario nuevo (D20).
# El walreceiver no respeta este límite: para él está vigilar_copia (abajo).
export PGCONNECT_TIMEOUT=10

# Vigilante de las copias (#84). En la Mac, el proxy de red de OrbStack no
# avisa al contenedor cuando la otra máquina cierra la conexión, y el
# walreceiver se queda esperando para siempre en LibPQWalReceiverConnect.
# Si lleva más de 60 s así, se le manda SIGTERM y PostgreSQL lo relanza.
# Solo toca al walreceiver: el PID sale de pg_stat_activity y se revisa con ps.
vigilar_copia() {
    # Sin "set -e": si la consulta no trae filas, read falla y el ciclo debe seguir.
    set +e
    local pid seg
    while sleep 15; do
        read -r pid seg < <(gosu postgres psql -d postgres -AtX -F ' ' -c "
            SELECT pid, extract(epoch FROM now() - backend_start)::int
            FROM pg_stat_activity
            WHERE backend_type = 'walreceiver'
              AND wait_event = 'LibPQWalReceiverConnect'
              AND now() - backend_start > interval '60 seconds'" 2>/dev/null)
        [ -n "$pid" ] || continue
        ps -o args= -p "$pid" | grep -q walreceiver || continue
        echo "$(date -u '+%F %T') UTC vigilante: walreceiver $pid atorado conectando ${seg} s; SIGTERM"
        kill -TERM "$pid"
    done
}
case "$FRAGMENTO" in *-copia) vigilar_copia & ;; esac

exec gosu postgres /opt/patroni/bin/patroni /etc/patroni.yml
