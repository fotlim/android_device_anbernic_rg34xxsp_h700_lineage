#!/usr/bin/env python3
"""sd176: audio_flinger dumps use /metadata/dsh (no /tmp at runtime), first 80 lines."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / "patches" / "patch-live-snapshot.py"


def main():
    s = SNAP.read_text(encoding="utf-8")
    assert "> /tmp/dsh-af" not in s
    assert "dumpsys media.audio_flinger > /metadata/dsh/dsh-af.txt 2>&1" in s
    assert "sed -n '1,80p' /metadata/dsh/dsh-af.txt" in s
    assert "dumpsys media.audio_flinger > /metadata/dsh/dsh-af-late.txt 2>&1" in s
    assert "sed -n '1,80p' /metadata/dsh/dsh-af-late.txt" in s
    assert "sed -n '1,50p' /metadata/dsh/dsh-af.txt" not in s
    print("OK: sd176 audio_flinger dumps use /metadata/dsh (exists at runtime), 80-line view")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
