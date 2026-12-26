# better-wifi

Elige entre tus redes wifi guardadas la que más conviene, explica cómo está tu conexión en
palabras simples y protege en redes públicas.

*Picks the best of your saved Wi-Fi networks, explains your connection in plain words and
hardens public networks. The interface is currently in Spanish only.*

## Estado

| Sistema | Estado |
|---|---|
| Linux (NetworkManager) | Probado en un equipo (Arch con Hyprland) |
| Windows 10/11 | **Experimental: sin probar con wifi real** |
| macOS | **Experimental: sin probar con wifi real** |

## Instalar

**Linux**

    sudo pacman -S pyside6     # o el PySide6 de tu distribución
    git clone https://github.com/sbuffose/better-wifi && cd better-wifi
    ./install.sh               # ./install.sh quitar para desinstalar

**Windows y macOS:** todavía no hay aplicaciones para descargar. Se puede probar desde el
código con Python 3.11 o posterior:

    git clone https://github.com/sbuffose/better-wifi && cd better-wifi
    pip install .
    better-wifi interfaz

En macOS los nombres de las redes requieren permiso de ubicación, que al ejecutar desde el
código puede no concederse. En Windows 11 puede hacer falta activar la ubicación.

## Qué hace

- Pasa a una red preferida cuando conviene (cada 5 minutos, sin cortar descargas en curso).
- Modos: Automático, Reunión (no cambia de red), Juegos (menor demora) y Descargar (más velocidad).
- Compara tus redes y tu país (mediana de Speedtest/Ookla, marzo de 2026, vía Wikipedia).
- En redes abiertas o con portal: aviso, sin reconexión automática y VPN (Cloudflare WARP, si
  está instalada). Nunca se conecta sola a una red abierta.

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
