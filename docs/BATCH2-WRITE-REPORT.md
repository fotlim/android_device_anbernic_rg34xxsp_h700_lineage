# B 阶段 Batch 2 写卡报告（sd185-b2 → TF）

- 时间：2026-12-17 21:12–22:50
- 状态：**已写 TF 卡并 Eject**（只写 GPT p4 与 `G:\initrd.img`，未改 Image / DTB / boot.scr / userdata）

## 1. seccomp 拼写 1 秒复核
`cat out/target/product/rg34xxsp/vendor/etc/seccomp_policy/mediaextractor.policy` 与
`device/anbernic/rg34xxsp/seccomp_policy/mediaextractor.policy` 均为：
第 1 行 `memfd_create: 1`，**第 2 行 `ftruncate64: 1`**（t 在），第 3 行 `ftruncate: 1`，第 4 行 `fcntl: 1`。
二进制/源文件无误（仅 `BATCH2-REPORT.md` 正文的笔误 `fruncate64` 已改回 `ftruncate64`），**无需重编**。

## 2. sparse → RAW + lpdump 验真
- `/root/android/lineage/out/host/linux-x86/bin/simg2img stage-sd185-b2/super.img stage-sd185-b2/super.raw.img`
  → **4,294,967,296 B**（`stat` 精确等于 GPT p4 长度）。
- sha256 **`e750c61236ae514470ac1036aa67a0733e4b01fbde784d8c1961b219098d7c2d`**；已追加进 `SHA256SUMS.txt`（第 3 行）。
- `lpdump super.raw.img` exit 0，`Metadata version 10.0`、`Metadata size 592`，四分区合法：
  `system` extents `2048..1624696`（1622648 sectors）；`system_ext` `1626112..1790640`（164528）；
  `product` `1792000..2521824`（729824）；`vendor` `2523136..2614960`（91824）；group `rg34xxsp_dynamic_partitions`
  max `4290772992`；block device `super` first 2048 size 4294967296。无报错。输出存 `_b2_lpdump.txt`。

## 3. 双重防误刷校验 + 写入 + Eject
- `G:` → `Get-Partition -DriveLetter G`: **DiskNumber=3**, PartitionNumber=1, Offset=1048576, Size=268435456。
  `Get-Disk 3`: FriendlyName **Mass Storage Device**, Model **Storage Device**, BusType **USB**, Size 31,914,983,424,
  Serial 121220160204。全机 USB 磁盘 **唯一 = 3**（`USB_DISK_COUNT=1`）。
- 直接读 PhysicalDrive3 LBA1：`EFI PART`，entries=8 entrySize=128；**p4 name=super firstSector=567296
  lastSector=8955903 sectors=8388608 startBytes=290455552 sizeBytes=4294967296** → 全项匹配（`_b2_writeprecheck.txt` PRECHECK_PASS=True）。
- 写入：`FileStream '\\.\PhysicalDrive3'` seek **290455552**，写 **4,294,967,296 B**，Flush(true) → WRITE_TOTAL 4294967296。
- **读回 p4**：`_cmp_p4.py` 逐块比 4GB 全部字节 → `compared 4294967296 first None`（完全一致）；
  对应 sha256 = `e750c61236ae514470ac1036aa67a0733e4b01fbde784d8c1961b219098d7c2d` = super.raw.img。
  （注：首次 PowerShell `SHA256.TransformBlock` 读回得到错误值 e3fe…；按字节 compare 全等证明为哈希 API 复用 buffer 的读法问题，非写错。最终以逐块 compare 结果为准。）
- `G:\initrd.img`：Copy 后 size **1,937,826**，Get-FileHash **`a5222d33507789048858a05700fc87b3b3532e9ae3c09cb9fd442af9f9366215`** = stage，match=True（原 c91cacde…）。
- 写后 G 根目录确认：Image 67,287,048 / 两 DTB 50,629、50,641 / boot.scr 700 未变；initrd 已 1,937,826。
- `Write-VolumeCache -DriveLetter G` → Shell.Application `InvokeVerb('Eject')` → **G GONE (ejected)**。
