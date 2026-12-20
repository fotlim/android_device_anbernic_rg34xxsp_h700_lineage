# SD193-B3 — 零内核重编的 pm_test 自动诊断包

日期：2026-12-19 15:35–16:15

状态：**已编包、已仅写 GPT p4、已读回校验并 Eject，等上机。**

硬约束全程保持：`G:\Image` = `204126ffb75baf70de32113bc158d30cdfc930768f674d97dfe4d30dac8103a7`
（67,287,048 B，未写）；DTB、boot.scr 未动；`initrd.img` = `19cc620ddc9ac20449e5a14b75d6d9e13b4e2d29f5226ec64b90ca0024d335b9`
（1,906,353 B，未写）；`first_stage_init.cpp` 337 行原版零改动（md5 `662c1ce74ea2f0bdd6e45f9c5599727b`）。

## 1. 设备树改动

- `device/anbernic/rg34xxsp/init/93-dsh-skip-suw.rc`：671→471 B，sha256
  `249dda6aed3c5f11fa5cbb76bb94625874d5ce84e3f90b519a6b86ba2fd18e5e`。删掉 sd191 的
  `write /sys/power/sync_on_suspend 0` 及两行注释，恢复内核默认 `sync_on_suspend=1`。
  out 的 `vendor/etc/init/93-dsh-skip-suw.rc` 已无 `sync_on_suspend`。
- `device/anbernic/rg34xxsp/init/98-framework-logs.rc`：807→1271 B，sha256
  `7a5a6e41a554146b5a488ac1354618012ff8057aeb296b2a839edeb885972175`。删掉唯一一条
  `-r 4096 -n 2 -f /data/local/tmp/dsh-android.log` 的 4 MiB 轮转 logcat（out 全文件无
  `-r 4096`），换成无轮转、`-s` 白名单的精选 tag 小日志
  `/data/local/tmp/dsh-pm.log`（PowerManagerService、DisplayPowerController、
  PhoneWindowManager、SystemSuspend、InputReader、InputDispatcher）；已有 `-f /dev/kmsg`
  白名单过滤链在原来的 SurfaceFlinger、hwcomposer、libc、DEBUG 四个 `-s` 后追加同样六个 tag。
  `-s tag` 即 logcat 的 whitelist 语法（未列 tag 默认 silent）；crash 那条 `-f /dev/kmsg` 未动。
- 新增 `device/anbernic/rg34xxsp/init/95-dsh-pmtest.rc`：345 B，sha256
  `0d6dab93fc65549e08f822d9a8ddf281aa063a3220c4b68a85bc918b3f1bf411`。
  `service dsh-pmtest /system/bin/sh /vendor/bin/dsh-pmtest.sh`：class core、oneshot、user root、
  group root、disabled；`on property:sys.boot_completed=1` `start dsh-pmtest`。不改原生 first stage。
- 新增 `device/anbernic/rg34xxsp/init/dsh-pmtest.sh`：3483 B，sha256
  `8122fee6ea4b37872e28ac0fdef05db6e9e552b8af51e6c3733afc7dc26f37dc`（sh -n 通过）。
  `sleep 25` 后向 `/dev/kmsg` 打 `=== SD193 PM_TEST START ===`，输出 mem_sleep、sync_on_suspend、
  pm_test、pm_debug_messages、wakeup_count、gpio-keys-lid 与 axp20x-pek 的 `power/wakeup` 状态
  （按 `/sys/class/input/input*/name` 找设备）、含 lid/pek/axp 的 /proc/interrupts 初始计数和
  suspend_stats；设 `svc power stayon true` 与 `settings put system screen_off_timeout 2147483647`；
  依次跑 4 轮 `freezer` → `devices` → `devices` → `core`。每轮前打
  `=== SD193 PM_TEST STAGE <n>: <stage> BEGIN ===`，写 `/sys/power/pm_test` 后 `echo mem > /sys/power/state`，
  返回立刻把 rc、elapsed、全量 suspend_stats 与 IRQ 计数写 `/dev/kmsg`。最后 `echo none > /sys/power/pm_test`、
  `svc power stayon false`、`settings put system screen_off_timeout 60000`，并打
  `=== SD193 PM_TEST DONE, READY FOR MANUAL LID TEST ===`。
- `device.mk`：`PRODUCT_COPY_FILES` 加
  `init/dsh-pmtest.sh -> /vendor/bin/dsh-pmtest.sh` 与
  `init/95-dsh-pmtest.rc -> /vendor/etc/init/95-dsh-pmtest.rc`。

## 2. 构建与产线核验

- `m -j8 vendorimage` → build completed successfully（43 s）；`m -j8 superimage` → build completed
  successfully（43 s）；`m -j8 check-vintf-all` → exit 0，**COMPATIBLE**。
- `out/target/product/rg34xxsp/vendor.img` = 60,035,124 B，sha256
  `5215d3352806c59c24579b93a611302d52a9e671b0f957f40bb5b388e4c04057`。
- `out/.../super.img` = **1,329,289,948 B**，sha256
  `5f70678cfc424f3ad18f601f05f58713b0ae3e55d20deb405fb74c03dd5831d6`。
- `simg2img super.img super.raw.img` → **4,294,967,296 B**，sha256
  `e14cd186642cf17fc9d85efe8d6a467ca192b0a23103759a8fea09bf8e8d7619`。
- `lpdump /root/super-raw.img`（绝对路径）：4 个逻辑分区齐全，group `rg34xxsp_dynamic_partitions`，
  属性 readonly：system 1592904 扇区（815,566,848 B）、system_ext 164536（84,242,432 B）、
  product 729824（373,669,888 B）、vendor 117616（60,219,392 B）。逐个 simg2img 解出的原镜像与
  super.raw 对应 extent dd 出来逐字节等同（4/4 hash_ok=yes）。
- `system/core/init/first_stage_init.cpp` = 337 行 / 11,915 B，md5
  `662c1ce74ea2f0bdd6e45f9c5599727b`、sha256
  `ec2f56c1c0a89630adc33a094604b9d33850b11d03e9ade48af89197ce71877e`（原版，未动）。
- `F:\rg34xxsp\stage-sd193-b3\`：`super.img`、`super.raw.img`，以及未变的 `initrd.img`
  （19cc620d…）和 `Image`（204126ff…）基线副本 + `SHA256SUMS.txt`（305 B，4 行）。

## 3. 物理盘双重防误刷校验 + 只写 GPT p4

- `Get-Volume -DriveLetter G`：DriveType Removable、FAT32、BOOT；`Get-Partition -DriveLetter G`
  → DiskNumber 3 / PartitionNumber 1 / Offset 1048576 / Size 268435456；`Get-Disk` 中 BusType
  USB 的盘 **只有 Disk 3**（Mass Storage Device，SerialNumber 121220160204）。
- 原始 GPT 解析（`_sd193_writeprecheck.txt`）：EFI PART、entries=8、entrySize=128、entryLBA=2；
  P4 name=super firstSector=567296 lastSector=8955903 sectors=8388608
  startBytes=290455552 sizeBytes=4294967296 → **P4_CHECKS: True / PRECHECK_PASS=True**。
  （P1 2048–526335、P2 526336–534527、P3 534528–567295、P5 8955904–16777181 同前。）
- 写前 P4 sha256 读回 = `2f25bf6f…` = sd191/sd192 基线，四周边界未动。
- 写前文件基线：Image `204126ff…`、initrd `19cc620d…`、boot.scr `c5e6dbb5…`、
  dtb `94f27130…` / v2 panel `0b51659c…`。
- 写：`_sd193_write_p4.ps1` 预检 source sha、G 盘 disk、唯一 USB 盘都过 →
  `wrote 4294967296 bytes at 290455552 in 226.5s` → `WRITE_DONE`。只写 `\\.\PhysicalDrive3`
  的 [290455552, 4585422848) 区间，未碰别的分区/文件。
- `Write-VolumeCache -DriveLetter G` 成功。读回：`P4_READBACK_SHA256=e14cd186…`、
  `P4_READBACK_BYTES=4294967296`、`MATCH=True`、`COMPARE_DONE compared=4294967296 first=None`
  （逐块全等）。
- 写后复验：Image/initrd/boot.scr/两个 DTB 全部 `SAME=True`，UNCHANGED_ALL=True；GPT P4 几何仍
  PRECHECK_PASS=True。Shell `InvokeVerb('Eject')` → `TEST_PATH_G_AFTER=False`；Disk 3 回到
  No Media/Offline。**卡已安全弹出。**

## 4. 上机步骤（用户）

1. 插卡冷启，进桌面后**静置约 2 分钟**：等 `sys.boot_completed=1` 后 25 秒起的 4 轮 pm_test 跑完，
   且脚本已恢复 60 秒息屏。
2. **合盖等 25 秒 → 开盖等 3 秒 → 短按电源键等 3 秒。**
3. 若仍黑屏，不要立刻断电：等到**距离合盖满 75 秒**后再长按关机，拔卡取 `G:\DEBUG\kmsg-*.txt`
   （找 `=== SD193 PM_TEST ... ===`、`STAGE`、`STATS`、`IRQ`）。

关键日志文件：`F:\rg34xxsp\_sd193_writeprecheck.txt`、`_sd193_write.log`、`_sd193_p4_verify.txt`、
`_sd193_afterwrite_check.txt`、`_sd193_eject.txt`、`_sd193_lpdump.txt`、
`_sd193_vendor_build2.log` / `_sd193_super_build2.log` / `_sd193_vintf2.log`。
