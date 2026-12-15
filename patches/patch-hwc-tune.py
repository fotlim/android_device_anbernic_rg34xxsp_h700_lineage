#!/usr/bin/env python3
"""sd153: stop the screen from flickering by forcing GPU (client) composition.

Evidence (live-logcat/live-sf-late on boot ff10eddf):

    E SurfaceFlinger: [Sprite#0] rejecting buffer: bufWidth=33, bufHeight=33,
                      front.active_legacy.{w=29, h=37}
    E hwc-platform-drm-generic: failed to import prime fd 31 ret=-1
    E hwc-drm-two: Failed to import layer, ret=-1   (repeats many times/second)

drm_hwcomposer is trying to drive small/odd layers (the mouse cursor sprite and
other overlay-plane candidates) straight to DRM overlay planes, but its gralloc
importer (DrmGenericImporter) cannot import those dma-bufs ("failed to import
prime fd ... ret=-1").  Every failed import makes the layer flip between
GPU-composited and plane-composited, which is exactly the visible flicker.

drmhwctwo.cpp:265 reads `hwc.drm.use_overlay_planes` (default "1"):
    property_get("hwc.drm.use_overlay_planes", prop, "1");
    ... overlay planes are only collected when it is non-zero.

Setting it to 0 leaves only the PRIMARY plane, so SurfaceFlinger always GPU
composites and the HWC does a single full-frame flip.  On a 720x480 panel that
is cheap and is the standard workaround for this class of flicker.

Set from a vendor rc `early-init` action so it is in effect before the composer
service (class hal) is started.  /vendor/etc is overlaid writable by the first
stage, so publishing the rc from the ramdisk needs no image/super rebuild.
"""

import sys

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"

CONSTS = r'''// sd153/sd156/sd160: user prefers the GPU-composition behaviour for flicker
// (overlay planes path produced layer-import flicker). Force client (GPU)
// composition again. The stutter is being addressed separately with a zram swap
// (see patch-skip-suw.py), since it was present in every build.
const char kHwcTuneRc[] =
    "on early-init\n"
    "    setprop hwc.drm.use_overlay_planes 0\n"
    "on boot\n"
    "    setprop hwc.drm.use_overlay_planes 0\n";

'''

FUNC_ANCHOR = "void PublishServiceRcOverrides() {"
PUBLISH_ANCHOR = """    PublishTextFile("/vendor/etc/init/android.hardware.wifi.supplicant-service.rc",
                    kWpaSupplicantRc, 0644);
"""
PUBLISH_ADD = PUBLISH_ANCHOR + """    PublishTextFile("/vendor/etc/init/89-dsh-hwc-tune.rc", kHwcTuneRc, 0644);
"""

MARKER = "kHwcTuneRc"

with open(PATH, encoding="utf-8") as f:
    text = f.read()

if MARKER in text:
    print("already patched (hwc tune published), nothing to do")
    sys.exit(0)

if FUNC_ANCHOR not in text:
    sys.exit("anchor for consts not found")
if PUBLISH_ANCHOR not in text:
    sys.exit("anchor for wifi stub rc publish not found")

text = text.replace(FUNC_ANCHOR, CONSTS + FUNC_ANCHOR, 1)
text = text.replace(PUBLISH_ANCHOR, PUBLISH_ADD, 1)

with open(PATH, "w", encoding="utf-8") as f:
    f.write(text)

print("patched", PATH, "lines:", len(text.splitlines()))
