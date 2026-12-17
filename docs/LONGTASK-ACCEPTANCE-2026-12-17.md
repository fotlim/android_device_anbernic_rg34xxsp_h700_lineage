# 长线任务验收报告 · 2026-12-17 上午（sd180 结果 → sd181 重试包）

## 结论先行

1. **sd180 上机结果（boot 1e37122e）**：Stage A（unbind rtw88 → 3 次 pm_test=devices）3/3 `rc=0 elapsed=6s`；
   Stage B（rebind + svc wifi enable → 1 次 devices）也 `rc=0 elapsed=6s`。
   → devices 级 4/4 全过，**WiFi / rtw88 SDIO 不是凶手**（sd179 的 1 次 devices 挂死是偶发，不能归到 WiFi）。
2. **Stage C 的 rc=1 不是 hang**：`pm_test=none` 第一次 `echo freeze` 01:22:45→50 返回 `rc=1 elapsed=4s`；
   dmesg `alarmtimer alarmtimer.0.auto: ... platform_pm_suspend returns -16` → `suspend of devices aborted after
   92.274 msecs`。这是 `kernel/time/alarmtimer.c:261-263` 的 <2s alarmtimer early wake（-16=-EBUSY），
   在 devices suspend 阶段主动中止，**完全没有进 s2idle_loop**。
3. **下一步 sd181（已写卡，等用户回来插卡）**：Stage C 重试 6 次（rc!=0 后 sleep 5 再 echo freeze），
   每次记录 rc/elapsed/dmesg/wakeup_count，同时落 `/proc/timer_list`、clockid 8|9 timerfd fdinfo、
   dumpsys alarm、suspend_stats 抓 alarmtimer 来源。

## 本轮做的事（按时间）

- 09:32 收到新 `G:\DEBUG`：识别出新增 boot `1e37122e`（另 `5491cf80` 是 86.76s 早夭的同一 sd180 boot，无 pm 数据）。
- 读 `pm-bisect.log` 全 256 行、`kmsg-1e37122e.txt`：得到上表全部数值；读 `kernel/time/alarmtimer.c` 确认 -16 语义。
- 更新 `docs/PM-WIFI-ISOLATION-sd180.md` 的「上机实测」节、`docs/WORKLOG-2026-12-16.md`。
- 设计并构建 **sd181**：`patch-live-snapshot.py` 的 LIVE_SH 删掉 sd180 的 Stage A/B 大段，
  改短为「固定 pm_debug=1, mem_sleep=s2idle, pm_test=none → 6 次 echo freeze 重试」；
  加 `/proc/timer_list`（timer-list-before.txt / timer-list-try-$i.txt）、fdinfo 的 `clockid: 8|9` 扫描、
  `dumpsys alarm`→`live-alarm-dump.txt`、`/sys/power/suspend_stats/*`、wakeup_sources alarmtimer。
- `_build_init.sh` 09:47 OK；`_repack.sh` OK；`verify-patch-chain.sh` → **OK … 3707 lines**；写 G: 并 eject。

## sd181 产物（回来直接插卡）

- `G:\initrd.img`：25,817,818 B，sha256 `a5de4dd69f96bd0fbbaa00428bd5c0de5a28555a4ba0bc2405d56900bcaf6318`（**已写**）
- `G:\Image` 未动：`cf979f79d0754996d522a494c398478dd4d2c3a5dcc1759a0de71e700f34bcd4`；无 super.img
- `F:\rg34xxsp\stage-sd181\`：initrd.img、SHA256SUMS.txt、flash-sd181.ps1
- init.android：2,217,720 B，sha256 `117e349275a7bd4bb5c61b33fe49e718a70e172f035e56921e72da44a87d0036`
- first_stage_init.cpp sha256 `391e0d6b0267861d65f4cbd2af1cc3927a3cfc99e656d11efd0ceccab2bf2c5c`
- commit：`2d0c44d sd181: Stage C retry around alarmtimer -16; record sd180 result`

## 回来怎么验收

1. 把 TF 卡插回 RG34XX-SP，短按电源开机，等快照自动跑（约 2–3 分钟）。
2. 看 `G:\DEBUG\pm-bisect.log`：找 `===== sd181 s2idle-retry start` 和 `STAGE C RETRY result: C_OK=`。
   - 某次 try 只有 `=== stage C try N: echo freeze ... ===` 没有 `returned rc=` → **终于进了 s2idle_loop**（黑屏即证）；
     等 30 秒后短按电源键/开合上盖唤醒，回来再看日志。
   - 某次 `returned rc=0` → 完成一次 s2idle 往返，看 dmesg `PM: suspend exit`。
   - 6 次都 `rc=1` 且 dmesg 都 `alarmtimer ... -16` → 读 `timer-list-try-*.txt` / fdinfo 定位常驻 alarmtimer。
3. 其余文档：`docs/PM-S2IDLE-RETRY-sd181.md`（方案）、`docs/PM-WIFI-ISOLATION-sd180.md`（上一轮结果）。

## 回来后验收结果（2026-12-17 12:17，boot 2c24b0f5）

**sd181 成功，第一次就完整走通 s2idle。** `stage C try 1` 04:00:03→04:00:32 `rc=0 elapsed=28s`、`C_OK=1`；
dmesg `PM: suspend-to-idle` → 26.85s 后 `PM: Triggering wakeup from IRQ 25` → `resume from suspend-to-idle` → `suspend exit`；
`suspend_stats` 无失败。sd180 的 alarmtimer -16 未复现，rtc1 `wakealarm=yes`。
C 阶段核心目标「能进 s2idle、能唤醒」达成。未测：Android SystemSuspend 自动触发（screen_off_timeout/常亮仍开着）、
重复性压力。下一步建议：恢复自动息屏（screen_off_timeout=30000 等）看 SystemSuspend 能否触发。
