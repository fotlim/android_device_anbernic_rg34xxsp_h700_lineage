#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Build the old static dsh-joymouse binary that the verified B3 initrd ships.
# This is NOT the current Android.bp dynamic module in system/bin (20616 B);
# the initrd reference carries the 555056 B static build from this source.
#
#   tools/build-dsh-joymouse.sh -o <staging>/dsh-joymouse
#
# v1.1-M3: lets tools/install-initrd.sh rebuild the entry without any host
# staging directory.  Needs the aarch64 cross toolchain used by debug-init.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
REPO_DIR=$(cd "$HERE/.." && pwd)
OUT=""
CC=${CC:-aarch64-linux-gnu-gcc}
STRIP=${STRIP:-aarch64-linux-gnu-strip}

while [ $# -gt 0 ]; do
	case "$1" in
		-o) OUT=$2; shift 2 ;;
		-h|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
		*) echo "unknown option: $1" >&2; exit 1 ;;
	esac
done

[ -n "$OUT" ] || { echo "usage: $0 -o <output>" >&2; exit 1; }
SRC="$REPO_DIR/device/anbernic/rg34xxsp/dsh-joymouse/joymouse.c"
[ -f "$SRC" ] || { echo "!! missing $SRC" >&2; exit 1; }
command -v "$CC" >/dev/null || { echo "!! $CC not found" >&2; exit 1; }
command -v "$STRIP" >/dev/null || { echo "!! $STRIP not found" >&2; exit 1; }

mkdir -p "$(dirname "$OUT")"
RAW="$OUT.unstripped"
trap 'rm -f "$RAW"' EXIT
"$CC" -static -O2 -o "$RAW" "$SRC"
cp -f "$RAW" "$OUT"
"$STRIP" "$OUT"
chmod 0755 "$OUT"
echo "==> $OUT ($(stat -c%s "$OUT") B)"
sha256sum "$OUT"
