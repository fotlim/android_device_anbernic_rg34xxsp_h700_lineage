#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# install-initrd.sh -- assemble the RG34XX-SP external initrd.img from source.
#
# v1.1-M3: every byte comes from one of three in-tree places -- the Android
# product output (OUT_STAGE_DIR), this repository's device tree, or a helper
# build from this repository's source.  No host staging directory is read.
#
# tools/initramfs-manifest.tsv is the whitelist and the contract: its 35 rows
# are the exact cpio entries (26 files + 9 auto-generated directories, in
# archive order), including the full st_mode and sha256 of every file.
#
# Usage:
#   tools/install-initrd.sh --out FILE [--stage EMPTY_DIR] [--manifest FILE]
#   tools/install-initrd.sh [CARD_MOUNT] [--out FILE ...]
#
# Without CARD_MOUNT the packed archive is left at --out (default /tmp/initrd.img).
# With CARD_MOUNT it is copied to $CARD_MOUNT/initrd.img after the same checks.
set -euo pipefail

. "$(cd "$(dirname "$0")" && pwd)/env-defaults.sh"

OUT=${INITRD_OUT:-/tmp/initrd.img}
STAGE=${INITRD_STAGE_DIR:-}
MANIFEST=$REPO_DIR/tools/initramfs-manifest.tsv
CARD=${CARD_MOUNT:-}
# Fixed header mtime of the verified B3 reference archive: a successful
# source-only rebuild is byte-for-byte identical to release-b3-final/initrd.img.
GZIP_MTIME=${INITRD_GZIP_MTIME:-1797596721}

die() { echo "!! $*" >&2; exit 1; }

usage() {
	cat <<'EOF'
Usage: tools/install-initrd.sh [--out FILE] [--stage EMPTY_DIR] [--manifest FILE] [CARD_MOUNT]

  --out FILE       write the packed initrd.img here (default /tmp/initrd.img)
  --stage DIR      initially-empty scratch directory for the staged inputs and logs
  --manifest FILE  entry manifest (default tools/initramfs-manifest.tsv)
  CARD_MOUNT       optional mounted boot partition; copy the checked image there

All inputs come from OUT_STAGE_DIR (default ${OUT_DIR:-$AOSP_TREE/out}/target/product/rg34xxsp),
this repository's device/anbernic/rg34xxsp tree, and tools/debug-init or the build helpers.
EOF
}

while [ $# -gt 0 ]; do
	case "$1" in
		--out) [ $# -ge 2 ] || die "--out needs a value"; OUT=$2; shift 2 ;;
		--stage) [ $# -ge 2 ] || die "--stage needs a value"; STAGE=$2; shift 2 ;;
		--manifest) [ $# -ge 2 ] || die "--manifest needs a value"; MANIFEST=$2; shift 2 ;;
		-h|--help) usage; exit 0 ;;
		--) shift; [ $# -gt 0 ] && { CARD=$1; shift; } ;;
		-*) die "unknown option: $1 (try --help)" ;;
		*) CARD=$1; shift ;;
	esac
done

[ -f "$MANIFEST" ] || die "manifest not found: $MANIFEST"
[ -d "$OUT_STAGE_DIR" ] || die "OUT_STAGE_DIR not found: $OUT_STAGE_DIR (run the Android build first)"
if [ -n "$STAGE" ]; then
	[ -d "$STAGE" ] || die "--stage directory does not exist: $STAGE"
	[ -z "$(ls -A "$STAGE")" ] || die "--stage must be empty: $STAGE"
else
	STAGE=$(mktemp -d "${TMPDIR:-/tmp}/rg34xxsp-initrd.XXXXXX")
fi
STAGE=$(cd "$STAGE" && pwd -P)
mkdir -p "$STAGE/root" "$STAGE/logs" "$STAGE/buildout"
mkdir -p "$(dirname "$OUT")"

echo "=== v1.1-M3 source-only initrd assembly ==="
printf '  OUT_STAGE_DIR=%s\n  REPO_DIR=%s\n  MANIFEST=%s\n  STAGE=%s\n' \
	"$OUT_STAGE_DIR" "$REPO_DIR" "$MANIFEST" "$STAGE"

run_build() {
	local name=$1
	shift
	local log="$STAGE/logs/$name.log"
	if ! "$@" >"$log" 2>&1; then
		echo "---- $name log tail ----" >&2
		tail -40 "$log" >&2 || true
		die "$name build failed (log: $log)"
	fi
}

declare -a ADD_ARGS=()
file_count=0
dir_count=0

while IFS=$'\t' read -r kind path mode size sha256 source; do
	case "${kind:-}" in ''|\#*) continue ;; esac
	case "$kind" in
		dir)
			dir_count=$((dir_count + 1))
			continue
			;;
		file) ;;
		*) die "bad manifest type: $kind $path" ;;
	esac
	file_count=$((file_count + 1))
	[[ "$mode" =~ ^[01][0-7]{5}$ ]] || die "bad mode in manifest: $mode $path"
	[[ "$size" =~ ^[0-9]+$ ]] || die "bad size in manifest: $size $path"
	dest="$STAGE/root/$path"
	mkdir -p "$(dirname "$dest")"
	src=""
	case "$source" in
		out:*)
			src="$OUT_STAGE_DIR/${source#out:}"
			;;
		repo:*)
			src="$REPO_DIR/${source#repo:}"
			;;
		build:debug-init)
			run_build debug-init bash "$REPO_DIR/tools/debug-init/build.sh" -o "$dest"
			src=$dest
			;;
		build:dsh-joymouse)
			run_build dsh-joymouse bash "$REPO_DIR/tools/build-dsh-joymouse.sh" -o "$dest"
			src=$dest
			;;
		build:gl-probe|build:hwc-probe|build:wifi-stub)
			tag=${source#build:}
			case "$tag" in
				gl-probe) cand="$OUT_STAGE_DIR/vendor/bin/hw/dsh-glprobe" ;;
				hwc-probe) cand="$OUT_STAGE_DIR/vendor/bin/hw/dsh-hwcprobe" ;;
				wifi-stub) cand="$OUT_STAGE_DIR/system/bin/dsh-wifi-stub" ;;
			esac
			if [ -f "$cand" ] && [ "$(stat -c%s "$cand")" = "$size" ] && \
			   [ "$(sha256sum "$cand" | cut -d' ' -f1)" = "$sha256" ]; then
				src=$cand
			else
				run_build "$tag" bash "$REPO_DIR/tools/build-$tag.sh" "$AOSP_TREE" "$STAGE/buildout"
				src="$STAGE/buildout/vendor-overlay/bin/hw/$(basename "$path")"
			fi
			;;
		*) die "unknown source in manifest: $source ($path)" ;;
	esac
	[ -f "$src" ] || die "input missing after resolution: $path <- $source ($src)"
	if [ "$src" != "$dest" ]; then
		cp -f "$src" "$dest"
	fi
	chmod "0${mode: -3}" "$dest"
	got_size=$(stat -c%s "$dest")
	[ "$got_size" = "$size" ] || die "size mismatch: $path expected $size got $got_size"
	got_sha=$(sha256sum "$dest" | cut -d' ' -f1)
	[ "$got_sha" = "$sha256" ] || die "sha256 mismatch: $path expected $sha256 got $got_sha"
	ADD_ARGS+=(--add "$dest:$path:0${mode: -3}")
done < "$MANIFEST"

[ "$file_count" -gt 0 ] || die "manifest has no file rows"
echo "manifest: $file_count files + $dir_count directories"
echo
echo "=== packing gzip newc cpio ==="
python3 "$REPO_DIR/tools/make-initrd.py" --out "$OUT" --gzip --gzip-mtime "$GZIP_MTIME" "${ADD_ARGS[@]}"

echo
echo "=== verify archive against manifest ==="
python3 - "$OUT" "$MANIFEST" <<'PY'
import gzip, hashlib, sys

def parse(path):
    data = gzip.open(path, 'rb').read()
    pos = 0
    rows = []
    while True:
        if data[pos:pos + 6] != b'070701':
            raise SystemExit('bad magic at %d' % pos)
        f = [int(data[pos + 6 + i * 8:pos + 14 + i * 8], 16) for i in range(13)]
        mode, size, nsize = f[1], f[6], f[11]
        name = data[pos + 110:pos + 110 + nsize - 1].decode()
        body = (pos + 110 + nsize + 3) & ~3
        if name == 'TRAILER!!!':
            break
        kind = 'dir' if (mode & 0o170000) == 0o040000 else ('file' if (mode & 0o170000) == 0o100000 else 'other')
        rows.append((kind, name, '%06o' % mode, size,
                     '-' if kind == 'dir' else hashlib.sha256(data[body:body + size]).hexdigest()))
        pos = (body + size + 3) & ~3
    return rows

def load_manifest(path):
    rows = []
    for line in open(path, encoding='utf-8'):
        if line.startswith('#') or not line.strip():
            continue
        kind, name, mode, size, sha, source = line.rstrip('\n').split('\t')
        rows.append((kind, name, mode, int(size), sha))
    return rows

expected = load_manifest(sys.argv[2])
actual = parse(sys.argv[1])
if actual != expected:
    for i in range(max(len(actual), len(expected))):
        a = actual[i] if i < len(actual) else None
        e = expected[i] if i < len(expected) else None
        if a != e:
            raise SystemExit('entry %d mismatch: actual=%r expected=%r' % (i, a, e))
    raise SystemExit('entry count mismatch: actual=%d expected=%d' % (len(actual), len(expected)))
print('OK: %d cpio entries = %d files + %d dirs; path, mode, size, sha256 all match manifest'
      % (len(actual), sum(1 for r in actual if r[0] == 'file'), sum(1 for r in actual if r[0] == 'dir')))
PY

gzip -dc "$OUT" | cpio -tv > "$STAGE/cpio-tv.txt" 2> "$STAGE/cpio-tv.stderr"
sha256sum "$OUT" > "$STAGE/initrd.sha256"

echo
echo "=== archive ==="
ls -l "$OUT"
cat "$STAGE/initrd.sha256"
echo "  cpio -tv: $STAGE/cpio-tv.txt"

if [ -n "$CARD" ]; then
	[ -d "$CARD" ] || die "!! $CARD is not mounted -- archive left at $OUT"
	[ -f "$CARD/extlinux/extlinux.conf" ] || die "!! $CARD has no extlinux/extlinux.conf -- archive left at $OUT"
	echo
	echo "=== installing to $CARD/initrd.img ==="
	cp -f "$OUT" "$CARD/initrd.img"
	sync
	ls -l "$CARD/initrd.img"
	sha256sum "$CARD/initrd.img"
	grep -n 'initrd' "$CARD/extlinux/extlinux.conf" || echo "!! no initrd line found"
fi
