# B2→B3 控制变量审计（只读） — 2026-12-19 15:30

审计对象：B2 黄金基线（`3d2e2e4` + `first_stage_init_2872.cpp` 的 B2 运行态发布）↔ B3（`9bfb45f`，sd191 基线，sd192 已回滚）。
方法：`git diff`、`b3_literals/*.bin` 逐字节对照、`git show 3d2e2e4:...`、`aapt2 dump resources`、内核源码只读。**未编译、未写卡、未改内核。**

## 0. 结论（先看）

**没有找到能解释 s2idle 睡死的明确 B2→B3 单点回归。** 六方向逐项对账后，B2 与 B3 的电源参数、fstab、SELinux、input 资源当前完全一致；
唯一新增的 sleep 参数是 sd191 的 `write /sys/power/sync_on_suspend 0`（它本身是问题出现后的试验，不是 B2→B3 回归）；
另外确认 `dsh-android.log` 的 4 MB 轮转后 0 字节是 B3 的日志工具链新问题（B2 同样 `-r 4096 -n 2` 却轮转成功）。
因此按第 7 节走**零内核重编的 pm_test 诊断**，等用户拍板后再编包。

## 1. 电源与休眠配置

| 项 | B2（effective） | B3（9bfb45f） | 判定 |
|---|---|---|---|
| `rg34xxsp-standby.rc` | 存在，early-init: `mem_sleep s2idle` + `pm_debug_messages 1`，boot: 再写 mem_sleep s2idle | 同文件，`git diff 3d2e2e4..9bfb45f` = 空 | 无差异 |
| `init.rg34xxsp.rc` | 原样 | 同文件，diff = 空 | 无差异 |
| `93-dsh-skip-suw.rc` | 461 B（`kSkipSuwRc.bin`）：service 用 `/metadata/dsh/dsh-skip-suw.sh`；early-init 写 `mem_sleep s2idle`、`pm_debug_messages 1` | 671 B：路径改 `/vendor/bin/...`；另加 sd191 的 3 行注释 + `write /sys/power/sync_on_suspend 0` | 只差路径（gate fix）+ sd191 试验行；其余逐字同 |
| `dsh-skip-suw.sh` | 15410 B | 15410 B，`cmp` 相同 | 无差异 |
| `sync_on_suspend` | 无写入 → 内核默认 `sync_on_suspend_enabled = !CONFIG_SUSPEND_SKIP_SYNC`；.config `# CONFIG_SUSPEND_SKIP_SYNC is not set` → **1** | 仅 `93-dsh-skip-suw.rc` early-init 的 sd191 行写 **0**（sd189/190 时还没有） | **差异 = sd191 自身**；若审 B2 对 B3原始，默认均为1 |
| `mem_sleep` / `pm_debug_messages` | early-init 1 次（另 boot 再写 mem_sleep） | 完全同；只是 93 rc 和 standby rc 都写 | 无差异 |
| `system_suspend` 服务 | `/system/etc/init/android.system.suspend@1.0-service.rc` 标准版：`class early_hal`、user system、group system wakelock、CAP BLOCK_SUSPEND | 同文件（AOSP 未改） | 无差异 |
| PowerHAL | 无 android.hardware.power@1.0::IPower（B2 c80 log 「Cannot find entry ...」） | 同样没有；无新增 power HAL 服务 | 无差异 |
| 其它 service rc | — | `rg34xxsp-standby`、`init.rg34xxsp` 无改动；新增 rc 无 `wake_lock` 写入/无 declared wake lock | 无新增阻断者 |

## 2. 挂载与文件系统

- **`fstab.rg34xxsp` B2 与 B3 逐字节相同**（`git diff 3d2e2e4..9bfb45f -- .../fstab.rg34xxsp` exit 0，sha256 `b268843efcb035b1eeae294f6001b60bcdbee406532c161edc41a635699d7901`，1904 B）。
  - metadata：`ext4 noatime,nosuid,nodev  wait,formattable,first_stage_mount`
  - userdata：`ext4 noatime,nosuid,nodev,errors=panic  wait,check,quota,formattable,reservedsize=128M`
  - system/system_ext/product/vendor：same as B2.
- 交付途径差异不是内容差异：B3 `tools/install-initrd.sh` 只新增 FSTAB（`/fstab.rg34xxsp`、`/first_stage_ramdisk/fstab.rg34xxsp`）两份 cpio 条目 + device.mk 新增 `/vendor/etc/fstab.rg34xxsp`；B2 由 `PublishRamdiskFstab()` 在 first-stage remount/overlay 写入同两处同名 fstab。`stage-sd187-b2c/initrd.img` 的 cpio list 无 fstab（当时走 first-stage publish），B3 改由 initrd 装载；生效 bytes 同 `b268...`，dmesg 两次均 `EXT4-fs (dm-0..3) mounted` 且 userdata `mmcblk0p5 ... r/w`→**mount 选项无差异**。
- **debug-init 的 G: FAT 挂载**：`tools/debug-init/debug-init.c` 不在 3d2→9bfb 的 diff 里（文件未改）；`mount_boot_partition()` 仍是 `mount(boot_candidates[j], "/mnt", "vfat", 0, NULL)`（无 rw/ro/noatime 变更）。所以 **不存在 debug-init 挂载选项差异**。
  - 旁证：B2 `kmsg-c80` 的 16 条 `mmcblk0p1: Can't mount, would change RO state` 不是 debug-init 产生——是 B2 的 `live-snapshot.sh` 又 `mount -t vfat -o rw /dev/block/mmcblk0p1 $CARD` 的重复挂载；B3 删 live-snapshot 后为 0 条。属预期差异，非挂载参数问题。
- 结论：**mount/fstab 无任何可引起 sd190 第二次 `pm_sleep_fs_sync` 的字段差异**。sd190 的 `Filesystems sync` 行之后才挂，file system 类型/挂载参数/B2 同样存在；问题应在内核 `pm_sleep_fs_sync()` 自己的异步 work 机制，不在 fstab。

## 3. SELinux 与权限

- 启动参数 `tools/mk-sdcard.sh` 的 bootargs 一直有 `androidboot.selinux=permissive`（B2、B3 同）；B2 c80 与 B3（e84/e481）kmsg 的 avc 全部 `permissive=1` → **B2/B3 同为 permissive**。没有从 enforcing 变 permissive 或反之。
- 两个 context 表：B2 `PublishSelinuxContexts()` 的结果记录：vendor_service_contexts 379→**19203 B / 249 platform lines**；vendor_hwservice_contexts 2568→**11320 B / 86 lines**。B3 sd189 在 out 手工合回后 `stat` 也是 **19203 / 11320**（同一 merge 算法重现，0 duplicate skipped）→ 与 B2 等长同构。
- 比较 `git diff 3d2..HEAD`：没有改 `device/anbernic/rg34xxsp/sepolicy/*`、没有改 sepolicy 源文件；audit 范围内未发现权限/上下文差异。
- 在 permissive 下，SELinux 不影响 `suspend`/`power`/`input`/`display` 的访问判定。**无此方向回归**。

## 4. 输入与翻盖/电源键

- 现役 `out/.../system/framework/framework-res.apk`（7,128,804 B）`aapt2 dump resources`：
  `resource 0x0111009c bool/config_lidControlsSleep` → `() true`；
  `resource 0x011100f6 bool/config_useDevInputEventForAudioJack` → `() true`。
  与 B2 `BATCH2-REPORT.md:31-32` 完全相同（true/true）。无差异。
- 输入映射：`device/anbernic/rg34xxsp/keylayout`（`Vendor_484b_Product_14df.kl` 2102 B、`gpio-keys-volume.kl` 38 B）与 `dsh-joymouse` source 在 3d2→9bfb 的 diff = 空。DTS 的 `gpio-keys-lid` (PE7/SW_LID/wakeup-source)、`axp20x-pek` (KEY_POWER) 未动。B3 sd190 的 logcat 里仍见 `gpio-keys-lid` 设备 + `WAKE_REASON_LID` path 正常（当时审计上下文）。
- `dsh-joymouse`：source 未改，仍无 `wake_lock`/`device_init_wakeup` 调用（只读 input、uinput、jlog）。**但 B3 的 out `system/bin/dsh-joymouse` 是 20,616 B 的动态构建，B2 initrd 的 `dshsysapp/dsh-joymouse` 是 555,056 B 静态构建**（同一 source 不同构建，未验二者行为等价）。列为**未闭合线索**，无证据可归因 s2idle。
- 无电源键/翻盖配置新增差异。

## 5. 显示与后台服务

- 以 B2 first-stage 的 literal 对照 B3 的 15 个迁移文件：13 个 EQUAL（92-systemserver-classpath、99-mount、98-logs、97-graphics、96-mesa、composer 2.1 rc 292、composer 2.2 no-op 206、wifi supplicant rc 479、allocator rc 359、dsh-wifi-conf.sh、dsh-skip-suw.sh、public.libraries.txt、netd rc）。2 个 DIFF 只在上节：94 wifi-conf rc 与 93 skip rc 的路径；93 另有 sd191 行。
- 先前 B3 补漏（sd189）恢复的：composer@2.1-service 76,320+rc292、memtrack.default.so 11,328、drmserver 51,748、app_widgets 82、preloaded-classes 531,703、services.odex/vdex 210、prop.default 1554、contexts、mediaextractor.policy 957、mediacodec.policy 1415，已各 `stat` 验与 B2 publish receipt 同值。它们不是“新增服务”，是 B2 原本也有（first-stage 拷贝）→ 已恢复等价。
- 实际服务差异只一项：**B2 有 `live-snapshot`（`kLiveSnapshotSh` 28,045 B，script 有 `sleep 75`、重复 mount `/dev/block/mmcblk0p1`、大量 dumpsys），B3 已整段移除**。其源码无 `wake_lock`/`stay_on` 写、无 `/sys/power/state`；只有读取 screen_off_timeout/wakeup_count，属纯只读诊断。**移除它不构成 s2idle 阻塞残留**；其消失造成上面 `Can't mount` 计数差。无新增会阻断 s2idle 的进程/wakelock。
- `wpa_supplicant`、`drmserver`、`composer@2.1` 的 rc/service 都照 B2 存在；没有 `power` HAL 或新 wakelock 服务。`dsh-joymouse` 的 rebuilt 仍是唯一未闭合服务差异。

## 6. `dsh-android.log` 4 MB 轮转后 0 字节的根因 / 修法

证据（`userdata-e481d96c.img`，dump from `/data/local/tmp`）：
- `.1` = **4,194,434 B**，从 05:24:52.039 到 06:14:52.218；`dsh-android.log` = **0 B**（mtime 06:14:52）；旧 `.2` 4,194,422 B。06:14:52 后到 9de 结束（06:14:57）没有再写一行，e481 整轮 `dsh-android.log` 仍 0。
- 4,194,434 = 4096 KiB + 130 B；恰好跨过 `logcat.cpp` 的 `(out_byte_count_/1024) >= log_rotate_size_kb_` 阈值 → 触发 `Logcat::RotateLogs()`。该函数先 close+rename `.1→.2`、`main→.1`，再 `openLogFile(main, 4096)`（`O_APPEND|O_CREAT` + `fallocate(FALLOC_FL_KEEP_SIZE, 4MB)`）并将 `out_byte_count_=0`。文件因此 0 B 是“轮转后的新 main”。之后没有字节写入，且 logcat 进程没有“exec … exited”记录。
- B2 同参数 `-r 4096 -n 2` 的 afterc80 文件工作正常（.2 4,194,448→.1 4,194,327→main 786,432，跨轮转继续写）。**B3-only**：同一 logcat 代码在 B3 一次轮转后停写（状态无法从静态代码确认，需在下一轮加验证；不排除 B3 环境/权限/时间差）。磁盘不忙：userdata free 932,924/977,659 blocks（3.6 GB）→非 ENOSPC。
- 修复方案（最小、无需内核）：不再依赖 `logcat -r/-n` 做 4 MB 轮转。
  1. `98-framework-logs.rc` 的第三条已经 `-s SurfaceFlinger -s hwcomposer -s libc -s DEBUG -f /dev/kmsg` → **追加 `-s PowerManagerService -s SystemSuspend -s InputReader`**，这些行由 `/dev/kmsg`→`kmsg-*.txt` 的常驻 follower 落盘，不受 4MB 文件轮转影响（kmsg 有自己 4 MB 缓冲）。
  2. 将第一条 `-r 4096 -n 2 -f /data/local/tmp/dsh-android.log` 改成一个 **no-rotation、只写精选 tag** 的 小日志 `/data/local/tmp/dsh-pm.log`（同上 tag 列表），或 wrapper 每 10s 用 `logcat -b main -b system -b crash -v threadtime -d | tail -n 500 > /data/local/tmp/dsh-last.log.tmp && mv`（保留最后几百行）；不再让通用 4MB 全量文件轮转。
  3. 这样 `PowerManagerService/SystemSuspend/InputReader/SurfaceFlinger` 的“最后几百行”必在 `/data/local/tmp/dsh-pm.log` 或 `kmsg-*.txt` 里；即使冻结后完全不写盘，最后一行到 `PM: suspend entry` 也不会丢。

## 7. 下一步最小验证（等用户拍板，先不编包）

- 如果是单点回归：上面没有任何已证实的单点；**不能说有一条**。若只能选一条待证：B3 的 dsh-joymouse rebuilt 20,616 vs B2 的 555,056（该服务无 wake lock API），仍需未来单独 A/B，不投机改。
- 零内核重编诊断（用现役 204126ff Image；`CONFIG_PM_DEBUG=y` / `CONFIG_PM_SLEEP_DEBUG=y` / `CONFIG_SUSPEND_FREEZER=y` 已在 .config）：
  1. **撤掉** `device/anbernic/rg34xxsp/init/93-dsh-skip-suw.rc` 的 `write /sys/power/sync_on_suspend 0`（恢复默认=1；同时删注释两行），恢复 B2 等价的 suspend 设置；**first_stage_init.cpp 保持 337 行原版不动**。
  2. 修日志：按 §6 把同三个 tag `PowerManagerService/SystemSuspend/InputReader/SurfaceFlinger` 加进 `/dev/kmsg` filter（+ 可选小 `dsh-pm.log`，无 -r）。确认 `dsh-android.log` 轮转后不会再变 0。
  3. 外层调试脚本（vendor rc/oneshot，不动原生 first_stage_init）：等 `sys.boot_completed=1` 且空闲 30s（先 `screen_off_timeout=2147483647`、`svc power stayon true` 防止自动睡）→ 依次 `echo freezer > /sys/power/pm_test; echo mem > /sys/power/state`（记录 rc/时间）；再 `devices`，再 `core`；每级最多 30s（`pm_test` 自带 5s 自动回）；每级后 `dmesg tail`/`/sys/power/suspend_stats` 写 `/dev/kmsg` 标记后自动 `pm_test=none`。**先 freezer→devices→core 顺序**；如果一写就卡在 `pm_sleep_fs_sync`（无 `Filesystems sync`）→ 是 fs-sync 层（原 sd190 现象）；如果 `freezer` 正常、`devices` 卡 → device suspend/resume；都过 `core` 卡 → core/irq；全过但 `pm_test=none` 仍不可唤醒 → s2idle 唤醒源。
  4. 仅当某层复现才改对应子系统的单点并重新出最小包。
