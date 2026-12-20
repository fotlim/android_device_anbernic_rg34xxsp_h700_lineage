#!/bin/sh
# B3 (sd188-b3): first-stage patch chain RETIRED.
# All former static publishes now live in device/anbernic/rg34xxsp (device tree /
# source patches). AOSP tree patches: device/anbernic/rg34xxsp/patches/apply-aosp-patches.sh
# first_stage_init.cpp is restored to Android 11 pristine (337 lines, 0 patch).
echo "B3: legacy first-stage patch chain retired; use device/anbernic/rg34xxsp/patches/apply-aosp-patches.sh --check"
exit 0
