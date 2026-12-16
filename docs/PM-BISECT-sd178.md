# sd178: 重编调试内核（CONFIG_PM_DEBUG）+ pm_test 五级 bisect

## 改动

- `kernel/fragment.config`：追加
  `CONFIG_PM_DEBUG=y`、`CONFIG_PM_SLEEP_DEBUG=y`。
- `patches/patch-live-snapshot.py`：LIVE_SH 末尾（所有 snapshot 完成之后、umount 前）加
  `PMTEST_LOG=$CARD/DEBUG/pm-bisect.log` 的 pm_test 五级 bisect：
  `echo 1 > /sys/power/pm_debug_messages`；`echo s2idle > /sys/power/mem_sleep`；
  依次 `freezer → devices → platform → processors → core`：每级先把 `=== level ... start ===`
  直写 `$CARD/DEBUG/pm-bisect.log` + sync，再 `echo freeze > /sys/power/state`，返回后立刻写
  `returned rc=$?` 和 `dmesg | grep -iE "PM:|suspend|freeze|dpm|error|fail" | tail -30` + sync；
  最后 `echo none > /sys/power/pm_test`。`screen_off_timeout=2147483647` 保持不动。
- 无其它源码/补丁链改动。`verify-patch-chain.sh`：OK byte-for-byte，3659 lines（sd177 3632）。

## 内核构建备忘（必须记录）

`tools/build-kernel.sh` 按设计会 `--set-str INITRAMFS_SOURCE ''`（第 509 行附近，HANDOVER.md 有警告）；
而 sd31 之后 Image 必须内建 `/root/initramfs-embed`，否则卡上一启动就黑。因此本阶段：
1. 先跑 `tools/build-kernel.sh`（网络/补丁全成功，exit 0，初版 Image 32,286,728 B 无 initramfs，**弃用**）；
2. 补回 HANDOVER §6.1 的收尾：`scripts/config --set-str INITRAMFS_SOURCE /root/initramfs-embed`、
   `olddefconfig`、`rm -f usr/initramfs_data.* usr/built-in.a arch/arm64/boot/Image`、`make Image`；
3. 该步骤同时 restore 被 build-kernel 新 base 冲掉的旧 sd177 config 差异：`DEVFREQ_GOV_USERSPACE=y`、
   `PSTORE_RAM=y`、`REED_SOLOMON(+ENC8/DEC8)=y`；`INITRAMFS_COMPRESSION_GZIP=y`（旧 config 为 NONE；
   因为 initramfs 已有 25.8 MB framework，用 gzip 把 Image 压到 67,287,048 B）。
4. 最终重新 `make Image`（在 _build_init 之后，确保嵌的是含 pm-bisect 的 sd178 initramfs）→
   cp 到 `/root/rg34xxsp-kernel/out/Image` 和 `device/anbernic/rg34xxsp/kernel/Image`。
- `strings Image` 的 version：`Linux version 7.1.2+ (root@LibertyLin) (aarch64-linux-gnu-gcc ...)
  #7 SMP PREEMPT Wed Dec 16 17:46:59 CST 2026`（旧 #4 → 新 #7，前缀完全相同；无 .ko 模块，
  `7.1.2+ SMP preempt mod_unload modversions aarch64` 同旧）。
- 原 DTB 未动（G:\ 旧 DTB sha 与 backup-sd177-good 一致：`94f271…` / `0b5165…`）；
  build-kernel 的 out DTB 是 repo 里未改 USB 的 50633/50621 两份，不写卡。

## 产物

- `F:\rg34xxsp\stage-sd178\Image`：67,287,048 B，sha256
  `cf979f79d0754996d522a494c398478dd4d2c3a5dcc1759a0de71e700f34bcd4`
- `F:\rg34xxsp\stage-sd178\initrd.img`：25,817,223 B，sha256
  `751229a855f48909aec8c6ccf20dce065c4506156a4f236a708822b5cae8c302`
- `init.android`：2,217,600 B，sha256 `ada26ef14c1c0d02ce390c648972f5f4030a357fc89cebf4e720344ccc765545`
- `stage-sd178/SHA256SUMS.txt`、`stage-sd178/flash-sd178.ps1`。
- G:\ 已挂载 → 已直接覆盖 `G:\Image`、`G:\initrd.img`，Get-FileHash 一致，已 eject。

## 上机实测（boot 81749c80，sd178 卡）

- `ran-81749c80.txt:46`：`stage 8: init.android xok=1 size=2217600` → sd178；`dmesg-81749c80.txt`
  `Linux version 7.1.2+ ... #7 SMP PREEMPT Wed Dec 16 17:46:59 CST 2026` → 新内核。
- `pm-bisect.log`：start 13:52:38 GMT → end 13:53:01 GMT，五级结果：

| 级别 | 开始→返回 | rc | 关键日志 |
|---|---:|---:|---|
| freezer | 13:52:39→44 | 0 | `PM: suspend debug: Waiting for 5 second(s).` → `suspend exit`（只做 freezer，5s）|
| devices | 13:52:45→51 | 0 | `suspend of devices complete after 330.010 msecs` / resume 1116.785ms |
| platform | 13:52:52→59 | 0 | devices+late 2.564ms+noirq 2.240ms → Waiting → resume all → exit；期间 hci0 `RTL: download fw command failed (-110)` |
| processors | 13:52:59→13:53:00 | **1** | `PM: Unsupported test mode for suspend to idle, please choose none/freezer/devices/platform.`（-EAGAIN）|
| core | 13:53:00→00 | **1** | 同上（-EAGAIN）|

- **判读**：能跑的 **freezer / devices / platform 全部 rc0 且 5–7s 正常返回**；`processors/core` 的 rc1 是
  `kernel/power/suspend.c:583-585` 的 s2idle 限制（静态审计已预告），不是失败。dpm_suspend 全过
  → rtw88/sunxi-mmc/panfrost/sun4i-codec 等 device suspend callback 嫌疑未在此路径发作。
- **重要**：`suspend_test(TEST_PLATFORM)` 在 `suspend.c:445-449` 的 `goto Platform_wake` 位于
  `if (state == PM_SUSPEND_TO_IDLE) s2idle_loop();` **之前** → platform 通过根本没进入 s2idle_loop；
  `processors/core` 对 s2idle 本来不支持。`kmsg-81749c80` 的 `suspend entry` 只 5 条（全为上述 test）；
  pm_test none 后没有再发真实 s2idle。**结论：真正的 s2idle 停摆（s2idle_loop 的 CPU idle 路）未被本次
  五级覆盖，仍需下一包用 `pm_test=none` 直接 `echo freeze > /sys/power/state` 复现。**

> **后记（22:20，sd179 boot 576fd585）**：sd179 复跑旧五级时 **devices 级挂死**（freezer 后 14:20:04 起无返回，
> kmsg 只 1 条 suspend entry/exit，无 devices complete），未到新增的真 s2idle 段。与 sd178 的 devices rc0 6s 相反
> → 上述「dpm_suspend 全过、device suspend callback 嫌疑排除」**撤回**；该级是偶发挂死，Top5 嫌疑重新成立。
> 详见 `docs/PM-S2IDLE-sd179.md` 上机实测节。
