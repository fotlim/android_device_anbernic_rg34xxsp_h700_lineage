#!/usr/bin/env python3
"""sd171: xml.etree.ElementTree checks for the two new audio config files."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT / "patches" / "audio-hal"
POLICY = AUDIO / "audio_policy_configuration.xml"
EFFECTS = AUDIO / "audio_effects.xml"


def main():
    raw = POLICY.read_text(encoding="utf-8")
    assert "xi:include" not in raw, "policy must be self-contained: no xi:include"

    root = ET.fromstring(raw)
    assert root.tag == "audioPolicyConfiguration"
    assert root.attrib.get("version") == "1.0"
    mods = root.findall("./modules/module")
    assert len(mods) == 1 and mods[0].attrib.get("name") == "primary"
    assert mods[0].attrib.get("halVersion") == "3.0"
    assert mods[0].findtext("defaultOutputDevice") == "Speaker"
    assert [x.text for x in mods[0].findall("./attachedDevices/item")] == ["Speaker"]
    mp = mods[0].find("./mixPorts/mixPort")
    assert mp is not None and mp.attrib.get("role") == "source"
    assert "AUDIO_OUTPUT_FLAG_PRIMARY" in mp.attrib.get("flags", "")
    assert mp.find("profile").attrib.get("samplingRates") == "48000"
    assert mp.find("profile").attrib.get("channelMasks") == "AUDIO_CHANNEL_OUT_STEREO"
    assert mp.find("profile").attrib.get("format") == "AUDIO_FORMAT_PCM_16_BIT"
    dp = mods[0].find("./devicePorts/devicePort")
    assert dp is not None and dp.attrib.get("tagName") == "Speaker"
    assert dp.attrib.get("type") == "AUDIO_DEVICE_OUT_SPEAKER" and dp.attrib.get("role") == "sink"
    rt = mods[0].find("./routes/route")
    assert rt is not None and rt.attrib.get("sink") == "Speaker"
    assert rt.attrib.get("sources") == "primary output"

    # sd172: the same file must carry the flattened legacy volume tables
    # (parseLegacyVolumes() in EngineConfig.cpp reads <volume> from this file);
    # without it AudioService's index range is 0 and the volume slider cannot move.
    vols = root.findall("./volumes/volume")
    refs = root.findall("./volumes/reference")
    streams = {x.attrib.get("stream") for x in vols}
    for need in ("AUDIO_STREAM_MUSIC", "AUDIO_STREAM_RING",
                 "AUDIO_STREAM_ALARM", "AUDIO_STREAM_SYSTEM"):
        assert need in streams, need
    assert len(vols) == 70 and len(refs) == 15, (len(vols), len(refs))
    assert "DEFAULT_MEDIA_VOLUME_CURVE" in {r.attrib.get("name") for r in refs}

    e = ET.fromstring(EFFECTS.read_text(encoding="utf-8"))
    assert e.tag.rsplit("}", 1)[-1] == "audio_effects_conf"
    assert e.attrib.get("version") == "2.0"
    ns = "{http://schemas.android.com/audio/audio_effects_conf/v2_0}"
    libs = e.findall("./" + ns + "libraries/" + ns + "library")
    fx = e.findall("./" + ns + "effects/" + ns + "effect")
    # sd174: the empty config (sd171) made AudioFxService crash (Equalizer cannot be
    # created); the vendor image has the six soundfx libraries, so use the AOSP
    # full audio_effects.xml which loads them and defines the 12 standard effects.
    assert len(libs) == 6 and len(fx) == 12, (len(libs), len(fx))
    assert "bundle" in {x.attrib.get("name") for x in libs}
    assert any(x.attrib.get("name") == "equalizer" for x in fx)

    print("OK: audio_policy_configuration.xml self-contained (1 primary module, Speaker 48k/16bit/stereo, "
          "70 volume + 15 reference entries); audio_effects.xml loads 6 soundfx libraries / 12 effects")
    return 0


if __name__ == "__main__":
    sys.exit(main())
