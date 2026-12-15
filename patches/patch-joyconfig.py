#!/usr/bin/env python3
"""sd151: publish the DshJoyConfig settings app into /system/app.

The app is built by tools/build-joy-config.sh and staged into the initrd's
dshsysapp/ as DshJoyConfig.apk.  The /system/app overlay is already set up for
DshFallbackHome; we just copy a second app into the same overlay so
PackageManagerService scans it at boot.  No image/super rebuild is needed.
"""

import sys

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"

ANCHOR = """        have_fallback = CopyAppAt(dfd, "dshsysapp/DshFallbackHome.apk",
                                  "/system/app/DshFallbackHome",
                                  "/system/app/DshFallbackHome/DshFallbackHome.apk");
"""

ADD = ANCHOR + """        // sd151: gamepad mapping editor (see patches/joyconfig/).
        CopyAppAt(dfd, "dshsysapp/DshJoyConfig.apk",
                  "/system/app/DshJoyConfig",
                  "/system/app/DshJoyConfig/DshJoyConfig.apk");
"""

MARKER = "dshsysapp/DshJoyConfig.apk"

with open(PATH, encoding="utf-8") as f:
    text = f.read()

if MARKER in text:
    print("already patched (DshJoyConfig publish present), nothing to do")
    sys.exit(0)

if ANCHOR not in text:
    sys.exit("anchor for DshFallbackHome CopyAppAt not found")

text = text.replace(ANCHOR, ADD, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(text)

print("patched", PATH, "lines:", len(text.splitlines()))
