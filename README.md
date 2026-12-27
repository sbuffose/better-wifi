<p align="center">
  <img src="docs/portada.png" alt="betterwifi: tu mejor red, sin pensarlo" width="100%">
</p>

<p align="center">
  <b>Elige la mejor de tus redes wifi, te explica tu conexión en palabras simples<br>
  y te protege en redes públicas.</b><br>
  <i>Picks your best Wi-Fi network and explains it in plain words. Spanish interface for now.</i>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/licencia-MIT-0a0a0a" alt="Licencia MIT">
  <img src="https://img.shields.io/badge/Linux-probado-0a7d3f" alt="Linux: probado">
  <img src="https://img.shields.io/badge/macOS%20%7C%20Windows-experimental-b45309" alt="macOS y Windows: experimental">
</p>

<p align="center">
  <img src="docs/principal.png" alt="Pantalla principal: estado, otras redes y modos" width="80%">
</p>

| 🙂 Sin tecnicismos | 🔀 Automático | 🛡️ Redes públicas |
|---|---|---|
| Videollamadas, películas, juegos y descargas: "Muy bien", "Justo" o "Mal" | Cambia de red cuando conviene, sin cortar descargas ni reuniones | Avisa y evita que se vuelvan a conectar solas (en Linux y Windows) |

<details>
<summary><b>Ver los detalles avanzados</b></summary>
<p align="center">
  <img src="docs/detalles.png" alt="Comparación de redes con bajada, subida y demora" width="80%">
</p>
</details>

<sub>Las capturas usan redes de ejemplo.</sub>

## Estado

| Sistema | Estado |
|---|---|
| Linux (NetworkManager) | Probado en un equipo (Arch con Hyprland) |
| Windows 10/11 | **Experimental: sin probar con wifi real** |
| macOS | **Experimental: sin probar con wifi real** |

## Instalar

**Linux y macOS**, en la Terminal (el mismo comando actualiza):

    curl -fsSL https://sbuffose.github.io/better-wifi/instalar.sh | bash

No usa sudo y necesita Python 3.11 o posterior. Para quitarla, agrega `-s quitar` al final.
[Ver el script](docs/instalar.sh). En macOS es experimental: arma la app en tu Mac.

**Linux, desde el código**

    sudo pacman -S pyside6     # o el PySide6 de tu distribución
    git clone https://github.com/sbuffose/better-wifi && cd better-wifi
    ./install.sh               # ./install.sh quitar para desinstalar

**macOS, desde el código (experimental)**, con Python 3.11 o posterior (`brew install python@3.13`):

    git clone https://github.com/sbuffose/better-wifi && cd better-wifi
    ./packaging/mac.sh         # ./packaging/mac.sh quitar para desinstalar

Pide permiso de ubicación para ver los nombres de las redes. Empieza sin cambiar de red sola; se
activa en Detalles avanzados → Ajustes.

**Windows (experimental):** todavía no hay descarga. Se puede probar desde el código con
Python 3.11 o posterior:

    git clone https://github.com/sbuffose/better-wifi && cd better-wifi
    pip install .
    better-wifi interfaz

En Windows 11 puede hacer falta activar la ubicación.

## Qué hace

- Pasa a una red preferida cuando conviene (cada 5 minutos, sin cortar descargas en curso).
- Antes de una reunión: al elegir el modo Reunión (o con `better-wifi reunion`) prueba si la red
  alcanza para video en HD y, si no, sugiere otra de tus redes.
- Durante la llamada: con la app abierta, avisa si la red falla cerca de un minuto. No cambia sola.
- Modos: Automático, Reunión (no cambia de red), Juegos (menor demora) y Descargar (más velocidad).
- Compara tus redes y tu país (mediana de Speedtest/Ookla, marzo de 2026, vía Wikipedia).
- En redes abiertas o con portal: aviso, sin reconexión automática y VPN (Cloudflare WARP, si
  está instalada). Nunca se conecta sola a una red abierta.

## Consumo

Medido en un equipo con Linux, 76 minutos casi siempre en segundo plano (diciembre de 2026):

| CPU | Memoria | Disco |
|---|---|---|
| 0,7% de un núcleo | unos 75 MB | unos 690 MB, casi todo PySide6 |

## Limitaciones en Windows y macOS

- macOS no desactiva la reconexión ni cambia el identificador al entrar en una red pública, y
  conectarse a una red conocida puede pedir la clave del llavero.
- Windows no usa un identificador (MAC) aleatorio, y conectarse a una red nueva asume WPA2.

## Privacidad

Las pruebas de velocidad y la VPN usan servicios de Cloudflare; la demora se mide contra 1.1.1.1
y el portal de acceso contra msftconnecttest.com. No se envían nombres de redes ni datos
personales. Las claves no se guardan en la app: quedan en el sistema.

## Desarrollo

    python3 -m unittest discover -s tests

Configuración: `config.toml` en `~/.config/better-wifi`, `%APPDATA%\better-wifi` o
`~/Library/Application Support/better-wifi`. Claves en `betterwifi/config.py`.

Íconos de [Phosphor](https://phosphoricons.com) (MIT). Licencia MIT.
