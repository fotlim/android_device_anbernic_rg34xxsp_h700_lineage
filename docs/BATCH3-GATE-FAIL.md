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
