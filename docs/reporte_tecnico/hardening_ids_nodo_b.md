# Reporte técnico: hardening e IDS del nodo B (Fedora)

Responsable: Álvaro Alexis Acosta · Revisor: Angel Ricardo Figueroa Flores (dueño del nodo B)
Issues: #91 (hardening) y #98 (IDS) · Detalle completo y evidencias: `docs/seguridad/hardening/hardening.md` y `docs/seguridad/hardening/ids_fail2ban.md`.
Riesgos que atiende: R-SSH y R-DOCKER de `docs/seguridad/analisis_riesgos.md`.

## 1. Objetivo y alcance

El fragmento B de SIGAF (`pg-b1`, `pg-b2`, la copia de A, etcd y la API) corre en Docker sobre una laptop con Fedora 44, y solo se llega a ella por Tailscale (D19, D20). El objetivo fue reducir la superficie de ataque del sistema operativo y detectar y bloquear la fuerza bruta contra SSH, **sin tumbar el fragmento B**.

Por eso se trabajó con reglas fijadas por el dueño del nodo:

- No tocar firewalld (zonas ni `--reload`), porque Docker publica sus puertos por fuera de firewalld y un reload puede borrarle las reglas.
- No tocar Docker, los `docker-compose` ni la base: son de otro integrante y vienen en sus propias ramas.
- Cada cambio se propuso antes en una lista y se aplicó solo con su OK; nada de reinicios sin avisar.
- Acceso con un usuario propio (`alexis`, en `wheel` pero **no** en `docker`, porque estar en `docker` equivale a ser root) y llave ed25519, verificando la huella del servidor contra la consola antes de aceptarla. El acceso es temporal y se retira después de las defensas.

## 2. Método

Se escribió `foto_estado.sh`, un script **de solo lectura** que junta usuarios y grupos, la configuración efectiva de sshd (`sshd -T`), servicios, puertos (`ss -tulpn`), firewalld (`--list-all`), actualizaciones pendientes, contenedores (usuario, privileged, capacidades) y el estado de fail2ban, tapando las IPs porque el repositorio es público. Se corrió antes (5 dic 2026) y después (6 dic 2026) de los cambios, y la comparación es la evidencia principal.

## 3. Hallazgos iniciales

| Área | Hallazgo | Riesgo |
|---|---|---|
| SSH | Aceptaba contraseña, `PermitRootLogin prohibit-password`, `X11Forwarding yes`, `MaxAuthTries 6`, sin `AllowUsers` ni timeout de sesiones muertas | Fuerza bruta y contraseñas robadas (R-SSH) |
| IDS | fail2ban no instalado | Nadie detectaba ni bloqueaba intentos fallidos |
| Servicios | cups, avahi (5353), LLMNR (5355), un PostgreSQL del sistema sin uso, passim en `0.0.0.0:27500`, bluetooth y agentes de máquina virtual en una laptop física | Superficie de ataque sin uso |
| Actualizaciones | ~320 paquetes pendientes (openssh, openssl, sudo, pam, kernel) y sin actualizaciones automáticas | Vulnerabilidades conocidas sin parchar |
| Contenedores | etcd y los PostgreSQL corren como root dentro del contenedor, sin `privileged` ni `cap_add` | Un escape del contenedor cae como root (R-DOCKER) |
| Ya estaba bien | SELinux `Enforcing`, root bloqueado, ninguna cuenta sin contraseña, en `docker` solo el dueño, SSH solo por `tailscale0` | — |

## 4. Medidas aplicadas

### 4.1 Servicios sin uso
Se deshabilitaron cups, avahi, el PostgreSQL del sistema, los agentes de máquina virtual (vboxservice, vmtoolsd, vgauthd, qemu-guest-agent, iscsi), passim y bluetooth, y se apagó LLMNR con un drop-in de systemd-resolved. Se usó `reload` y no `restart` de resolved porque Tailscale depende de él para MagicDNS. Tras el reinicio se comprobó que passim (que lo despierta fwupd) seguía inactivo.

### 4.2 SSH
Drop-in `/etc/ssh/sshd_config.d/10-sigaf-hardening.conf`. El prefijo 10 importa: sshd se queda con el **primer** valor que lee, así que gana sobre el `50-redhat.conf` de Fedora.

| Directiva | Antes | Después |
|---|---|---|
| `PasswordAuthentication` / `KbdInteractiveAuthentication` | yes | no |
| `PermitRootLogin` | prohibit-password | no |
| `X11Forwarding` | yes | no |
| `MaxAuthTries` | 6 | 3 |
| `LoginGraceTime` | 120 | 30 |
| `ClientAliveInterval` / `ClientAliveCountMax` | 0 | 300 / 2 |
| `AllowUsers` | (sin límite) | ricardofigflo alexis |

Se aplicó con `install -m 600`, `restorecon` (etiqueta de SELinux), `sshd -t`, revisión con `sshd -T` y `systemctl reload sshd`, que no corta las sesiones abiertas. Prueba: con llave entra; con `-o PubkeyAuthentication=no` el servidor responde `Permission denied (publickey,...)` y ya no ofrece contraseña.

### 4.3 Actualizaciones de seguridad
`dnf upgrade --security --exclude='docker*,containerd*,tailscale*'`: 327 paquetes actualizados y 14 instalados, incluido el kernel 7.3.7. Docker, containerd y Tailscale se excluyeron porque el despliegue depende de esas versiones. Antes de reiniciar se verificó que `docker`, `tailscaled`, `fail2ban` y `firewalld` arrancan solos. El reinicio lo hizo el dueño desde su escritorio: su sesión gráfica lo bloqueaba y no se quiso aflojar polkit para saltarlo.

### 4.4 IDS: fail2ban
Se eligió fail2ban y no Suricata: el tráfico por la VPN va cifrado (un IDS de red vería poco) y el riesgo a atacar es la fuerza bruta contra SSH.

- Se instaló solo `fail2ban-server` y no el metapaquete, porque este trae `fail2ban-firewalld`, que banea en la zona por defecto de firewalld (no aplicaría a `tailscale0` y además tocaría firewalld).
- Jail `sshd`: `backend = systemd`, `maxretry = 3`, `findtime = 10m`, `bantime = 5m`, `banaction = nftables[type=multiport]` en su propia tabla `inet f2b-table`. Así no se toca firewalld.
- `ignoreip`: localhost y el equipo del administrador (en el repo va un marcador; la IP real solo vive en la Fedora).

Prueba de ataque (6 dic, 12:43): cinco intentos sin llave con un usuario inexistente. Los cuatro primeros dan `Permission denied` y el quinto `Connection reset`. En el log aparecen cuatro `Found` y un `Ban`; a los 5 minutos el ban se quita solo (`Total failed: 4 · Total banned: 1`). El ban llega al cuarto intento y no al tercero porque fail2ban lee el journal en lotes.

## 5. Verificación de que B siguió funcionando

Después del reinicio: kernel `7.3.7-200.fc44`, Tailscale conectado, los 7 contenedores arriba con la API `healthy`, jail `sshd` activa, SELinux `Enforcing`, Patroni con `pg-b1` líder y `pg-b2` réplica síncrona (lag 0) y la copia de A en streaming. La prueba de caída de B dio **failover en 21 s y cero pérdida**; la escritura sin réplica se quedó esperando, como exige el modo CP.

## 6. Resultado antes y después

| Área | Antes | Después |
|---|---|---|
| SSH | Contraseña permitida, root con llave, 6 intentos | Solo llave, sin root, 3 intentos, solo 2 usuarios |
| IDS | Ninguno | fail2ban con jail `sshd` probado |
| Puertos fuera de Docker | 631, 5353, 5355, 5432 y `0.0.0.0:27500` | Solo sshd (22, filtrado a `tailscale0`), DNS y chrony locales y tailscaled |
| Actualizaciones de seguridad | ~320 pendientes | `No security updates needed` |
| Kernel | 6.19.10 | 7.3.7 |

## 7. Riesgos residuales

- **Contenedores como root:** se documenta y no se cambia; los compose son de otro integrante y cambiar el usuario de PostgreSQL/etcd puede romper los permisos de los volúmenes. Mitigan SELinux, ningún contenedor privilegiado y puertos publicados solo en 127.0.0.1 o Tailscale.
- **firewalld no filtra los puertos de Docker:** por eso se publican solo en 127.0.0.1 o en la IP de Tailscale (D19).
- **El perfil FedoraWorkstation abre 1025-65535 en la LAN:** es el valor por defecto y no se tocó por la regla de no modificar firewalld.
- **Sin actualizaciones automáticas:** queda propuesto `dnf-automatic` solo de seguridad con las mismas exclusiones.
- **Acceso temporal de `alexis`:** se retira (usuario, share de Tailscale y regla de la ACL del puerto 22) después de las defensas, no antes.
