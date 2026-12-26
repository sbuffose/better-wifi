"""Linux con NetworkManager."""
import json
from pathlib import Path

from .system import Base, run

MAC = "802-11-wireless.cloned-mac-address"
AUTO = "connection.autoconnect"


def split_terse(line):
    """Separa una línea de `nmcli -t`, que escapa ':' y '\\'."""
    fields, current, chars = [], "", iter(line)
    for c in chars:
        if c == "\\":
            current += next(chars, "")
        elif c == ":":
            fields.append(current)
            current = ""
        else:
            current += c
    return fields + [current]


class LinuxSystem(Base):
    def interface(self):
        for line in run("nmcli", "-t", "-f", "DEVICE,TYPE", "device")[1].splitlines():
            device, kind = split_terse(line)[:2]
            if kind == "wifi":
                return device
        return None

    def active(self):
        """Nombre del perfil wifi conectado, o None."""
        iface = self.interface()
        if not iface:
            return None
        name = run("nmcli", "-g", "GENERAL.CONNECTION", "device", "show", iface)[1]
        return name.replace("\\:", ":") or None

    def get(self, name, setting):
        return run("nmcli", "-g", setting, "connection", "show", "id", name)[1].replace("\\:", ":")

    def set(self, name, setting, value):
        return run("nmcli", "connection", "modify", "id", name, setting, value)[0]

    def saved(self):
        """{nombre del perfil: SSID} de las redes wifi guardadas."""
        out = run("nmcli", "-t", "-f", "NAME,TYPE", "connection", "show")[1]
        names = [f[0] for f in map(split_terse, out.splitlines()) if f[-1] == "802-11-wireless"]
        return {n: self.get(n, "802-11-wireless.ssid") for n in names}

    def is_open(self, name):
        return self.get(name, "802-11-wireless-security.key-mgmt") in ("", "none", "owe")

    def signals(self, rescan=True):
        """{SSID: señal %} de lo visible."""
        out = run("nmcli", "-t", "-f", "SIGNAL,SSID", "device", "wifi", "list",
                  "--rescan", "yes" if rescan else "no")[1]
        result = {}
        for line in out.splitlines():
            signal, ssid = split_terse(line)[:2]
            result[ssid] = max(int(signal or 0), result.get(ssid, 0))
        return result

    def connect(self, name):
        return run("nmcli", "-w", "25", "connection", "up", "id", name)[0]

    def scan(self, rescan=True):
        """[(señal, ssid, seguridad)] de todo lo visible."""
        out = run("nmcli", "-t", "-f", "SIGNAL,SSID,SECURITY", "device", "wifi", "list",
                  "--rescan", "yes" if rescan else "no")[1]
        rows = (split_terse(line) for line in out.splitlines())
        return [(int(r[0] or 0), r[1], r[2]) for r in rows if len(r) >= 3]

    def country(self):
        """Código de país de la región del wifi ('AR'), o ''."""
        for line in run("iw", "reg", "get")[1].splitlines():
            if line.startswith("country "):
                return line[8:10]
        return ""

    def details(self):
        """{SSID: banda y canal} del punto de acceso con más señal."""
        out = run("nmcli", "-t", "-f", "SIGNAL,SSID,FREQ,CHAN", "device", "wifi", "list",
                  "--rescan", "no")[1]
        best = {}
        for row in (split_terse(line) for line in out.splitlines()):
            if len(row) >= 4 and int(row[0] or 0) >= best.get(row[1], (-1,))[0]:
                mhz = int(row[2].split()[0] or 0)
                band = "2.4 GHz" if mhz < 3000 else "5 GHz" if mhz < 5925 else "6 GHz"
                best[row[1]] = (int(row[0] or 0), f"{band} · canal {row[3]}")
        return {ssid: text for ssid, (_, text) in best.items()}

    def join(self, ssid, password=None):
        """Conecta a una red nueva. La clave va por la entrada estándar, no como argumento."""
        before = set(self.saved())
        if password is None:
            ok = run("nmcli", "-w", "30", "device", "wifi", "connect", ssid)[0]
        else:
            ok = run("nmcli", "--ask", "-w", "30", "device", "wifi", "connect", ssid,
                     stdin=password + "\n")[0]
        if not ok:
            # no dejar guardado un perfil con la clave equivocada
            for name in set(self.saved()) - before:
                run("nmcli", "connection", "delete", "id", name)
        return ok

    def portal(self):
        return run("nmcli", "-g", "connectivity", "general")[1] == "portal"

    def mic_in_use(self):
        ok, out = run("pactl", "-f", "json", "list", "source-outputs")
        if not ok:
            return False
        try:
            streams = json.loads(out)
        except ValueError:
            return False
        ignored = {"PulseAudio Volume Control", "org.PulseAudio.pavucontrol"}
        return any(not s.get("corked")
                   and s.get("properties", {}).get("application.name") not in ignored
                   and s.get("properties", {}).get("stream.monitor") != "true"
                   for s in streams)

    def firewall_on(self):
        try:
            return "ENABLED=yes" in Path("/etc/ufw/ufw.conf").read_text()
        except OSError:
            return None

    def notify(self, title, body):
        run("notify-send", "-a", "better-wifi", title, body)

    def byte_count(self):
        iface = self.interface()
        if not iface:
            return 0
        stats = Path("/sys/class/net", iface, "statistics")
        return sum(int((stats / f).read_text()) for f in ("rx_bytes", "tx_bytes"))

    def bind(self):
        return ["--interface", self.interface()]

    def ping_args(self):
        return ["-I", self.interface(), "-c", "10", "-i", "0.2", "-q"]

    def protect(self, name):
        previous = {AUTO: self.get(name, AUTO) or "yes", MAC: self.get(name, MAC)}
        done = []
        if self.set(name, AUTO, "no"):
            done.append("No se volverá a conectar sola")
        if self.set(name, MAC, "random"):
            done.append("Identificador aleatorio desde la próxima conexión")
        return (previous if done else {}), done

    def restore(self, name, previous):
        for setting, value in previous.items():
            self.set(name, setting, value)
