#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
printf '%s\n' 'Install the OS prerequisites (python3-venv, portaudio19-dev, alsa-utils, python3-tk for GUI) separately.'
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
printf '%s\n' 'Activate with: source .venv/bin/activate' 'See mic.md for wiring and Raspberry Pi audio configuration.'
