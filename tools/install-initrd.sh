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
# v1.1-M3 stage2: by default the exact size/sha256 in the manifest is only
# enforced for static repo: source rows. The out: and build: rows are outputs
# of the current build and legitimately change bytes across a clean build
# (build date / fingerprint / build-id); for those we print the actual
# size/sha256 and require a non-empty, sane file.  Pass --strict-ref-sha to
# restore the old full reference-byte contract for all 35 rows.
#
# Usage:
#   tools/install-initrd.sh --out FILE [--stage EMPTY_DIR] [--manifest FILE] [--strict-ref-sha]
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
STRICT_REF_SHA=0

die() { echo "!! $*" >&2; exit 1; }

usage() {
	cat <<'EOF'
Usage: tools/install-initrd.sh [--out FILE] [--stage EMPTY_DIR] [--manifest FILE] [CARD_MOUNT]

  --out FILE       write the packed initrd.img here (default /tmp/initrd.img)
  --stage DIR      initially-empty scratch directory for the staged inputs and logs
  --manifest FILE  entry manifest (default tools/initramfs-manifest.tsv)
  --strict-ref-sha also require out:/build: rows to equal the old reference size/sha256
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
		--strict-ref-sha) STRICT_REF_SHA=1; shift ;;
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

echo "=== v1.1-M3 source-only initrd assembly (strict_ref_sha=$STRICT_REF_SHA) ==="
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
	case "$path" in ''|/*|*..*) die "bad manifest path (must be relative, no ..): $path" ;; esac
	case "$kind" in
		dir)
			[[ "$mode" =~ ^[01][0-7]{5}$ ]] || die "bad mode in manifest: $mode $path"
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
			if [ "$STRICT_REF_SHA" = 1 ]; then
				if [ -f "$cand" ] && [ "$(stat -c%s "$cand")" = "$size" ] && \
				   [ "$(sha256sum "$cand" | cut -d' ' -f1)" = "$sha256" ]; then
					src=$cand
				else
					run_build "$tag" bash "$REPO_DIR/tools/build-$tag.sh" "$AOSP_TREE" "$STAGE/buildout"
					src="$STAGE/buildout/vendor-overlay/bin/hw/$(basename "$path")"
				fi
			else
				if [ -s "$cand" ]; then
					src=$cand
				else
					run_build "$tag" bash "$REPO_DIR/tools/build-$tag.sh" "$AOSP_TREE" "$STAGE/buildout"
					src="$STAGE/buildout/vendor-overlay/bin/hw/$(basename "$path")"
				fi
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
	got_sha=$(sha256sum "$dest" | cut -d' ' -f1)
	[ "$got_size" -gt 0 ] || die "zero-size artifact: $path ($source)"
	if [ "$STRICT_REF_SHA" = 1 ] || [[ "$source" == repo:* ]]; then
		[ "$got_size" = "$size" ] || die "size mismatch: $path expected $size got $got_size"
		[ "$got_sha" = "$sha256" ] || die "sha256 mismatch: $path expected $sha256 got $got_sha"
	else
		# out:/build: rows are rebuilt outputs; verify they are real files and
		# report actual size/sha256 instead of forcing the old reference bytes.
		if [[ "$path" == *.apk ]]; then
			magic=$(head -c 4 "$dest" | od -An -tx1 | tr -d ' \n')
			[ "$magic" = "504b0304" ] || die "not a ZIP/apk: $path magic=$magic"
		else
			magic=$(head -c 4 "$dest" | od -An -tx1 | tr -d ' \n')
			[ "$magic" = "7f454c46" ] || die "not an ELF: $path magic=$magic"
		fi
		echo "  [nonref] $path size=$got_size sha256=$got_sha (ref size=$size sha256=$sha256)"
		printf '%s\t%s\t%s\n' "$path" "$got_size" "$got_sha" >> "$STAGE/artifact-size-sha.txt"
	fi
	ADD_ARGS+=(--add "$dest:$path:0${mode: -3}")
done < "$MANIFEST"

[ "$file_count" -gt 0 ] || die "manifest has no file rows"
[ "$file_count" -eq 26 ] || die "manifest file count $file_count != 26"
[ "$dir_count" -eq 9 ] || die "manifest dir count $dir_count != 9"
echo "manifest: $file_count files + $dir_count directories"
echo
echo "=== packing gzip newc cpio ==="
python3 "$REPO_DIR/tools/make-initrd.py" --out "$OUT" --gzip --gzip-mtime "$GZIP_MTIME" "${ADD_ARGS[@]}"

echo
echo "=== verify archive against manifest ==="
python3 - "$OUT" "$MANIFEST" "$STRICT_REF_SHA" <<'PY'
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
        parts = line.rstrip('\n').split('\t')
        if len(parts) != 6:
            raise SystemExit('bad manifest row: %r' % line)
        kind, name, mode, size, sha, source = parts
        if not name or name.startswith('/') or '..' in name.split('/'):
            raise SystemExit('bad manifest path: %r' % name)
        rows.append((kind, name, mode, int(size), sha, source))
    return rows

strict = sys.argv[3] == '1'
expected = load_manifest(sys.argv[2])
actual = parse(sys.argv[1])
if len(expected) != 35 or sum(1 for r in expected if r[0] == 'file') != 26 or sum(1 for r in expected if r[0] == 'dir') != 9:
    raise SystemExit('manifest shape is not 35 = 26 files + 9 dirs')
if len(actual) != len(expected):
    raise SystemExit('entry count mismatch: actual=%d expected=%d' % (len(actual), len(expected)))

for i, (a, e) in enumerate(zip(actual, expected)):
    ekind, ename, emode, esize, esha, esource = e
    if a[0] != ekind or a[1] != ename or a[2] != emode:
        raise SystemExit('entry %d structure mismatch: actual=%r expected=%r' % (i, a[:3], e[:3]))
    if ekind == 'dir':
        if a[3] != 0:
            raise SystemExit('dir has non-zero size: %s' % ename)
    elif esource.startswith('repo:') or strict:
        if a[3] != esize or a[4] != esha:
            raise SystemExit('entry %d exact size/sha256 mismatch: %r vs expected=%r' % (i, a, e))
    else:
        if a[3] <= 0:
            raise SystemExit('zero-size file entry: %s' % ename)
        print('  nonref-ok: %s size=%d sha256=%s' % (ename, a[3], a[4]))

print('OK: %d cpio entries = %d files + %d dirs; path/mode/kind all match manifest (strict_ref_sha=%s)'
      % (len(actual), sum(1 for r in actual if r[0] == 'file'), sum(1 for r in actual if r[0] == 'dir'), sys.argv[3]))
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
