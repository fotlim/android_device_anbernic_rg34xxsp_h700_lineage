#!/usr/bin/env python3
"""sd177: audio finish -- gpio-keys-volume keylayout.

The kernel gpio-keys-volume device (PE1=KEY_VOLUMEUP 115, PE2=KEY_VOLUMEDOWN 114)
has no name-specific .kl; InputReader falls back to Generic.kl. Add an explicit
/vendor/usr/keylayout/gpio-keys-volume.kl (the name-resolution path is
/vendor/usr/keylayout/<canonical input device name>.kl) so the mapping is owned
by this device and does not depend on Generic.kl.
"""
import sys

FSI = "/root/android/lineage/system/core/init/first_stage_init.cpp"
MARKER = "kGpioKeysVolumeKl"


def main():
    with open(FSI, "r", encoding="utf-8") as f:
        text = f.read()

    if MARKER in text:
        print("already patched (%s present), nothing to do" % MARKER)
        return 0

    block = (
        "// sd177: gpio-keys-volume (PE1=KEY_VOLUMEUP 115, PE2=KEY_VOLUMEDOWN 114)\n"
        "// has no name-specific .kl; make the mapping explicit in /vendor.\n"
        "const char kGpioKeysVolumeKl[] =\n"
        '    "key 114 VOLUME_DOWN\\n"\n'
        '    "key 115 VOLUME_UP\\n";\n\n'
    )
    anchor = "void PublishServiceRcOverrides() {"
    if anchor not in text:
        sys.exit("patch-sd177: PublishServiceRcOverrides anchor not found")
    text = text.replace(anchor, block + anchor, 1)

    copy_anchor = ('                  "/vendor/usr/keylayout/Vendor_484b_Product_14df.kl");\n')
    if copy_anchor not in text:
        sys.exit("patch-sd177: keylayout CopyAppAt anchor not found")
    text = text.replace(
        copy_anchor,
        copy_anchor +
        '        PublishTextFile("/vendor/usr/keylayout/gpio-keys-volume.kl", kGpioKeysVolumeKl, 0644);\n',
        1,
    )

    with open(FSI, "w", encoding="utf-8") as f:
        f.write(text)
    print("patched", FSI, "lines:", len(text.splitlines()), "; sd177 gpio-keys-volume keylayout added")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
