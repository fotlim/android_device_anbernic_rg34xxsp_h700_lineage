#
# SPDX-License-Identifier: Apache-2.0
#
# device.mk -- Anbernic RG34XX-SP (Allwinner H700, 1 GiB) on LineageOS 18.1 / Android 11
#
# 这个文件里每一个 PRODUCT_PACKAGES 的模块名都必须在 18.1 树里真实存在，
# 否则 mka bacon 会在很久以后才报 "package X not found"。用
#     tools/verify-modules.py <aosp-root>
# 可以先全部体检一遍。HAL 命名在各代 Android 之间差别很大，别照抄 13/15 时代的
# 设备树（composer 的上限在 11 是 2.1/2.2，不是 2.4）。
#

$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/updatable_apex.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/developer_gsi_keys.mk)

# 1 GiB 内存的堆参数（AOSP 现成的 7" 平板档，比手搓 vm.heapsize 靠谱）
$(call inherit-product, frameworks/native/build/tablet-7in-hdpi-1024-dalvik-heap.mk)

DEVICE_PATH := device/anbernic/rg34xxsp

# ---------------------------------------------------------------------------
# 内核：树外编译的 prebuilt
# ---------------------------------------------------------------------------
# lineage-18.1 的 kernel.mk（vendor/lineage/build/tasks/kernel.mk）在
# TARGET_KERNEL_SOURCE 为空时会走 prebuilt 分支，把 TARGET_PREBUILT_KERNEL
# 拷到 $(PRODUCT_OUT)/kernel，boot.img 就从那里取内核（BoardConfig 里已经设了）。
#
# 所以这里**不要**再放 `PRODUCT_COPY_FILES += $(LOCAL_KERNEL):kernel`：
# 两个规则写同一个目标文件，kati 会报 overriding recipe。
#
# 内核是单体的（所有驱动内建），不加载 vendor_dlkm。

# ---------------------------------------------------------------------------
# rootdir / 配置
# ---------------------------------------------------------------------------
# fstab 进 ramdisk、ueventd.rc 进 /vendor —— 为什么不能用 PRODUCT_COPY_FILES
# 扔到 /vendor/etc，见 rootdir/Android.mk 顶部注释。
PRODUCT_PACKAGES += \
    fstab.rg34xxsp_ramdisk \
    ueventd.rg34xxsp.rc

PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/init/init.rg34xxsp.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/init.rg34xxsp.rc \
    $(DEVICE_PATH)/keylayout/Vendor_484b_Product_14df.kl:$(TARGET_COPY_OUT_VENDOR)/usr/keylayout/Vendor_484b_Product_14df.kl

# ---------------------------------------------------------------------------
# B1 (sd184): static assets/config from the first-stage chain, now normal
# device-tree inputs.  The old patch-* chain is still present for rollback.
# ---------------------------------------------------------------------------
PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/audio_hal/audio_policy_configuration.xml:$(TARGET_COPY_OUT_VENDOR)/etc/audio_policy_configuration.xml \
    $(DEVICE_PATH)/audio_hal/audio_effects.xml:$(TARGET_COPY_OUT_VENDOR)/etc/audio_effects.xml \
    $(DEVICE_PATH)/audio_hal/media_codecs.xml:$(TARGET_COPY_OUT_VENDOR)/etc/media_codecs.xml \
    $(DEVICE_PATH)/audio_hal/media_codecs_performance.xml:$(TARGET_COPY_OUT_VENDOR)/etc/media_codecs_performance.xml \
    $(DEVICE_PATH)/init/90-dsh-audio-hal.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/90-dsh-audio-hal.rc \
    $(DEVICE_PATH)/init/dsh-audio-route.sh:$(TARGET_COPY_OUT_VENDOR)/etc/dsh-audio-route.sh \
    $(DEVICE_PATH)/init/88-dsh-c2-tune.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/88-dsh-c2-tune.rc \
    $(DEVICE_PATH)/init/89-dsh-hwc-tune.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/89-dsh-hwc-tune.rc \
    $(DEVICE_PATH)/init/90-dsh-drmserver.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/90-dsh-drmserver.rc \
    $(DEVICE_PATH)/init/91-dsh-joymouse.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/91-dsh-joymouse.rc \
    $(DEVICE_PATH)/init/rg34xxsp-standby.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/rg34xxsp-standby.rc \
    $(DEVICE_PATH)/keylayout/gpio-keys-volume.kl:$(TARGET_COPY_OUT_VENDOR)/usr/keylayout/gpio-keys-volume.kl \
    $(DEVICE_PATH)/seccomp_policy/mediaextractor.policy:$(TARGET_COPY_OUT_VENDOR)/etc/seccomp_policy/mediaextractor.policy \
    $(DEVICE_PATH)/permissions/android.software.webview.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/permissions/android.software.webview.xml \
    $(DEVICE_PATH)/permissions/android.hardware.wifi.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/permissions/android.hardware.wifi.xml

PRODUCT_PACKAGES += \
    audio.primary.rg34xxsp \
    dsh-joymouse \
    DshJoyConfig \
    DshFallbackHome

DEVICE_PACKAGE_OVERLAYS += $(DEVICE_PATH)/overlay

# ---------------------------------------------------------------------------
# sd87: 补上 handheld_system*.mk 才有的那批系统应用
# ---------------------------------------------------------------------------
# 本产品的继承链是 core_64_bit -> base -> common_full_tablet_wifionly，
# 从来没经过 build/make/target/product/handheld_system.mk 和
# handheld_system_ext.mk，于是下面这些模块一个都没装：
#
#   SystemUI      —— handheld_system_ext.mk:29。**缺它是致命的**：
#                    WindowManagerService.performEnableScreen() 有一条
#                    "Don't enable the screen until all existing windows have
#                    been drawn"，等的是系统装饰窗口（状态栏）；状态栏属于
#                    SystemUI，它不在就没有任何窗口能满足，于是
#                    mActivityManager.bootAnimationComplete() 永远不调用，
#                    ActivityManagerService.finishBooting() 在
#                    "if (!mBootAnimationComplete) { mCallFinishBooting = true; return; }"
#                    处早退，sys.boot_completed 不设置、UserController 的
#                    finishUserBoot 不跑、用户 0 停在 STATE_BOOTING，
#                    resolveHomeActivity() 于是返回 null（"No home screen found"）。
#                    boot 450b1a1c / ad81325c 的完整证据见开发日志 §54。
#   FusedLocation —— handheld_system.mk:51。sd81 之前是用 initrd 里十六进制
#                    内嵌进 init 硬塞的（patches/patch-fused-location-embed.py），
#                    现在从产品里正常安装，那个补丁要一起退掉，否则同一个包会有
#                    两个 APK。
#   InputDevices / KeyChain / Telecom —— 同属 handheld_system.mk，
#                    分别是输入设备、密钥链、电话的 system server app；
#                    缺 InputDevices 时键盘/手柄的 InputManager 侧也会缺。
#
# 只列需要的模块，不继承整个 handheld_system*.mk：那两个 mk 还会塞 Telephony/
# MmsService/vr 等一堆东西，和 common_full_tablet_wifionly 的
# PRODUCT_PROPERTY_OVERRIDES 有重叠（例如 ro.carrier），继承会撞重复定义。
PRODUCT_PACKAGES += \
    SystemUI \
    FusedLocation \
    InputDevices \
    KeyChain \
    Telecom


# HAL 声明。没有 DEVICE_MANIFEST_FILE，这些 HAL 即使编出来也不会被注册，
# SurfaceFlinger 会一直等 composer，表现就是开机动画不动。
DEVICE_MANIFEST_FILE += $(DEVICE_PATH)/manifest.xml

# ---------------------------------------------------------------------------
# 产品形状：掌机，720x480 @ 240dpi，无相机、无 modem、无 GPS
# ---------------------------------------------------------------------------
PRODUCT_CHARACTERISTICS := tablet
PRODUCT_AAPT_CONFIG := normal
PRODUCT_AAPT_PREF_CONFIG := hdpi
PRODUCT_LOCALES := en_US
# 必须是下划线形式的 en_US，不能写 BCP47 的 en-US。
# build/make/core/product_config.mk:224-229 把 PRODUCT_LOCALES 原样拼进
# PRODUCT_AAPT_CONFIG（PRODUCT_AAPT_CONFIG := $(subst $(space),$(comma),
# $(PRODUCT_LOCALES) $(PRODUCT_AAPT_CONFIG))），于是 aapt2 收到
# `-c en-US,normal` 直接报 `error: invalid config 'en-US' for -c option`，
# 死在 packages/modules/ModuleMetadata。en_US / en-rUS / en 三种写法实测都能过。

# ---------------------------------------------------------------------------
# 图形栈：drm_hwcomposer + cros_gralloc(minigbm)，两者 18.1 树里本来就有
# ---------------------------------------------------------------------------
# 组合是从 18.1 树里现成能跑的那套抄来的（cuttlefish 用同一组模块）：
#   composer@2.2-service  -> HwcLoader 走 hw_get_module("hwcomposer")
#                            -> 由 ro.hardware.hwcomposer 决定加载哪个 .so
#                            -> hwcomposer.drm_minigbm.so（drm_hwcomposer + minigbm importer）
#   allocator@4.0-service.minigbm   自己带 cros_gralloc 驱动，是真正的分配器
#   mapper@4.0-impl.minigbm         给 SurfaceFlinger 用的 passthrough mapper
# 注意 composer 只到 2.2：Android 11 的 HWC HIDL 上限就是 2.4，但 drm_hwcomposer
# 这一支实现的是 HWC2，配 2.2 是官方示例里验证过的组合。
PRODUCT_PACKAGES += \
    hwcomposer.drm_minigbm \
    android.hardware.graphics.composer@2.2-service \
    android.hardware.graphics.allocator@4.0-service.minigbm \
    android.hardware.graphics.mapper@4.0-impl.minigbm \
    gralloc.minigbm \
    libdrm

# The health@2.1 binderized service is a thin wrapper: it dlopen()s the
# passthrough implementation and CHECK()s that it got one
# (hardware/interfaces/health/2.1/default/service.cpp:28), dying with
#   "Cannot find passthrough implementation of health 2.1 HAL for instance default"
# when the impl is missing. The module's stem makes the file
# android.hardware.health@2.0-impl-2.1.so. Nothing in this product pulled the
# module in, so it never reached vendor.img and the service crash-looped; every
# failure stops the HAL notifier, which keeps `init` restarting class `main`
# and therefore keeps zygote from ever getting to system_server.
PRODUCT_PACKAGES += \
    android.hardware.health@2.1-impl

# Same story, one HAL over: android.hardware.memtrack@1.0-service is a
# passthrough wrapper too, and boot d85ef342 showed it exiting with status 1
# every 5 s:
#   E LegacySupport: Could not get passthrough implementation for
#                    android.hardware.memtrack@1.0::IMemtrack/default
#   init: Service 'vendor.memtrack-hal-1-0' (pid 294) exited with status 1
# The impl module exists but nothing pulled it in, so /vendor/lib64/hw had no
# android.hardware.memtrack@1.0-impl.so (installed-files.txt listed only
# /system/lib*/android.hardware.memtrack@1.0.so and libmemtrack.so).
PRODUCT_PACKAGES += \
    android.hardware.memtrack@1.0-impl

# B2 (sd185-b2): Mesa 23.3.6 prebuilt libraries from prebuilt/mesa/ replace the
# old SwiftShader product packages.  (All six are 64-bit aarch64; no 32-bit
# Mesa userland exists on this device.)
PRODUCT_PACKAGES += \
    mesa_prebuilt_libEGL_swiftshader \
    mesa_prebuilt_libGLESv2_swiftshader \
    mesa_prebuilt_panfrost_dri \
    mesa_prebuilt_libglapi \
    mesa_prebuilt_libcxx_shared \
    mesa_prebuilt_libdrm

# sd186-b2b: 32-bit SwiftShader EGL fallback for zygote_secondary (app_process32).
# B2 left no /vendor/lib/egl driver at all: 32-bit zygote dies in
# ZygoteInit.preload with "couldn't find an OpenGL ES implementation".
# These two are the original sd184 libs, restored to /vendor/lib/egl;
# 64-bit stays Mesa.  Do NOT re-enable the 64-bit SwiftShader modules.
PRODUCT_PACKAGES += \
    swiftshader32_libEGL_swiftshader \
    swiftshader32_libGLESv2_swiftshader

# ---------------------------------------------------------------------------
# 其它 HAL
# ---------------------------------------------------------------------------
PRODUCT_PACKAGES += \
    android.hardware.health@2.1-service \
    android.hardware.memtrack@1.0-service \
    android.hardware.usb@1.0-service \
    android.hardware.drm@1.3-service-lazy.clearkey \
    disable_configstore

# Keystore 的两根支柱。本机没有 TEE，两份都走软件实现：
#   gatekeeper：hardware/interfaces/gatekeeper/1.0/software —— 纯软件，
#               Android.bp 里带 vintf_fragments，manifest 会自动合入。
#   keymaster ：hardware/interfaces/keymaster/4.0/default + system/keymaster
#               的 libkeymaster4（软件模拟），manifest 条目手写在 manifest.xml。
# 缺 gatekeeper 或 keymaster 时，droid 阶段的 check_vintf_compatible_log
# 会直接报 "Device manifest and framework compatibility matrix are
# incompatible"，构建失败。
PRODUCT_PACKAGES += \
    android.hardware.gatekeeper@1.0-service.software \
    android.hardware.keymaster@4.0-service

# 音频：Android 11 的 HIDL 5.0 服务 + tinyalsa。设备侧的 audio_hw 实现还没写
# （见 docs/PORTING.md §2），先放服务本体，HAL 缺失只会让 AudioService 降级，
# 不挡开机。
PRODUCT_PACKAGES += \
    android.hardware.audio.service \
    android.hardware.audio@5.0-impl \
    android.hardware.audio.effect@5.0-impl \
    libtinyalsa

# ---------------------------------------------------------------------------
# sd143: 补齐"日用"系统包 —— 本产品继承链绕过了 handheld/full 那批应用，
# 导致浏览器(Jelly)、日历(Etar)、设置都缺依赖：
#   webview          —— Jelly/Browser 依赖的 WebView 提供者（com.android.webview）。
#                       仓库 external/chromium-webview/prebuilt/arm64/webview.apk 现成。
#   CalendarProvider —— Etar 日历依赖的 com.android.calendar ContentProvider，
#                       缺它 Etar onResume 直接 SecurityException → 闪退。
#   Settings         —— 系统设置入口（也是 SetupWizard 崩溃的根因），装上后可去掉 skip-suw 绕过。
PRODUCT_PACKAGES += \
    webview \
    CalendarProvider \
    Settings

# ---------------------------------------------------------------------------
# sd146: 真正的 WiFi —— 驱动（rtw88_8821cs + firmware）已在 Image 里且 2026-11-20
# 的 boot a50e2655 实测加载成功（mmc2 SDIO，firmware 24.11.0），但上层一直是假的：
#   - patches/patch-wpa-supplicant-stub.py 把 wpa_supplicant 定义成 sleep，扫描永远空;
#   - 没有 WiFi HAL / supplicant HAL 服务。
# 真链路 = WiFi HAL(1.4) + wpa_supplicant(自带 supplicant HIDL 1.3 + 服务 rc) + 配置。
# WIFI_DRIVER_SOCKET_IFACE 是 wpa_supplicant.conf 生成脚本要的接口名（驱动给的是 wlan0）。
PRODUCT_PACKAGES += \
    android.hardware.wifi@1.0-service \
    wpa_supplicant \
    wpa_cli

# 注意：Android 11 的 wpa_supplicant 编译时带 CONFIG_CTRL_IFACE_HIDL=y，
# 网络由 WifiService 通过 supplicant HIDL 下发，**不需要** wpa_supplicant.conf
# （那个模块只在老设备树里靠 wpa_supplicant_conf.mk 生成，本树里不是 ninja 目标）。

# ---------------------------------------------------------------------------
# 分区与构建开关
# ---------------------------------------------------------------------------
PRODUCT_USE_DYNAMIC_PARTITIONS := true
PRODUCT_BUILD_SUPER_PARTITION := true

# 恢复界面：720x480 上留一点边距
TARGET_RECOVERY_UI_MARGIN_HEIGHT := 56

# ---------------------------------------------------------------------------
# B3 native init (sd188-b3): first-stage publish files moved to the device tree.
# ---------------------------------------------------------------------------
PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/fstab.rg34xxsp:$(TARGET_COPY_OUT_VENDOR)/etc/fstab.rg34xxsp \
    $(DEVICE_PATH)/etc/public.libraries.txt:$(TARGET_COPY_OUT_SYSTEM)/etc/public.libraries.txt \
    $(DEVICE_PATH)/init/99-mount-data.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/99-mount-data.rc \
    $(DEVICE_PATH)/init/98-framework-logs.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/98-framework-logs.rc \
    $(DEVICE_PATH)/init/97-graphics-device.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/97-graphics-device.rc \
    $(DEVICE_PATH)/init/92-systemserver-classpath.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/92-systemserver-classpath.rc \
    $(DEVICE_PATH)/init/dsh-wifi-conf.sh:$(TARGET_COPY_OUT_VENDOR)/bin/dsh-wifi-conf.sh \
    $(DEVICE_PATH)/init/94-dsh-wifi-conf.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/94-dsh-wifi-conf.rc \
    $(DEVICE_PATH)/init/96-mesa.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/96-mesa.rc \
    $(DEVICE_PATH)/init/dsh-skip-suw.sh:$(TARGET_COPY_OUT_VENDOR)/bin/dsh-skip-suw.sh \
    $(DEVICE_PATH)/init/93-dsh-skip-suw.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/93-dsh-skip-suw.rc  \
    $(DEVICE_PATH)/init/dsh-pmtest.sh:$(TARGET_COPY_OUT_VENDOR)/bin/dsh-pmtest.sh \
    $(DEVICE_PATH)/init/95-dsh-pmtest.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/95-dsh-pmtest.rc \
    $(DEVICE_PATH)/prebuilt/restored/memtrack.default.so:$(TARGET_COPY_OUT_VENDOR)/lib64/hw/memtrack.default.so \
    $(DEVICE_PATH)/prebuilt/restored/android.software.app_widgets.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/permissions/android.software.app_widgets.xml

# B3 gap-fix (sd189): composer 2.1 service was only ever provided by first-stage copy.
PRODUCT_PACKAGES += android.hardware.graphics.composer@2.1-service

PRODUCT_PACKAGES += drmserver
