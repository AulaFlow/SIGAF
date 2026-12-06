# Hardening del nodo B (Fedora)

Issue: #91 · Responsable: Alexis · Revisor: Ricardo (dueño del nodo B)
Relacionado: `docs/seguridad/analisis_riesgos.md` (R-SSH, R-DOCKER), decisiones D18 y D19.

## 1. Contexto y reglas

El fragmento B corre en la laptop Fedora de Ricardo, todo en Docker. A ella solo se llega por
Tailscale. Ricardo puso estas reglas para no tumbar B mientras se hacía el hardening:

- No tocar firewalld: ni las zonas `sigaf-vpn`/docker ni `firewall-cmd --reload`, porque Docker publica sus puertos por fuera de firewalld y un reload puede tirarle las reglas.
- No tocar Docker, `docker-compose`, `db/` ni `~/proyectofinal` (vienen en sus ramas #84 y #90).
- Cada cambio se propone antes en una lista y se aplica solo con su OK. Nada de reinicios sin avisar.
- Para SSH: dejar una sesión abierta, validar con `sshd -t` y que él pruebe desde su Mac.

Acceso de Alexis: usuario propio `alexis` (en `wheel`, **no** en `docker`, porque estar en docker
equivale a ser root) con llave ed25519. Antes de aceptar la huella del servidor se comparó
(`SHA256:Ql/lm…FI3xQ`) con la que Ricardo leyó en la consola. El acceso es **temporal**: al
terminar las defensas se quitan el usuario (`userdel -r alexis`), el share de Tailscale y la
regla de la ACL que le da el puerto 22. Mientras dure, la ACL deja llegar al 22 a dos equipos:
la Mac de Ricardo y la laptop de Alexis (R-SSH decía que solo la Mac).

## 2. Método: misma foto antes y después

`docs/seguridad/hardening/foto_estado.sh` es un script **de solo lectura**. Junta usuarios y
grupos, la configuración efectiva de sshd (`sshd -T`), los servicios, los puertos (`ss -tulpn`),
firewalld (solo `--list-all`), las actualizaciones pendientes, los contenedores (usuario,
privileged, capacidades) y el estado de fail2ban. Tapa las IPs, porque el repo es público.

```
sudo bash foto_estado.sh antes   | tee antes.txt     # 5 dic 2026, 22:5x
sudo bash foto_estado.sh despues | tee despues.txt   # 6 dic 2026, 15:24, después de C
```

## 3. Antes (5 dic 2026)

| Área | Hallazgo | Riesgo |
|---|---|---|
| SSH | `PasswordAuthentication yes` (comprobado en vivo: al fallar la llave, pidió contraseña), `PermitRootLogin prohibit-password`, `X11Forwarding yes`, `MaxAuthTries 6`, sin `AllowUsers`, sin timeout de sesiones muertas | Fuerza bruta y contraseñas robadas (R-SSH) |
| IDS | fail2ban no instalado (se resuelve en `ids_fail2ban.md`) | Los intentos fallidos no se detectan ni se bloquean |
| Servicios | cups, avahi-daemon (5353), LLMNR (5355) y un PostgreSQL del sistema en 127.0.0.1:5432 que SIGAF no usa; servicios de máquina virtual habilitados en una laptop física (vboxservice, vmtoolsd, vgauthd, qemu-guest-agent, iscsi) | Superficie de ataque sin uso |
| Actualizaciones | ~320 paquetes pendientes, entre ellos openssh, openssl, sudo, pam y kernel. No hay actualizaciones automáticas | Vulnerabilidades conocidas sin parchar |
| Contenedores | etcd, pg-b1, pg-b2 y pg-a-copia corren como root (usuario por defecto de la imagen), sin `privileged` ni `cap_add` | Si alguien escapa del contenedor, cae como root (R-DOCKER) |
| Ya estaba bien | SELinux Enforcing; root bloqueado; ninguna cuenta sin contraseña; en `docker` solo está ricardofigflo; SSH solo por `tailscale0` (zona `sigaf-vpn`, D19); ningún contenedor privilegiado; cockpit apagado | — |

## 4. Cambios aplicados (6 dic 2026)

### D. Servicios que no se usan
```
sudo systemctl disable --now cups.service cups.socket cups.path avahi-daemon.service avahi-daemon.socket postgresql.service
sudo systemctl disable --now vboxservice vmtoolsd vgauthd qemu-guest-agent iscsi-onboot iscsi-starter
sudo install -D -m 644 10-sigaf-sin-llmnr.conf /etc/systemd/resolved.conf.d/
sudo systemctl reload systemd-resolved   # reload y no restart: Tailscale usa resolved para MagicDNS
```
Resultado: ya no escucha nada en 631, 5353 ni 5355, y `tailscale status` sigue conectado.
Después, con el OK de Ricardo (6 dic), también se apagaron passim y bluetooth:
```
sudo systemctl disable --now passim bluetooth
```
passim es el servicio de fwupd para compartir firmware en la LAN y escuchaba en 0.0.0.0:27500; bluetooth no se usa en la Fedora.
passim no tiene enlaces de arranque propios (lo despierta fwupd), así que se revisó después del reinicio: sigue `inactive` y ya no hay nada en 27500.
Si regresara, el siguiente paso sería `systemctl mask passim`.

### A. SSH
Drop-in `/etc/ssh/sshd_config.d/10-sigaf-hardening.conf` (archivo en `docs/seguridad/hardening/`).
Lleva el prefijo 10 porque sshd se queda con el **primer** valor que encuentra, y así gana sobre `50-redhat.conf`:
`PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `PermitRootLogin no`,
`X11Forwarding no`, `MaxAuthTries 3`, `LoginGraceTime 30`, `ClientAliveInterval 300`,
`ClientAliveCountMax 2`, `AllowUsers ricardofigflo alexis`.

Pasos: `install -m 600` → `restorecon` (etiqueta de SELinux) → `sshd -t` → revisar los valores
con `sshd -T` → `systemctl reload sshd` (reload no corta las sesiones abiertas) → prueba con
una conexión nueva. Para revertir: `rm` del drop-in y `reload`.

Evidencia (laptop de Alexis, después del reload):
```
$ ssh fedora-sigaf 'echo entro con llave'
entro con llave
$ ssh -o PubkeyAuthentication=no fedora-sigaf
alexis@<IP-fedora>: Permission denied (publickey,gssapi-keyex,gssapi-with-mic).
```
Antes del cambio, ese mismo intento sin llave terminaba pidiendo `password:`. Ahora la contraseña ya no aparece entre los métodos que ofrece el servidor.

### C. Actualizaciones de seguridad
Con aviso a Ricardo, porque incluye kernel y requiere reinicio:
```
sudo dnf upgrade --security --exclude='docker*,containerd*,tailscale*' 2>&1 | tee ~/updates_c.txt
```
Docker, containerd y Tailscale se excluyen porque el despliegue depende de esas versiones.
Resultado: 327 paquetes actualizados y 14 instalados (1 GiB), entre ellos el kernel 7.3.7. Al final salieron dos avisos
`libselinux ... Regex version mismatch` (el archivo compilado de contextos es de una versión anterior de la librería de regex). Solo son avisos y
SELinux sigue en `Enforcing`.

Antes del reinicio se revisó que todo arranca solo: `sshd -t` sin errores y `systemctl is-enabled docker tailscaled fail2ban firewalld` → 4 veces `enabled`.
El reinicio no se pudo lanzar desde la cuenta `alexis`. La sesión gráfica de Ricardo lo bloqueaba (inhibitor de GNOME), y polkit no deja que ni root se salte
ese bloqueo. No se agregó una regla de polkit para permitirlo, porque eso sería aflojar la seguridad. Ricardo reinició desde su escritorio.

Revisión al volver:

| Revisión | Resultado |
|---|---|
| `uname -r` | `7.3.7-200.fc44.x86_64` (antes `6.19.10-300.fc44`) |
| `tailscale status` | `sigaf-mac` activo, conexión directa |
| `docker ps` | los 7 contenedores `Up` y la API `healthy` |
| `fail2ban-client status sshd` | jail `sshd` activa |
| `getenforce` | `Enforcing` |
| `patronictl list` (B) | pg-b1 `Leader` y pg-b2 `Sync Standby` `streaming`, lag 0 |
| `patronictl list` (copia de A) | pg-a-copia `Standby Leader` `streaming` |

**Prueba de caída de B** (`bash patroni/prueba_caida.sh b`, desde la carpeta `db` de Ricardo):
failover en **21 s** (pg-b2 pasó a líder) y **cero pérdida**: la calificación de prueba siguió ahí.
En el punto 5 la escritura sin réplica se quedó esperando, como pide el modo estricto (CP). Se confirmó cuando
regresó la réplica (fila 303, "sin réplica"). El script se colgó en ese punto: `timeout 8` no terminó el
`docker compose exec` y tampoco respondió a Ctrl+C. Por eso el punto 6 se hizo a mano desde otra sesión
(`docker compose start pg-b1`). pg-b1 regresó como `Sync Standby` `streaming` con lag 0. El script no se cambió antes de
la defensa: el arreglo posible es `timeout -k 2 8`, que manda SIGKILL si el proceso ignora la señal normal.
La prueba de partición la corre Ricardo desde su Mac en el redespliegue.

## 5. Después (6 dic 2026, después de C)

| Área | Antes | Después |
|---|---|---|
| SSH (`sshd -T`) | `passwordauthentication yes`, `permitrootlogin prohibit-password`, `x11forwarding yes`, `maxauthtries 6`, `logingracetime 120`, `clientaliveinterval 0`, sin `allowusers` | `passwordauthentication no`, `permitrootlogin no`, `x11forwarding no`, `maxauthtries 3`, `logingracetime 30`, `clientaliveinterval 300` / `clientalivecountmax 2`, `allowusers ricardofigflo alexis` |
| IDS | fail2ban no instalado | `fail2ban-server` activo, jail `sshd` (ver `ids_fail2ban.md`) |
| Servicios corriendo | incluían avahi-daemon, bluetooth, cups, passim y postgresql | ya no están; se agregó fail2ban |
| Habilitados al arranque | avahi, bluetooth, postgresql, iscsi-onboot, iscsi-starter, qemu-guest-agent, vboxservice, vgauthd, vmtoolsd | quitados; se agregó fail2ban |
| Puertos fuera de Docker | 5353 (avahi), 5355 (LLMNR), 631 (cups, local), 5432 (PostgreSQL del sistema, local), **0.0.0.0:27500 (passim)** | solo quedan sshd 22 (firewalld solo lo deja entrar por `tailscale0`), DNS local de resolved, chrony local y tailscaled 41641 |
| Actualizaciones de seguridad | ~320 paquetes pendientes (openssh, openssl, sudo, pam, kernel) | `No security updates needed` |
| Kernel | 6.19.10 | 7.3.7 |
| Sin cambio (a propósito) | — | contenedores como root, puertos de Docker, zonas de firewalld, SELinux `Enforcing`, root bloqueado, `docker` solo con ricardofigflo |

Los puertos publicados por Docker (8000, 5434-5435, 7070, 8443, 8444) quedaron igual: son de Ricardo y ya estaban limitados a 127.0.0.1, a Tailscale o a la LAN para la API HTTPS (D19).

## 6. Riesgos que quedan
- **Contenedores como root:** se documenta y no se cambia. Los compose son de Ricardo (#84/#90), y cambiar el usuario de PostgreSQL/etcd puede romper los permisos de los volúmenes. Mitigación actual: SELinux enforcing, ningún contenedor privilegiado, puertos publicados solo en 127.0.0.1/Tailscale.
- **firewalld no filtra los puertos de Docker.** Por eso los puertos se publican solo en 127.0.0.1 o en la IP de Tailscale (decisión de Ricardo, D19).
- **FedoraWorkstation abre 1025-65535 en la LAN:** es lo que trae Fedora por defecto y no se tocó (regla de firewalld). Riesgo documentado en D19.
- **Sin actualizaciones automáticas:** queda como propuesta `dnf-automatic` solo de seguridad, con las mismas exclusiones. Hoy hay 618 actualizaciones que no son de seguridad y que no se instalaron.
- **Acceso temporal de Alexis:** después de las defensas se quitan `alexis` (`userdel -r`), el share de Tailscale y la regla de la ACL del puerto 22.
