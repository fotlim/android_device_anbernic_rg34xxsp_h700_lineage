# Batch 3 最终收官报告（sd188-b3，不写卡）

- 分支：`b3-native-init`，基于 `b2-clean-super` @ `3d2e2e4`
- 状态：**编包 + 产线终检完成；未写 TF 卡、未动 Image/DTB；等用户确认后写卡。**
- 产物：`F:\rg34xxsp\stage-sd188-b3\`
  - `super.raw.img` 4,294,967,296 B，sha256 `c75996b4fdccf6c9750b604530842a2bc7b2d5ea9e0e62eb912b78547e32084e`
  - `initrd.img` 1,905,320 B，sha256 `1a7ed8ac0d0025c078a2978b6503a2b7f2d5dabfeab0686af461f41b9eccb326`
  - `super.img` 1,344,260,816 B，sha256 `1d0a97925b1b0fe165a97afa13ce9031a937f0d707365dc86e54821d6ad19227`
  - `SHA256SUMS.txt`

## ① first_stage_init.cpp 最终

- **337 行（与 Android 11 release 原版 first_stage_init.cpp 逐字节一致，md5 662c1ce74ea2f0bdd6e45f9c5599727b，diff = 0；0 补丁原生 init）**。
- 原 2872 行快照 `F:\rg34xxsp\first_stage_init_2872.cpp` 仅作审计留档。
- 编译产物 `init.android` 2,089,984 B，sha `745361241d34b1060ec6880849ba67e8f645e11865917442770d0c3f1f32c031`。
- 旧 first-stage 补丁链已退役：`patches/apply.sh` 改为 B3 退役提示（不再调用 33 循环 + 2 直调 + base patch）；`first_stage_init.cpp` 不再有空块。
- fstab：原生 first_stage 从 `/first_stage_ramdisk/fstab.rg34xxsp`（ramdisk fstab，根目录 fstab 由 `fstab.rg34xxsp_ramdisk` 安装）读，原 `PublishRamdiskFstab` 的 124 行已删；`/data` 的 mount_all 由 99-mount-data.rc / `init.rg34xxsp.rc` 正常处理。**无需保留最小挂载补丁**（无 fstab patch）。外层 ramdisk 的 `ran-*.txt` / `kmsg-*.txt` 由独立 debug-init 起，未动，保底日志不受影响。

## ② AOSP 标准补丁集与 --check

- 目录：`device/anbernic/rg34xxsp/patches/<repo>/*.patch`，共 11 个：
  - external_minigbm：0001 sun4i-drm backend、0002 cros_gralloc drop-master
  - external_drm_hwcomposer：0001 drmdevice take DRM master
  - frameworks_opt_net_wifi：0001 wifi_hal_fallback legacy shim（sd148）
  - packages_apps_Settings：0001 video-anr、0002 tether-anr、0003 webview-npe
  - system_netd：0001 netd.rc；hardware_interfaces_graphics：0001 composer rc、0002 allocator rc；external_wpa_supplicant_8：0001 wifi supplicant rc
- 一键脚本 `device/anbernic/rg34xxsp/patches/apply-aosp-patches.sh --check` 实跑：
  **`apply-aosp-patches --check: 11 patches in place, 0 missing`，exit 0**。

## ③ 4 DIFF + 18 缺失项销号

- 4 DIFF（按当前运行态字节写入 device tree `init/`）：`netd.rc` 519 B、`android.hardware.graphics.composer@2.2-service.rc` 206 B、
  `android.hardware.wifi.supplicant-service.rc` 479 B、`android.hardware.graphics.allocator@4.0-service.minigbm.rc` 359 B。
  同步落源（netd server、graphics composer 2.1/2.2、allocator、wpa sup）使 out 新 bytes同值。
- 18 缺失：功能项全部入 `device/anbernic/rg34xxsp/init/`（99-mount-data.rc 472、98-framework-logs.rc 807、97-graphics-device.rc 246、
  96-system-fix.rc 86、92-systemserver-classpath.rc 3475、94-dsh-wifi-conf.rc 166、96-mesa.rc 882、93-dsh-skip-suw.rc 461、
  dsh-wifi-conf.sh 397、dsh-skip-suw.sh 15410、fix-public-libs.sh 6793、public.libraries.txt 471 等），
  via device.mk 的 B3 PRODUCT_COPY_FILES（非冲突项）；
  纯调试/废弃：devprobe（111行）、live-snapshot（473行）、adb-bringup（62行）、wifi-stub 等——**全删，不入树**。
- 唯一逐字节 EQUAL 的 `kMemtrackRc` 195 B 直接删，不再发布。

## ④ 产线终检（全部 PASS）

- `m -j8 systemimage productimage systemextimage vendorimage` → `build completed successfully`；`m -j8 superimage` → 成功；`m -j8 check-vintf-all` → **COMPATIBLE**。
- `lpdump stage-sd188-b3/super.raw.img`：system / system_ext / product / vendor 4 个逻辑分区完好；super.raw 精确 4,294,967,296 B。
- aapt2：config_lidControlsSleep=true、config_useDevInputEventForAudioJack=true。
- 32/64 位 audio.primary.rg34xxsp.so：42288 / 24276 B；32/64 位 EGL+Mesa 全套库在位（libEGL_swiftshader 1430312、libGLESv2 242144、32bit 1769052/11211276、panfrost 14648424 等）。
- `android.hardware.wifi.xml` 双 feature、`manifest.xml` 2354 B 11 HAL 零碎片、audio_policy/audio_effects/mediaextractor.policy/gpio-keys-volume.kl、vendor/build.prop 四大属性均 PASS。
- `first_stage_init.cpp` 337 行；`initrd.img` 1,905,320 B（比 sd187-b2c 1,937,826 B 再减 32,506 B）。
- 未写 TF 卡：未动 `stage-sd187-b2c`、`backup-sd184-good`、`G:\`、Image/DTB。

## ⑤ git

- `b3-native-init` 本地提交（本报告）；工作区清零。
