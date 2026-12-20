# RG34XX-SP — B3 毕业报告（v1.0-rg34xxsp-b3-final）

- 日期：2026-12-20
- 最终版：LineageOS 18.1 / Android 11，`b3-native-init` → `main`，附注 Tag `v1.0-rg34xxsp-b3-final`
- **版本边界：v1.0 是「日用实机毕业成果」，不是「已通过第三方 clean build」的版本。** 两件事分开记在下文。

## 1. v1.0 日用实机毕业成果（已验证）

- **原生 first-stage init**：`system/core/init/first_stage_init.cpp` 337 行，Android 11 原版，0 补丁，md5 `662c1ce74ea2f0bdd6e45f9c5599727b`，`diff -u` 对 Android 11 参考版 = 0。
- **initrd 瘦身**：`initrd.img` 1,906,353 B（1.90 MB），从 25.8 MB 的 first-stage initramfs 瘦身而来。
- **AOSP 源码补丁**：原 11 个占位 `.patch` 已替换成真实 `git diff`；补齐 `frameworks/av` 3 个、`frameworks/base` 1 个、`external/swiftshader` 1 个，共 **16 个真实 patch / 10 个子仓库**。`device/anbernic/rg34xxsp/patches/apply-aosp-patches.sh --check` 对每个子仓库执行真实的 `git -C <repo> apply --reverse --check <patch>`，输出 `16 patches in 10 repos, 0 failures (expected 16)`，exit 0（原 11/0 的假绿已修）。
- **VINTF**：`check-vintf-all` → **COMPATIBLE**（manifest 11 HAL，零 fragment）。
- **sd198 上机验收数据（`G:\DEBUG\kmsg-6661e6d3.txt`，2111 行，uptime 19.43→2770.68s，约 46 分钟）**：
  - `PM: suspend entry` 22 / `PM: suspend exit` 22，全部返回；
  - `PM: suspend-to-idle` 16 / `PM: resume from suspend-to-idle` 16 → **16/16 全返回**，单次 3.38–381.09 s（最长 381.09 s）；
  - `Going to sleep` 6 次、`Waking up from Asleep` 6 次（LID 3 + POWER_BUTTON 3）→ **6/6 翻盖与电源键唤醒**；
  - SD198 marker 15 条齐：`SD198: startup`×3、`SD198: mode0 disconnect rc=0 state=DISCONNECTED`×6、`SD198: mode2 reconnect rc=0`×6、`iw_fallback`×0；
  - 无 panic、无 watchdog；6 次未到 s2i 的早退（1 次 freeze abort + 5 次 alarmtimer −16）均正常 `suspend exit` 后重试成功。
  - 全功能回归：**WiFi / 音频 / 耳机 / 音量键 / 手柄 / Jelly 全通过**。
- **已知非阻塞限制**：无 WoWLAN，亮屏重连需 0.6–6 s；不建议 1–2 秒极速连开合盖；5 s 息屏窗口内偶发 1/6 `WifiService` 抢连但仍可正常进出 `s2idle`（彻底封死可在 v1.1 考虑 `disable_network`/`enable_network`）。

### 1.1 release-b3-final 完整 7 件核心固件（SHA256SUMS.txt，`sha256sum -c` 7/7 OK）

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `boot.scr` | 700 | `c5e6dbb5f3059e677527ca5483acd80c1378a9040b9ec7a6d245a74663dc0502` |
| `Image` | 67,287,048 | `204126ffb75baf70de32113bc158d30cdfc930768f674d97dfe4d30dac8103a7` |
| `initrd.img` | 1,906,353 | `19cc620ddc9ac20449e5a14b75d6d9e13b4e2d29f5226ec64b90ca0024d335b9` |
| `sun50i-h700-anbernic-rg34xx-sp.dtb` | 50,629 | `94f271306e3569f555e02f2a4d1eee10899fd9c6ac74b81564c7669039b40386` |
| `sun50i-h700-anbernic-rg34xx-sp-v2-panel.dtb` | 50,641 | `0b51659c7cac6c9e59ae71d90c8268624e103984b79596b7f8abee362bad1270` |
| `super.img` | 1,329,285,852 | `33383c0957916827923a0e54a4cfacc50b2c22a33f787cab7f6bbc82c070c91e` |
| `super.raw.img` | 4,294,967,296 | `191fe41fb903f9949dde070def9eeb14809c9b79f1e2974884dcdfb94520a5e4` |

- `F:\rg34xxsp\release-b3-final\SHA256SUMS.txt`（591 B，sha256 `527464478a74b5594c01f50065a0748c8903203963c9eef805c607619b82cbbe`）按上表 7 行列出。
- `release-b3-final/backup-diffs/`：`kernel-dirty.patch` 257,465 B（65 个 diff，= 52 M +13 untracked 全量）、`kernel-dirty.status.txt` 3,073 B / 65 行、SHA256SUMS.txt。
- `release-b3-final/backup-out-only/`：`vendor_service_contexts` 19,203 B `ebcc8382…`、`vendor_hwservice_contexts` 11,320 B `1f2332e5…`、SHA256SUMS.txt。
- 原 `stage-sd198-b3` 与 `backup-sd184-good` 未动；`backup-sd184-good` 的 `boot.scr`/2 DTB 与现役 G: 及 release 逐字节相同。
- **DTB / boot.scr 漂移已消**：repo 旧 `kernel/dtb` 2 件（50,621/50,633，`112bff7b…`/`e5b1988a…`）只是 ROCKNIX 原版，`dtc` 反编译 diff 仅 `usb@5100000 dr_mode=otg`（现役为 `peripheral`，见 docs/USB-ADB-NOTES.md:17）；repo 旧 `boot/boot.scr`（777 B `8a767e9b…`, Nov10 `rg34xxsp-boot`）与现役 700 B `c5e6db…`（Nov19 `rg34xxsp-breadcrumb`）不同（前者无 `drm.debug=0x0`/`log_buf_len=4M`，有两个已废弃 bootarg）。两处确认是过时旧版，已同步为 release-b3-final 现役字节并在 kernel/dtb/README.md 注明。

### 1.2 安全刷写 GPT p4 / 一键回滚

**安全刷写（只写 GPT p4，不重建整卡）**

1. 确认目标：`G:` 应为 Disk 3、唯一 USB、`Mass Storage Device`、Serial `121220160204`、31,914,983,424 B；`Get-Partition -DriveLetter G` → DiskNumber 3 / PartitionNumber 1 / 268,435,456 B / Offset 1,048,576。只写 `\\.\PhysicalDrive3`，不要对整盘 `mk-sdcard.sh`。
2. 读 GPT 原始 entry 4：name `super`、firstSector **567296**、lastSector **8955903**（8,388,608 扇区）→ **startBytes 290,455,552，sizeBytes 4,294,967,296**；`P4_CHECKS: True`。
3. 校验 `release-b3-final\super.raw.img` 的 sha256 = `191fe41fb903f9949dde070def9eeb14809c9b79f1e2974884dcdfb94520a5e4` 且 `lpdump` 4 个逻辑分区（system/system_ext/product/vendor）齐全。
4. **写前先备份旧 p4**：从 offset 290,455,552 读 4 GiB 存 `p4-prev.raw` 并记下它的 sha256。然后以管理员 PowerShell 打开 `\\.\PhysicalDrive3`（ReadWrite，独占），`Seek(290455552)`，按 8 MiB 块写 `super.raw.img` 全 4,294,967,296 B，`Flush($true)`（全量写约 218.5 s）。
	Linux 等价：`sudo dd if=super.raw.img of=/dev/sdX bs=1M seek=277 count=4096 conv=notrunc,fsync,status=progress`（`/dev/sdX` = 整张 TF 卡，先核对不是别的盘）。
5. 读回：`Write-VolumeCache -DriveLetter G` 后从 p4 读 4 GiB sha256 必须 = `191fe41f…`，逐块比对第一个差异必须 `first=None`；G 根 `Image/initrd.img/boot.scr/2 DTB` 五个哈希必须与写前 SAME（`Image 204126ff…`、`initrd 19cc620d…`、`boot.scr c5e6db…`、DTB `94f271…`/`0b516…`），然后 Eject（`TEST_PATH_G_AFTER=False`）。

**一键回滚**

- 写前那份 `p4-prev.raw` 用同一 offset 原路写回：`dd if=p4-prev.raw of=/dev/sdX bs=1M seek=277 count=4096 conv=notrunc,fsync` → 读回 sha 与记录的 baseline 相同 → Eject/重插 = 回到刷前。**不要动 p1 boot 区的 7 件套**；boot 套件与 p4 互相独立。
- 已知上一版备件：`F:\rg34xxsp\stage-sd197-b\super.raw.img`（4 GiB，sha `0ecf24238af9708e8c86d6fcea87dc042a04cde2f296027f639c29e148ffc747`）可同 offset 写回（sd197-B 可开机但有无 sd198 修复的睡死问题，仅作救援/降级）。最新已验版就是 `stage-sd198-b3` / `release-b3-final`。

## 2. v1.1 第三方 clean-build 待办清单（尚未完成，不得称「已通过第三方 clean build」）

> 2026-12-20 后续：v1.1-M1 已修 3/5/6 类，v1.1-M2 已解决 1/2/4 类。最新状态见 `docs/V1.1-M2-REPORT.md`；以下为 v1.0 毕业时点原始快照。

本轮阶段 A 已把 29 个 AOSP 脏路径导出为 16 个真实 `git diff` patch 并重写真的 `--check`；但下列项仍未做，v1.0 只是**实机日用毕业**：

1. **2 个 SELinux contexts 正规入树**：`vendor_service_contexts` 19,203 B / `vendor_hwservice_contexts` 11,320 B 目前仍只有 out 原样备份（`release-b3-final/backup-out-only/`）；clean build 的 m4 只产 379 / 2,636 B，必须变成 device tree 可复制/可生成项。
2. **`services.odex` / `services.vdex`** 的 210 B shadow（arm64）需要正规 build 开关替代；当前是 out-only 手工文件。
3. **`dsh-skip-suw.sh:155` ADB 公钥脱敏**：尾注 `<user>@<host>`（个人 user@host）；`tools/build-image.sh:19,23` 及 `tools/` 28/47 文件 137 行硬编码 `/root`、`/mnt/c/Users/<user>...` 要参数化（留到开源前 v1.1，统一做，本轮不推公开）。
4. **`system/etc/prop.default`** 仍 1,215 B（旧 1,554 B 的 9 项追加掉 8 项：sys.use_memfd / persist.sys.disable_rescue / hwc.drm.device / debug.sf.nobootanimation / debug.stagefright.c2-poolmask / debug.stagefright.ccodec / ro.hardware.audio.primary / ro.config.ringtone）；需改为源码级属性，不能手改 out。**【2026-12-20 v1.1-M2 正式销号：8项全在 vendor.prop:49-57，live-allprops 8/8 生效，保留不动，不再补 prop.default】**
5. **`.repo/local_manifests` 为空**、device tree 非 repo 管理；需要单仓 local_manifest 化。
6. **ROCKNIX 补丁源** `distribution/next` raw URL 未 pin commit（`JOYPAD_REV` 定义未用）；需 pin 并记录。
7. 还需把 `apply-aosp-patches.sh` 接入 clean build 流程并做完整 clean build 复验（本轮未重编、未 `m clean`、未 `repo sync`；沿用已验真 sd198 产物，全部改动仅为文档/补丁文本，不动代码 rc 脚本产物）。
