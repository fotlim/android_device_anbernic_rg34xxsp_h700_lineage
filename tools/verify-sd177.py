#!/usr/bin/env python3
"""sd177: static checks for the audio-finish round (volume keys, ringtone, headphone)."""
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "patches" / "audio-hal" / "audio_policy_configuration.xml"
CONFIG = ROOT / "device" / "anbernic" / "rg34xxsp" / "overlay" / "frameworks" / "base" / "core" / "res" / "res" / "values" / "config.xml"
HAL = ROOT / "patches" / "audio-hal" / "audio_primary_rg34xxsp.c"
SNAP = ROOT / "patches" / "patch-live-snapshot.py"
AHAL = ROOT / "patches" / "patch-audio-hal.py"
FIN = ROOT / "patches" / "patch-sd177-audio-finish.py"


def main():
    root = ET.parse(POLICY).getroot()
    tags = [p.attrib.get("tagName") for p in root.findall(".//devicePort")]
    assert "Speaker" in tags and "Headphone" in tags, tags
    assert any(p.attrib.get("tagName") == "Headphone"
               and p.attrib.get("type") == "AUDIO_DEVICE_OUT_WIRED_HEADPHONE"
               for p in root.findall(".//devicePort"))
    assert any(r.attrib.get("sink") == "Headphone" for r in root.findall(".//route"))

    assert 'config_useDevInputEventForAudioJack' in CONFIG.read_text(encoding="utf-8")
    assert '<bool name="config_useDevInputEventForAudioJack">true</bool>' in CONFIG.read_text(encoding="utf-8")

    c = HAL.read_text(encoding="utf-8")
    for needle in ("rg_handle_routing_string", "rg_apply_route", "Speaker Switch",
                   "AUDIO_DEVICE_OUT_WIRED_HEADPHONE"):
        assert needle in c, needle

    s = SNAP.read_text(encoding="utf-8")
    assert "grep -E 'Frames written|Total writes|Hal stream dump' /metadata/dsh/dsh-af-late.txt" in s
    assert "headphone switch state (sd177)" in s

    a = AHAL.read_text(encoding="utf-8")
    assert "ro.config.ringtone=Ring_Synth_04.ogg" in a
    assert "vendor-overlay/framework-res.apk" in a
    assert "kGpioKeysVolumeKl" in FIN.read_text(encoding="utf-8")
    print("OK: sd177 audio-finish statics (volume keylayout, ringtone prop, headphone route, grep TODO)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
