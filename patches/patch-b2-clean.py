#!/usr/bin/env python3
"""sd185-b2: remove first_stage_init blocks for assets moved to the device tree.

Batch 2 (first clean super.img + slim initrd): Settings, Mesa, framework-res
and the B1 static file publications must no longer patch the image from the
first stage -- the normal build (system/vendor images) now provides them.
Run at the END of patches/apply.sh so the rest of the chain stays intact.

This script only edits text (no imports), is idempotent via its own marker:
it asserts every expected block exists before cutting it.
"""
import re
import sys

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"

STATIC_PATHS = [
    "/system/etc/permissions/android.hardware.wifi.xml",
    "/system/etc/permissions/android.software.webview.xml",
    "/vendor/etc/vintf/manifest.xml",
    "/vendor/etc/media_codecs.xml",
    "/vendor/etc/media_codecs_performance.xml",
    "/vendor/etc/init/89-dsh-hwc-tune.rc",
    "/vendor/etc/init/88-dsh-c2-tune.rc",
    "/vendor/etc/audio_policy_configuration.xml",
    "/vendor/etc/audio_effects.xml",
    "/vendor/etc/init/90-dsh-audio-hal.rc",
    "/vendor/etc/dsh-audio-route.sh",
    "/vendor/usr/keylayout/gpio-keys-volume.kl",
    "/vendor/etc/init/91-dsh-joymouse.rc",
    "/vendor/etc/init/90-dsh-drmserver.rc",
]

STATIC_CONSTS = [
    "kAudioPolicyConfigXml", "kAudioEffectsConfigXml", "kAudioHalRc", "kAudioRouteSh",
    "kGpioKeysVolumeKl", "kVintfManifestOmx", "kMediaCodecsXml", "kMediaCodecsPerformanceXml",
    "kHwcTuneRc", "kC2TuneRc", "kWebViewFeatureXml", "kWifiFeatureXml",
    "kJoyMouseRc", "kDrmServerRc",
]


def cut_range(s, start, end, what):
    i = s.find(start)
    if i < 0:
        sys.exit("b2-clean: start anchor missing: " + what)
    j = s.find(end, i + len(start))
    if j < 0:
        sys.exit("b2-clean: end anchor missing: " + what)
    return s[:i] + s[j:]


def cut_stmt(s, needle):
    """Cut from the line start containing needle through the line ending in ';\n'."""
    i = s.find(needle)
    if i < 0:
        sys.exit("b2-clean: statement missing: " + needle)
    start = s.rfind("\n", 0, i) + 1
    end = s.find(";\n", i)
    if end < 0:
        sys.exit("b2-clean: statement terminator missing: " + needle)
    return s[:start] + s[end + 2:]


def cut_const(s, name):
    m = re.search(r"^const char " + re.escape(name) + r"\[\]\s*=\s*", s, re.M)
    if not m:
        sys.exit("b2-clean: const missing: " + name)
    i = m.start()
    j = s.find("\n", s.find(";\n", m.end()))
    if j < 0:
        j = len(s)
    else:
        j += 1
    return s[:i] + s[j:]


def restore_wifi_shim():
    """sd185-b2: wifi_hal_fallback.cpp was the original NOT_SUPPORTED stub in
    the source tree; without the sd148 shim WiFi dies at HAL init.  Re-assert
    the shipped shim (idempotent byte compare) so it cannot be lost again."""
    src = "/root/repo/patches/wifi-hal/wifi_hal_fallback.cpp"
    dst = "/root/android/lineage/frameworks/opt/net/wifi/libwifi_hal/wifi_hal_fallback.cpp"
    a = open(src, "rb").read()
    b = open(dst, "rb").read()
    if b != a:
        open(dst, "wb").write(a)
        print("b2-clean: restored wifi_hal_fallback.cpp shim")
    if b"sd148" not in open(dst, "rb").read():
        sys.exit("b2-clean: wifi_hal_fallback shim marker missing")


def disable_swiftshader():
    """Soong has old libEGL_swiftshader/libGLESv2_swiftshader modules which
    still define install rules for the same egl paths.  Disable the two old
    modules so the Mesa 23.3.6 cc_prebuilt_library_shared modules own those
    output paths (sd185-b2)."""
    p = "/root/android/lineage/external/swiftshader/src/Android.bp"
    t = open(p, encoding="utf-8").read()
    if "sd185-b2: disabled old SwiftShader" in t:
        return
    for nm in ("libEGL_swiftshader", "libGLESv2_swiftshader"):
        old = 'cc_library_shared {\n    name: "%s",\n' % nm
        new = old + '    // sd185-b2: disabled old SwiftShader (replaced by Mesa 23.3.6 prebuilt).\n    enabled: false,\n'
        if old not in t:
            sys.exit("b2-clean: swiftshader module block missing: " + nm)
        t = t.replace(old, new, 1)
    open(p, "w", encoding="utf-8").write(t)


def main():
    disable_swiftshader()
    restore_wifi_shim()
    with open(PATH, encoding="utf-8") as f:
        s = f.read()

    if "sd185-b2-clean: stripped" in s:
        print("b2-clean: already stripped")
        return 0

    # 1) Settings 18.6 MB block in PublishSystemApp.
    s = cut_range(s,
                  "    // sd155: patched Settings (video preview disabled -> no ANR). See",
                  "    // sd127: remap the gamepad",
                  "Settings block")

    # 2) Mesa 23.3.6 copy calls (6) in PublishMesa; leave rc/hwcomposer bits.
    for needle in ('CopyAppAt(dfd, "vendor-overlay/mesa_egl.so"',
                   'CopyAppAt(dfd, "vendor-overlay/mesa_glesv2.so"',
                   'CopyAppAt(dfd, "vendor-overlay/mesa_panfrost_dri.so"',
                   'CopyAppAt(dfd, "vendor-overlay/libglapi.so"',
                   'CopyAppAt(dfd, "vendor-overlay/libc++_shared.so"',
                   'CopyAppAt(dfd, "vendor-overlay/libdrm.so"'):
        s = cut_stmt(s, needle)
    # Remove the same names from the diagnostic kCheck list so it does not log
    # stat errors for files that intentionally no longer exist in initramfs.
    for nm in ("mesa_egl.so", "mesa_glesv2.so", "mesa_panfrost_dri.so", "libglapi.so"):
        s = s.replace('            "vendor-overlay/%s",\n' % nm, "")

    # 3) framework-res overlay block at end of PublishAudioHalFiles.
    s = cut_range(s,
                  "    // sd177: rebuilt framework-res.apk carries config_useDevInputEventForAudioJack=true,",
                  "    return ok64 && ok32;",
                  "framework-res block")

    # 4) B1 static file publications (14 PublishTextFile calls) and constants.
    for p in STATIC_PATHS:
        rx = re.compile(r'[ \t]*PublishTextFile\("' + re.escape(p) + r'"[^;]*?\);\n')
        s, n = rx.subn("", s)
        if n != 1:
            sys.exit("b2-clean: PublishTextFile count %d for %s" % (n, p))
    for name in STATIC_CONSTS:
        s = cut_const(s, name)

    # marker near top (C comment fine)
    s = "// sd185-b2-clean: stripped Settings/mesa/framework-res + B1 static publish blocks\n" + s
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(s)
    print("b2-clean: stripped; lines now", len(s.splitlines()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
