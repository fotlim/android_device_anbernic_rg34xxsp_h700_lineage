#!/bin/sh
# Apply the device patches to a Lineage tree.
#   apply.sh /root/android/lineage
#
# Two patches, in this order:
#   1. system/core/init  -- first stage init publishes the ramdisk fstab, the
#      mount_all rc, the framework log rc, the graphics device rc, the public
#      library list, and (sd48) the three rebuilt minigbm modules, onto the
#      read-only /vendor before the ramdisk is freed.
#   2. external/minigbm  -- a sun4i-drm backend, the card-node fallback in
#      cros_gralloc_driver::init(), and gralloc.minigbm installed into hw/.
set -e
TREE=${1:-/root/android/lineage}
HERE=$(cd "$(dirname "$0")" && pwd)

cd "$TREE/system/core"
if grep -q 'PublishVendorGraphics' init/first_stage_init.cpp; then
	echo "system/core/init: already applied"
else
	git apply "$HERE/init-first-stage-publish-ramdisk-fstab.patch"
	echo "system/core/init: base applied"
fi

# The per-capability scripts layer on top of the base patch.  Each one is
# idempotent: it checks for its own marker first, so re-running apply.sh is safe
# and a tree that already has (say) the graphics block only gets the new one.
for p in patch-mount-data-rc.py patch-framework-logs-rc.py \
         patch-graphics-device-rc.py patch-logcat-to-file.py \
         patch-public-libraries.py patch-public-libs-filter.py \
         patch-vendor-graphics.py patch-selinux-contexts.py \
         patch-devprobe.py patch-service-rc.py patch-composer-rc.py \
         patch-disable-rescue.py patch-hwc-drm-device.py patch-wifi-stub-rc.py \
         patch-wifi-feature.py patch-webview-feature.py patch-wifi-supplicant-rc.py \
         patch-system-app-overlay.py patch-mesa-publish.py \
         patch-skip-bootanim.py patch-privapp-log.py \
         patch-live-snapshot.py patch-skip-suw.py patch-adb-bringup.py patch-joymouse.py patch-joyconfig.py patch-hwc-tune.py patch-settings-overlay.py patch-vintf-omx.py patch-media-codecs.py patch-c2-tune.py patch-audio-hal.py patch-sd177-audio-finish.py; do
	if [ -f "$HERE/$p" ]; then
		python3 "$HERE/$p" || { echo "$p: FAILED"; exit 1; }
	fi
done
# sd185-b2: the three Settings Java patches must be in the source tree before
# the first-stage Settings block is removed.  Re-assert them every chain run
# (all three scripts are idempotent and exit 0 when already applied).
for p in patch-settings-video-anr.py patch-settings-tether-anr.py patch-settings-webview-npe.py; do
	python3 "$HERE/$p" || { echo "$p: FAILED"; exit 1; }
done

# sd185-b2: after the legacy chain, strip the blocks whose assets are now
# normal device-tree inputs (Settings/Mesa/framework-res + B1 static files).
python3 "$HERE/patch-b2-clean.py" || { echo "patch-b2-clean.py: FAILED"; exit 1; }

cd "$TREE/external/minigbm"
if grep -q 'backend_sun4i' drv.c; then
	echo "external/minigbm: already applied"
else
	git apply "$HERE/minigbm/minigbm-graphics.patch"
	echo "external/minigbm: applied"
fi
# sd163: the git patch only names sun4i.c; the source file must be copied too
# (the build fails with "module source path external/minigbm/sun4i.c does not exist").
cp -f "$HERE/minigbm/sun4i.c" "$TREE/external/minigbm/sun4i.c"
echo "external/minigbm: sun4i.c copied"

# sd102: drm_hwcomposer must take DRM master (see patches/patch-drm-master.py).
cd "$TREE"
python3 "$HERE/patch-drm-master.py" || { echo "patch-drm-master.py: FAILED"; exit 1; }
python3 "$HERE/patch-gralloc-drop-master.py" || { echo "patch-gralloc-drop-master.py: FAILED"; exit 1; }

echo "done -- rebuild with:"
echo "  m init_first_stage gralloc.minigbm \\"
echo "    android.hardware.graphics.mapper@4.0-impl.minigbm \\"
echo "    android.hardware.graphics.allocator@4.0-service.minigbm"
