import os
import tempfile
import unittest

from betterwifi import config, meeting, rating
from betterwifi.system import parse_loss
from tests.test_rules import CFG, Fake

GOOD = {"bajada": 90, "subida": 40, "latencia": 5}


class Call(Fake):
    """Red falsa con calidad y velocidad configurables."""
    def __init__(self, *a, quality=(0, 5), speeds=(90, 40), **k):
        super().__init__(*a, **k)
        self.q, self.s, self.tested, self.scans = quality, speeds, 0, []

    def quality(self): return self.q

    def speeds(self):
        self.tested += 1
        return self.s

    def signals(self, rescan=True):
        self.scans.append(rescan)
        return self.sig


class Meeting(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["XDG_STATE_HOME"] = os.environ["XDG_CONFIG_HOME"] = self.tmp.name
        self.state = config.load_state()

    def check(self, system):
        return meeting.check(CFG, self.state, system)

    def test_good_network(self):
        result = self.check(Call())
        self.assertEqual(result["nivel"], rating.BIEN)
        self.assertEqual(self.state["medidas"]["B"]["subida"], 40)

    def test_bad_network_suggests_but_never_switches(self):
        self.state["medidas"]["A"] = GOOD
        system = Call(speeds=(2, 0.5))
        result = self.check(system)
        self.assertEqual(result["nivel"], rating.MAL)
        self.assertIn("pasar a A", result["texto"])
        self.assertEqual(system.current, "B")

    def test_never_suggests_open_weak_or_unmeasured(self):
        self.assertNotIn("pasar a", self.check(Call(speeds=(2, 0.5)))["texto"])
        self.state["medidas"]["A"] = GOOD
        self.assertNotIn("pasar a", self.check(Call(speeds=(2, 0.5), open_={"A"}))["texto"])
        weak = Call(speeds=(2, 0.5), signals={"A": 30, "B": 60})
        self.assertNotIn("pasar a", self.check(weak)["texto"])

    def test_loss_lowers_a_fast_network(self):
        self.assertEqual(self.check(Call(quality=(20, 5)))["nivel"], rating.MAL)

    def test_no_internet_no_wifi_and_partial_data(self):
        self.assertIn("internet", self.check(Call(quality=(100, None), speeds=(None, None)))["titulo"])
        offline = Call()
        offline.current = None
        self.assertEqual(self.check(offline)["titulo"], "No hay wifi")
        self.assertIsNone(self.check(Call(speeds=(None, 40)))["nivel"])
        self.assertIsNone(self.check(Call(quality=(None, None)))["nivel"])

    def test_during_a_call_no_speed_test_nor_scan(self):
        self.state["medidas"].update(A=GOOD, B=GOOD)
        system = Call(mic=True, quality=(20, 5))
        self.check(system)
        self.assertEqual((system.tested, system.scans), (0, [False]))

    def test_unmeasured_network_failing_during_a_call(self):
        result = self.check(Call(mic=True, quality=(20, 5)))
        self.assertEqual(result["nivel"], rating.MAL)
        self.assertIsNone(self.check(Call(mic=True))["nivel"])

    def watch(self, system, qualities, start=0):
        watch, found = getattr(system, "watch", None) or meeting.Watch(system), []
        system.watch = watch
        for i, quality in enumerate(qualities):
            system.q = quality
            found.append(watch.step(start + i * meeting.EVERY))
        return found

    def test_warns_once_when_sustained(self):
        system = Call(mic=True)
        found = self.watch(system, [(0, 5), (20, 5), (30, 5), (10, 5), (10, 5)])
        self.assertEqual([bool(f) for f in found], [False, False, False, True, False])
        self.assertEqual(found[3], (20, 5))
        self.assertTrue(any(self.watch(system, [(20, 5)] * 4, start=2000)))

    def test_one_spike_does_not_warn(self):
        self.assertFalse(any(self.watch(Call(mic=True), [(0, 5), (30, 5), (0, 5), (0, 400)] * 3)))

    def test_ignores_blocked_ping_but_sees_total_loss(self):
        self.assertFalse(any(self.watch(Call(mic=True), [(100, None)] * 6)))
        found = self.watch(Call(mic=True), [(0, 5)] + [(100, None)] * 3)
        self.assertEqual(found[-1], (100, None))

    def test_silent_without_a_call(self):
        self.assertFalse(any(self.watch(Call(), [(50, 400)] * 6)))

    def test_warning_text_and_no_switch(self):
        self.state["medidas"]["A"] = GOOD
        system = Call(mic=True)
        meeting.warn(CFG, self.state, system, "B", 20, 200)
        self.assertIn("20%", system.notes[0][1])
        self.assertIn("pasar a A", system.notes[0][1])
        self.assertEqual((system.current, system.scans), ("B", [False]))

    def test_loss_formats(self):
        self.assertEqual(parse_loss("10 packets transmitted, 9 received, 10% packet loss"), 10)
        self.assertEqual(parse_loss("10 packets received, 0.0% packet loss"), 0)
        self.assertEqual(parse_loss("perdidos = 1\n    (10% perdidos),"), 10)
        self.assertIsNone(parse_loss(""))


if __name__ == "__main__":
    unittest.main()
