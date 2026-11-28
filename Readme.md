# RasPad Auto Rotator — Wayland

Turns the screen of a [RasPad](https://raspad.com) when the tablet is turned, reading the
accelerometer (SH3001) of the Accel SHIM on the GPIO header.

This is a fork of [raspad-tablet/raspad-auto-rotator](https://github.com/raspad-tablet/raspad-auto-rotator)
rewritten for current Raspberry Pi OS (Bookworm, Trixie), where the desktop is Wayland (labwc):

| | Original | This fork |
|---|---|---|
| Display | `xrandr` + `xinput`; a Wayland path that leaves the touch screen behind | `wlr-randr`, and the touch turned with a libinput calibration matrix in labwc's `rc.xml` |
| Sensor driver | `pip install` of `python-sh3001` from GitHub (refused by Debian's Python since Bookworm) | built in, on top of the packaged `python3-smbus2` |
| Install | as root, in `/usr/local` and `/etc/xdg/autostart`, edits `/boot/config.txt` | for the user, in `~/.local` and `~/.config/autostart`; I2C through `raspi-config` |
| Behaviour | rotates as soon as an axis passes 45° | hysteresis, hold time, no change while lying flat, median of 5 readings |
| Control | `stop`, `reset` | `lock` / `unlock`, `status`, `probe`, configurable orientations |
| Calibration | min/max learned while running (a knock can spoil it) | explicit `calibrate` command, offsets stored in a file |
| Tests | none | `python3 -m unittest discover -s tests` |

## Install

```sh
git clone -b wayland https://github.com/manzolo/raspad-auto-rotator
cd raspad-auto-rotator
./install.sh --deps
```

It starts at the next login. To try it right away: `~/.local/bin/raspad-auto-rotator run`.

## Is the SHIM seen?

```sh
~/.local/bin/raspad-auto-rotator status
i2cdetect -y 1          # 36 must show up
```

The SHIM is held on the GPIO pins by friction only. If `36` comes and goes, the data pins
(3 and 5) are not making contact: press the SHIM down, or hold it in place with a 2x3 female
header or by soldering it.

## Calibration

The SH3001 can read a large constant offset on one axis (0.8 g on the unit this was tested
with): uncalibrated, a tablet at rest looks turned on its side. Do it once:

```sh
~/.local/bin/raspad-auto-rotator calibrate
```

and turn the tablet slowly like a steering wheel, two full turns in 30 seconds. The offsets go
to `~/.config/raspad-auto-rotator/calibration`; log out and in to use them. `status` shows them.

## Configuration

`~/.config/raspad-auto-rotator/config` ([example](packaging/config.example)):

```ini
# landscape only, both ways up
orientations = +y:normal, -y:180
hold = 1.0
```

`raspad-auto-rotator probe` prints the readings and the axis that feels gravity while you turn
the tablet: use it if the screen turns the wrong way and swap the transforms in `orientations`.

`raspad-auto-rotator lock` keeps the current orientation until `unlock`.

## Touch screen

labwc (0.20) does not turn the touch coordinates when the output is turned, even with
`<touch mapToOutput="..."/>`: tap a corner and another corner answers. So at every rotation
the rotator writes the matching libinput calibration matrix in `~/.config/labwc/rc.xml`

```xml
<libinput>
  <device category="touch">
    <calibrationMatrix>0 -1 1 1 0 0</calibrationMatrix>
  </device>
</libinput>
```

and runs `labwc --reconfigure`. The rest of the file is kept. Two things learned the hard way:
the category must be `touch` (a category with the device name is ignored for this setting),
and the rotator must run inside the desktop session, where `LABWC_PID` is set.

`touch = none` in the configuration leaves `rc.xml` alone.

## License

GPL-3.0, as the original.
