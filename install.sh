#!/bin/bash
# Instala para el usuario actual. No usa sudo. Desinstalar: ./install.sh quitar
set -e
here=$(cd "$(dirname "$0")" && pwd)
units=~/.config/systemd/user
app=~/.local/share/applications/better-wifi.desktop
autostart=~/.config/autostart/better-wifi.desktop
bin=~/.local/bin/better-wifi

if [[ $1 == quitar ]]; then
  systemctl --user disable --now better-wifi.timer || true
  rm -f "$units"/better-wifi.{service,timer} "$app" "$autostart" "$bin"
  systemctl --user daemon-reload
  exit
fi

py=python3
[[ -x $here/.venv/bin/python ]] && py=$here/.venv/bin/python
"$py" -c 'import PySide6' 2>/dev/null || { echo "Falta PySide6: sudo pacman -S pyside6"; exit 1; }

mkdir -p "$units" ~/.local/bin "$(dirname "$app")" "$(dirname "$autostart")"
printf '#!/bin/sh\nPYTHONPATH="%s" exec "%s" -m betterwifi "$@"\n' "$here" "$py" > "$bin"
chmod +x "$bin"
printf '[Unit]\nDescription=better-wifi: aplicar reglas\n[Service]\nType=oneshot\nExecStart=%s tick\n' "$bin" > "$units/better-wifi.service"
printf '[Unit]\nDescription=better-wifi cada 5 minutos\n[Timer]\nOnStartupSec=1min\nOnUnitActiveSec=5min\n[Install]\nWantedBy=timers.target\n' > "$units/better-wifi.timer"
printf '[Desktop Entry]\nType=Application\nName=better-wifi\nIcon=network-wireless\nExec=%s interfaz\nCategories=Network;\n' "$bin" > "$app"
sed 's/interfaz$/interfaz --oculta/' "$app" > "$autostart"

[[ -e ~/.config/better-wifi/config.toml ]] || "$bin" configurar
# reemplaza al prototipo, si está
systemctl --user disable --now wifi-mejor.timer 2>/dev/null || true
systemctl --user daemon-reload
systemctl --user enable --now better-wifi.timer
echo "Listo. Abre 'better-wifi' desde el lanzador de aplicaciones."
