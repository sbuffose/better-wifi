"""Windows (experimental). Usa netsh; los perfiles se leen como XML, sin depender del idioma."""
import glob
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from .system import Base, run

NS = {"w": "http://www.microsoft.com/networking/WLAN/profile/v1"}


def netsh(*args):
    return run("netsh", "wlan", *args)


def parse_interfaces(out):
    """(perfil conectado o None, nombre de la interfaz)."""
    fields = dict(re.findall(r"^\s*([^:\n]+?)\s*:\s*(.*?)\s*$", out, re.M))
    iface = fields.get("Name") or fields.get("Nombre")
    profile = fields.get("Profile") or fields.get("Perfil")
    return (profile if fields.get("SSID") else None), iface


def parse_networks(out):
    """[(señal, ssid, seguridad)] de `show networks mode=bssid`."""
    result = []
    for block in re.split(r"^SSID \d+ *:", out, flags=re.M)[1:]:
        lines = block.splitlines()
        ssid = lines[0].strip()
        values = [line.split(":", 1)[1].strip() for line in lines[1:] if ":" in line]
        auth = values[1] if len(values) > 1 else ""  # 0 tipo, 1 autenticación
        signal = max((int(s) for s in re.findall(r"(\d+)\s*%", block)), default=0)
        if auth in ("Open", "Abierta", "Abierto"):
            security = ""
        elif "Enterprise" in auth or "Empresa" in auth:
            security = "802.1X"
        else:
            security = auth
        result.append((signal, ssid, security))
    return result


def parse_profile(xml):
    """(nombre, ssid, autenticación)."""
    root = ET.fromstring(xml)
    text = lambda path: root.findtext(path, "", NS)
    return (text("w:name"), text("w:SSIDConfig/w:SSID/w:name"),
            text("w:MSM/w:security/w:authEncryption/w:authentication"))


def profile_xml(ssid, password):
    name = escape(ssid)
    if password is None:
        auth = ("<authEncryption><authentication>open</authentication><encryption>none"
                "</encryption><useOneX>false</useOneX></authEncryption>")
    else:
        auth = ("<authEncryption><authentication>WPA2PSK</authentication><encryption>AES"
                "</encryption><useOneX>false</useOneX></authEncryption><sharedKey><keyType>"
                "passPhrase</keyType><protected>false</protected><keyMaterial>"
                f"{escape(password)}</keyMaterial></sharedKey>")
    return (f'<?xml version="1.0"?><WLANProfile xmlns="{NS["w"]}"><name>{name}</name>'
            f"<SSIDConfig><SSID><name>{name}</name></SSID></SSIDConfig>"
            "<connectionType>ESS</connectionType>"
            f"<connectionMode>{'manual' if password is None else 'auto'}</connectionMode>"
            f"<MSM><security>{auth}</security></MSM></WLANProfile>")


class WindowsSystem(Base):
    def __init__(self):
        self._profiles, self._read = {}, None

    def interface(self):
        return parse_interfaces(netsh("show", "interfaces")[1])[1]

    def active(self):
        return parse_interfaces(netsh("show", "interfaces")[1])[0]

    def profiles(self):
        """{nombre: (ssid, autenticación)}; se vuelve a leer si cambia la lista."""
        listing = netsh("show", "profiles")[1]
        if listing != self._read:
            with tempfile.TemporaryDirectory() as folder:
                netsh("export", "profile", f"folder={folder}")  # sin las claves
                found = {}
                for path in glob.glob(os.path.join(folder, "*.xml")):
                    with open(path, "rb") as handle:
                        name, ssid, auth = parse_profile(handle.read())
                    found[name] = (ssid, auth)
            self._profiles, self._read = found, listing
        return self._profiles

    def saved(self):
        return {name: ssid for name, (ssid, _) in self.profiles().items()}

    def is_open(self, name):
        return self.profiles().get(name, ("", ""))[1].lower() in ("", "open", "owe")

    def scan(self, rescan=True):
        return parse_networks(netsh("show", "networks", "mode=bssid")[1])

    def signals(self, rescan=True):
        result = {}
        for signal, ssid, _ in self.scan():
            result[ssid] = max(signal, result.get(ssid, 0))
        return result

    def connect(self, name):
        ok = netsh("connect", f"name={name}")[0]
        return ok and self._wait(name)

    def _wait(self, name, tries=20):
        import time
        for _ in range(tries):
            if self.active() == name:
                return True
            time.sleep(1)
        return False

    def join(self, ssid, password=None):
        existed = ssid in self.saved()
        with tempfile.TemporaryDirectory() as folder:  # la clave vive solo un instante
            path = os.path.join(folder, "profile.xml")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(profile_xml(ssid, password))
            added = netsh("add", "profile", f"filename={path}", "user=current")[0]
        ok = added and self.connect(ssid)
        if not ok and not existed:
            netsh("delete", "profile", f"name={ssid}")
        return ok

    def protect(self, name):
        if netsh("set", "profileparameter", f"name={name}", "connectionmode=manual")[0]:
            return {"connectionmode": "auto"}, ["No se volverá a conectar sola"]
        return {}, []

    def restore(self, name, previous):
        if "connectionmode" in previous:
            netsh("set", "profileparameter", f"name={name}",
                  f"connectionmode={previous['connectionmode']}")

    def firewall_on(self):
        import winreg
        path = (r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters"
                r"\FirewallPolicy\PublicProfile")
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                return bool(winreg.QueryValueEx(key, "EnableFirewall")[0])
        except OSError:
            return None

    def mic_in_use(self):
        """Windows anota quién usa el micrófono; fin en 0 = sigue en uso."""
        import winreg
        root = (r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager"
                r"\ConsentStore\microphone")

        def in_use(path):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                    try:
                        if winreg.QueryValueEx(key, "LastUsedTimeStop")[0] == 0:
                            return True
                    except OSError:
                        pass
                    count = winreg.QueryInfoKey(key)[0]
                    return any(in_use(f"{path}\\{winreg.EnumKey(key, i)}") for i in range(count))
            except OSError:
                return False

        return in_use(root)

    def country(self):
        import locale
        name = locale.getdefaultlocale()[0] or ""
        return name.split("_")[-1] if "_" in name else ""

    def byte_count(self):
        for line in run("netstat", "-e")[1].splitlines():
            numbers = [int(n) for n in line.split() if n.isdigit()]
            if len(numbers) == 2:
                return sum(numbers)
        return 0

    def ping_args(self):
        return ["-n", "10"]
