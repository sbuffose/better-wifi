"""Lo que es igual en todos los sistemas, y la elección del backend."""
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"


def run(*args, timeout=40, stdin=None):
    extra = {"encoding": "oem", "creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=stdin,
                           errors="replace", env=dict(os.environ, LC_ALL="C.UTF-8"), **extra)
    except (OSError, subprocess.TimeoutExpired):
        return False, ""
    return p.returncode == 0, p.stdout.strip()


def instance_name():
    """Nombre único por usuario para no abrir la app dos veces. Windows no tiene getuid."""
    user = os.getuid() if hasattr(os, "getuid") else getpass.getuser()
    return f"better-wifi-{user}"


class Base:
    """Interfaz que usan las reglas y la app. Cada sistema completa lo que puede."""

    def country(self):
        return ""

    def details(self):
        return {}

    def firewall_on(self):
        return None

    def mic_in_use(self):
        return False

    def protect(self, name):
        """(valores previos, frases de lo hecho) al proteger una red pública."""
        return {}, []

    def restore(self, name, previous):
        pass

    def portal(self):
        """True si una página de acceso intercepta la conexión."""
        try:
            with urllib.request.urlopen("http://www.msftconnecttest.com/connecttest.txt",
                                        timeout=5) as reply:
                return reply.read(64) != b"Microsoft Connect Test"
        except OSError:
            return False

    def byte_count(self):
        return 0

    def traffic_kb(self, seconds=3):
        before = self.byte_count()
        time.sleep(seconds)
        return max(0, self.byte_count() - before) / seconds / 1000

    def notify(self, title, body):
        pass

    def vpn_status(self):
        """'conectada', 'desconectada', 'sin-registro' o 'no-instalada'."""
        if not shutil.which("warp-cli"):
            return "no-instalada"
        out = run("warp-cli", "status")[1]
        if "Registration Missing" in out:
            return "sin-registro"
        return "conectada" if "Connected" in out else "desconectada"

    def vpn_register(self):
        # Solo llamar después de que la persona acepte los términos de Cloudflare
        return run("warp-cli", "--accept-tos", "registration", "new")[0]

    def vpn_set(self, on):
        return run("warp-cli", "connect" if on else "disconnect")[0]

    def bind(self):
        """Argumentos para que ping y curl salgan por el wifi."""
        return []

    def ping(self):
        ok, out = run("ping", *self.ping_args(), "1.1.1.1")
        return parse_ping(out)

    def quality(self):
        """(pérdida %, latencia ms) de este momento; None en lo que no se pudo."""
        ok, out = run("ping", *self.ping_args(), "1.1.1.1")
        return parse_loss(out), parse_ping(out)

    def measure(self):
        """(bajada Mbit/s, subida Mbit/s, latencia ms); None en lo que no se pudo."""
        latency = self.ping()
        return (*self.speeds(), latency)

    def speeds(self):
        """(bajada, subida) en Mbit/s. Transfiere unos 7 MB."""
        def curl(*args):
            ok, out = run("curl", *self.bind(), "-s", "-o", os.devnull, "-m", "15", *args)
            code, speed = (out.split() + ["", "0"])[:2]
            return round(float(speed.replace(",", ".")) * 8 / 1e6, 1) if code == "200" else None

        down = curl("-w", "%{http_code} %{speed_download}",
                    "https://speed.cloudflare.com/__down?bytes=5000000")
        payload = tempfile.NamedTemporaryFile(delete=False)
        with payload:
            payload.write(bytes(2_000_000))
        up = curl("-w", "%{http_code} %{speed_upload}", "--data-binary", f"@{payload.name}",
                  "https://speed.cloudflare.com/__up")
        os.unlink(payload.name)
        return down, up


def parse_ping(out):
    """Promedio en ms de la salida de ping, en cualquier idioma."""
    summary = re.search(r"= *[\d.]+/([\d.]+)/", out)  # Linux y macOS
    if summary:
        return float(summary.group(1))
    times = [float(t) for t in re.findall(r"(?:time|tiempo)[=<] ?(\d+) ?ms", out, re.I)]  # Windows
    return round(sum(times[:10]) / len(times[:10]), 1) if times else None


def parse_loss(out):
    """Porcentaje perdido de la salida de ping, en cualquier idioma."""
    found = re.search(r"(\d+(?:[.,]\d+)?) ?%", out)
    return float(found.group(1).replace(",", ".")) if found else None


def System():
    if WINDOWS:
        from .windows import WindowsSystem as backend
    elif MAC:
        from .macos import MacSystem as backend
    else:
        from .linux import LinuxSystem as backend
    return backend()
