#!/bin/sh
# Removes what install.sh installed. The configuration is kept; I2C stays on.
set -eu
PREFIX="${PREFIX:-$HOME/.local}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}"
pkill -u "$(id -u)" -f "$PREFIX/bin/raspad-auto-rotator" 2>/dev/null || true
rm -f "$PREFIX/bin/raspad-auto-rotator" "$CONFIG_DIR/autostart/raspad-auto-rotator.desktop"
echo "Removed. Configuration kept in $CONFIG_DIR/raspad-auto-rotator."
