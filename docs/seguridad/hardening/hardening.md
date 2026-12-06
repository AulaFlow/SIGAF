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
sudo bash foto_estado.sh despues | tee despues.txt   # después de C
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
Se dejaron como estaban: passim (0.0.0.0:27500), porque Ricardo pidió no tocarlo todavía, y bluetooth, que queda pendiente de su respuesta.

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
⏳ Pendiente (con aviso a Ricardo, porque incluye kernel y requiere reinicio):
`dnf updateinfo list --security` y luego
`sudo dnf upgrade --security --exclude='docker*' --exclude='containerd*' --exclude='tailscale*'`.
Docker y Tailscale se excluyen porque el despliegue depende de esas versiones. Al volver:
`patronictl list`, revisar que las copias sigan en streaming, `prueba_caida b` y la prueba de partición.

## 5. Después
⏳ Se llena con `foto_estado.sh despues` cuando termine C.

## 6. Riesgos que quedan
- **Contenedores como root:** se documenta y no se cambia. Los compose son de Ricardo (#84/#90), y cambiar el usuario de PostgreSQL/etcd puede romper los permisos de los volúmenes. Mitigación actual: SELinux enforcing, ningún contenedor privilegiado, puertos publicados solo en 127.0.0.1/Tailscale.
- **firewalld no filtra los puertos de Docker.** Por eso los puertos se publican solo en 127.0.0.1 o en la IP de Tailscale (decisión de Ricardo, D19).
- **FedoraWorkstation abre 1025-65535 en la LAN:** es lo que trae Fedora por defecto y no se tocó (regla de firewalld). Riesgo documentado en D19.
- **passim (27500):** Ricardo lo está revisando.
- **Sin actualizaciones automáticas:** queda como propuesta `dnf-automatic` solo de seguridad, con las mismas exclusiones.
