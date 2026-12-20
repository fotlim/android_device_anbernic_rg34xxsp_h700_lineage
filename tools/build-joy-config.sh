#!/bin/bash
# shellcheck source=env-defaults.sh
. "$(cd "$(dirname "$0")" && pwd)/env-defaults.sh"
# sd151: build the DshJoyConfig settings app and stage it into the initrd's
# dshsysapp/ so the first stage can publish it to /system/app.
#
#   tools/build-joy-config.sh [tree] [embed]
set -e
set -o pipefail

A=${1:-$AOSP_TREE}
REPO=${REPO:-$REPO_DIR}
EMBED=${2:-$INITRAMFS_DIR}
SRC="$A/packages/apps/DshJoyConfig"
PROD="$A/out/target/product/rg34xxsp/system/app/DshJoyConfig/DshJoyConfig.apk"
DST="$EMBED/dshsysapp/DshJoyConfig.apk"

echo "=== stage sources ==="
mkdir -p "$SRC/src/com/dsh/joyconfig"
cp -f "$REPO/patches/joyconfig/Android.bp" "$SRC/Android.bp"
cp -f "$REPO/patches/joyconfig/AndroidManifest.xml" "$SRC/AndroidManifest.xml"
cp -f "$REPO/patches/joyconfig/src/com/dsh/joyconfig/MainActivity.java" "$SRC/src/com/dsh/joyconfig/MainActivity.java"
ls -l "$SRC" "$SRC/src/com/dsh/joyconfig"

echo "=== build DshJoyConfig (jobs=${JOBS:-4}) ==="
cd "$A"
source build/envsetup.sh >/dev/null 2>&1 || true
lunch lineage_rg34xxsp-userdebug >/dev/null 2>&1 || true
m DshJoyConfig -j"${JOBS:-4}" 2>&1 | tail -30

if [ ! -f "$PROD" ]; then
    echo "!! build did not produce $PROD" >&2
    exit 1
fi
mkdir -p "$(dirname "$DST")"
cp -f "$PROD" "$DST"
chmod 644 "$DST"
echo "=== staged ==="
ls -l "$DST"
sha256sum "$DST"
