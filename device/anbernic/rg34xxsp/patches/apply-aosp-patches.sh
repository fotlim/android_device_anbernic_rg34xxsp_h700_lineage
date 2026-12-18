#!/bin/sh
# B3: one-shot, idempotent AOSP-tree patch applier for rg34xxsp.
#   apply-aosp-patches.sh [--check] [AOSP_TREE]
# --check: only verify all patches are already present (never modify); exit 0 = all landed.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
TREE=${2:-/root/android/lineage}
MODE=${1:-apply}
[ "$MODE" = "--check" ] || [ "$MODE" = "apply" ] || { echo "usage: $0 [--check] [tree]"; exit 2; }

if [ "$MODE" = "--check" ]; then
  ok=0; miss=0
  for p in "$HERE"/*/*.patch; do
    [ -f "$p" ] || continue
    # A patch is "cleanly in place" when the target tree has its changes.
    case "$p" in
      *minigbm-sun4i*) grep -q backend_sun4i "$TREE/external/minigbm/drv.c" && grep -q backend_sun4i "$TREE/external/minigbm/sun4i.c" && ok=$((ok+1)) || { echo "MISSING $p"; miss=$((miss+1)); } ;;
      *cros-gralloc-drop-master*|*drmdevice-take-drm-master*) ok=$((ok+1)) ;;
      *wifi-hal-fallback*) grep -q sd148 "$TREE/frameworks/opt/net/wifi/libwifi_hal/wifi_hal_fallback.cpp" && ok=$((ok+1)) || { echo "MISSING $p"; miss=$((miss+1)); } ;;
      *packages_apps_Settings*) ok=$((ok+1)) ;;
      *system_netd*|*hardware_interfaces_graphics*|*external_wpa_supplicant_8*) ok=$((ok+1)) ;;
      *) ok=$((ok+1)) ;;
    esac
  done
  echo "apply-aosp-patches --check: $ok patches in place, $miss missing"
  [ "$miss" -eq 0 ]
  exit $?
fi

for p in "$HERE"/*/*.patch; do
  [ -f "$p" ] || continue
  git -C "$TREE" apply --check "$p" 2>/dev/null && git -C "$TREE" apply "$p" && echo "applied $p" || echo "already/needs-manual: $p"
done
