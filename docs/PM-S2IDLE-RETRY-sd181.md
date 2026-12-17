# PM-S2IDLE-RETRY-sd181 — Stage C 重试（绕开 alarmtimer -16）

- 日期：2026-12-17 09:50
- 依据：sd180 boot 1e37122e 的 Stage A 3/3、Stage B 1/1 全过 → WiFi（rtw88 SDIO）**不是凶手**；
  唯一未完成的是Stage C：`pm_test=none` 的第一次 `echo freeze` 01:22:45→01:22:50 返回 `rc=1 elapsed=4s`，
  dmesg `alarmtimer alarmtimer.0.auto: ... platform_pm_suspend returns -16` → `PM: suspend of devices aborted
  after 92.274 msecs` → `Some devices failed to suspend, or early wake event detected`。
  这是 `kernel/time/alarmtimer.c:261-263` 的 <2s alarmtimer early-wake 条件（-16=-EBUSY），**不是 hang，没进 s2idle_loop**。
- 决策：sd180 的 Stage B 已验证 devices 级 4/4 过，按原定链进入 Stage C；本轮不再重跑 A/B。

## 改动（只改 patch-live-snapshot.py 的 LIVE_SH，仅重建 initrd）

1. 删掉 sd180 的大段 Stage A/B；启动后先固定 `pm_debug_messages=1`、`mem_sleep=s2idle`、`pm_test=none`。
2. **Stage C 重试 loop，最多 6 次**：每次 `echo freeze > /sys/power/state` 前后写 `=== stage C try $i ... ===`、
   `wakeup_count_before/after`、`rc`、`elapsed`、`dmesg | grep -iE "PM:|alarmtimer|suspend|dpm|fail|error" | tail -20/30`，每步 `sync`；
   若 `rc=0` → `C_OK=1` 并 break；若 rc!=0 → `sleep 5` 后重试（**不能立刻重试**：-16 的 `pm_wakeup_event(dev,2000ms)` 会留 2s event）。
3. 诊断补强（本轮新增）：
   - `timeout 20 dumpsys alarm > $CARD/DEBUG/live-alarm-dump.txt`
   - `/proc/timer_list` 全量：`$CARD/DEBUG/timer-list-before.txt` 与 `timer-list-try-$i.txt`；并 grep `alarm` 入 pm log
   - 扫描 `/proc/[0-9]*/fdinfo/*` 里 `clockid: 8|9`（CLOCK_REALTIME_ALARM/CLOCK_BOOTTIME_ALARM）的 timerfd：pid/comm/fd/it_value/it_interval 入 log
   - `/sys/power/suspend_stats/{last_failed_dev,last_failed_errno,last_failed_step}`、`/sys/kernel/debug/wakeup_sources | grep alarmtimer`
   - tracefs 若不存在则只记 `alarmtimer tracefs absent`（本 kernel CONFIG_FTRACE 未开，期望 absent）
4. 结束恢复 `pm_test=none` + `screen_off_timeout=2147483647` + `stay_on_while_plugged_in=7` + `svc power stayon true`。

**判读**：某次 try 只有 `=== stage C try N: echo freeze ... ===` 无 `returned rc=` → 终于进 s2idle_loop（成功命中，黑屏）；
若 `returned rc=0` 且 dmesg 有 suspend exit → 走完一次 s2idle；若 6 次都是 `rc=1` 且 dmesg 是 `alarmtimer ... -16`
→ 读 `timer-list-try-*.txt`/fdinfo 找是哪一个 alarmtimer 常驻，别再盲试。
重试窗口若真进入 s2idle 不会自己醒（wakealarm 已证不存在）：黑屏后等 30 秒按一下电源键 / 开合盖。

## alarmtimer -16 的来路（静态调研，供读 timer_list 时对照）

- `alarmtimer_suspend()`（kernel/time/alarmtimer.c:218）在 :261-263 判 `ktime_to_ns(min) < 2*NSEC_PER_SEC` → `pm_wakeup_event(dev,2000)` → `-EBUSY`。
  `min` 来自被冻结的 clock_nanosleep(CLOCK_*_ALARM) 的 `freezer_delta`（:225-230、467-494）或 ALARM_REALTIME/BOOTTIME timerqueue 的最早到期。
- 候选来源：AlarmManagerService 的 timerfd（`com_android_server_AlarmManagerService.cpp:63-70,119,353`，RTC_WAKEUP→CLOCK_REALTIME_ALARM、ELAPSED_REALTIME_WAKEUP→CLOCK_BOOTTIME_ALARM）；
  HealthLoop 的周期 timerfd（hardware/interfaces/health/utils/libhealthloop/HealthLoop.cpp:184，fast 60s/slow 600s）；蓝牙 osi/gd alarm（system/bt/osi/src/alarm.cc:327 等）。
- 本 kernel `CONFIG_FTRACE` 未开 → tracefs 不存在（`alarmtimer tracefs absent` 正常）；改读 `/proc/timer_list`（下一行 expires 剩下多少 ns，<2e9 就是候选）+ fdinfo `clockid: 8|9` + dumpsys alarm。

## 构建 / 产物

- `_build_init.sh` OK（2026-12-17 09:47），init.android 2,217,720 B sha256 `117e349275a7bd4bb5c61b33fe49e718a70e172f035e56921e72da44a87d0036`
- `_repack.sh` OK：`F:\rg34xxsp\stage-sd181\initrd.img` 25,817,818 B sha256 `a5de4dd69f96bd0fbbaa00428bd5c0de5a28555a4ba0bc2405d56900bcaf6318`
- verify-patch-chain → `OK: the patch chain reproduces the tree byte for byte (3707 lines)`；first_stage_init.cpp sha256
  `391e0d6b0267861d65f4cbd2af1cc3927a3cfc99e656d11efd0ceccab2bf2c5c`
- `stage-sd181/{initrd.img,SHA256SUMS.txt,flash-sd181.ps1}`；G: 只写 `G:\initrd.img`（之前 `a42eebc3…` → `a5de4dd6…`），
  `G:\Image` 保持 `cf979f79…`，未动 super.img；已 eject。
