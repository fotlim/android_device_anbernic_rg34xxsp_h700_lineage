# B 阶段 Batch 1 报告 — 静态资产与配置正统入树

- 日期：2026-12-17 16:13–17:05
- 状态：**已执行并编译核验通过；未覆盖 TF 卡、未改现有 initrd.img/super.img**
- 前置退路：`F:\rg34xxsp\backup-sd184-good\`（Image 204126ff…、initrd c91cacde…、两 DTB、boot.scr、SHA256SUMS 全验 OK）；
  `/root/repo` git clean。

## ① Batch 1 已入树资产清单（device/anbernic/rg34xxsp）

### 新增文件（25）
- 音频：`audio_hal/{audio_primary_rg34xxsp.c,Android.bp,audio_policy_configuration.xml,audio_effects.xml}`；
  `keylayout/gpio-keys-volume.kl`；`seccomp_policy/mediaextractor.policy`；
  `init/90-dsh-audio-hal.rc`、`init/dsh-audio-route.sh`
- 媒体/VINTF：`audio_hal/{media_codecs.xml,media_codecs_performance.xml}`；`manifest.xml` 换成
  `patches/vintf-omx/vendor-manifest.omx.xml`（2354B：原 10 个 hal 块 + 唯一 `android.hardware.media.omx@1.0` IOmx/IOmuxStore，无碎片）；
  `permissions/android.software.webview.xml`、`permissions/android.hardware.wifi.xml`
- 电源/输入：`init/rg34xxsp-standby.rc`（on early-init/boot `write /sys/power/mem_sleep s2idle`、`write /sys/power/pm_debug_messages 1`）；
  `init/88-dsh-c2-tune.rc`、`init/89-dsh-hwc-tune.rc`、`init/90-dsh-drmserver.rc`、`init/91-dsh-joymouse.rc`；
  `apps/DshJoyConfig/*`、`apps/DshFallbackHome/*`、`dsh-joymouse/{joymouse.c,Android.bp}`
- 修改：`device.mk`（新增 15 条 PRODUCT_COPY_FILES + `PRODUCT_PACKAGES += audio.primary.rg34xxsp dsh-joymouse DshJoyConfig DshFallbackHome`）；
  `vendor.prop`（10 个静态属性：sys.use_memfd、disable_rescue、hwc.drm.device、nobootanimation、
  privapp_permissions=log、c2-poolmask=786432、ccodec=0、hardware.audio.primary、ringtone、use_overlay_planes=0）；
  `overlay/.../config.xml` 加 `config_lidControlsSleep=true`；`manifest.xml`。

### 编译核验（全部通过）
- `tools/sync-device-tree.sh /root/android/lineage` → 完成（fonts/lcd_density/hwui probe non-zero）。
- `m -j8 audio.primary.rg34xxsp dsh-joymouse DshJoyConfig DshFallbackHome` → **exit 0**，
  `build completed successfully (36:23 (mm:ss))`，2788/2788 nodes。模块产物：
  `vendor/lib{64}/hw/audio.primary.rg34xxsp.so`、`system/bin/dsh-joymouse`(20616 B)、`system/app/DshJoyConfig/DshJoyConfig.apk`(20894 B)、
  `system/app/DshFallbackHome/DshFallbackHome.apk`(20894 B) 均已安装；15 个 PRODUCT_COPY_FILES 目标全部在 out 树存在。
- `m -j8 check-vintf-all` → **exit 0，`COMPATIBLE`**（1:44；vendor manifest 及 manifest fragments 都成功读取，无冲突）；
  `verify-vintf-omx.py`、`verify-media-codecs-xml.py`、`verify-audio-config.py` 全部 OK。
- 未动：G:\、现有 initrd.img、Image、super.img；无新 VINTF fragment。

## ② 预计可从 first_stage_init 剥离的补丁数量 / initrd 瘦身幅度

- 全量 B 完成后：**33 个 apply.sh 循环 patch-*.py + 2 个直调（patch-drm-master / patch-gralloc-drop-master）+ 1 个
  init-first-stage-publish-ramdisk-fstab.patch = 36 个补丁**可从 first_stage_init 剥离（另有 9 个链外 patch-*.py 归 B3 归档）。
  first_stage_init.cpp 3658 行 → 接近 AOSP 337 行基线。
- `initrd.img`：sd184 = 25,817,195 B（未压 ~54.85 MB）→ **目标 <2 MB（瘦 ~92%）**。大头：Settings 18.6 MB + mesa 24.64 MB +
  framework-res 7.13 MB = 92.8%。Batch 1 只编译无 image 产出，**Batch 2 是第一次重编 super.img 的批次**。

## ③ Batch 2 重编干净 super.img + 精简 initrd.img 的精准执行步骤（等确认后开编）

1. `git switch -c b2-clean-super`（在 0501722/B1 commit 的下一 commit 上）；确认 `F:\rg34xxsp\backup-sd184-good\` 可回滚。
2. **硬前置**：把 `0157-input-axp20x-pek-do-not-report-the-key-press-that-woke-the-system.patch` 从
   `/root/rg34xxsp-kernel/patches` 列表/目录移除（或在 repo 加 undo patch）→ 重编 Image 不会把 sd184 回退。
3. 大件搬家（旧蓝图 §3 S1–S3）：
   - Settings 18.6 MB：`PRODUCT_PACKAGES += Settings` + 3 个 Java patch，删 `dshsysapp/Settings.*` 与 patch-settings-overlay；
   - mesa 24.64 MB：`device/.../prebuilt/Android.bp` `cc_prebuilt_library_shared` 6 件，删 patch-mesa-publish/patch-vendor-graphics 的对应块；
   - framework-res 7.13 MB：靠 device overlay 里的 `config_useDevInputEventForAudioJack=true` 做一次正常 system rebuild 生成，删 overlay 旧 APK；
   - 删对应 first-stage block（patch-audio-hal 的 5 行 overlay 等）。
4. `cd /root/android/lineage && source build/envsetup.sh && lunch lineage_rg34xxsp-userdebug`
   `rm -f out/target/product/rg34xxsp/{system.img,product.img,system_ext.img,vendor.img,super.img}`
   → `m -j8 systemimage productimage systemextimage vendorimage` → `m -j8 superimage` → **全新 super.img** →
   `F:\rg34xxsp\stage-sd185-b2\super.img`（先不写卡）。
5. `_build_init.sh` → `_repack.sh` 产出瘦身 initrd → `verify-patch-chain.sh`（行数从 3658 显著下降）→ 验证 `live-standby-state` 还跑。
6. 只有用户点头才写卡：`super.img + initrd.img`（不碰 Image/DTB），按 §4 全表回归；过→进 Batch 3；失败→用 backup-sd184-good 回滚。
7. **Batch 3（终局）**：删 33 循环+2直调+base first-stage patch（first_stage_init.cpp→~337 行、initrd<2 MB），删诊断 X 项；不再重编 super。

## 备注（sd178–sd184 新资产）
见 `docs/SOLIDIFY-BLUEPRINT.md` §9.1：PM_DEBUG/PM_SLEEP_DEBUG 保留；0157 revert 要进 build-kernel 前处理；early-init s2idle/pm_debug；
config_lidControlsSleep=true；screen_timeout 一次性 60000 + dsh_screen_timeout_init；live-standby-state；DTS lid wakeup-source 无需改。
