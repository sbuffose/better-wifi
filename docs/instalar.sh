#!/bin/bash
# Instala o actualiza better-wifi para el usuario actual (Linux y macOS). No usa sudo.
#   curl -fsSL https://sbuffose.github.io/better-wifi/instalar.sh | bash
#   curl -fsSL https://sbuffose.github.io/better-wifi/instalar.sh | bash -s quitar
set -euo pipefail

url=${BETTER_WIFI_URL:-https://github.com/sbuffose/better-wifi/archive/refs/heads/main.tar.gz}
base="$HOME/.local/share/better-wifi"
src="$base/src"

fail() { echo "better-wifi: $*" >&2; exit 1; }

# Cada sistema tiene su propio instalador dentro del código
install_app() {
  if [[ $(uname) == Darwin ]]; then ./packaging/mac.sh "$@"; else ./install.sh "$@"; fi
}

check_linux() {
  command -v nmcli >/dev/null || fail "necesita NetworkManager (no encontré nmcli)."
  command -v systemctl >/dev/null || fail "necesita systemd."
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null ||
    fail "necesita Python 3.11 o posterior."
}

# PySide6 del sistema si está; si no, uno propio que no toca el sistema
prepare_linux() {
  python3 -c 'import PySide6' 2>/dev/null && return
  [[ -x .venv/bin/python ]] && .venv/bin/python -c 'import PySide6' 2>/dev/null && return
  echo "Descargando PySide6 (varios cientos de MB, solo la primera vez)…"
  python3 -m venv .venv || fail "falta el módulo venv de Python (en Debian/Ubuntu: python3-venv)."
  .venv/bin/python -m pip install --quiet --disable-pip-version-check PySide6
}

main() {
  case $(uname) in
    Linux) [[ ${1:-} == quitar ]] || check_linux ;;
    Darwin) ;;
    *) fail "este instalador es para Linux y macOS." ;;
  esac

  if [[ ${1:-} == quitar ]]; then
    [[ -d $src ]] || fail "no está instalado con este instalador."
    cd "$src"
    install_app quitar
    cd "$HOME"
    rm -rf "$src"
    echo "Se quitó better-wifi. Tu configuración quedó guardada."
    return
  fi

  echo "Descargando better-wifi…"
  mkdir -p "$base"
  tmp=$(mktemp -d "$base/nuevo.XXXXXX")
  trap 'rm -rf "$tmp"' EXIT
  curl -fsSL "$url" -o "$tmp/codigo.tar.gz" || fail "no se pudo descargar."
  mkdir "$tmp/src"
  tar -xzf "$tmp/codigo.tar.gz" -C "$tmp/src" --strip-components 1
  [[ -f $tmp/src/install.sh ]] || fail "la descarga está incompleta."
  # al actualizar se conserva lo ya descargado
  for keep in .venv build; do
    if [[ -d $src/$keep ]]; then mv "$src/$keep" "$tmp/src/$keep"; fi
  done
  rm -rf "$src"
  mv "$tmp/src" "$src"
  cd "$src"
  if [[ $(uname) == Linux ]]; then prepare_linux; fi
  install_app
  echo "Si better-wifi ya estaba abierto, ciérralo y ábrelo de nuevo para usar esta versión."
}

# todo está en funciones: si la descarga del script se corta, no se ejecuta nada a medias
main "$@"
