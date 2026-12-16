#!/usr/bin/env python3
"""sd175: no pipe-to-head on audio_flinger dumpsys (SIGPIPE kills audio HAL)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / "patches" / "patch-live-snapshot.py"


def main():
    s = SNAP.read_text(encoding="utf-8")
    assert "dumpsys media.audio_flinger 2>&1 | head" not in s
    assert "dumpsys media.audio_flinger > /tmp/dsh-af.txt" in s
    assert "dumpsys media.audio_flinger > /tmp/dsh-af-late.txt" in s
    assert "sed -n '1,50p' /tmp/dsh-af.txt" in s
    assert "sed -n '1,80p' /tmp/dsh-af-late.txt" in s
    print("OK: sd175 audio_flinger dumps go through a temp file, not a pipe to head")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
