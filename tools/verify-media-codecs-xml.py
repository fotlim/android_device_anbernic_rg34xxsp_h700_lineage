#!/usr/bin/env python3
"""sd169: validate the self-contained media_codecs XML files with xml.etree."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "patches" / "media-codecs" / "media_codecs.xml"
PERF = ROOT / "patches" / "media-codecs" / "media_codecs_performance.xml"

EXPECTED = 27


def main():
    media = MEDIA.read_text(encoding="utf-8")
    perf = PERF.read_text(encoding="utf-8")
    for label, text in (("media_codecs.xml", media), ("media_codecs_performance.xml", perf)):
        root = ET.fromstring(text)  # raises on syntax error
        assert root.tag == "MediaCodecs", (label, root.tag)
        assert not list(root.iter("Include")), label + ": Include present"
        assert "href" not in text, label + ": href present"

    root = ET.fromstring(media)
    names = [e.get("name") for e in root.iter("MediaCodec")]
    assert len(names) == EXPECTED and len(set(names)) == EXPECTED
    assert all(n.startswith("OMX.google.") for n in names), [n for n in names if not n.startswith("OMX.google.")]
    assert len(root.findall("Decoders/MediaCodec")) == 18
    assert len(root.findall("Encoders/MediaCodec")) == 9
    print("OK: media_codecs.xml syntax valid, self-contained (no Include/href),"
          " 27 OMX.google.* components (18 dec, 9 enc); performance valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
