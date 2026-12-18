# B 阶段 Batch 2 报告 — 干净 super.img + 瘦身 initrd.img

- 日期：2026-12-17 17:15–21:05
- 分支：`b2-clean-super`（从 `85b0770` 起）
- 状态：**编包 + 产线体检完成，未写 TF 卡，未改 Image / DTB；等确认**
- ⚠ 12-18：本包（sd185-b2，super 0ccada95…）首启卡 debug-init 屏。真根因与修复见 `BATCH2B-FIX-REPORT.md`（sd186-b2b，super 3a41a9dc…）——本报告产物已作废。
- 产物目录：`F:\rg34xxsp\stage-sd185-b2\`（super.img、initrd.img、SHA256SUMS.txt）

## ① 回滚闭环 / 分支 / 0157

- `git switch -c b2-clean-super` 完成（工作树干净）。
- `F:\rg34xxsp\backup-sd184-good\` 复核：5 个文件 + SHA256SUMS 全项验 OK；Image `204126ff…`（67,287,048 B）、
  initrd `c91cacde…`（25,817,195 B）、2 DTB、boot.scr、SHA256SUMS.txt。
- **当前 TF 卡在用的正常 super.img 本机已有完好备份（不是独立文件，在整卡镜像里）**：
  - 路径：`F:\rg34xxsp\rg34xxsp-sd-256.img`（8,589,934,592 B，整盘 sha256
    `69765b17029eaa990f8d59190a345cfcbacdb383c5ecc07440a972a1ad9c34f0`）
  - GPT p4：start sector 567296 → 偏移 290,455,552；sectors 8,388,608 → 4,294,967,296 B
  - p4 段 sha256 = **`2ab468f4c3e491c9cac99d7f8784aca8d6791c782c9241fe7d20ec5b86d767d2`**
  - 与删除前 `/root/android/lineage/out/target/product/rg34xxsp/super.img` 的 sha256 完全一致 ⇒ 备份完好。
  - 结论：**不是写卡前强制补备份项**（本机已有）。整卡镜像本轮未改（mtime 仍 Dec 15 13:00）。
- **0157 已停用（记录在案，本轮未重编/替换 Image、DTB）**：
  - `/root/rg34xxsp-kernel/patches/0157-input-axp20x-pek-do-not-report-the-key-press-that-woke-the-system.patch`
    → 同目录 `.patch.disabled`（2004 B）
  - `/root/repo/tools/build-kernel.sh` 中该行已注释（加 `sd184/B2: ... disabled`）；以后 build-kernel 不再打。
  - `F:\rg34xxsp\backup-sd184-good\Image` 204126ff…、两只 DTB 原样未动。

## ② 产线体检（逐项）

### 4.1 aapt2 dump resources（重编 `system/framework/framework-res.apk`）
`out/host/linux-x86/bin/aapt2 dump resources .../framework-res.apk`：
- `resource 0x0111009c bool/config_lidControlsSleep` → `() true`
- `resource 0x011100f6 bool/config_useDevInputEventForAudioJack` → `() true`
**两项同时生效 PASS**。原始输出存 `F:\rg34xxsp\_b2_aapt2_check.txt`。

### 4.2 产物存在性 / 完整性（out/target/product/rg34xxsp/）
- **audio.primary 双位**：`vendor/lib/hw/audio.primary.rg34xxsp.so` 24,276 B **ELF 32-bit ARM**；
  `vendor/lib64/hw/audio.primary.rg34xxsp.so` 42,288 B **ELF 64-bit AArch64**。`audio_hal/Android.bp`
  已有 `compile_multilib: "both"`，两位同时编入 PASS。
- **Mesa 23.3.6 全套（6 件，均 64-bit、原字节 check_elf_files:false/strip none）**：
  `vendor/lib64/egl/libEGL_swiftshader.so` 1,430,312；`vendor/lib64/egl/libGLESv2_swiftshader.so` 242,144；
  `vendor/lib64/hw/panfrost_dri.so` 14,648,424；`vendor/lib64/hw/libglapi.so` 1,239,224；
  `vendor/lib64/hw/libc++_shared.so` 6,766,464；`vendor/lib64/hw/libdrm.so` 313,720。
  安装路径：egl/ 2 件 + hw/ 4 件（原 LIBGL_DRIVERS_PATH=/vendor/lib64/hw）；无 32 位变体（原来只发 lib64）。
  `device/.../prebuilt/mesa/Android.bp` 六模块全部显式 `check_elf_files: false`、`strip: { none: true }`，
  `compile_multilib: "64"`，`stem` 原名。原 SwiftShader 两模块已 `enabled:false` 防同路径冲突。
- **VINTF**：`vendor/etc/vintf/manifest.xml` 2354 B，**11 个 `<hal>`**（audio, audio.effect, drm,
  graphics.allocator, graphics.composer, graphics.mapper, health, keymaster, media.omx, memtrack, usb），
  含 `android.hardware.media.omx@1.0`；无新增 manifest fragment，无重复；`m check-vintf-all` = **COMPATIBLE**。
- **audio_policy_configuration.xml**：15,466 B，含 `<volumes>` 70 个 `<volume>` 条目 + `Headphone` devicePort/route（2 处）。
- **audio_effects.xml**：7,359 B，`<libraries>` 恰 6 个：bundle/reverb/visualizer/downmix/loudness_enhancer/dynamics_processing。
- **seccomp_policy/mediaextractor.policy**：53 B，4 行 = memfd_create/ftruncate64/ftruncate/fcntl 各 `: 1`，mode 0755 世界可读。
- **keylayout/gpio-keys-volume.kl**：38 B = `key 114 VOLUME_DOWN` / `key 115 VOLUME_UP`。
- 以上所有 `stat` PASS（mode 0755/0644，root:root，可读）。

### 4.3 vendor/build.prop 四项
全部落盘：`debug.stagefright.c2-poolmask=786432`、`debug.stagefright.ccodec=0`、
`hwc.drm.use_overlay_planes=0`、`ro.config.ringtone=Ring_Synth_04.ogg`。

### 4.4 dsh-audio-route.sh / mem_sleep rc 路径与权限
- `vendor/etc/dsh-audio-route.sh` 498 B 0755；`vendor/etc/init/90-dsh-audio-hal.rc` 以
  `exec - root root -- /system/bin/sh /vendor/etc/dsh-audio-route.sh` 调用（用 sh 显式读，无 x 位依赖）。
- `vendor/etc/init/rg34xxsp-standby.rc` 361 B 0755，含 `on early-init` / `on boot`
  `write /sys/power/mem_sleep s2idle` + `write /sys/power/pm_debug_messages 1`（无 pm_test）。
- 两者都在 vendor 镜像内（非 first-stage overlay），只读分区只读、init 读 0644/0755 可读 → **无只读/权限冲突**。
- 已从 first_stage_init 删除对应发布块（`patch-b2-clean.py`，first_stage_init.cpp **3658 → 2872 行**，
  `verify-patch-chain.sh` = **OK ... byte for byte (2872 lines)**，唯一 hash bf200c3b…）。

### 4.0 开编前源码/模块核对（发现并修复两个缺口）
- audio_hal Android.bp `compile_multilib: "both"` —— PASS（原文）。
- Mesa prebuilt 6 件路径/大小与 initramfs 的 6 个原件逐字节一致（total 24,640,288 B）；模块定义已写。
- Settings 3 个 Java 补丁初查**不在** `/root/android/lineage` 源树（无 sd155/dsh-tether-stop/sd159 标记）
  → 已重跑 patch-settings-video-anr.py / tether-anr.py / webview-npe.py 补上并确认（VideoPreference:172、
  TetherEnabler:192、WebViewUpdateServiceWrapper:48/56），随后重编 Settings→system_ext→super。
- `wifi_hal_fallback.cpp` 初查也是原版 755 B（不是 7713 B shim）→ 已从 patches/wifi-hal 覆盖（sha b77845…）
  并重编 libwifi-hal→vendor→super（strings 有 `legacy HAL shim installed`）。
- `minigbm/sun4i.c`（width ALIGN 16/32）、`patch-drm-master`（drmdevice.cpp:138 drmSetMaster）、
  `patch-gralloc-drop-master`（cros_gralloc_driver.cc:97 drmDropMaster）均在树 PASS。
- 调试退路保留：`live-snapshot`/`live-standby-state`/kmsg 落盘钩子未删（留 Batch 3 最终清理）。

## ③ 最终产物对比（stage-sd185-b2/SHA256SUMS.txt）

| 文件 | sd184 旧（在卡） | sd185-b2 新 | 变化 |
|---|---:|---:|---:|
| super.img | 4,294,967,296 B / sha `2ab468f4…d767d2` | **1,331,305,168 B / sha `0ccada95…5ef5`** | **−69.00%**（新为 Android sparse v1.0） |
| initrd.img | 25,817,195 B / sha `c91cacde…1f5b28` | **1,937,826 B / sha `a5222d33…36215`** | **−92.49%** |

新 super.img sha256 = `0ccada95e44c3daca8750c4ce7a789b5e36c22529f0c5a6bfa2e72bdabad5ef5`
新 initrd.img sha256 = `a5222d33507789048858a05700fc87b3b3532e9ae3c09cb9fd442af9f9366215`
（对应 out: system.img 828,264,668 / system_ext 83,984,448 / product 372,543,624 / vendor 46,870,580）

## 编包记录
- 清理 system/product/system_ext/vendor/super 五个旧 img 及对应 PACKAGING  intermediates 后：
  `m -j8 systemimage productimage systemextimage vendorimage` → 成功（含中途补齐 out/symbols/apex/com.android.art.release/javalib
  目录后，02:49:25）；`m -j8 superimage` → 成功（02:14）；Settings 补丁重编→systemextimage→super；wifi shim 重编→vendorimage→super。
- 最终 super 是 settings+wifi 重编后的 `0ccada…`（之前两次中间 hash bb9a…/fcb2… 已作废）。
- 日志：`_b2_system_build.log`、`_b2_super_build.log`、`_b2_settings_rebuild.log`、`_b2_wifi_rebuild.log`、
  `_b2_check_vintf.log`、`_b2_postcheck.txt`。
