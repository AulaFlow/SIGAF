# IDS del nodo B (Fedora): fail2ban

Issue: #98 · Responsable: Alexis · Revisor: Ricardo
Relacionado: `hardening.md` (#91, mismo nodo y mismas reglas de trabajo), `analisis_riesgos.md` (R-SSH, IV-d.6).

**Antes:** fail2ban no estaba instalado, así que nadie detectaba ni bloqueaba los intentos fallidos de SSH.
Se eligió fail2ban y no Suricata: el tráfico por la VPN va cifrado (Suricata vería poco), ya
estaba ensayado el 1 dic y el riesgo que se ataca es la fuerza bruta contra SSH (decisión de Alexis y Ricardo, 5 dic).

## Configuración
- Se instaló **solo `fail2ban-server`** (más `python3-systemd`) y no el metapaquete `fail2ban`. El metapaquete trae `fail2ban-firewalld`, que banea con rich rules en la zona **por defecto** de firewalld. Como el SSH entra por `tailscale0` (zona `sigaf-vpn`), esas reglas no aplicarían, y además tocarían firewalld.
- Jail `/etc/fail2ban/jail.d/sigaf.local`: `backend = systemd` (lee el journal de `sshd` y `sshd-session`), `maxretry = 3`, `findtime = 10m`, `bantime = 5m`, `port = ssh`, `banaction = nftables[type=multiport]`. Usa su propia tabla `inet f2b-table`, así que no hay que tocar firewalld ni hacer `--reload`.
- `ignoreip`: localhost y la Mac de Ricardo, que es quien administra el nodo. En el repo va un marcador; la IP real solo está en la Fedora.

Prueba de ataque (6 dic, 12:43, desde la laptop de Alexis, con un usuario que no existe):
```
$ for i in 1 2 3 4 5; do ssh -o PubkeyAuthentication=no -o ConnectTimeout=5 usuariofalso@<IP-fedora>; done
usuariofalso@<IP-fedora>: Permission denied (publickey,gssapi-keyex,gssapi-with-mic).   (x4)
Connection reset by <IP-fedora> port 22
```
Del lado de la Fedora (Ricardo):
```
$ sudo grep -E 'Found|Ban' /var/log/fail2ban.log
2026-12-06 12:43:46,637 fail2ban.filter  INFO    [sshd] Found <IP-laptop-alexis>
2026-12-06 12:43:46,887 fail2ban.filter  INFO    [sshd] Found <IP-laptop-alexis>
2026-12-06 12:43:47,221 fail2ban.filter  INFO    [sshd] Found <IP-laptop-alexis>
2026-12-06 12:43:47,536 fail2ban.filter  INFO    [sshd] Found <IP-laptop-alexis>
2026-12-06 12:43:47,537 fail2ban.actions NOTICE  [sshd] Ban <IP-laptop-alexis>
$ sudo fail2ban-client status sshd      # 12:50, ya pasado el bantime
Total failed: 4 · Total banned: 1 · Currently banned: 0
```
El ban llegó en el 4º intento y no en el 3º porque los intentos fueron casi en el mismo
segundo y fail2ban procesa el journal en lotes. A los 5 minutos se quitó solo.

## Cómo se revisa en la defensa
```
sudo fail2ban-client status sshd             # contadores y IPs baneadas
sudo nft list table inet f2b-table           # la regla de bloqueo (solo durante un ban)
sudo fail2ban-client set sshd unbanip <IP>   # desbanear a mano
```
