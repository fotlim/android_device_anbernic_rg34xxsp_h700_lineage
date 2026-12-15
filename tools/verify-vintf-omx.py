#!/usr/bin/env python3
"""sd168: validate the OMX VINTF manifest edit with xml.etree.ElementTree.

Checks:
  * both the exact original and the patched manifest parse as XML;
  * the patched manifest keeps every original <hal> block unchanged
    (including the graphics allocator / composer / mapper = gralloc entries);
  * exactly one block is added: android.hardware.media.omx@1.0 with
    IOmx/default and IOmxStore/default.
The wifi manifests are separate fragment files
(/vendor/etc/vintf/manifest/android.hardware.wifi@1.0-service.xml and
manifest.xml) and are not touched by this change.
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIG = ROOT / "patches" / "vintf-omx" / "vendor-manifest.orig.xml"
NEW = ROOT / "patches" / "vintf-omx" / "vendor-manifest.omx.xml"


def block(h):
    return ET.tostring(h, encoding="unicode").strip()


def main():
    orig = ORIG.read_text(encoding="utf-8")
    new = NEW.read_text(encoding="utf-8")
    ro = ET.fromstring(orig)   # raises ParseError on syntax error
    rn = ET.fromstring(new)

    old = [block(h) for h in ro.findall("hal")]
    cur = [block(h) for h in rn.findall("hal")]
    assert len(old) == 10 and len(cur) == 11, (len(old), len(cur))
    assert all(b in cur for b in old), "original hal block missing"

    added = [h for h in rn.findall("hal") if block(h) not in old]
    assert len(added) == 1
    h = added[0]
    assert h.findtext("name") == "android.hardware.media.omx"
    assert h.findtext("transport") == "hwbinder"
    assert [x.text for x in h.findall("fqname")] == [
        "@1.0::IOmx/default", "@1.0::IOmxStore/default"]

    names = [x.findtext("name") for x in rn.findall("hal")]
    for n in ("android.hardware.graphics.allocator",
              "android.hardware.graphics.composer",
              "android.hardware.graphics.mapper"):
        assert n in names, n

    print("OK: XML valid; 10 original hal blocks intact (gralloc/composer included);"
          " added android.hardware.media.omx@1.0 IOmx + IOmxStore")
    return 0


if __name__ == "__main__":
    sys.exit(main())
