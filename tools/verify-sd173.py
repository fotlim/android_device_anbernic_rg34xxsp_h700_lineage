#!/usr/bin/env python3
"""sd173: static checks for the vendor additional mediaextractor seccomp policy."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILTER = ROOT / "patches" / "patch-public-libs-filter.py"
SNAP = ROOT / "patches" / "patch-live-snapshot.py"


def main():
    t = FILTER.read_text(encoding="utf-8")
    for needle in (
        "mkdir -p /vendor/etc/seccomp_policy",
        "echo 'memfd_create: 1' > /vendor/etc/seccomp_policy/mediaextractor.policy",
        "chmod 0644 /vendor/etc/seccomp_policy/mediaextractor.policy",
    ):
        assert needle in t, needle
    # sd172's /system copy is not the file mediaextractor reads: main_extractorservice.cpp
    # kSystemSeccompPolicyPath = /apex/com.android.media/etc/seccomp_policy/mediaextractor.policy
    # and SetUpMinijail() appends the /vendor file as additional policy.
    assert "vendor mediaextractor.policy:" in t
    s = SNAP.read_text(encoding="utf-8")
    for needle in ("live-apex-mediaextractor.policy", "apex mediaextractor.policy:",
                   "vendor mediaextractor.policy:", "live-audio-late.txt",
                   "dumpsys media.audio_flinger (late)"):
        assert needle in s, needle
    print("OK: sd173 vendor mediaextractor seccomp policy + live-audio-late diagnostics present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
