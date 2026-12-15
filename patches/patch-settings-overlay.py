#!/usr/bin/env python3
"""sd155: overlay the patched Settings (video preview disabled) into system_ext.

Settings lives on /system_ext (a fixed super partition), so the only ways to
swap it are: rebuild super (needs a full Rufus flash), or overlay the files.
/system_ext/priv-app is already overlaid writable by the first stage (that is how
TrebuchetQuickStep/SystemUI are replaced), so we copy the patched
Settings.apk + its matching Settings.odex/.vdex (kept consistent so ART does not
have to recompile on first launch) into that overlay.

See patches/patch-settings-video-anr.py for the actual ANR fix.
"""

import sys

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"

ANCHOR = """    bool have_treb = CopyAppAt(dfd, "dshsysapp/TrebuchetQuickStep.apk",
                               "/system_ext/priv-app/TrebuchetQuickStep",
                               "/system_ext/priv-app/TrebuchetQuickStep/TrebuchetQuickStep.apk");
"""

ADD = ANCHOR + """    // sd155: patched Settings (video preview disabled -> no ANR). See
    // patches/patch-settings-video-anr.py.
    CopyAppAt(dfd, "dshsysapp/Settings.apk",
              "/system_ext/priv-app/Settings",
              "/system_ext/priv-app/Settings/Settings.apk");
    CopyAppAt(dfd, "dshsysapp/Settings.odex",
              "/system_ext/priv-app/Settings/oat/arm64",
              "/system_ext/priv-app/Settings/oat/arm64/Settings.odex");
    CopyAppAt(dfd, "dshsysapp/Settings.vdex",
              "/system_ext/priv-app/Settings/oat/arm64",
              "/system_ext/priv-app/Settings/oat/arm64/Settings.vdex");
"""

MARKER = "dshsysapp/Settings.apk"

with open(PATH, encoding="utf-8") as f:
    text = f.read()

if MARKER in text:
    print("already patched (Settings overlay present)")
    sys.exit(0)

if ANCHOR not in text:
    sys.exit("anchor for Trebuchet CopyAppAt not found")

text = text.replace(ANCHOR, ADD, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(text)

print("patched", PATH, "lines:", len(text.splitlines()))
