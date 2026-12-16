# sd179：真 s2idle 单次复现包（pm_test=none）

## 为什么做

sd178 的 pm_test 五级 bisect：freezer/devices/platform 全 rc0（每级 5–7s 正常返回），
processors/core 的 rc1 是 `Unsupported test mode for suspend to idle`（-EAGAIN）。
但 `suspend_test(TEST_PLATFORM)` 的 `goto Platform_wake` 在 `s2idle_loop()` 之前
（kernel/power/suspend.c:445-449），**三个有效级都没有进入真正的 s2idle_loop**，
kmsg 的 `suspend entry` 也仅 5 条（全是 pm_test 自己的）。所以「s2idle 停摆」尚未复现。

sd179 只改 `patches/patch-live-snapshot.py` 的 LIVE_SH：在 sd178 五级 bisect 结束后，
`pm_test=none`、`mem_sleep=s2idle`，同步写好标记后直接 `echo freeze > /sys/power/state` 一次。

## 改动（仅 initrd，不重编 kernel）

patch-live-snapshot.py 新增的 LIVE_SH 段：

- 新日志：`$CARD/DEBUG/pm-s2idle.log`
- `echo 1 > /sys/power/pm_debug_messages`，`echo s2idle > /sys/power/mem_sleep`，`echo none > /sys/power/pm_test`
- 若 `/sys/class/rtc/rtc0/wakealarm` 存在，设 `date +%s + 30` 绝对秒闹钟（试试自动醒）
- 写 `=== s2idle: echo freeze > /sys/power/state at $(date) ===` + `sync`，然后 `echo freeze > /sys/power/state 2>>$S2IDLE_LOG`
- 返回后立刻记录 rc、`dmesg | grep -iE "PM:|suspend|freeze|s2idle|dpm|error|fail" | tail -60`、wakeup_count、结束时间
- 之后仍是原流程：sync → 写 snapshot 日志 → umount → exit 0

**判读**：若卡在 s2idle 不返回 → 日志只有 `=== s2idle: echo freeze ... at <时间> ===` 没有
`=== s2idle: returned rc=...` → 命中 s2idle_loop。若返回 → 看 rc 与相隔时长（几秒内是出现 wakeup_pending 立刻退出，不叫复现）。
黑屏后等 30 秒，不醒就按一下电源键 / 开合一下盖子（都是合法 wakeup source）应能唤醒。

## 构建 / 校验

- `_build_init.sh` 成功（2026-12-16 22:12），init_first_stage 2217672 B（前 sd178 2217600，+72）
- init.android 2,217,672 B sha256 `81c9d915f7aa6c58fb7c16c5529d22346ca133fe2ecc15bb37e14bf11817dcc4`
- `verify-patch-chain.sh` → `OK: the patch chain reproduces the tree byte for byte (3685 lines)`
  （first_stage_init.cpp sha256 e559c5a4918f6545871982f81275a8f6f0528a98d3c5ff635c92c4f9130c4e10）

## 产物

- `F:\rg34xxsp\stage-sd179\Image`：67,287,048 B，sha256 `cf979f79d0754996d522a494c398478dd4d2c3a5dcc1759a0de71e700f34bcd4`（同 sd178，未动）
- `F:\rg34xxsp\stage-sd179\initrd.img`：25,817,437 B，sha256 `e00aac1c8acf9a752f9ed7bbc7439a05673ea6701297b9dcff596ac400935e73`
- `stage-sd179/SHA256SUMS.txt`、`stage-sd179/flash-sd179.ps1`
- G: 已覆写并核哈希一致后 eject（22:13）

## 上机步骤（用户）

1. 把卡插回 RG34XX-SP，短按电源开机，等系统起来（快照会自己执行，约 2 分钟）。
2. 黑屏说明进 s2idle：等 30 秒；不亮就按一下电源键（或开合一下盖子）。
3. 醒来后等脚本收尾 → 关机 → 拔卡插回电脑 → 把 `G:\DEBUG` 新文件发我（重点 `pm-s2idle.log`）。

## 上机实测（boot 576fd585，sd179 卡，22:20 收到）

- `ran-576fd585.txt`：`stage 8: init.android xok=1 size=2217672` → **sd179 已加载**；dmesg `Linux version ... #7` 同 sd178。
- **没有 `pm-s2idle.log`** → sd179 新增的真 s2idle 段根本没执行到。
- `pm-bisect.log` 6145 B，只到第 40 行：freezer start 14:19:59 → returned rc=0 14:20:04（5s，正常）；
  devices start 14:20:04 → `=== level devices: echo freeze > /sys/power/state ===` 之后**无 returned、无回读**，文件到此为止（14:20:04 后全 G:\DEBUG 无新写）。
- `kmsg-576fd585.txt`：`PM: suspend entry (s2idle)` 1 条（488.023s）→ `Waiting for 5 second(s)` → `suspend exit` 493.183s，
  仅 freezer 这一次；**无第二条 suspend entry、无 suspend of devices complete**。`tb: up=487.89` 是最后心跳，之后停。
- **判断**：sd179 卡在旧五级 pm_test 的 `devices` 级（dpm_suspend 阶段挂死），没有走到新加的 `pm_test=none` 真 s2idle 段，
  也没有到 s2idle_loop。与 sd178（81749c80）同级的 devices rc0 6s 相反 → 该级是**偶发挂死**，上一轮
  “dpm_suspend 全过、device callback 嫌疑排除”的结论撤回；Top5 嫌疑重新成立。
- **下一包 sd180**：先删/跳过旧五级 pm_test loop（已被这轮证明会随机挡路），直接 `pm_test=none` → `echo s2idle` → `echo freeze` 一次；
  若要抓 devices 挂点，需记录 dpm 最后 debug 或 watchdog。
