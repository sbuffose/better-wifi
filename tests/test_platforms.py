"""Lectura de salidas de Windows y macOS con ejemplos; no reemplaza probar en esos sistemas."""
import types
import unittest
from unittest import mock

from betterwifi import macos, system, windows
from betterwifi.system import parse_ping


class Platforms(unittest.TestCase):
    def test_windows_networks_any_language(self):
        out = ("Interface name : Wi-Fi\n\nSSID 1 : Casa\n    Tipo de red : Infraestructura\n"
               "    Autenticación : WPA2-Personal\n    Cifrado : CCMP\n    BSSID 1 : aa:bb\n"
               "         Señal : 80%\n\nSSID 2 : Bar\n    Network type : Infrastructure\n"
               "    Authentication : Open\n    Encryption : None\n    BSSID 1 : cc:dd\n"
               "         Signal : 40%\n")
        self.assertEqual(windows.parse_networks(out),
                         [(80, "Casa", "WPA2-Personal"), (40, "Bar", "")])

    def test_windows_interface(self):
        out = "    Name : Wi-Fi\n    State : connected\n    SSID : Casa\n    Profile : Casa 1\n"
        self.assertEqual(windows.parse_interfaces(out), ("Casa 1", "Wi-Fi"))
        self.assertEqual(windows.parse_interfaces("    Name : Wi-Fi\n")[0], None)

    def test_windows_profile_round_trip_escapes(self):
        name, ssid, auth = windows.parse_profile(windows.profile_xml('A & <B>', "x<y&z"))
        self.assertEqual((name, ssid, auth), ("A & <B>", "A & <B>", "WPA2PSK"))

    def test_mac_parsers(self):
        self.assertEqual(macos.parse_hardware_ports("Hardware Port: Wi-Fi\nDevice: en1\n"), "en1")
        self.assertEqual(macos.parse_preferred("Preferred networks on en0:\n\tCasa\n"), ["Casa"])
        self.assertEqual(macos.percent(-60), 80)

    def test_instance_name_without_getuid(self):
        with mock.patch.object(system, "os", types.SimpleNamespace()), \
                mock.patch.object(system.getpass, "getuser", return_value="ana"):
            self.assertEqual(system.instance_name(), "better-wifi-ana")

    def test_ping_formats(self):
        self.assertEqual(parse_ping("rtt min/avg/max/mdev = 1.0/3.5/9.0/1.0 ms"), 3.5)
        windows_out = "Reply: time=10ms TTL=5\nRespuesta: tiempo<20ms\n Minimum = 10ms, Maximum = 20ms"
        self.assertEqual(parse_ping(windows_out), 15)
        self.assertIsNone(parse_ping("sin respuesta"))


if __name__ == "__main__":
    unittest.main()
