# SOLIDIFY-BLUEPRINT — B 阶段：RG34XX-SP 专属设备树固化蓝图

- 日期：2026-12-16（v1，sd178 之后）；**2026-12-17 16:13 v2（sd184 验收后，展开 3 批）**
- 目标：把 `patches/apply.sh` 的 first-stage 注入链（33 个循环脚本 + 2 个直调脚本 + 1 个底层 git patch）
  收编回 `device/anbernic/rg34xxsp` 的规范构建；把 25.8 MB `initrd.img` 瘦回去。
- 红线：不改 `super.img`、不新增重复 VINTF manifest 碎片、不碰 joymouse EVIOCGRAB。
- 本文是蓝图，**没有改任何源码/补丁链**。

## 0. 一句话现状

当前所有 Android 侧改动几乎都靠 `system/core/init/first_stage_init.cpp` 在 first-stage 把
`/vendor`、`/system/etc`、`/system/framework/oat`、`/system_ext/priv-app` 等目录做 **tmpfs overlay**，
再逐文件写入。这套临时机制是 bring-up 期的加速器，不是产品形态：链上 33 个 `patch-*.py` ≈ 5,000 行、
first_stage_init.cpp 已长到 3,650 行，还带 7.1 MB `framework-res.apk` 与 18.4 MB `Settings.apk` 进 initrd。

## 1. 当前 `stage-sd178/initrd.img` 的构成（54,851,016 B 解包，gzip 后 25,817,223 B）

| 块 | 未压大小 | 占未压 | 说明 |
|---|---:|---:|---|
| `dshsysapp/Settings.apk` + `.odex` + `.vdex` | 18,617,612 B | 33.9% | 由 sd155/159 的 Settings 源改重编，first-stage overlay 到 `/system_ext/priv-app/Settings` |
| `vendor-overlay/mesa*`+`libc++_shared`+`libdrm` | 24,640,288 B | 44.9% | mesa_panfrost_dri 14,648,424 + libc++_shared 6,766,464 + mesa_egl 1,430,312 + libglapi 1,239,224 + libdrm 313,720 + mesa_glesv2 242,144 |
| `vendor-overlay/framework-res.apk` | 7,128,804 B | 13.0% | sd177 的 config_useDevInputEventForAudioJack=true 重编 APK：当前靠 OverlayDir(`/system/framework`) 替换 |
| `init.android` + `init` | 2,912,896 B | 5.3% | first-stage 可执行（含全部补丁字符串）|
| 其余 27 个文件（audio HAL/graphics/小 app 等）| 1,436,872 B | 2.6% | 见 §4 名单 |
| **合计** | **54,851,016 B** | | 前 10 大文件 = 53,407,924 B = **97.4%** |

> 结论：只要把 §4 的 1–3 步做完，initrd 未压 ~1.4 MB 级；压缩后目标 < 2 MB（现 25.8 MB）。

## 2. 迁移映射（全部 44 个 `patch-*.py` + 底层 git patch）

图例：**D**=`device/anbernic/rg34xxsp` 静态复制（rc/xml/sepolicy/keylayout）；**VP**=`vendor.prop`/product prop；
**RRO**=RRO overlay（`.../overlay/frameworks/base/core/res/res/values/config.xml`）；**PP**=`PRODUCT_PACKAGES`；
**V**=`vendor/` 预编译（soong prebuilt）；**G**=AOSP `git format-patch`；**X**=仅调试移除/已废弃。

### 2.1 `apply.sh` for 循环的 33 个脚本（按执行顺序）

| # | 补丁 | 做什么（一句话） | 归入 |
|---:|---|---|---|
| 1 | patch-mount-data-rc.py | 发布 fstab/mount_all rc | D |
| 2 | patch-framework-logs-rc.py | 发布 framework log rc | D |
| 3 | patch-graphics-device-rc.py | 发布 graphics 设备 rc，指 `/dev/dri/card1` | D |
| 4 | patch-logcat-to-file.py | logcat 服务改落 `/data` | D |
| 5 | patch-public-libraries.py | 补 `/system/etc/public.libraries.txt` | D |
| 6 | patch-public-libs-filter.py | 按实际构建过滤 public.libraries 列表 | D（构建期生成） |
| 7 | patch-vendor-graphics.py | 从 ramdisk 发 Graphics/GPU 模块到 `/vendor/lib64/hw` | V |
| 8 | patch-selinux-contexts.py | 发布 service/hwservice contexts | D（sepolicy） |
| 9 | patch-devprobe.py | 只读 selinux 探针 | X |
| 10 | patch-service-rc.py | 覆盖 netd 等两份系统 rc | D |
| 11 | patch-composer-rc.py | 覆盖 composer service 版本 rc | D |
| 12 | patch-disable-rescue.py | 关 RescueParty 的 prop | VP |
| 13 | patch-hwc-drm-device.py | `hwc.drm.device=/dev/dri/card1` | VP |
| 14 | patch-wifi-stub-rc.py | wifi binder stub 服务 rc | D |
| 15 | patch-wifi-feature.py | 声明 FEATURE_WIFI XML | RRO |
| 16 | patch-webview-feature.py | 声明 FEATURE_WEBVIEW XML | RRO |
| 17 | patch-wifi-supplicant-rc.py | 真 wpa_supplicant 的 rc/conf | D |
| 18 | patch-system-app-overlay.py | 发 FusedLocation/SystemUI/fallback apk+权限清单 | PP + D |
| 19 | patch-mesa-publish.py | 从 ramdisk 发 mesa + panfrost 库到 `/vendor/lib64` | V |
| 20 | patch-skip-bootanim.py | `debug.sf.nobootanimation=1` | VP |
| 21 | patch-privapp-log.py | `ro.control_privapp_permissions=log` | VP |
| 22 | patch-live-snapshot.py | 开机快照诊断（live-* 全套） | X |
| 23 | patch-skip-suw.py | 跳过 SetupWizard + provisioning 的 props/动作 | VP + D |
| 24 | patch-adb-bringup.py | USB ADB bringup（已搁置） | X |
| 25 | patch-joymouse.py | dsh-joymouse 守护进程 + 服务 | PP + V |
| 26 | patch-joyconfig.py | 发 DshJoyConfig 设置 app | PP |
| 27 | patch-hwc-tune.py | 强制 GPU(client) 合成的 props | VP |
| 28 | patch-settings-overlay.py | 发重编 Settings.apk/odex/vdex | PP + G（配套源 patch） |
| 29 | patch-vintf-omx.py | 把 media.omx 并入已有 vendor manifest.xml | D（合并进 `manifest.xml`，**不新建碎片**） |
| 30 | patch-media-codecs.py | 发 media_codecs.xml + performance | D |
| 31 | patch-c2-tune.py | C2 poolmask / ccodec props | VP |
| 32 | patch-audio-hal.py | audio HAL 源、policy/effects XML、rc | D + PP |
| 33 | patch-sd177-audio-finish.py | gpio-keys-volume.kl | D（keylayout） |

### 2.2 `apply.sh` 循环外但**仍在链上**的 4 项

| 项 | 做什么 | 归入 |
|---|---|---:|
| init-first-stage-publish-ramdisk-fstab.patch | first-stage 基础补丁（fstab/mount 链条的根）| X（B 完成后整份删；换成标准 `vendor/etc/fstab`/rc）|
| external/minigbm 的 minigbm-graphics.patch + sun4i.c | minigbm sun4i-drm backend、gralloc.minigbm | G（AOSP git format-patch）|
| patches/patch-drm-master.py | drm_hwcomposer `drmdevice.cpp` 取 DRM master | G（AOSP git format-patch）|
| patches/patch-gralloc-drop-master.py | cros_gralloc_driver.cc 放 DRM master | G（AOSP git format-patch）|

### 2.3 链外 9 个 `patch-*.py`（不在 apply.sh 执行）

| 补丁 | 当前用途 | 归入 |
|---|---|---:|
| patch-lineage-wifi-npe.py | `lineage-sdk/.../ProfileTriggerHelper.java` 空指针 guard（build-platform-jar.sh 调）| G |
| patch-settings-tether-anr.py | Settings `TetherEnabler.onStop` ANR | G |
| patch-settings-video-anr.py | Settings `VideoPreference` MediaPlayer ANR | G |
| patch-settings-webview-npe.py | Settings `WebViewUpdateServiceWrapper` NPE | G |
| patch-binderfs-early.py | sd50 contingency（从未启用，勿跑）| X |
| patch-crash-log-to-kmsg.py | 早期 crash 日志镜像 | X |
| patch-fused-location-embed.py | sd82 旧 embed 路径，已由 #18 取代 | X |
| patch-system-framework-overlay.py | sd81 起 UNUSED（参考技术） | X |
| patch-wpa-supplicant-stub.py | sd80 旧 wifi stub，已由 #17 取代 | X |

### 2.4 按去向汇总

- **D 静态复制**：1–6,8,10–11,14,17–18,29–30,32–33 + 若干 rc → 约 20 项；落 `device/anbernic/rg34xxsp/{init,sepolicy,keylayout,overlay,prebuilt_etc}/`
- **VP**：12,13,20,21,23,27,31 → 落 `vendor.prop` 的 `PRODUCT_PROPERTY_OVERRIDES`/`vendor_property_overrides`
- **RRO**：15,16 → 直接写 `device/anbernic/rg34xxsp/overlay/frameworks/base/core/res/res/values/config.xml`
  （读 `config_wifi...`/`config_webView...` 这类框架 resource）
- **PP**：18,25,26,28,32 → `device.mk: PRODUCT_PACKAGES += ...`
- **V**：7,19,25 → 在 `device/.../prebuilt/` 建模块，或 `vendor/` 生成的 prebuilt
- **G**：28 + 链外 4 个 Settings/Lineage Java 补丁 + minigbm/drm 3 个 → `device/anbernic/rg34xxsp/patches/00xx-*.patch`，由 normal build 的 `applypatch` 消费
- **X**：9,22,24 + 链外 5 个 + base first-stage patch → 删除，不进产品

## 3. 瘦身 25.8 MB `initrd.img` 分步计划

按“先去掉最大且独立的，再消灭 all-static 基座”的顺序；每步都可回滚（用 sd177-good backup + sd178 stage）：

### S0 基线与护栏（0.5 轮）
1. 固定基线：`stage-sd178/Image` sha `cf979f79…`、`stage-sd178/initrd.img` sha `751229a8…`，bundle 存
   `F:\rg34xxsp\backup-sd177-good\`（已备）。
2. 保留 `verify-patch-chain.sh` 3659 行的输出与 `tools/verify-*.py`；B 开始前打 tag。
3. 每个 S N 后必须回归：`verify-patch-chain.sh`（若链只减不改路径时）+ boot kernel/init 全链路（§5）。

### S1 拆 Settings 18.6 MB → PRODUCT_PACKAGES（1–2 轮）
- 现状：`dshsysapp/Settings.apk` 18,413,024 + `.odex` 144,304 + `.vdex` 60,284 + `patch-settings-overlay.py` 在 first-stage overlay `/system_ext/priv-app/Settings`（因为 system_ext 是旧图）。
- 做法：full product build with `PRODUCT_PACKAGES += Settings`（已在 device.mk，缺 `PRODUCT_PACKAGES` 的构建
  产物与权限）→ 用 `device/.../overlay/.../config.xml` RRO 或 source patch（#28 的 3 个 Java 补丁）后，删
  `dshsysapp/Settings.*` 与 #28；`patch-settings-overlay.py` 删除；`patch-system-app-overlay` 拆掉 Settings 部分。
- 预期：未压 −18.6 MB（33.9%）。

### S2 拆 Mesa/panfrost 24.64 MB → vendor 预编译/模块（1–2 轮）
- 现状：`vendor-overlay/{mesa_panfrost_dri,mesa_egl,mesa_glesv2,libglapi,libc++_shared,libdrm}` 全部由
  `patch-mesa-publish.py` / `patch-vendor-graphics.py` 在 first-stage overlay 到 `/vendor/lib64/egl|hw`。
- 做法：建 `device/anbernic/rg34xxsp/prebuilt/Android.bp` 的 `cc_prebuilt_library_shared`（`relative_install_path:
  "egl"/"hw"`）+ `PRODUCT_PACKAGES`，或走 vendor image 的 `PRODUCT_COPY_FILES`；`patch-mesa-publish.py` 删除。
- 预期：未压 −24.64 MB（44.9%）；`init.android` 的 static 串也小一截。
- 风险：mesa 的依赖 `libc++_shared`、`libdrm` 一起；`libglapi` symlink 要 `prebuilt` 保留同名。

### S3 拆 framework-res 7.13 MB → 正常 system build（1 轮）
- 现状：sd177 给 `device/.../overlay/.../config.xml` 增加 `<bool name="config_useDevInputEventForAudioJack">true</bool>`，
  重编 `framework-res.apk` 后由 `PublishAudioHalFiles` 的 `OverlayDir("/system/framework")` 临时替换。
- 做法：保留 device overlay 的 config 行 → 有一次 full system rebuild 后 framework-res 直接带 true；
  删 `vendor-overlay/framework-res.apk` 与 `patch-audio-hal.py` 的 5 行 overlay 代码。
- 预期：未压 −7.13 MB（13.0%）；也是 B 的“正常构建”标志。

### S4 拆其余 first-stage 静态文件 & 删一次性钩子（1–2 轮）
- 照 §2 映射，把剩余 D/VP/RRO/PP/V 全搬；然后删 `patch-*.py` 链上 33 个 + 2 个直调 + base patch。
- 验收：full build 无 `patch-first-stage` 输出，`first_stage_init.cpp` 回到 AOSP 原样（约 337 行基线）或接近；
  `initrd.img` 只留 AOSP 的 ramdisk（或完全不用 extern initrd：boot.img 带 ramdisk）。
- 预期：25.8 MB → <2 MB（未压 54.85→<2.5）；最终 `file initrd.img` 仍 gzip newc cpio。

### S5 清理/删除
- `patch-live-snapshot.py`（诊断）、`patch-devprobe.py`、`patch-adb-bringup.py`、链外 X 全删；保留
  `tools/verify-*` 作历史 refer。

## 4. 回归验证清单（每一步 / 最终）

- 构建：`verify-patch-chain.sh` 最后一行要 `OK ... byte for byte (3659 lines)`（B 完成后行号应骤降）；
  `m init_first_stage` exit0，Image hash 记档（`stage-sd178/Image cf979f79…`）。
- boot：`ran-<id>.txt` `stage 8: init.android xok=1 size=...`；不出现 kernel panic；`dmesg` 无 `Oops/FATAL`。
- 显示：720×480 画面、SurfaceFlinger running、无 `hwcomposer` err。
- Audio（sd171–sd177 验收线回归）：`diag-audio-pm.log` `Libraries loaded` 6/6；`live-audio-late` `Frames written>0`；
  `AudioFlinger server died`/`signal13` 0；`Couldn't open fd` 0；volume key `adjustSuggestedStreamVolume` ≥1；
  headphone `setWiredDeviceConnectionState` 1→0 route；`ro.config.ringtone` present。
- 外设：`live-input-devices` 5 个 input name 一致；`live-allprops` ro.hardware.audio.primary=rg34xxsp；WiFi/网。
- 性能：`live-logcat` 无新的 `Fatal signal/am_crash`，`am_anr` 不增多（sd177 known 1 次冷启动毛刺）。
- 回滚：每个 S step 保留上一版 `stage-sdN`；失败 → `F:\rg34xxsp\backup-sd177-good` 的 Image+initrd (sha in
  `SHA256SUMS.txt`) 秒回。

---

## 9. v2（2026-12-17，sd184 验收后）：sd178–sd184 新资产 + 3 批渐进固化

### 9.1 sd178–sd184 新增待机/翻盖/内核配置（必须纳入固化）

| # | 新资产 | 来源 / 现状 | 固化归属 |
|---:|---|---|---|
| 1 | `CONFIG_PM_DEBUG=y`、`CONFIG_PM_SLEEP_DEBUG=y` | sd178 `kernel/fragment.config`（已入 repo，保留） | 内核 fragment 本身，无需搬 |
| 2 | **0157 axp20x-pek 吞键回退**：`axp20x_pek_irq()` 恢复 `input_report_key(KEY_POWER,...)`，删 `<linux/suspend.h>` | sd184；只改在 `/root/rg34xxsp-kernel/linux` 工作树。`tools/build-kernel.sh` 的 31 patch 列表仍含 0157（重跑会还原 bug）→ **B2 之前必须把 0157 从 patch 列表/目录移除或换成 repo 内反向 patch** | 内核补丁清单（B2 前硬前置） |
| 3 | early-init `write /sys/power/mem_sleep s2idle` + `write /sys/power/pm_debug_messages 1` | sd183/184 patch-skip-suw SKIP_RC | **Batch 1 已入树**：`device/.../init/rg34xxsp-standby.rc` |
| 4 | `config_lidControlsSleep=true`（= Settings.Global.LID_BEHAVIOR_SLEEP=1） | sd183 patch-skip-suw `settings put global lid_behavior 1` | **Batch 1 已入树**：`overlay/frameworks/base/core/res/res/values/config.xml` |
| 5 | screen_off_timeout 首次 60000 + `dsh_screen_timeout_init` 标记 + 删旧 2147483647/stay_on/keepawake | sd183 patch-skip-suw SKIP_SH 运行期迁移 | Batch 2 用 device 默认/firstboot 脚本替代；现在仍由 patch-skip-suw 做 |
| 6 | `live-standby-state.txt` 轻量只读 receipt（mount 后早写 exit） | sd184 patch-live-snapshot | 诊断项；B3 一并删 |
| 7 | DTS：`gpio-keys-lid` 的 `wakeup-source`、`SW_LID`、`EV_ACT_DEASSERTED`；`axp20x-pek` `device_init_wakeup` | 原生 mainline dt；无需改动 | 无（确认保留） |

### 9.2 三批渐进固化（哪批重编什么）

- **Batch 1（本轮已执行）— 静态资产与配置正统入树：仅重编测试模块，不重编 super.img，不瘦 initrd.img。**
  静态项全部落 `device/anbernic/rg34xxsp`（audio_hal/{音频 HAL 源码,policy/effects XML,media codecs}、keylayout/gpio-keys-volume.kl、
  seccomp_policy/mediaextractor.policy、init/88-91 rc + rg34xxsp-standby.rc、permissions/webview+wifi、manifest.xml、
  vendor.prop 的 10 个静态属性、overlay config_lidControlsSleep、DshJoyConfig/DshFallbackHome/dsh-joymouse 源码模块）。
  验证：`tools/sync-device-tree.sh`；`m -j8 audio.primary.rg34xxsp dsh-joymouse DshJoyConfig DshFallbackHome` exit0（36:23）；
  `m check-vintf-all` → COMPATIBLE。**不动 TF 卡、不换现有 initrd.img、不 produce super.img**。

- **Batch 2（待用户确认后开编）— 首次重编干净 `super.img` + 首刀瘦身 `initrd.img`。**
  这是第一个重编 image 的批次（**唯一进入 super.img 重编的批次**；Batch 1 仍只模块级）。范围=原蓝图 §3 S1–S3：

  1. `git switch -c b2-clean-super`；确认 `F:\rg34xxsp\backup-sd184-good\` 可回滚。
  2. 先处理硬前置：把 0157 从 `/root/rg34xxsp-kernel/patches` 的 build 列表移除（或加 repo 内 undo patch），保证重编 Image 不会回退 sd184。
  3. 大件搬家：Settings 18.6 MB → `PRODUCT_PACKAGES += Settings`（保留 3 个 Java patch）；mesa 24.64 MB → `device/.../prebuilt/Android.bp`
     `cc_prebuilt_library_shared`；framework-res 7.13 MB → 由带 overlay 的正常 system build 生成（不再 overlay 旧 APK）。删对应 first-stage block。
  4. `cd /root/android/lineage && source build/envsetup.sh && lunch lineage_rg34xxsp-userdebug`
     `rm -f out/target/product/rg34xxsp/{system.img,product.img,system_ext.img,vendor.img,super.img}`
     `m -j8 systemimage productimage systemextimage vendorimage` → `m -j8 superimage` → 得到**全新干净 super.img**
     （与 sd184 的旧 super 无承袭）→ 写成 `F:\rg34xxsp\stage-sd185-b2\super.img`（暂不写卡）。
  5. `_build_init.sh`→`_repack.sh` 产出瘦身 initrd（本轮目标先掉 S1–S3 的 50.4 MB 未压 / 25.8→~2.4? 按蓝图预计 <2 MB化进度），
     `verify-patch-chain.sh` 行数应从 3658 明显下降；确认 boot 快照仍可跑（`live-standby-state`）。
  6. 写前回滚点：留 sd184 backup；先只让用户刷 `super.img + initrd.img`（不碰 Image/DTB），回归 §4 全表；过→进入 B3。
- **Batch 3（终局）— 拆 first-stage 膏药：** Batch2 验收后，照 §2 映射搬剩余 D/VP/RRO/PP/V，删 `apply.sh` 33 循环 + 2 直调 + base
  first-stage patch（`first_stage_init.cpp` 3658 → 接近 AOSP ~337 行），`initrd.img` → <2 MB；删 `patch-live-snapshot`/`patch-devprobe`/`patch-adb-bringup`
  等 X 项，最终全量回归；**不再需要重编 super（沿用 Batch2 的）**。

### 9.3 数字（汇报口径）

- 全量 B 完成后可从 first_stage_init 剥离：**33 个 apply 循环 patch-*.py + 2 个直调 patch（drm-master/gralloc-drop-master） + 1 个
  init-first-stage-publish-ramdisk-fstab.patch = 36**；另有 9 个链外 patch-*.py 属 B3 一并归档。first_stage_init.cpp 3658 行→接近 337 行基线。
- `initrd.img`：sd184 25,817,195 B（未压 ~54.85 MB）→ 目标 **<2 MB（瘦 ~92%）**；大头 Settings 18.6MB + mesa 24.64MB + framework-res 7.13MB = 92.8%。
- Batch1 只做编译验证（本批无 image 产出）；Batch2 是第一次、也是唯一一次重编 super.img 的批次。
- **执行记录 12-17 21:05：Batch 2 编包+产线体检完成**（b2-clean-super，未写卡）：first_stage_init.cpp 3658→2872 行；
  super.img 1,331,305,168 B sha `0ccada95…`；initrd.img 1,937,826 B sha `a5222d33…`；详见 `docs/BATCH2-REPORT.md`。

