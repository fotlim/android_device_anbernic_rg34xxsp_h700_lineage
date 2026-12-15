#!/usr/bin/env python3
"""sd171: xml.etree.ElementTree check for the audio entries in the published
main /vendor/etc/vintf/manifest.xml (patches/vintf-omx/vendor-manifest.omx.xml).

The audio entries are already part of the stock main manifest and are the
5.0 pair that matches the shipped 5.0 service/impl:
  android.hardware.audio        @5.0::IDevicesFactory/default
  android.hardware.audio.effect @5.0::IEffectsFactory/default
For sd171 no manifest edit is needed; this script proves the entries are there
and that the other original blocks (gralloc/composer/.../media.omx) are intact.
Pass a directory (the extracted vendor image's /etc/vintf) to also check the
separate wifi fragment file is present and still declares android.hardware.wifi.
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "patches" / "vintf-omx" / "vendor-manifest.omx.xml"
ORIG = ROOT / "patches" / "vintf-omx" / "vendor-manifest.orig.xml"


def block(h):
    return ET.tostring(h, encoding="unicode").strip()


def main(argv):
    rn = ET.parse(MANIFEST).getroot()
    ro = ET.parse(ORIG).getroot()

    old = [block(h) for h in ro.findall("hal")]
    cur = [block(h) for h in rn.findall("hal")]
    assert len(old) == 10 and len(cur) == 11, (len(old), len(cur))
    assert all(b in cur for b in old), "original hal block missing"

    names = [h.findtext("name") for h in rn.findall("hal")]
    for required in ("android.hardware.graphics.allocator",
                     "android.hardware.graphics.composer",
                     "android.hardware.graphics.mapper",
                     "android.hardware.media.omx"):
        assert required in names, required
    assert len([n for n in names if n == "android.hardware.media.omx"]) == 1

    def fqs(name):
        hs = [h for h in rn.findall("hal") if h.findtext("name") == name]
        assert len(hs) == 1, name
        assert (hs[0].findtext("transport") or "") == "hwbinder"
        return [x.text for x in hs[0].findall("fqname")]

    assert fqs("android.hardware.audio") == ["@5.0::IDevicesFactory/default"]
    assert fqs("android.hardware.audio.effect") == ["@5.0::IEffectsFactory/default"]

    if len(argv) > 1:
        vintf = Path(argv[1])
        wifi = vintf / "manifest" / "android.hardware.wifi@1.0-service.xml"
        wr = ET.parse(wifi).getroot()
        assert any(h.findtext("name") == "android.hardware.wifi" for h in wr.findall("hal")), wifi
        print("wifi fragment intact:", wifi.name)

    print("OK: XML valid; 11 hal blocks (10 original + media.omx); "
          "audio@5.0 IDevicesFactory + audio.effect@5.0 IEffectsFactory present; "
          "gralloc/composer/omx intact")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
