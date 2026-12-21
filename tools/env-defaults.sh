# Portable defaults shared by the RG34XX-SP helper scripts.
# Every value is an environment override; source this file from a tool:
#   . "$(dirname "$0")/env-defaults.sh"

SCRIPT_DIR=${SCRIPT_DIR:-$(cd "$(dirname "$0")" && pwd)}
REPO_DIR=${REPO_DIR:-$(cd "$SCRIPT_DIR/.." && pwd)}
AOSP_TREE=${AOSP_TREE:-$HOME/android/lineage}
INITRAMFS_DIR=${INITRAMFS_DIR:-$HOME/initramfs-embed}
KERNEL_DIR=${KERNEL_DIR:-$HOME/rg34xxsp-kernel/linux}
KERNEL_WORK=${KERNEL_WORK:-$HOME/rg34xxsp-kernel}
ARTIFACTS_DIR=${ARTIFACTS_DIR:-$HOME/artifacts}
OUT_STAGE_DIR=${OUT_STAGE_DIR:-${OUT_DIR:-$AOSP_TREE/out}/target/product/rg34xxsp}
NDK_DIR=${NDK_DIR:-$HOME/ndk/android-ndk-r25c}
NDK_CROSS_FILE=${NDK_CROSS_FILE:-$HOME/ndk-aarch64.cross}
LIBDRM_SRC=${LIBDRM_SRC:-$HOME/libdrm-src/libdrm-2.4.120}
MESA_SRC=${MESA_SRC:-$HOME/mesa-src/mesa-23.3.6}
CCACHE_DIR=${CCACHE_DIR:-$HOME/.ccache}
WORKSPACE_DIR=${WORKSPACE_DIR:-$HOME/default-workspace}
DOWNLOADS_DIR=${DOWNLOADS_DIR:-$HOME/Downloads}
CARD_MOUNT=${CARD_MOUNT:-}
