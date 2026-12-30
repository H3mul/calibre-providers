#!/bin/sh
# Builds a tiny `cps` package around the Metadata class of a catalog, so that providers can be tested without the rest.
# Usage: scripts/make_stub.sh <Metadata.py> <out dir>
set -eu
mkdir -p "$2/cps/services"
: > "$2/cps/services/__init__.py"
: > "$2/cps/__init__.py"
echo 'STATIC_DIR = "static"' > "$2/cps/constants.py"
printf 'import logging\n\n\ndef create():\n    return logging.getLogger("cps")\n' > "$2/cps/logger.py"
cp "$1" "$2/cps/services/Metadata.py"
