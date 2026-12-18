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
