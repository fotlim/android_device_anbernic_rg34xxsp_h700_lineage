#!/bin/bash
# B3: real AOSP-tree patch verifier / applier for rg34xxsp.
#   apply-aosp-patches.sh [--check|apply] [AOSP_TREE]
#
# --check only: for every patch and its owning sub-repository, run the real
#              `git -C <subrepo> apply --reverse --check <patch>`; exit 0 only
#              when every patch is exactly in place.  It never modifies files.
# apply:       idempotent; already-present patches are reported, otherwise the
#              patch is checked and applied in its sub-repository.
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
MODE=${1:-apply}
TREE=${2:-${AOSP_TREE:-$HOME/android/lineage}}
EXPECTED_TOTAL=16

if [ "$MODE" != "--check" ] && [ "$MODE" != "apply" ]; then
    echo "usage: $0 [--check|apply] [AOSP_TREE]" >&2
    exit 2
fi

repo_for_dir() {
    case "$1" in
        external_drm_hwcomposer)       echo external/drm_hwcomposer ;;
        external_minigbm)              echo external/minigbm ;;
        external_swiftshader)          echo external/swiftshader ;;
        external_wpa_supplicant_8)     echo external/wpa_supplicant_8 ;;
        frameworks_av)                 echo frameworks/av ;;
        frameworks_base)               echo frameworks/base ;;
        frameworks_opt_net_wifi)       echo frameworks/opt/net/wifi ;;
        hardware_interfaces_graphics)  echo hardware/interfaces ;;
        packages_apps_Settings)        echo packages/apps/Settings ;;
        system_netd)                   echo system/netd ;;
        *) return 1 ;;
    esac
}

total=0
failed=0
repos=0

for d in "$HERE"/*/; do
    [ -d "$d" ] || continue
    name=${d%/}
    name=${name##*/}
    if ! rel=$(repo_for_dir "$name"); then
        echo "FAIL $name: no sub-repository mapping" >&2
        failed=$((failed + 1))
        continue
    fi
    if [ ! -d "$TREE/$rel" ]; then
        echo "FAIL $name: missing sub-repository $TREE/$rel" >&2
        failed=$((failed + 1))
        continue
    fi
    n=0
    rbad=0
    for p in "$d"*.patch; do
        [ -f "$p" ] || continue
        total=$((total + 1))
        n=$((n + 1))
        if [ "$MODE" = "--check" ]; then
            if git -C "$TREE/$rel" apply --reverse --check "$p"; then
                echo "PASS $name/$(basename "$p")"
            else
                echo "FAIL $name/$(basename "$p")"
                failed=$((failed + 1))
                rbad=1
            fi
        else
            if git -C "$TREE/$rel" apply --reverse --check "$p" >/dev/null 2>&1; then
                echo "already $name/$(basename "$p")"
            elif git -C "$TREE/$rel" apply --check "$p" && git -C "$TREE/$rel" apply "$p"; then
                echo "applied $name/$(basename "$p")"
            else
                echo "FAIL $name/$(basename "$p")"
                failed=$((failed + 1))
                rbad=1
            fi
        fi
    done
    if [ "$n" -eq 0 ]; then
        echo "FAIL $name: no patch files" >&2
        failed=$((failed + 1))
    elif [ "$rbad" -eq 0 ]; then
        repos=$((repos + 1))
        echo "REPO $name: $n patches OK"
    else
        echo "REPO $name: FAILED"
    fi
done

if [ "$total" -ne "$EXPECTED_TOTAL" ]; then
    echo "FAIL expected $EXPECTED_TOTAL patch files, found $total" >&2
    failed=$((failed + 1))
fi

if [ "$MODE" = "--check" ]; then
    echo "apply-aosp-patches --check: $total patches in $repos repos, $failed failures (expected $EXPECTED_TOTAL)"
else
    echo "apply-aosp-patches apply: $total patches in $repos repos, $failed failures (expected $EXPECTED_TOTAL)"
fi
[ "$failed" -eq 0 ]
