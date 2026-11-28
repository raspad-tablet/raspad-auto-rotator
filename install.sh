#!/bin/sh
# Installs RasPad Auto Rotator for the current user (~/.local) and starts it at login.
#   ./install.sh            install, turn I2C on if needed
#   ./install.sh --deps     install the Debian packages first (python3-smbus2, wlr-randr, i2c-tools)
# No pip, no files outside the home directory. Raspberry Pi OS Bookworm/Trixie with labwc.
set -eu
cd "$(dirname "$0")"
PREFIX="${PREFIX:-$HOME/.local}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}"

if [ "${1:-}" = "--deps" ]; then
    sudo apt-get install -y python3-smbus2 wlr-randr i2c-tools
fi

if [ ! -e /dev/i2c-1 ]; then
    echo "I2C is off: turning it on (raspi-config nonint do_i2c 0)"
    sudo raspi-config nonint do_i2c 0
fi
# The i2c group gives access to /dev/i2c-*; a new membership needs a new login.
if ! id -nG | tr ' ' '\n' | grep -qx i2c; then
    sudo usermod -aG i2c "$(id -un)"
    echo "Added $(id -un) to the i2c group: log out and in again (or reboot)."
fi

install -D -m755 raspad-auto-rotator "$PREFIX/bin/raspad-auto-rotator"
mkdir -p "$CONFIG_DIR/raspad-auto-rotator" "$CONFIG_DIR/autostart"
[ -e "$CONFIG_DIR/raspad-auto-rotator/config" ] || cp packaging/config.example "$CONFIG_DIR/raspad-auto-rotator/config"
# Absolute path: ~/.local/bin is usually not in the PATH of the desktop session.
sed "s#@BINDIR@#$PREFIX/bin#" packaging/raspad-auto-rotator.desktop.in > "$CONFIG_DIR/autostart/raspad-auto-rotator.desktop"

cat <<MSG

Installed: $PREFIX/bin/raspad-auto-rotator (starts at the next login).
Check the sensor:    $PREFIX/bin/raspad-auto-rotator status
Calibrate (once):    $PREFIX/bin/raspad-auto-rotator calibrate
Find the axes:       $PREFIX/bin/raspad-auto-rotator probe
Configuration:       $CONFIG_DIR/raspad-auto-rotator/config
MSG
