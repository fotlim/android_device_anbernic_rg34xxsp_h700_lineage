#!/usr/bin/env python3
"""sd165: declare FEATURE_WEBVIEW so the framework does not crash in WebViewFactory.

AOSP 11 WebViewFactory.getProvider(WebViewFactory.java:242) calls
isWebViewSupported() = PackageManager.hasSystemFeature(FEATURE_WEBVIEW).
This product declares no android.software.webview permission XML, so
FEATURE_WEBVIEW is false and every WebView use throws
UnsupportedOperationException (39 logcat lines / 8 FATAL on the last boot).
SystemServer also never registers the webviewupdate service (hence the
WebViewUpdateServiceWrapper NPE fixed in patch-settings-webview-npe.py).

Fix: publish /system/etc/permissions/android.software.webview.xml from the
first stage, exactly like patch-wifi-feature.py publishes the wifi XML.
"""

import sys

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"

FEATURE_XML = '''// sd165: see patches/patch-webview-feature.py.
const char kWebViewFeatureXml[] =
    "<?xml version=\\"1.0\\" encoding=\\"utf-8\\"?>\\n"
    "<permissions>\\n"
    "    <feature name=\\"android.software.webview\\" />\\n"
    "</permissions>\\n";

'''

FUNC_ANCHOR = "void PublishServiceRcOverrides() {"

PUBLISH_ANCHOR = (
    '    PublishTextFile("/system/etc/permissions/android.hardware.wifi.xml", kWifiFeatureXml,\n'
    '                    0644);\n'
)

PUBLISH_ADD = PUBLISH_ANCHOR + (
    '    PublishTextFile("/system/etc/permissions/android.software.webview.xml",\n'
    '                    kWebViewFeatureXml, 0644);\n'
)


def main():
    with open(PATH, encoding="utf-8") as f:
        text = f.read()

    if "kWebViewFeatureXml" in text:
        print("already patched (kWebViewFeatureXml present), nothing to do")
        return 0

    if FUNC_ANCHOR not in text:
        sys.exit("anchor for the consts not found")
    text = text.replace(FUNC_ANCHOR, FEATURE_XML + FUNC_ANCHOR, 1)

    if PUBLISH_ANCHOR not in text:
        sys.exit("anchor for the wifi feature publish not found")
    text = text.replace(PUBLISH_ANCHOR, PUBLISH_ADD, 1)

    # sd166: put libwebviewchromium_plat_support.so back into kPublicLibraries
    # (sd45 removed it when the library was missing; now it exists via
    # patch-system-app-overlay's /system/lib64 overlay).
    if 'libwebviewchromium_plat_support.so\\n' not in text:
        a = '    "libvulkan.so\\n"\n'
        if a not in text:
            sys.exit("anchor for the public libraries list not found")
        text = text.replace(a, a + '    "libwebviewchromium_plat_support.so\\n"\n', 1)

    with open(PATH, "w", encoding="utf-8") as f:
        f.write(text)
    print("patched", PATH, "lines:", len(text.splitlines()),
          "; FEATURE_WEBVIEW xml published")
    return 0


if __name__ == "__main__":
    sys.exit(main())
