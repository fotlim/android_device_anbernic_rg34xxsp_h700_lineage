#!/usr/bin/env python3
"""sd171: a real tinyalsa primary Audio HAL, its policy/effects xml and rc.

The 5.0 HIDL audio stack in the image is complete except for the device side:
  /vendor/bin/hw/android.hardware.audio.service     32-bit service (already shipped)
  /vendor/lib/hw/android.hardware.audio@5.0-impl.so 32-bit impl (already shipped)
  /vendor/lib64/hw/android.hardware.audio@5.0-impl.so 64-bit impl (already shipped)

What is missing is the legacy-hw module that 5.0-impl loads with
hw_get_module_by_class("audio", "primary"):
  /vendor/lib/hw/audio.primary.rg34xxsp.so       (the 32-bit service's ABI)
  /vendor/lib64/hw/audio.primary.rg34xxsp.so
plus /vendor/etc/audio_policy_configuration.xml and /vendor/etc/audio_effects.xml.

The module source (patches/audio-hal/audio_primary_rg34xxsp.c) is a real
tinyalsa output HAL -- out_write() calls pcm_open(0,0,PCM_OUT,&cfg)+pcm_write()
at 48 kHz / PCM_16_BIT / stereo.  It is NOT the hardware/libhardware/modules/
audio stub (which only sleeps).  This script installs its build files into the
device tree (device/anbernic/rg34xxsp/audio_hal/) and adds
audio.primary.rg34xxsp to PRODUCT_PACKAGES.

This script also edits system/core/init/first_stage_init.cpp (in the same
insert-only style as the other patch-*.py):
  * kAudioPolicyConfigXml / kAudioEffectsConfigXml / kAudioHalRc literals; 
    publishes the two xml files and /vendor/etc/init/90-dsh-audio-hal.rc
    (chmod 0666 /dev/snd/* on boot, setprop ro.hardware.audio.primary)
  * appends ro.hardware.audio.primary=rg34xxsp to PublishPropDefault
  * PublishAudioHalFiles(dfd): publishes both 32/64 .so from the initramfs
    vendor-overlay via CopyFromRamdisk (and overlays /vendor/lib/hw for 32-bit)
"""
import os
import shutil
import sys

TREE = "/root/android/lineage"
FSI = TREE + "/system/core/init/first_stage_init.cpp"
DEV = TREE + "/device/anbernic/rg34xxsp"
AUDIO_DIR = DEV + "/audio_hal"
HERE = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(HERE, "audio-hal")

MARKER = "kAudioHalRc"
FUNC_ANCHOR = "void PublishServiceRcOverrides() {"
CALL_ANCHOR = '    PublishTextFile("/vendor/etc/init/88-dsh-c2-tune.rc", kC2TuneRc, 0644);\n'
CALL_ADD = CALL_ANCHOR + (
    '    PublishTextFile("/vendor/etc/audio_policy_configuration.xml", kAudioPolicyConfigXml, 0644);\n'
    '    PublishTextFile("/vendor/etc/audio_effects.xml", kAudioEffectsConfigXml, 0644);\n'
    '    PublishTextFile("/vendor/etc/init/90-dsh-audio-hal.rc", kAudioHalRc, 0644);\n'
    '    PublishTextFile("/vendor/etc/dsh-audio-route.sh", kAudioRouteSh, 0755);\n'
)

PROP_ANCHOR = '    text += "debug.stagefright.ccodec=0\\n";\n'
PROP_ADD = PROP_ANCHOR + (
    '    // sd171: lets hw_get_module_by_class("audio", "primary") prefer audio.primary.rg34xxsp.so\n'
    '    text += "ro.hardware.audio.primary=rg34xxsp\\n";\n'
    '    // sd177: RingtoneManager.ensureDefaultRingtones() reads ro.config.ringtone;\n'
    '    // without it TYPE_RINGTONE queries DISPLAY_NAME="" and no default is set.\n'
    '    text += "ro.config.ringtone=Ring_Synth_04.ogg\\n";\n'
)

CALL_GRAPHICS = "    PublishVendorGraphics(dfd);\n"
CALL_GRAPHICS_ADD = CALL_GRAPHICS + "    PublishAudioHalFiles(dfd);\n"

HAL_FILES_BLOCK = r'''// sd171: the audio service is 32-bit, so the real tinyalsa primary HAL is
// carried in the initramfs vendor-overlay and copied into both ABI dirs.
// /vendor/lib64/hw is already overlaid by PublishVendorGraphics; the 32-bit
// directory needs its own overlay because /vendor is read-only.
bool PublishAudioHalFiles(int dfd) {
    if (dfd < 0) {
        pubnote("audio-hal: no ramdisk handle, skipping audio.primary.rg34xxsp");
        return false;
    }
    bool ok64 = CopyFromRamdisk(dfd, "vendor-overlay/lib64/hw/audio.primary.rg34xxsp.so",
                                 "/vendor/lib64/hw/audio.primary.rg34xxsp.so", 0644);
    bool ov32 = OverlayDir("/vendor/lib/hw", "/dev/vg_lib32_upper", "/dev/vg_lib32_work");
    bool ok32 = false;
    if (ov32) {
        ok32 = CopyFromRamdisk(dfd, "vendor-overlay/lib/hw/audio.primary.rg34xxsp.so",
                               "/vendor/lib/hw/audio.primary.rg34xxsp.so", 0644);
    } else {
        pubnote("audio-hal: /vendor/lib/hw overlay failed");
    }
    pubnote("audio-hal: published audio.primary.rg34xxsp 64=%d 32=%d",
            ok64 ? 1 : 0, ok32 ? 1 : 0);
    // sd177: rebuilt framework-res.apk carries config_useDevInputEventForAudioJack=true,
    // so WiredAccessoryManager listens to the H616 codec jack's evdev SW switch.
    bool ovfw = OverlayDir("/system/framework", "/dev/sysfw_upper", "/dev/sysfw_work");
    if (ovfw) {
        chmod("/system/framework", 0755);
        chmod("/dev/sysfw_upper", 0755);
        chmod("/dev/sysfw_work", 0755);
    }
    bool okfw = ovfw && CopyFromRamdisk(dfd, "vendor-overlay/framework-res.apk",
                                         "/system/framework/framework-res.apk", 0644);
    pubnote("audio-hal: published framework-res (jack config) %d", okfw ? 1 : 0);
    return ok64 && ok32;
}

'''


def fail(msg):
    sys.exit("patch-audio-hal: " + msg)


def c_literal(text):
    out = []
    for line in text.splitlines():
        esc = line.replace("\\", "\\\\").replace('"', '\\"')
        out.append('    "%s\\n"\n' % esc)
    return "".join(out)


def read(name):
    with open(os.path.join(SRC_DIR, name), "r", encoding="utf-8", newline="") as f:
        return f.read()


def install_files():
    os.makedirs(AUDIO_DIR, exist_ok=True)
    for name in ("audio_primary_rg34xxsp.c", "Android.bp"):
        src = os.path.join(SRC_DIR, name)
        dst = os.path.join(AUDIO_DIR, name)
        with open(src, "rb") as f:
            data = f.read()
        old = None
        if os.path.exists(dst):
            with open(dst, "rb") as f:
                old = f.read()
        if old != data:
            with open(dst, "wb") as f:
                f.write(data)
            print("copied %s -> %s (%d bytes)" % (name, dst, len(data)))


def patch_device_mk():
    path = os.path.join(DEV, "device.mk")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    if "audio.primary.rg34xxsp" in text:
        return
    anchor = "    android.hardware.audio.effect@5.0-impl \\\n    libtinyalsa\n"
    if anchor not in text:
        fail("device.mk audio PRODUCT_PACKAGES anchor not found")
    repl = ("    android.hardware.audio.effect@5.0-impl \\\n"
            "    libtinyalsa \\\n"
            "    audio.primary.rg34xxsp\n")
    text = text.replace(anchor, repl, 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("device.mk: added audio.primary.rg34xxsp to PRODUCT_PACKAGES")


def main():
    with open(FSI, "r", encoding="utf-8") as f:
        text = f.read()

    install_files()
    patch_device_mk()

    if MARKER not in text:
        policy = read("audio_policy_configuration.xml")
        effects = read("audio_effects.xml")
        rc = ("on early-init\n"
              "    setprop ro.hardware.audio.primary rg34xxsp\n"
              "on boot\n"
              "    chmod 0666 /dev/snd/controlC0\n"
              "    chmod 0666 /dev/snd/pcmC0D0p\n"
              "    chmod 0666 /dev/snd/seq\n"
              "    chmod 0666 /dev/snd/timer\n"
              "    exec - root root -- /system/bin/sh /vendor/etc/dsh-audio-route.sh\n")
        route_sh = ("#!/system/bin/sh\n"
                    "# sd171: early speaker route init (same values as the snapshot diag block)\n"
                    "{\n"
                    "  echo \"== dsh audio route $(date) ==\"\n"
                    "  tinymix -D 0 \"DAC Playback Switch\" 1 1\n"
                    "  tinymix -D 0 \"DAC Reversed Playback Switch\" 0 0\n"
                    "  tinymix -D 0 \"DAC Playback Volume\" 63\n"
                    "  tinymix -D 0 \"Line Out Playback Switch\" 1 1\n"
                    "  tinymix -D 0 \"Line Out Playback Volume\" 31\n"
                    "  tinymix -D 0 \"Line Out Source Playback Route\" Stereo\n"
                    "  tinymix -D 0 \"Speaker Switch\" 1\n"
                    "  tinymix -D 0\n"
                    "} > /metadata/dsh/audio-route.log 2>&1\n")

        block = (
            "// sd171: self-contained AudioPolicy config (primary module + Speaker 48k/16bit/stereo,\n"
            "// no xi:include) and an empty audio_effects.xml (no missing soundfx libraries).\n"
            "const char kAudioPolicyConfigXml[] =\n"
            + c_literal(policy)
            + ";\n"
            "const char kAudioEffectsConfigXml[] =\n"
            + c_literal(effects)
            + ";\n"
            "// sd171: audio HAL rc: ro.hardware.audio.primary names the hw module and /dev/snd\n"
            "// is opened by the audioserver-group audio service -> 0666 for the device nodes.\n"
            "const char kAudioHalRc[] =\n"
            + c_literal(rc)
            + ";\n"
            "// sd171: early speaker route init; runs at on boot via 90-dsh-audio-hal.rc exec.\n"
            "const char kAudioRouteSh[] =\n"
            + c_literal(route_sh)
            + ";\n\n"
        )

        if FUNC_ANCHOR not in text:
            fail("anchor for PublishServiceRcOverrides not found")
        text = text.replace(FUNC_ANCHOR, block + FUNC_ANCHOR, 1)

        if CALL_ANCHOR not in text:
            fail("anchor for c2 tune rc publish not found")
        text = text.replace(CALL_ANCHOR, CALL_ADD, 1)

        if PROP_ANCHOR not in text:
            fail("anchor for ccodec prop line not found")
        text = text.replace(PROP_ANCHOR, PROP_ADD, 1)

        if CALL_GRAPHICS not in text:
            fail("anchor PublishVendorGraphics(dfd) not found")
        text = text.replace(CALL_GRAPHICS, CALL_GRAPHICS_ADD, 1)

        if "void PublishRamdiskFstab(DIR* ramdisk) {" not in text:
            fail("anchor PublishRamdiskFstab not found")
        text = text.replace("void PublishRamdiskFstab(DIR* ramdisk) {",
                            HAL_FILES_BLOCK + "void PublishRamdiskFstab(DIR* ramdisk) {", 1)

        with open(FSI, "w", encoding="utf-8") as f:
            f.write(text)
        print("patched", FSI, "lines:", len(text.splitlines()),
              "; sd171 audio HAL publications added")
    else:
        print("already patched (%s present), nothing to do" % MARKER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
