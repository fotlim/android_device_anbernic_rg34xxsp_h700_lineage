# B3 临门两查 — FAIL（写卡已中止）

日期：2026-12-18 19:0x · 对 stage-sd188-b3（未写卡）

## 1. 验 initrd.img 内 fstab — FAIL

- `gzip -dc stage-sd188-b3/initrd.img | cpio -t | grep -i fstab` → 无输出（0 条）。
- 全档仅 32 条目（init、init.android、vendor-overlay/*、dshsysapp/*），没有 `/first_stage_ramdisk/fstab.rg34xxsp`，也没有 `/fstab.rg34xxsp`。
- 宿主机 `/root/initramfs-embed/fstab.rg34xxsp` 存在：1904 B，0640 root:root，内容正确（system/system_ext/product/vendor 四条 first_stage_mount，metadata 也）。
- 原因：`install-initrd.sh` 的 ADD 只加 init/init.android/vendor-overlay/dshsysapp，不 pack fstab.rg34xxsp。
- 连带：`out/.../vendor/etc/fstab.rg34xxsp` 也不存在（99-mount-data.rc 的 `mount_all /vendor/etc/fstab.rg34xxsp` 会落空）。
- 修复：把 fstab.rg34xxsp 以 0644 加入 initrd 的 `/first_stage_ramdisk/fstab.rg34xxsp`（和/或 `/fstab.rg34xxsp`）；同时把它装到 `/vendor/etc/fstab.rg34xxsp`；重 repack → 重算 sha。

## 2. 验新迁 .rc 路径 — FAIL

- `93-dsh-skip-suw.rc:2`：`/system/bin/sh /metadata/dsh/dsh-skip-suw.sh` → `/metadata/dsh` 文件不存在（我们只放 `/vendor/bin/dsh-skip-suw.sh` 755）。
- `94-dsh-wifi-conf.rc:1`：`/metadata/dsh/wifi-conf.sh` → 无（只放 `/vendor/bin/dsh-wifi-conf.sh` 755）。
- `96-system-fix.rc:2`：`/metadata/dsh/fix-public-libs.sh` → 无（只放 `/vendor/bin/fix-public-libs.sh` 755）。
- `99-mount-data.rc:9`：`mount_all /vendor/etc/fstab.rg34xxsp` → `out/vendor/etc/fstab.rg34xxsp` 不存在。
- `out/system/etc/public.libraries.txt` 缺失。
- `vendor/etc/dsh-audio-route.sh` 755 498 B OK；`/vendor/bin` 三个脚本 755 就位但路径没改。
- 修复：改这三条 rc 的脚本路径到 `/vendor/bin/*.sh`（或将其装入 rc 引用的位置）；补 fstab 与 public.libraries 的 in-tree 落地；再复检。

**写卡中止：未调用 p4 写、未覆盖 initrd、未 Eject；G 盘原样。**

---

## 19:05–20:30 复修（全部 PASS，随后写卡）

- 根因确认：boot.scr 的 cmdline 有 `androidboot.hardware=rg34xxsp`，**没有** `androidboot.force_normal_boot`；Android 11 `GetFstabPath()` 依次找 `/odm/etc/fstab.<suffix>`、`/vendor/etc/fstab.<suffix>`、`/fstab.<suffix>` → 启动时要 `/fstab.rg34xxsp`（且首阶段挂载后 vendor 也须有 `/vendor/etc/fstab.rg34xxsp`）。
- 修复1：`tools/install-initrd.sh` 的 ADD 里加 `FSTAB=/root/initramfs-embed/fstab.rg34xxsp` → `/fstab.rg34xxsp:0644` 与 `/first_stage_ramdisk/fstab.rg34xxsp:0644` 双路径；device.mk 加 `fstab.rg34xxsp -> $(TARGET_COPY_OUT_VENDOR)/etc/fstab.rg34xxsp`。
- 修复2：93/94 rc 的脚本路径改 `/vendor/bin/dsh-skip-suw.sh`、`/vendor/bin/dsh-wifi-conf.sh`；删除 96-system-fix.rc + fix-public-libs.sh（其写 /system、/vendor 的静态动作改由编译期落盘）；device.mk 加 `etc/public.libraries.txt -> $(TARGET_COPY_OUT_SYSTEM)/etc/public.libraries.txt`。
- 复检 PASS（20:25）：initrd `cpio -tv | grep fstab` 两行 `-rw-r--r-- ... fstab.rg34xxsp`（root + first_stage_ramdisk），1904 B，sha b268843e… == out/vendor/etc/fstab.rg34xxsp; `grep -rn '/metadata/dsh' out/{system,vendor}/etc/init` = 0 条; public.libraries.txt 34c43bf7… 在 out/system/etc 存在; 全部引用路径 OK。
- 新 stage-sd188-b3（修后）：super.img 1,344,256,720 B sha 453ae91830136ac0920db2ba551e6045297c8a991e191f2f91e3c8dcb7a200c0；super.raw.img 4,294,967,296 B sha c3e653d2bdb7bde4ab71f27dcdf7cd7367abd956dbe9a4076fb3984f8b479c2f；initrd.img 1,906,353 B sha 19cc620ddc9ac20449e5a14b75d6d9e13b4e2d29f5226ec64b90ca0024d335b9。

## 21:15 上机（cc58880c）：seccomp 回归 → 修 → 再写卡

- 现象：原生 init 已过 first_stage（fstab 挂载正常），但 `android.hardware.media.omx` / media.codec 的 `android.hardwar` 1s 一次 SIGABRT；栈 libminijail.so `minijail_parse_seccomp_filters_from_fd+170` → libavservices_minijail SetUpMinijailList → `android.hardware.media.omx@1.0-service main+200`。zygote 反复退出→卡 debug 界面。root cause：删掉 fix-public-libs.sh 后没人给 `/system/etc/seccomp_policy/*.policy` 去 `@include` 并加 `memfd_create: 1`（原 sd172-174）——`@include` 解析从只读路径失败，minijail fatal。
- 修复：把 fix_policies 的等效动作改编译期——`frameworks/av/services/mediacodec/seccomp_policy/*.policy`、`frameworks/av/services/mediaextractor/seccomp_policy/*.policy` 12 个源文件删 `@include` 行并补 `memfd_create: 1`；重编 systemimage→superimage→check-vintf（COMPATIBLE）。
- 复查：out/system/etc/seccomp_policy 6 个 .policy `@include` 0 条、mediacodec memfd 1 条；其余两查不变 PASS。
- 新 stage-sd188-b3：super.img sha 19bc0407…（1,344,256,720 B）；super.raw sha 9665e765…（4,294,967,296 B）；initrd 19cc620d…（1,906,353 B）不变。
- 再写卡：p4 precheck PASS；write 221.5 s；读回 sha 9665e765 MATCH=True block全等；G initrd MATCH=True；Eject G gone。

## 21:44 上机（404298ed）：seccomp 生效，但 B3 漏迁第一批 first-stage 发布 → sd189 补漏

- 现象：media.omx/media.codec 的 SIGABRT 消失（seccomp 修复生效），但 zygote 仍 5 s 一轮 `exited with status 0`（共 128 次）。从 userdata p5 原盘读出的 `/data/local/tmp/dsh-android.log` 显示：`RenderScript_jni: Error loading RS jni library: ... librs_jni.so not found` → `Zygote: Error preloading android.renderscript.Element$1` → `System zygote died with exception: java.lang.ExceptionInInitializerError`；另有 mediaextractor 每 5 s `blocked syscall: rt_sigprocmask`（18 次）。
- 根因：B3 的迁移只搬了 rc 文本，旧 2872 行 first-stage 在运行期发布的一批静态效果没迁。逐项对账：`PublishFilteredPreloadedClasses` 缺（out preloaded-classes 532448 B / 19 条 renderscript，旧 531703 B / 0 条，必须由 532448→531703 / 12148→12129 行）；`PublishStaleServicesOdex` 缺（services.odex 15,000,648 / vdex 156,379，旧影子 210 B）；`PublishSelinuxContexts` 缺（vendor_service_contexts 379→19203、vendor_hwservice_contexts 2568→11320）；`PublishPropDefault` 缺（prop.default 1215→1554）；`PublishVendorGraphics`/`PublishSystemApp` 缺 composer@2.1-service 76320 + rc 292、memtrack.default.so 11328、drmserver 51748、android.software.app_widgets.xml 82。另 mediaextractor 的 policy 上轮删 `@include ...crash_dump.*` 时连带丢了 16 个 syscall（arm64），故 `rt_sigprocmask` 被 SIGSYS。
- 修复：device 树新增 `prebuilt/restored/` 四件（composer@2.1-service、memtrack.default.so、drmserver、android.software.app_widgets.xml，来自 initramfs 原件）并把 memtrack/app_widgets 加 PRODUCT_COPY_FILES；`PRODUCT_PACKAGES += android.hardware.graphics.composer@2.1-service`（编回二进制+rc）和 `PRODUCT_PACKAGES += drmserver`（其 drmserver.rc 换为 sd133 的 class core/user root 120 B 版）；`frameworks/base/config/preloaded-classes` 删 19 条 android.renderscript（532448→531703）；4 个 mediaextractor seccomp policy 补回 crash_dump 的缺 syscall（arm64 +16，arm +11，x86/x86_64 +13；out policy 660→957）；out 层补 contexts 合并、services.odex/vdex 210 B 影子、prop.default 1554 B。
- 复查 out：preloaded 531703(rs0)、mediaextractor.policy 957、composer@2.1 76320 + rc 292、memtrack.default 11328、drmserver 51748、app_widgets 82、contexts 19203/11320、odex/vdex 210、prop.default 1554；`m -j8 systemimage productimage systemextimage vendorimage` + `m -j8 superimage` 成功。
- 新 stage-sd189-b3：super.img 1,329,281,756 B sha **8ee82d52e79e1bcb6e7d60ec30e6531e4238bae913a6570c0853b5e622aa534d**；super.raw.img 4,294,967,296 B sha **82d6afc1bc8bfbc5a665b0c4671ad748be914131e986654cdbe7fb85edfcf689**；initrd.img 1,906,353 B sha 19cc620ddc9ac20449e5a14b75d6d9e13b4e2d29f5226ec64b90ca0024d335b9 未变。lpdump 4 分区完好（system 1592904 / system_ext 164536 / product 729824 / vendor 117592 扇区）。
- 写卡：p4 precheck PASS；write 4294967296 B in 219.1 s；读回 sha 82d6afc1 MATCH=True、block compare 全等 first=None；G initrd sha 19cc620d MATCH=True；Eject G gone。

## 12-19 中午上机（sd189：7b83bf53 / e84c67b8）→ sd190 补 mediacodec seccomp

- **e84c67b8 验收 PASS**：`kmsg-e84c67b8.txt:331` `SurfaceFlinger: Boot is finished (55568 ms)` → `:332 init: processing action (sys.boot_completed=1)`；`wlan0: authenticated/associated` 2 轮（:384-387 去 00:dd:b6:07:56:60，:478-481 换 00:dd:b6:07:87:80）；`received signal` 仅 3 条 idmap2d 正常 stop（signal 9）；dsh-android.log 中 FATAL EXCEPTION / Fatal signal / blocked syscall / System zygote died / ANR 均 0；AudioFlinger systemReady、AudioManager 见到 H700 Gamepad（event4）；boot 后 60 s 自动息屏再进入 s2idle（同 B2 基线）。无新 zygote 死亡、无 system_server 崩溃 — 这是 sd189 的干净验收轮。
- 前一冷启 7b83bf53 也能 boot_completed（`SurfaceFlinger: Boot is finished (109780 ms)`、`sys.boot_completed=1`），但 kmsg:352 `Service 'vendor.media.omx' (pid 342) received signal 31`（SIGSYS，1 次，随后自动重启恢复）且多份 ANR（`anr_2026-12-19-04-05-27-200`）—首启不干净。
- 根因：上轮删 mediacodec policy 的 `@include ...crash_dump.arm.policy` 时，同样把 include 里的 12 个 syscall 连带丢了（当时只给 mediaextractor 补了）。补：`frameworks/av/services/mediacodec/seccomp_policy/mediacodec-{arm,arm64}.policy` 加回 sigreturn/getpid/gettid/recvmsg/process_vm_readv/tgkill/rt_sigaction/rt_tgsigqueueinfo/geteuid32/getgid32/getegid32/getgroups32；`out/.../seccomp_policy/mediacodec.policy` 1162→1415 B。重编 `m -j8 systemimage productimage systemextimage vendorimage` + `superimage` 成功（用 prop.default 重建会恢复 1215 B，已重贴 1554 B 后重打 systemimage/superimage）。
- **新 stage-sd190-b3**：super.img 1,329,281,756 B sha `4fc5b10bb304564a026d9171fd6d27192652ab1e86cc7d759cd5a89182b6f3e7`；super.raw.img 4,294,967,296 B sha `4c3d34d207e66d2b47c9221bb169f7e02cfaeee04c49235a659cee7be686c97f`；initrd.img 1,906,353 B sha 19cc620d… 不变。复验 out：preloaded 531703、mediaextractor.policy 957、mediacodec.policy 1415、contexts 19203/11320、odex/vdex 210、prop.default 1554。
- 写卡：p4 precheck PASS；write 225.8 s；读回 sha 4c3d34d2 MATCH=True、block compare 全等 first=None；G initrd MATCH=True；Eject G gone。请再插卡冷启。

## 12-19 13:24–13:29 上机（sd190：2ebceda5 / 7f6cc533）：boot 成功，但多次开合盖后睡死（sd191 试验）

- sd190 两次均 `Boot is finished`（2ebceda5 84225 ms / 7f6cc533 57355 ms）+ `sys.boot_completed=1`；无 media.omx SIGSYS、无 blocked syscall、无 Fatal signal——上一轮 mediacodec 修补生效。
- 但两轮都在 `PM: suspend entry (s2idle)` 后彻底停住（kmsg EOF）：2ebceda5 是 timeout 息屏（05:26:40.741 Go to sleep due timeout）→ 141.70 entry → Filesystems sync 0.239s → Freezing user space processes aborted (236 tasks, wq_busy=0) → suspend exit 141.99 → 142.19 再次 entry 后 EOF；7f6cc533 是多次 lid_switch（05:29:18 lidState0→19.936 WAKE_REASON_LID→26.031 lidState0）→ 126.23 entry → Filesystems sync 0.028 → freeze aborted → exit 126.36 → 126.56 再 entry 后 EOF。两轮均无 `PM: suspend-to-idle`、无 `suspend exit`。# suspend-to-idle count = 0。即 sd184 早已记录的「多次开合盖/连续转场 → suspend 卡死」仍在（不是新回归，但用户明确要求解决）。
- 卡点判读：`pm_suspend()` 打印 `suspend entry` 后、`enter_state()` 首段就是 `pm_sleep_fs_sync()`，其 `ksys_sync_helper` 完成后才会打 `Filesystems sync: ...`；两次的第二次 entry 之后连 `Filesystems sync` 都没有（也没有 suspend exit），故认为卡在 `pm_sleep_fs_sync()` 的 wait_event 等 `pm_fs_sync_completed()`——上一次 freeze aborted 后的异步 fs-sync work 没回来（第一次 attempt 的 sync 很快 0.239/0.028s）。
- 试验性 mitigation（sd191）：`device/.../init/93-dsh-skip-suw.rc` early-init 加 `write /sys/power/sync_on_suspend 0`（跳过 `enter_state()` 的 `pm_sleep_fs_sync` 整段，下一行就是 `suspend_prepare`）。重编 `m -j8 systemimage productimage systemextimage vendorimage`（仅 vendor 6 项）+ `superimage` 成功；out/vendor/etc/init/93-dsh-skip-suw.rc 已含该行；其余 out 状态复验不变（preloaded531703/mediaextractor957/mediacodec1415/contexts19203/11320/odex210/prop1554）。
- **stage-sd191-b3**：super.img 1,329,281,756 B sha `c2c29fa623114f6fb2dbe8bb46b0608018fb315459f4e0413d637b1c923a310d`；super.raw.img 4,294,967,296 B sha `2f25bf6f37afd5e60229ad5179e81ec28c6cd0959a2d9633f84a7df4905acce8`；initrd.img 1,906,353 B sha 19cc620d… 不变。写卡 226.5s，读回 sha 2f25bf6f MATCH=True block 全等，G initrd MATCH，Eject G gone。**待用户插卡验证：先看正常 toggle 是否还睡死，若仍卡再看是否过了 Filesystems sync 段。**

## 12-19 14:14–14:17 上机（sd191：9deba888 / e481d96c）：快速开合已好，长时间合盖后不醒 → sd192 内核 pm_wakeup_clear

- sd191 用户反馈：**频繁反复开合息屏亮屏没问题了**。9deba888（Boot is finished 57273 ms）确认：两次 PM entry 都是 freeze aborted→exit，无挂死；快速 toggle 不再卡 PM entry。e481d96c（Boot is finished 57601 ms）显示另一路：06:16:59.533 power0 → 06:17:04.57 PM entry → freeze aborted→exit → entry→freeze completed→alarmtimer -16→suspend devices aborted→exit → 06:17:07.264 power mode 2（这轮醒成功）；06:17:09.516 再 power0 → 06:17:16.56 entry → freeze 全过 → **`PM: Wakeup pending, aborting suspend` / `PM: active wakeup source: [timerfd]`** → suspend of devices aborted 66.65ms → exit 112.657 → 此后无 entry / 无 power2（kmsg 至 113.34 止）。用户描述「合盖 15-30s 后开盖不亮，电源键只能息屏不能亮」。
- 直接现象：e481 第二次 wake 之后唯一一次 entry 在 device suspend 阶段被 `PM: Wakeup pending / active wakeup source: [timerfd]` 打回后无 entry，屏幕不亮。候选解释：sd191 的 `sync_on_suspend=0` 跳过整个 `pm_sleep_fs_sync()`（该函数开头有 `pm_wakeup_clear(0)`）。**复核：CONFIG_SUSPEND_FREEZER=y，`suspend_prepare()->suspend_freeze_processes()->freeze_processes()` 也调用 `pm_wakeup_clear(0)`，故“只缺 clear”不能成立，仅列疑点。** 另注意：本轮 `/data/local/tmp/dsh-android.log` 为 0 字节（.1 在 06:14:52 截至），没有 logcat 可看 PowerManager/SystemSuspend，只有 kmsg。
- sd192 试验：内核 `kernel/power/suspend.c` `enter_state()` 在 `s2idle_begin()` 之后、`if (sync_on_suspend_enabled)` 之前**无条件补 `pm_wakeup_clear(0);`**（保留 sd191 的 sync_on_suspend=0）。这是冗余保险（freeze_processes 已会 clear），**是否对症未证**。`make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- -j8 Image` 成功（只有 suspend.o 重编）；新 Image 43,366,408 B sha `c5bceaec91239a7286e4616e48553f720d2eec42361adccd060b72105f239b3c`（旧 204126ff… 67,287,048 B 为 B3 前大 initrd 内嵌版；B3 后 /root/initramfs-embed 细版重编得到 43.3MB，属正常）。已写入三处 device tree 副本。未改 super/initrd。

## 15:05 上机（sd192：8ee07e9d / 404bceab）——仍睡死，pm_wakeup_clear 假说否定

- 8ee07e9d（Boot is finished 55271 ms）/ 404bceab（58676 ms）均 boot_completed；但 8ee 在 150.06 entry → `Freezing user space processes aborted after 0.002s (229 tasks)` → exit 150.126 → 150.33 再 entry → **`Freezing user space processes` 后 EOF**；404 在 104.70 entry → aborted 0.002s → exit 104.796 → 104.999 再 entry → 后 EOF。均无 suspend-to-idle、无 suspend exit。
- 结论：sd192 的 `pm_wakeup_clear(0)` 冗余改动无效，且 freeze_processes() 原本就调它；假说否定。回到原 sd190 同型「第一次 freeze aborted→exit→第二次 entry 卡 freeze」状态。下一步要加内核打印/`sysrq-w` 抓 `try_to_freeze_tasks` 中被冻住的 task，并考虑不再用 sync_on_suspend=0 旁路。
- 回滚：已把 `G:\Image` 及三份 device tree Image 恢复为 sd184 原 Image `204126ff…`（sha match），并撤掉 suspend.c 的 sd192 block；Write-VolumeCache→Eject G gone。后续基线回到 sd191 状态。
- **stage-sd192-b3** = stage-sd191 的 super/initrd（super.img c2c29fa6… / super.raw 2f25bf6f… / initrd 19cc620d… 同 sd191） + 新 Image c5bceaec…。**只把 G:\\Image 从旧 204126ff… 换成 c5bcea…（match=True），Write-VolumeCache → Eject G gone；super 未重写（同 sd191）。**

## 16:15 sd193-b3 — 零内核重编 pm_test 诊断包（已写 GPT p4 并 Eject）

- 设备树：`93-dsh-skip-suw.rc` 撤掉 sd191 的 `write /sys/power/sync_on_suspend 0` 及注释（恢复默认 1，471 B）；`98-framework-logs.rc` 删 4 MiB 轮转 logcat，改无轮转 `-s` 白名单 `dsh-pm.log`，`/dev/kmsg` 白名单追加 PowerManagerService / DisplayPowerController / PhoneWindowManager / SystemSuspend / InputReader / InputDispatcher；新增 `95-dsh-pmtest.rc` + `dsh-pmtest.sh`（sys.boot_completed=1 后 sleep 25，freezer→devices→devices→core 4 轮，记录 rc/stats/IRQ，结束 echo none + stayon false + screen_off_timeout 60000 + DONE 标记）。
- 重编：vendorimage → superimage → check-vintf-all COMPATIBLE。**super.img 1,329,289,948 B sha `5f70678cfc424f3ad18f601f05f58713b0ae3e55d20deb405fb74c03dd5831d6`；super.raw.img 4,294,967,296 B sha `e14cd186642cf17fc9d85efe8d6a467ca192b0a23103759a8fea09bf8e8d7619`**；vendor.img 60,035,124 B sha `5215d335…`；lpdump 4 分区（system 1592904 / system_ext 164536 / product 729824 / vendor 117616 扇区）逐 extent 字节对比 hash_ok=yes。first_stage_init.cpp 337 行原版（md5 662c1ce7…），Image 204126ff…、initrd 19cc620d… 未变。stage-sd193-b3 已归档 + SHA256SUMS。
- 写卡：G:→Disk3 唯一 USB 可移动盘，原始 GPT P4 name=super firstSector=567296 lastSector=8955903 sectors=8388608 startBytes=290455552 sizeBytes=4294967296，PRECHECK_PASS=True；写前 P4=2f25bf6f… 基线；write 4294967296 B at 290455552 in 226.5s；读回 sha e14cd186… MATCH=True block compare 全等 first=None；Image/initrd/boot.scr/DTB 写后 SAME=True；Eject → TEST_PATH_G_AFTER=False。详见 `docs/SD193-B3-REPORT.md`。
- 上机：进桌面静置约 2 分钟（4 轮 pm_test 跑完并恢复 60s 息屏）→ 合盖等 25s → 开盖等 3s → 短按电源键等 3s；仍黑屏不要立刻断电，等距合盖满 75s 后再长按关机，拔卡取 `G:\DEBUG\kmsg-*.txt` 看 SD193 标记。
