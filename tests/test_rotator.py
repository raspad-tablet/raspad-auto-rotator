"""Tests of the parts that need neither the sensor nor a display.

    python3 -m unittest discover -s tests -v
"""
import importlib.machinery
import importlib.util
import math
import os
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "raspad-auto-rotator")
loader = importlib.machinery.SourceFileLoader("rotator", SCRIPT)
spec = importlib.util.spec_from_loader("rotator", loader)
rotator = importlib.util.module_from_spec(spec)
loader.exec_module(rotator)

G = 16384  # 1 g at the +-2 g range


def reading(angle_deg, tilt_deg=90.0):
    """Reading with gravity at `angle_deg` in the screen plane, screen tilted `tilt_deg` from flat."""
    planar = G * math.sin(math.radians(tilt_deg))
    return (round(planar * math.cos(math.radians(angle_deg))),
            round(planar * math.sin(math.radians(angle_deg))),
            round(G * math.cos(math.radians(tilt_deg))))


class Config(unittest.TestCase):
    def test_defaults_and_overrides(self):
        config = rotator.parse_config("# comment\n\noutput = HDMI-A-2\nHOLD=2.5\nnonsense line\n")
        self.assertEqual(config["output"], "HDMI-A-2")
        self.assertEqual(config["hold"], "2.5")
        self.assertEqual(config["address"], "0x36")

    def test_orientations(self):
        self.assertEqual(rotator.parse_orientations("+y:normal, -y : 180"), {"+y": "normal", "-y": "180"})
        self.assertEqual(len(rotator.parse_orientations(rotator.DEFAULTS["orientations"])), 4)

    def test_orientations_errors(self):
        for bad in ("", "+y", "+z:normal", "+y:upside", "y:normal"):
            with self.assertRaises(ValueError, msg=bad):
                rotator.parse_orientations(bad)

    def test_paths(self):
        env = {"HOME": "/home/u"}
        self.assertEqual(rotator.config_path(env), "/home/u/.config/raspad-auto-rotator/config")
        self.assertEqual(rotator.config_path({"HOME": "/home/u", "XDG_CONFIG_HOME": "/c"}), "/c/raspad-auto-rotator/config")
        self.assertEqual(rotator.lock_path({"HOME": "/home/u", "XDG_RUNTIME_DIR": "/run/user/1000"}),
                         "/run/user/1000/raspad-auto-rotator.lock")


class Calibration(unittest.TestCase):
    def test_parse_offsets(self):
        self.assertEqual(rotator.parse_offsets("-13497, 31, 0\n"), (-13497, 31, 0))
        self.assertEqual(rotator.parse_offsets(""), (0, 0, 0))
        self.assertEqual(rotator.parse_offsets("1, 2"), (0, 0, 0))
        self.assertEqual(rotator.parse_offsets("a, b, c"), (0, 0, 0))

    def test_offsets_from_a_full_turn(self):
        # x reads 0.8 g too low, as on a real SHIM; z never sees gravity.
        samples = [(round(G * math.cos(math.radians(a))) - 13500, round(G * math.sin(math.radians(a))), 300)
                   for a in range(0, 360, 5)]
        offsets, measured = rotator.offsets_from_samples(samples, previous=(1, 2, 3))
        self.assertEqual(measured, [True, True, False])
        self.assertAlmostEqual(offsets[0], -13500, delta=5)
        self.assertAlmostEqual(offsets[1], 0, delta=5)
        self.assertEqual(offsets[2], 3)

    def test_offsets_need_gravity_both_ways(self):
        quarter = [(round(G * math.cos(math.radians(a))), round(G * math.sin(math.radians(a))), 0)
                   for a in range(0, 91, 5)]
        offsets, measured = rotator.offsets_from_samples(quarter, previous=(7, 8, 9))
        self.assertEqual(measured, [False, False, False])
        self.assertEqual(offsets, (7, 8, 9))

    def test_offset_makes_rest_position_flat(self):
        # Real readings of a RasPad 3 on its wedge, 2026-11-28: looks like "-x" raw.
        raw = (-14614, 3048, -10016)
        self.assertEqual(rotator.dominant_side(*raw), "-x")
        corrected = rotator.apply_offsets(raw, (-13497, 31, 0))
        self.assertEqual(corrected, (-1117, 3017, -10016))
        self.assertIsNone(rotator.dominant_side(*corrected))
        self.assertEqual(rotator.dominant_side(*corrected, current="+y"), "+y")

    def test_paths(self):
        self.assertEqual(rotator.calibration_path({"HOME": "/home/u"}), "/home/u/.config/raspad-auto-rotator/calibration")


class Orientation(unittest.TestCase):
    def test_four_axes(self):
        for angle, side in ((0, "+x"), (90, "+y"), (180, "-x"), (270, "-y")):
            self.assertEqual(rotator.dominant_side(*reading(angle)), side)

    def test_tilt(self):
        self.assertAlmostEqual(rotator.tilt_degrees(0, 0, G), 0)
        self.assertAlmostEqual(rotator.tilt_degrees(0, G, 0), 90)
        self.assertAlmostEqual(rotator.tilt_degrees(*reading(90, 30)), 30, delta=0.1)

    def test_flat_keeps_current(self):
        self.assertEqual(rotator.dominant_side(*reading(0, 10), current="+y"), "+y")
        self.assertIsNone(rotator.dominant_side(*reading(0, 10)))
        # Leaning back on a stand, 50 degrees from flat, still counts.
        self.assertEqual(rotator.dominant_side(*reading(0, 50), current="+y"), "+x")

    def test_no_reading_keeps_current(self):
        self.assertEqual(rotator.dominant_side(0, 0, 0, current="-x"), "-x")

    def test_hysteresis(self):
        # The boundary between +y (90) and +x (0) is at 45 degrees; margin 15.
        self.assertEqual(rotator.dominant_side(*reading(40), current="+y"), "+y")
        self.assertEqual(rotator.dominant_side(*reading(31), current="+y"), "+y")
        self.assertEqual(rotator.dominant_side(*reading(29), current="+y"), "+x")
        # ...and the same on the way back.
        self.assertEqual(rotator.dominant_side(*reading(50), current="+x"), "+x")
        self.assertEqual(rotator.dominant_side(*reading(61), current="+x"), "+y")
        # Without a current orientation the nearest axis wins.
        self.assertEqual(rotator.dominant_side(*reading(40)), "+x")

    def test_only_configured_sides(self):
        landscape = ("+y", "-y")
        self.assertEqual(rotator.dominant_side(*reading(10), sides=landscape), "+y")
        self.assertEqual(rotator.dominant_side(*reading(350), sides=landscape), "-y")
        self.assertEqual(rotator.dominant_side(*reading(0), current="+y", sides=landscape), "+y")
        # A current value that is no longer configured does not stick.
        self.assertEqual(rotator.dominant_side(*reading(270), current="+x", sides=landscape), "-y")
        self.assertEqual(rotator.dominant_side(*reading(20), current="+x", sides=landscape), "+y")

    def test_debouncer(self):
        d = rotator.Debouncer(hold=1.0)
        self.assertIsNone(d.update("+y", 0.0))
        self.assertIsNone(d.update("+y", 0.9))
        self.assertEqual(d.update("+y", 1.0), "+y")
        # A short excursion is ignored and restarts the count.
        self.assertEqual(d.update("+x", 2.0), "+y")
        self.assertEqual(d.update("+y", 2.5), "+y")
        self.assertEqual(d.update("+x", 3.0), "+y")
        self.assertEqual(d.update("+x", 3.9), "+y")
        self.assertEqual(d.update("+x", 4.0), "+x")


class FakeBus:
    def __init__(self, chip_id=0x61, data=(0,) * 6):
        self.registers = {0x0F: chip_id, 0x22: 0x10}
        self.data = list(data)

    def read_byte_data(self, address, register):
        return self.registers.get(register, 0)

    def write_byte_data(self, address, register, value):
        self.registers[register] = value

    def read_i2c_block_data(self, address, register, length):
        return self.data[:length]


class Sensor(unittest.TestCase):
    def test_decode_little_endian_signed(self):
        self.assertEqual(rotator.SH3001.decode([0x00, 0x40, 0x00, 0xC0, 0xFF, 0xFF]), (16384, -16384, -1))
        self.assertEqual(rotator.SH3001.decode([0x34, 0x12, 0x00, 0x80, 0xFF, 0x7F]), (0x1234, -32768, 32767))

    def test_setup_writes_accelerometer_config(self):
        bus = FakeBus()
        rotator.SH3001(bus).setup()
        self.assertEqual(bus.registers[0x22], 0x11)   # filter bit added, others kept
        self.assertEqual(bus.registers[0x23], 0x04)   # 63 Hz
        self.assertEqual(bus.registers[0x25], 0x05)   # +-2 g

    def test_wrong_chip(self):
        with self.assertRaises(OSError):
            rotator.SH3001(FakeBus(chip_id=0x68)).setup()

    def test_median_ignores_one_bad_sample(self):
        class Flaky:
            def __init__(self):
                self.samples = [(100, 200, 300), (101, 199, 301), (-32768, 32767, 0), (99, 201, 299), (100, 200, 300)]

            def read(self):
                return self.samples.pop(0)
        self.assertEqual(rotator.median_reading(Flaky()), (100, 200, 300))


WLR_RANDR = """HDMI-A-1 "HCD PJ402D-2 LTM12 (HDMI-A-1)"
  Make: HCD
  Enabled: yes
  Modes:
    1280x800 px, 59.910000 Hz (preferred, current)
  Position: 0,0
  Transform: 90
  Scale: 1.000000
HDMI-A-2 "Other"
  Enabled: no
  Transform: normal
"""


class Screen(unittest.TestCase):
    def test_parse(self):
        outputs = rotator.parse_wlr_randr(WLR_RANDR)
        self.assertEqual(outputs["HDMI-A-1"], {"enabled": True, "transform": "90"})
        self.assertEqual(outputs["HDMI-A-2"], {"enabled": False, "transform": "normal"})

    def test_pick_output(self):
        outputs = rotator.parse_wlr_randr(WLR_RANDR)
        self.assertEqual(rotator.pick_output(outputs), "HDMI-A-1")
        self.assertEqual(rotator.pick_output(outputs, "HDMI-A-2"), "HDMI-A-2")
        self.assertIsNone(rotator.pick_output(outputs, "DSI-1"))
        self.assertIsNone(rotator.pick_output({"X": {"enabled": False, "transform": "normal"}}))

    def test_command(self):
        self.assertEqual(rotator.rotate_command("HDMI-A-1", "270"),
                         ["wlr-randr", "--output", "HDMI-A-1", "--transform", "270"])


if __name__ == "__main__":
    unittest.main()
