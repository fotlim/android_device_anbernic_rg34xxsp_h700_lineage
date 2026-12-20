# Batch 3 拆弹审计 — first_stage_init.cpp 2872 行 → 原版 337 行

- 日期：2026-12-18 晚 · 只读审计，**未改代码、未重编**
- 对象：`/root/android/lineage/system/core/init/first_stage_init.cpp`，2872 行（149,904 B），
  快照副本 `F:\rg34xxsp\first_stage_init_2872.cpp`
- 原版基线：AOSP 337 行；当前多 2535 行（+88.2%），含 129 处 `sd*` 注释标记。
- 前置：B2 已用 `patch-b2-clean.py` 删了 Settings/mesa/framework-res + B1 的 14 个静态 PublishTextFile
  及 14 个常量（3658→2872）。本文只审剩下的 2872。

## 0. 先说结论（防再踩 sd79 坑）

1. 剩余 2872 行**大头不是“可直接删的等价副本”**：逐文件看，只有 1 个 `PublishTextFile` 目标同 out 同字节
   （memtrack rc）；4 个同路径文件内容 **DIFF**（仍必须靠 first-stage 或先搬），其余 18 个目标 out 里
   根本没有文件。**绝不能因为“B1 已搬过”就 assume safe**——sd187 的 wifi.xml 就是反例（B1 文件是 sd79
   旧占位，B2 删 first-stage 覆盖后 FEATURE_WIFI 丢失→phase 550 NPE）。B3 每删一段前必须拿**本版 out
   （或 super.raw 里）的字节**与 first-stage 写入字节 `cmp`，不是看名字。
2. 真正能先删的：B2 之后变成空壳/纯调试的段（`PublishJoyMouseRc()` 已空、devprobe、live-snapshot、
   adb-bringup）与 publication helper。
3. 需走 AOSP 标准 `git format-patch` 的是源码补丁（不在 first_stage 行里）：minigbm、wifi_hal_fallback、
   Settings 3 补丁、drmSetMaster / drmDropMaster 等，见 §3。

## 1. 剩余 2872 行逐段清单（按顶层函数/常量块，行号=快照副本）

| 行号 | 段 | 行数 | 归属 | 下一步/依据 |
|---|---:|---:|---|---|
| 1–184 | 顶部 include/namespace + `pubnote/pubflush/PublishOne` 发布底座 | 184 | 原版头 + 基础设施 | 删所有 Publish* 后随链消失；pubnote receipt 是 B 阶段自建，不留 |
| 185–283 | `kMountDataRc`→`PublishMountRc`；`kFrameworkLogsRc`→`PublishLogRc`；`kGraphicsRc`→`PublishGraphicsRc` | 99 | D 待搬设备树 | 三个 rc 正文，要落 `device/.../init/`；先逐字节 diff 后删 |
| 284–483 | `kPublicLibraries`、`kFixPublicLibsSh/Rc`、`PublishSystemFix`、`PublishTextFile` | 200 | D/构建期 | public.libraries + 96-system-fix.rc（filter 脚本），先搬再删 |
| 485–634 | `kVendorGraphicsFiles[]`、`PublishVendorGraphics` | 150 | V 待搬 | 从 ramdisk 发 vendor graphics 库（B2 未动这段，只动了 PublishMesa 的 6 个 Copy） |
| 635–797 | `kServiceCandidates`…`PublishSelinuxContexts` | 163 | D（sepolicy contexts） | 发布 service/hwservice contexts 表 |
| 798–908 | `kDevProbeSh/…UidSh/Rc` + `PublishDevProbe` | 111 | **仅调试钩子** | 建议直接删，不做产品 |
| 909–1148 | `kNetdRc`,`kMemtrackRc`,`kSystemServerClasspathRc`,`PublishFilteredPreloadedClasses`,`PublishPropDefault`,`PublishStaleServicesOdex` | 240 | 混合 D/VP | 大多待搬；**唯一 EQUAL：`kMemtrackRc` 195 B == out/vendor/etc/init/android.hardware.memtrack@1.0-service.rc → 这一条可安全删**；其余 DIFF |
| 1149–1309 | `kComposer21Rc/kComposer22RcOff`、`kWifiStubRcOff`、`kWpaSupplicantRc`、`kDshWifiConfSh/Rc`、`PublishServiceRcOverrides` | 161 | D | composer2.2 rc 206→270 DIFF、wifi supplicant rc 479→676 DIFF、allocator rc diff → 先搬；wifi-stub 已废 |
| 1310–1425 | `DevNodeForBlock`、`MountCardBoot`、`CopyAppAt` | 116 | 基础设施 | 随链删 |
| 1426–1605 | `PublishSystemApp`（B2 已删 Settings 块，剩 SystemUI/Trebuchet/FusedLocation/DshFallbackHome/DshJoyConfig/joymouse/glprobe） | 180 | PP/D 待搬 | 与 device.mk 的 PRODUCT_PACKAGES 对齐后删 |
| 1606–1698 | `kMesaRc`、`kAllocatorRc`、`PublishMesa`（B2 已删 6 个 Copy，剩 rc） | 93 | D | out 无 96-mesa.rc/allocator rc → 先落 device 树 |
| 1699–2171 | `kLiveSnapshotSh`（455行）、`kLiveSnapshotRc`、`PublishLiveSnapshot` | 473 | **仅调试钩子** | 建议彻底删（见 §4）；占剩下 2872 的 16.5% |
| 2172–2433 | `kSkipSuwSh`（241行）、`kSkipSuwRc`、`PublishSkipSuw` | 262 | D（运行期 provisioning） | sd183 standby/screen_off 等、skip SetupWizard 的 settings 迁移；先落 device 初始化脚本/默认配置，再删 |
| 2434–2495 | `kAdbBringupSh/Rc`、`PublishAdbBringup` | 62 | **仅调试钩子** | 已搁置（sd162）；建议删 |
| 2496–2502 | `PublishJoyMouseRc()` | 7 | 空壳 | B1 已用 `device/.../init/91-dsh-joymouse.rc` 取代，函数体已空 → 直接删 |
| 2503–2522 | `PublishAudioHalFiles`（两 ABI 的 audio.primary Copy） | 20 | V 待核对 | B1 已 PRODUCT_PACKAGES 双位 audio.primary；需 cmp 字节对上 out 后删（不相等就继续留） |
| 2523–2646 | `PublishRamdiskFstab` 的 124 行 | 124 | **base 补丁根** | 删前必须确认 vendor fstab/init rc 已正常（否则 /data 不挂）→ 对应删 `init-first-stage-publish-ramdisk-fstab.patch` |
| 2647–2872 | `LoadKernelModules` + `FirstStageMain`（含 20+ 个 Publish* 调用点） | 226 | 原版骨架 + 调用网 | 调用点删完 → 回到 337 行原版 |

### 1.1 实际做的逐文件 diff 结果（Python 解 C 字符串字面量 → 对 out 同路径文件字节）

| 目标（PublishTextFile literal） | 字面量 B | out 文件 B | 结果 |
|---|---:|---:|---|
| `/vendor/etc/init/android.hardware.memtrack@1.0-service.rc` | 195 | 195 | **EQUAL → 可安全删（唯一）** |
| `/system/etc/init/netd.rc` | 519 | 590 | DIFF → 不能删，先搬 |
| `/vendor/etc/init/android.hardware.graphics.composer@2.2-service.rc` | 206 | 270 | DIFF → 不能删，先搬 |
| `/vendor/etc/init/android.hardware.wifi.supplicant-service.rc` | 479 | 676 | DIFF → 不能删，先搬 |
| `/vendor/etc/init/android.hardware.graphics.allocator@4.0-service.minigbm.rc` | 359 | 962 | DIFF → 不能删，先搬 |
| 其余 18 个 PublishTextFile 目标 | 见 `audit_first_stage_diff.py` | out 无文件 | 无“已等价”依据 → 先搬 |
| （反例存档）`/system/etc/permissions/android.hardware.wifi.xml` | B1 旧文件无 feature；sd187 已改回 sd80 两 feature 并重编 | 一致 | 本轮已验证；**说明为什么每件都必须 diff** |

脚本：`F:\rg34xxsp\audit_first_stage_diff.py`（解 const char 字面量、按 5 个 out 存在文件比较）；
未在 out 的 18 个 literal 为 `/metadata/dsh/*`、`/vendor/etc/init/9*.rc` 等（正常构建根本不产）。

## 2. AOSP 主干 `patches/`（git format-patch）清单（不在 2872 行内）

| 源补丁 | 目标源 | 动作 |
|---|---|---|
| `patches/minigbm/minigbm-graphics.patch` + `sun4i.c`（patch-vendor-graphics 相关） | `external/minigbm/drv.c`, `sun4i.c`, cros_gralloc | 整理 `000x-*.patch` 到 device/patches，normal build applypatch |
| `patches/wifi-hal/wifi_hal_fallback.cpp`（sd148 shim） | `frameworks/opt/net/wifi/libwifi_hal/` | git format-patch（B2 的 `patch-b2-clean.restore_wifi_shim()` 也还会重 assert） |
| `patch-settings-video-anr.py`、`-tether-anr.py`、`-webview-npe.py` | `packages/apps/Settings/...` | 3 个 Java 补丁 → format-patch |
| `patch-drm-master.py` / `patch-gralloc-drop-master.py` | `drmdevice.cpp`、`cros_gralloc_driver.cc` | format-patch |
| `patch-lineage-wifi-npe.py`（链外） | `lineage-sdk/.../ProfileTriggerHelper.java` | 可选归档；sd187 用 FEATURE_WIFI 不需它 |

## 3. 仅调试钩子建议（保留轻量开关 vs 彻底移除）

| 钩子 | 行数 | 建议 |
|---|---:|---|
| `kLiveSnapshotSh`/`PublishLiveSnapshot` | 473 | **彻底移除**。它每秒拍 170s 级 dumpsys 到 /metadata/dsh，纯 bring-up；B3 后留少量 adb/logcat 通道即可 |
| `PublishDevProbe` | 111 | 彻底移除（只读 selinux 探针，诊断用） |
| `PublishAdbBringup` | 62 | 彻底移除（sd162 已搁置） |
| `kmsg` logger / `pubnote` receipt | 散布在 helpers | 同上，随链删；恢复原生 `init_first_stage`。**不建议保留开关**：多一行 in-first-stage = 多一次重启风险，真的还要诊断可用 `adb logcat`/`dmesg` |

## 4. Batch 3 建议执行步骤（等用户拍板，未动）

1. 打 tag `b2-golden-sd187-b2c`（=0e2e7aa？加本文后提交）; 先做一份 `stage-sd187-b2c` 的 golden 清单 + sha 锁；`backup-sd184-good` 不动。
2. **逐文件 diff 前门**（防 sd79）：把 \#13 表 5 个 out 存在 file 再做：`python3 audit_first_stage_diff.py`；为每段从 first-stage literal 解出内容落到 `device/...` 对应路径，再 `md5sum` 对 `out/target/...`。**只有 EQUAL 才准删该段**；DIFF 的先改 device/ default 并重编看输出。
3. 迁 D/VP/PP/V 的剩余块（同 §1 表）：device tree init/rc、sepolicy contexts、props、product packages、prebuilt files。每块后 `m -j8 systemimage vendorimage`（或至少 `m -j8 systemimage`）。不重编 Image/DTB。
4. 源码 `git format-patch` 到 `device/.../patches/` 或 `patches/`（回填 vendor/device 的 common.mk `PRODUCT_...`）→ applypatch 验。
5. 删 `patches/apply.sh` 的 33 循环 + 2 直调 + base `init-first-stage-publish-ramdisk-fstab.patch`；删 `patch-b2-clean.py` 最后一步（已无块可删）；`first_stage_init.cpp` 回到 337 行（先备份 2872 快照）。
6. 重编 init 第一/第二段 → `initrd.img`（目标：只剩 AOSP ramdisk；<2 MB）；重新 `verify-patch-chain.sh` 要无/新行数。
7. **回归清单**：build `m -j8 ... init_first_stage bootimage`；boot `ran-*` stage8 size/magic OK, dmesg no Oops；720x480 display, SF running；WiFi 关联（wlan0 authenticated/associated）；audio `Frames written>0`、6/6 libraries、无 SIGPIPE/blocked syscall；Jelly no fatal；volume key、headphone 1→0 route；`live-input-devices` 5 input names 一致；`live-allprops` ro.hardware.audio.primary=rg34xxsp；s2idle auto screen-off+power wake; `live-standby-state`；last boot_completed=1；no new `Fatal signal/am_crash/am_anr`；若任何 FAIL→ backup-sd184-good。
8. 回滚：每一步保存上一版 stage；失败先回 sd187-b2c golden（不是 sd184）; 再不行 `backup-sd184-good`。

## 5. 关键文件

- `F:\rg34xxsp\first_stage_init_2872.cpp`（快照）
- `F:\rg34xxsp\audit_first_stage_diff.py`
- `docs/BATCH2-FINAL-REGRESSION.md`、`docs/BATCH2C-FIX-REPORT.md`
