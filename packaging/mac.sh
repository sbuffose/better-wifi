#!/bin/bash
# Arma la app en esta Mac y la instala para el usuario actual. No usa sudo.
#   ./packaging/mac.sh          armar e instalar
#   ./packaging/mac.sh quitar   desinstalar (deja la configuración)
set -euo pipefail
cd "$(dirname "$0")/.."
app="$HOME/Applications/better-wifi.app"
agent="$HOME/Library/LaunchAgents/io.github.sbuffose.better-wifi.plist"

[[ $(uname) == Darwin ]] || { echo "Este script es para macOS. En Linux: ./install.sh"; exit 1; }

if [[ ${1:-} == quitar ]]; then
  pkill -f "$app/Contents/MacOS/better-wifi" || true
  rm -rf "$app" "$agent"
  echo "Listo, se quitó better-wifi."
  exit
fi

py=
for option in python3.13 python3.12 python3.14 python3.11 python3 \
              /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if "$option" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    py=$option
    break
  fi
done
[[ $py ]] || { echo "Falta Python 3.11 o posterior. Con Homebrew: brew install python@3.13"; exit 1; }

echo "1/4 Preparando (la primera vez descarga varios cientos de MB)…"
"$py" -m venv build/venv
build/venv/bin/python -m pip install --quiet --upgrade pip
build/venv/bin/python -m pip install --quiet . pyinstaller
echo "2/4 Probando…"
build/venv/bin/python -m unittest discover -s tests
echo "3/4 Armando la app…"
build/venv/bin/pyinstaller --noconfirm --log-level WARN \
  --distpath dist --workpath build/pyinstaller packaging/better-wifi.spec
echo "4/4 Instalando…"
pkill -f "$app/Contents/MacOS/better-wifi" || true
mkdir -p "$HOME/Applications"
rm -rf "$app"
ditto dist/better-wifi.app "$app"
open "$app"
echo "Listo. Acepta el permiso de ubicación: sin él, macOS no muestra los nombres de las redes."
