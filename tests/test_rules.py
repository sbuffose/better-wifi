import os
import sys
import tempfile
import time
import tomllib
import types
import unittest
from unittest import mock

from betterwifi import benchmark, cli, config, engine, nearby, public, rating, stability
from betterwifi import linux as system_module
from betterwifi.linux import split_terse


class Fake:
    def __init__(self, active="B", signals=None, open_=(), fail=(), mic=False, traffic=0):
        self.current, self.sig = active, signals or {"A": 80, "B": 60}
        self.open, self.fail, self.mic, self.traffic = set(open_), set(fail), mic, traffic
        self.props, self.notes = {}, []

    def active(self): return self.current
    def saved(self): return {n: n for n in self.sig}
    def signals(self, rescan=True): return self.sig
    def is_open(self, n): return n in self.open
    def mic_in_use(self): return self.mic
    def traffic_kb(self): return self.traffic
    def portal(self): return False
    def restore(self, n, previous):
        for key, value in previous.items():
            self.set(n, key, value)

    def protect(self, n):
        previous = {"auto": self.props.get((n, "auto"), "yes")}
        self.set(n, "auto", "no")
        return previous, ["No se volverá a conectar sola"]
    def firewall_on(self): return True
    def notify(self, *a): self.notes.append(a)
    def get(self, n, s): return n if s.endswith("ssid") else self.props.get((n, s), "")

    def set(self, n, s, v):
        self.props[(n, s)] = v
        return True

    def connect(self, n):
        if n in self.fail:
            return False
        self.current = n
        return True


CFG = dict(config.DEFAULTS, redes=[{"nombre": "A", "senal_minima": 55},
                                   {"nombre": "B", "senal_minima": 0}])
quiet = lambda *_: None


class Rules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["XDG_STATE_HOME"] = os.environ["XDG_CONFIG_HOME"] = self.tmp.name
        self.state = config.load_state()

    def tick(self, system):
        engine.tick(CFG, self.state, system, quiet)
        return system.current

    def test_goes_up_to_preferred(self):
        self.assertEqual(self.tick(Fake()), "A")

    def test_stays_when_preferred_is_weak(self):
        self.assertEqual(self.tick(Fake(signals={"A": 45, "B": 60})), "B")

    def test_goes_down_only_if_much_better(self):
        self.assertEqual(self.tick(Fake("A", {"A": 45, "B": 55})), "A")
        self.assertEqual(self.tick(Fake("A", {"A": 45, "B": 70})), "B")

    def test_meeting_and_traffic_block_switching(self):
        self.assertEqual(self.tick(Fake(mic=True)), "B")
        self.assertEqual(self.tick(Fake(traffic=500)), "B")

    def test_never_joins_open_network(self):
        self.assertEqual(self.tick(Fake(open_={"A"})), "B")

    def test_failure_returns_and_waits(self):
        system = Fake(fail={"A"})
        self.assertEqual(self.tick(system), "B")
        system.fail = set()
        self.assertEqual(self.tick(system), "B")

    def test_unmanaged_network_untouched(self):
        self.assertEqual(self.tick(Fake("Cafe")), "Cafe")

    def test_download_prefers_fastest_then_holds(self):
        self.state["medidas"] = {"A": {"bajada": 5}, "B": {"bajada": 90}}
        system = Fake("A")
        engine.set_mode(CFG, self.state, system, "descarga", quiet)
        self.assertEqual(system.current, "B")  # más rápida y con señal suficiente
        self.assertEqual(engine.ranking(CFG, self.state, "descarga")[0]["nombre"], "B")
        self.assertEqual(engine.current_mode(CFG, self.state, system), "descarga")

    def test_measure_reorders_and_reconnects(self):
        system = Fake("A")
        system.measure = lambda: (90, 40, 5) if system.current == "B" else (10, 3, 30)
        cfg = dict(CFG)
        engine.measure_all(cfg, self.state, system, quiet)
        self.assertEqual([r["nombre"] for r in config.load()["redes"]], ["B", "A"])
        self.assertEqual(system.current, "A")

    def test_plain_language_rating(self):
        good = {"bajada": 144, "subida": 60, "latencia": 3}
        bad = {"bajada": 1.1, "subida": 1, "latencia": 77}
        self.assertEqual(rating.overall(good, 70), rating.BIEN)
        self.assertEqual(rating.overall(good, 30), rating.JUSTO)
        self.assertEqual(rating.overall(bad, 70), rating.MAL)
        self.assertIsNone(rating.overall(None, 70))
        medidas = {"A": good, "B": bad}
        self.assertEqual(rating.recommend(CFG["redes"], medidas, {"A": 80, "B": 60}, {}), "A")
        self.assertEqual(rating.recommend(CFG["redes"], medidas, {"A": 30, "B": 60}, {}), "B")
        self.assertIn("veces", rating.explain("A", "B", medidas)[0])

    def test_nearby_order_and_new_place(self):
        scan = [(90, "Casa", "WPA2"), (40, "Bar", ""), (70, "Bar", ""), (99, "", "WPA2"),
                (95, "Oficina", "WPA2 802.1X")]
        found = nearby.networks(scan, set())
        self.assertEqual([n["ssid"] for n in found], ["Bar", "Casa", "Oficina"])
        self.assertEqual(found[0]["senal"], 70)
        self.assertTrue(nearby.is_new_place(found))
        self.assertFalse(nearby.is_new_place(nearby.networks(scan, {"Casa"})))

    def test_password_never_in_arguments_and_bad_profile_removed(self):
        calls, saved = [], [{}, {"Bar": "Bar"}]
        original = system_module.run
        self.addCleanup(setattr, system_module, "run", original)
        system_module.run = lambda *a, **k: (calls.append((a, k)) or (False, ""))
        real = system_module.LinuxSystem()
        real.saved = lambda: saved.pop(0)
        self.assertFalse(real.join("Bar", "s3creta"))
        self.assertNotIn("s3creta", " ".join(calls[0][0]))
        self.assertEqual(calls[0][1]["stdin"], "s3creta\n")
        self.assertIn("delete", calls[1][0])

    def test_does_not_leave_a_much_faster_network_for_signal(self):
        self.state["medidas"] = {"A": {"bajada": 127}, "B": {"bajada": 18}}
        self.assertEqual(self.tick(Fake("A", {"A": 45, "B": 80})), "A")
        self.assertEqual(self.tick(Fake("A", {"A": 20, "B": 80})), "B")

    def test_manual_choice_is_respected(self):
        self.state["fijada"] = {"nombre": "B", "hasta": time.time() + 60}
        self.assertEqual(self.tick(Fake("B")), "B")

    def test_signal_noise_does_not_flicker(self):
        signal = stability.Signal()
        for value in (52, 49, 51, 38, 50, 47):
            signal.add("A", value)
            self.assertFalse(signal.weak)
        for value in (30, 30, 30, 30):
            signal.add("A", value)
        self.assertTrue(signal.weak)
        signal.add("A", 90)
        self.assertTrue(signal.weak)

    def test_country_benchmark(self):
        self.assertEqual(benchmark.verdict(127, "AR")[1], 2)
        self.assertIn("Muy por debajo", benchmark.verdict(18, "AR")[0])
        self.assertIsNone(benchmark.verdict(127, "ZZ"))
        self.assertIsNone(benchmark.verdict(None, "AR"))

    def test_manual_mode_expires(self):
        self.state.update(modo="gaming", modo_hasta=time.time() - 1)
        self.assertEqual(engine.current_mode(CFG, self.state, Fake()), "normal")

    def test_public_network_protected_and_restored(self):
        system = Fake("Aero", open_={"Aero"})
        system.props[("Aero", "auto")] = "yes"
        self.assertTrue(public.check(CFG, self.state, system))
        self.assertEqual(system.props[("Aero", "auto")], "no")
        self.assertEqual(len(system.notes), 1)
        public.trust(self.state, system, "Aero")
        self.assertEqual(system.props[("Aero", "auto")], "yes")
        self.assertIsNone(public.check(CFG, self.state, system))

    def test_autostart_option_is_accepted(self):
        opened = []
        fake = types.SimpleNamespace(main=lambda: opened.append(True) or 0)
        with mock.patch.dict("sys.modules", {"betterwifi.ui": fake}), \
                mock.patch.object(sys.modules["betterwifi"], "ui", fake, create=True):
            self.assertEqual(cli.main(["interfaz", "--oculta"]), 0)
        self.assertTrue(opened)

    def test_config_round_trip_and_escaping(self):
        cfg = dict(config.DEFAULTS, redes=[{"nombre": 'Café "5G": \\x', "senal_minima": 50}])
        self.assertEqual(tomllib.loads(config.dumps(cfg)), cfg)
        self.assertEqual(split_terse(r"70:Red\:casa"), ["70", "Red:casa"])


if __name__ == "__main__":
    unittest.main()
