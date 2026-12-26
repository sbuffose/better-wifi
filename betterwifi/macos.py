"""macOS (experimental). CoreWLAN para escanear y conectar; networksetup para lo demás."""
import ctypes
import ctypes.util
import re
import struct

from .system import Base, run

try:
    import CoreLocation
    import CoreWLAN
except ImportError:  # sin pyobjc
    CoreLocation = CoreWLAN = None


def parse_hardware_ports(out):
    """Nombre del dispositivo wifi (en0, en1…)."""
    match = re.search(r"Hardware Port: (?:Wi-Fi|AirPort)\nDevice: (\w+)", out)
    return match.group(1) if match else "en0"


def parse_preferred(out):
    return [line.strip() for line in out.splitlines()[1:] if line.strip()]


def percent(rssi):
    return max(0, min(100, 2 * (rssi + 100)))


class MacSystem(Base):
    def __init__(self):
        self.device = parse_hardware_ports(run("networksetup", "-listallhardwareports")[1])
        self.found = {}
        self.location = None
        if CoreLocation:  # sin permiso de ubicación macOS oculta los nombres de las redes
            self.location = CoreLocation.CLLocationManager.alloc().init()
            self.location.requestWhenInUseAuthorization()

    def _wifi(self):
        return CoreWLAN.CWWiFiClient.sharedWiFiClient().interface() if CoreWLAN else None

    def interface(self):
        return self.device

    def active(self):
        wifi = self._wifi()
        return (wifi.ssid() if wifi else None) or None

    def saved(self):
        out = run("networksetup", "-listpreferredwirelessnetworks", self.device)[1]
        return {ssid: ssid for ssid in parse_preferred(out)}

    def _networks(self, rescan):
        wifi = self._wifi()
        if wifi and (rescan or not self.found):
            networks = wifi.scanForNetworksWithName_error_(None, None)[0] or []
            found = {}
            for net in networks:
                ssid = net.ssid()
                if ssid and (ssid not in found or net.rssiValue() > found[ssid].rssiValue()):
                    found[ssid] = net
            self.found = found
        return self.found

    def _security(self, net):
        if net.supportsSecurity_(CoreWLAN.kCWSecurityNone):
            return ""
        if net.supportsSecurity_(CoreWLAN.kCWSecurityWPA2Enterprise):
            return "802.1X"
        return "WPA"

    def scan(self, rescan=True):
        return [(percent(net.rssiValue()), ssid, self._security(net))
                for ssid, net in self._networks(rescan).items()]

    def signals(self, rescan=True):
        result = {ssid: signal for signal, ssid, _ in self.scan(rescan)}
        wifi = self._wifi()
        if wifi and wifi.ssid():
            result[wifi.ssid()] = percent(wifi.rssiValue())
        return result

    def is_open(self, name):
        net = self._networks(False).get(name)
        return bool(net) and self._security(net) == ""

    def join(self, ssid, password=None):
        wifi, net = self._wifi(), self._networks(True).get(ssid)
        if not (wifi and net):
            return False
        return bool(wifi.associateToNetwork_password_error_(net, password, None)[0])

    def connect(self, name):
        # para redes conocidas macOS debería sacar la clave del llavero
        return self.join(name)

    def mic_in_use(self):
        try:
            audio = ctypes.CDLL(ctypes.util.find_library("CoreAudio"))
            code = lambda text: struct.unpack(">I", text.encode())[0]

            def read(obj, selector):
                address = (ctypes.c_uint32 * 3)(code(selector), code("glob"), 0)
                value, size = ctypes.c_uint32(0), ctypes.c_uint32(4)
                status = audio.AudioObjectGetPropertyData(
                    obj, address, 0, None, ctypes.byref(size), ctypes.byref(value))
                return value.value if status == 0 else 0

            device = read(1, "dIn ")
            return bool(device) and bool(read(device, "gone"))
        except OSError:
            return False

    def firewall_on(self):
        ok, out = run("/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate")
        return ("enabled" in out.lower()) if ok else None

    def country(self):
        wifi = self._wifi()
        return (wifi.countryCode() if wifi else "") or ""

    def byte_count(self):
        for line in run("netstat", "-ibn", "-I", self.device)[1].splitlines()[1:]:
            fields = line.split()
            if len(fields) >= 10 and fields[2].startswith("<Link"):
                return int(fields[-5]) + int(fields[-2])
        return 0

    def bind(self):
        return ["--interface", self.device]

    def ping_args(self):
        return ["-c", "10", "-i", "0.2", "-q"]

    def notify(self, title, body):
        # los textos van como argumentos: un nombre de red no puede inyectar AppleScript
        run("osascript", "-e", "on run argv", "-e",
            "display notification (item 2 of argv) with title (item 1 of argv)",
            "-e", "end run", title, body)
