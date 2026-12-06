#!/usr/bin/env bash
# Foto del estado de seguridad del nodo B (Fedora) para el hardening (#91).
# SOLO LECTURA: no cambia nada. Se corre igual antes y después para comparar.
# Uso (en la Fedora):  sudo bash foto_estado.sh antes | tee antes.txt
# Las IPs de Tailscale y de la LAN se tapan porque el repo es público.
set -u
etiqueta="${1:-sin-etiqueta}"

if [ "$(id -u)" -ne 0 ]; then
  echo "Córrelo con sudo (algunas lecturas lo piden)." >&2
  exit 1
fi

tapar_ips() {
  sed -E \
    -e 's/\b100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]{1,3}\.[0-9]{1,3}\b/<IP-tailscale>/g' \
    -e 's/\b192\.168\.[0-9]{1,3}\.[0-9]{1,3}\b/<IP-LAN>/g' \
    -e 's/\b10\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\b/<IP-LAN>/g' \
    -e 's/\b172\.(1[6-9]|2[0-9]|3[01])\.[0-9]{1,3}\.[0-9]{1,3}\b/<IP-docker>/g' \
    -e 's/fd7a:115c:a1e0:[0-9a-fA-F:]+/<IPv6-tailscale>/g'
}

seccion() { printf '\n===== %s =====\n' "$1"; }

{
echo "Foto de estado: ${etiqueta}"
echo "Fecha: $(date '+%Y-%m-%d %H:%M:%S %Z')"
seccion "Sistema"
grep -E '^(PRETTY_NAME)=' /etc/os-release
echo "Kernel: $(uname -r)"
echo "SELinux: $(getenforce 2>/dev/null || echo 'no disponible')"

seccion "1. Usuarios con shell de login (UID >= 1000) y root"
awk -F: '($3 >= 1000 && $7 !~ /(nologin|false)$/) || $1 == "root" {print $1, "uid=" $3, "shell=" $7}' /etc/passwd
seccion "1. Grupos con privilegios"
getent group wheel || true
getent group docker || true
seccion "1. Cuentas sin contraseña (debe salir vacío)"
awk -F: '$2 == "" {print $1}' /etc/shadow
seccion "1. Estado de la contraseña de root"
passwd -S root 2>/dev/null || true

seccion "2. SSH: configuración efectiva (sshd -T)"
sshd -T 2>/dev/null | grep -Ei '^(passwordauthentication|permitrootlogin|pubkeyauthentication|kbdinteractiveauthentication|permitemptypasswords|maxauthtries|logingracetime|allowusers|allowgroups|x11forwarding|clientaliveinterval|clientalivecountmax) ' | sort
seccion "2. SSH: archivos en sshd_config.d"
ls -l /etc/ssh/sshd_config.d/ 2>/dev/null

seccion "3. Servicios corriendo"
systemctl list-units --type=service --state=running --no-pager --no-legend | awk '{print $1}'
seccion "3. Servicios habilitados al arranque"
systemctl list-unit-files --type=service --state=enabled --no-pager --no-legend | awk '{print $1}'

seccion "4. Puertos escuchando (ss -tulpn)"
ss -tulpn | awk 'NR==1 || /LISTEN|UNCONN/ {print $1, $5, $7}' | column -t
seccion "4. firewalld: zonas activas (solo lectura)"
firewall-cmd --get-active-zones 2>/dev/null || echo "firewalld no responde"
seccion "4. firewalld: zona sigaf-vpn (solo lectura)"
firewall-cmd --zone=sigaf-vpn --list-all 2>/dev/null || true
seccion "4. firewalld: zona por defecto (solo lectura)"
firewall-cmd --list-all 2>/dev/null || true

seccion "5. Actualizaciones de seguridad pendientes"
dnf -q check-upgrade --security 2>/dev/null
echo "(código de dnf: $?  ->  100 = hay pendientes, 0 = al día)"
seccion "5. Paquetes excluidos del upgrade (Docker, containerd, Tailscale)"
rpm -qa | grep -Ei '^(docker|moby|containerd|tailscale)' | sort
seccion "5. Actualizaciones automáticas"
systemctl is-enabled dnf-automatic.timer dnf5-automatic.timer 2>/dev/null || true

seccion "6. Contenedores: puertos publicados"
docker ps --format '{{.Names}}\t{{.Ports}}' 2>/dev/null | sort
seccion "6. Contenedores: usuario, privilegios y capacidades"
for c in $(docker ps --format '{{.Names}}' 2>/dev/null | sort); do
  docker inspect --format '{{.Name}} user={{if .Config.User}}{{.Config.User}}{{else}}root(por defecto){{end}} privileged={{.HostConfig.Privileged}} readonly_fs={{.HostConfig.ReadonlyRootfs}} cap_add={{.HostConfig.CapAdd}} network={{.HostConfig.NetworkMode}}' "$c"
done

seccion "7. IDS: fail2ban"
rpm -q fail2ban fail2ban-server 2>/dev/null || true
echo "Servicio: $(systemctl is-active fail2ban 2>/dev/null)"
fail2ban-client status 2>/dev/null || true

seccion "8. Últimos accesos (10)"
last -n 10 -w 2>/dev/null | head -n 10
} | tapar_ips
