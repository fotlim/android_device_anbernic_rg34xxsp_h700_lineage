#!/usr/bin/env python3
"""sd174: static checks for the ftruncate64 policy addition and full audio_effects.xml."""
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
FILTER = ROOT / "patches" / "patch-public-libs-filter.py"
EFFECTS = ROOT / "patches" / "audio-hal" / "audio_effects.xml"
SNAP = ROOT / "patches" / "patch-live-snapshot.py"


def main():
    t = FILTER.read_text(encoding="utf-8")
    for needle in ("ftruncate64: 1", "ftruncate: 1", "fcntl: 1", "memfd_create: 1"):
        assert needle in t, needle

    root = ET.parse(EFFECTS).getroot()
    ns = "{http://schemas.android.com/audio/audio_effects_conf/v2_0}"
    assert len(root.findall("./" + ns + "libraries/" + ns + "library")) == 6
    assert len(root.findall("./" + ns + "effects/" + ns + "effect")) == 12
    assert any(e.attrib.get("name") == "equalizer" for e in root.findall("./" + ns + "effects/" + ns + "effect"))

    s = SNAP.read_text(encoding="utf-8")
    assert "live-vendor-mediaextractor.policy" in s
    assert "ftruncate64:" in s
    print("OK: sd174 ftruncate64 policy addition + full audio_effects.xml (6 libraries / 12 effects)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
