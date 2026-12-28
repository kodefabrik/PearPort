#!/usr/bin/env bash
# Build dist/PearPort-linux, the Linux release, inside Debian 11 using Docker.
#
# A Linux executable only runs on systems with the same or a newer C library than
# the one it was built on. Debian 11's is old enough for Ubuntu 22.04 and later.
set -euo pipefail
cd "$(dirname "$0")"

if ! docker info > /dev/null 2>&1; then
    echo "Docker is not installed, not running, or needs sudo." >&2
    exit 1
fi

mkdir -p dist
docker run --rm --security-opt label=disable \
    --user "$(id -u):$(id -g)" --env HOME=/tmp \
    --volume "$PWD:/src:ro" --volume "$PWD/dist:/out" \
    python:3.13-bullseye bash -c '
        set -e
        mkdir /tmp/build && cd /tmp/build
        cp -r /src/{run.py,build_exe.py,pearport.spec,requirements.txt,src} .
        if [ -f /src/carto_key.txt ]; then cp /src/carto_key.txt .; fi
        python -m venv /tmp/venv
        /tmp/venv/bin/pip install -q --disable-pip-version-check -r requirements.txt pyinstaller
        /tmp/venv/bin/python build_exe.py
        cp dist/PearPort /out/PearPort-linux
    '
echo
echo "Release file: dist/PearPort-linux"
