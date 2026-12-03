#!/bin/bash
# Arranca un nodo: prepara certificados y datos, escribe la config de Patroni
# y lanza Patroni como usuario postgres. Variables: NODO, FRAGMENTO, contraseñas.
# Nodo remoto por la VPN (issue #27, D18), todas opcionales:
#   SIGAF_PG_CONNECT   IP:puerto de la VPN con que otros nodos replican de este
#   SIGAF_API_CONNECT  IP:puerto de la VPN del REST de Patroni (lo revisa HAProxy)
#   SIGAF_ETCD         dónde está etcd (en Fedora: IP de la Mac en la VPN)
#   SIGAF_NOFAILOVER / SIGAF_NOSYNC  true en la réplica remota
#   SIGAF_IP_FEDORA    única IP de la VPN de la que se acepta replicación
set -euo pipefail
PG_CONNECT="${SIGAF_PG_CONNECT:-$NODO:5432}"
API_CONNECT="${SIGAF_API_CONNECT:-$NODO:8008}"
ETCD="${SIGAF_ETCD:-etcd:2379}"
NOFAILOVER="${SIGAF_NOFAILOVER:-false}"
NOSYNC="${SIGAF_NOSYNC:-false}"
HBA_VPN=""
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
if [ -n "${SIGAF_IP_FEDORA:-}" ]; then
    HBA_VPN="- hostssl replication sigaf_replicador ${SIGAF_IP_FEDORA}/32 scram-sha-256"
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
  connect_address: ${API_CONNECT}
# etcd con TLS mutuo (D18): el certificado del nodo también es su credencial.
# use_proxies: no pedirle a etcd su lista de miembros (anuncia "etcd:2379",
# nombre que en Fedora no existe).
etcd3:
  hosts: ${ETCD}
  protocol: https
  cacert: /run/certs/ca.crt
  cert: /run/certs/nodo.crt
  key: /run/certs/nodo.key
  use_proxies: true
tags:
  nofailover: ${NOFAILOVER}
  nosync: ${NOSYNC}
bootstrap:
  dcs:
    ttl: 20
    loop_wait: 5
    retry_timeout: 5
    maximum_lag_on_failover: 1048576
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
  initdb:
    - encoding: UTF8
    - data-checksums
  post_bootstrap: /usr/local/bin/post_bootstrap.sh
postgresql:
  listen: 0.0.0.0:5432
  connect_address: ${PG_CONNECT}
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
    log_statement: ddl
  pg_hba:
    - local all postgres peer
    - host all sigaf_dba 127.0.0.1/32 scram-sha-256
    # Patroni revisa su propia réplica por 127.0.0.1 (también con TLS)
    - hostssl replication sigaf_replicador 127.0.0.1/32 scram-sha-256
    # Solo la red de Docker del compose (issue #43, D19); antes 192.168.0.0/16
    # también cubría la LAN.
    - hostssl replication sigaf_replicador 192.168.77.0/24 scram-sha-256
    # Réplica remota por la VPN: solo la IP de Fedora (D18)
    ${HBA_VPN}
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

exec gosu postgres /opt/patroni/bin/patroni /etc/patroni.yml
