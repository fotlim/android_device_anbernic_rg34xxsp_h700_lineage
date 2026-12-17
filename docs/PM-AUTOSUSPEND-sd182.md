# PM-AUTOSUSPEND-sd182 — 恢复自动息屏，验证 Android SystemSuspend 路径

- 日期：2026-12-17 12:35
- 前提：sd181（boot 2c24b0f5）用 `pm_test=none` 的第一次 `echo freeze` **成功走通完整 s2idle 往返**
  （`PM: suspend-to-idle` 487.638 → IRQ25 唤醒 514.486 → resume；rc0 elapsed28s）。手动入口已通，
  还差 Android 自己因「无触摸 → 息屏 → SystemSuspend」那条真实待机路径。
- 目标：**不动内核/super，只换 initrd**；把现有的「常亮绕过」临时撤掉，让系统靠 `screen_off_timeout=30s`
  自己走到 SystemSuspend → s2idle，并用 `rtc1/wakealarm`（sd181 已证 `wakealarm=yes`）定时唤醒。

## 改动（patch-live-snapshot.py 的 LIVE_SH，删掉 sd181 的 Stage C retry 段）

写 `$CARD/DEBUG/pm-autosuspend.log`：

1. 固定 `pm_debug_messages=1`、`mem_sleep=s2idle`、`pm_test=none`；记 `PMCOUNT_BEFORE=$(dmesg | grep -c 'PM: suspend entry')`。
2. **撤绕过**：`settings put system screen_off_timeout 30000`；`settings put global stay_on_while_plugged_in 0`；
   `svc power stayon false`；`echo dsh-keepawake > /sys/power/wake_unlock`（释放 sd125 的 kernel wakelock）。
   记录前后 screen_off_timeout / stay_on / wake_lock 值。
3. 设 `/sys/class/rtc/rtc1/wakealarm = $(date +%s)+70`（先 echo 0 清），然后 `sleep 70` 让 30s 息屏倒计时到点、
   SystemSuspend 自行触发；醒来记 `elapsed`、`PMCOUNT_AFTER1`、`dmesg | grep -iE 'PM:|suspend|s2idle|wakeup|dpm|fail|error' | tail 50`、
   `dumpsys power | grep mWakefulness/mWakeLockSummary/mStayOn`。
4. 若 70s 后 PMCOUNT 未增（没睡）：`input keyevent 223`（KEYCODE_SLEEP）强制息屏一次 + 重设 rtc1 alarm +30s + `sleep 30`，同样记录。
5. 结束恢复「常亮」：screen_off_timeout 2147483647、stay_on 7、svc power stayon true、`echo dsh-keepawake > /sys/power/wake_lock`。

**判读**：pm-autosuspend.log 里 `PMCOUNT_AFTER1 > PMCOUNT_BEFORE` + dmesg 有 `PM: suspend entry (s2idle)`→`PM: suspend-to-idle`→`PM: suspend exit`
= **Android 自动息屏待机路径成功**。若只 AFTER2 增（input 强制）→ 超时触发没成但 SystemSuspend 可用；两者都不增→没自动睡，看 dumpsys power/wake_lock。

## 构建 / 产物

- `_build_init.sh` OK（12:34），init.android 2,217,704 B sha256 `ffcc7ec36031aafd95902df06ad3d054ea437979601eda2462af7c1b67fdf08a`
- `_repack.sh` OK：`F:\rg34xxsp\stage-sd182\initrd.img` 25,817,595 B sha256 `3383693bb36f0d8f8147af4c44d5b4107f6e211e5e441018d03a3aec42e99266`
- verify-patch-chain → `OK: the patch chain reproduces the tree byte for byte (3679 lines)`；first_stage_init.cpp sha256
  `8c5b03f3fa1bdce252989c34cc52a8880300211c6c2d08cf6b903a98f72d18bd`
- `stage-sd182/{initrd.img,SHA256SUMS.txt,flash-sd182.ps1}`；G: 只写 `G:\initrd.img`（`a5de4dd6…` → `3383693b…`），
  `G:\Image` 未动 `cf979f79…`，未动 super.img；已 eject。

## 上机实测（boot 499635a9 + a2a0e4af，2026-12-17 13:36 收到）——**自动息屏 → SystemSuspend → s2idle 成功**

- 两次 boot `ran-499635a9` / `ran-a2a0e4af` 都是 `stage 8: init.android xok=1 size=2217704` → sd182。`pm-autosuspend.log`
  是最后一次 a2a0e4af 的（04:56:48 → 05:09:13 GMT）：
  - before `screen_off_timeout=2147483647 stay_on=7`；after `screen_off_timeout=30000 stay_on=0`；
    `/sys/power/wake_lock` 文件根本不存在（`cat ... No such file or directory`，所以 dsh-keepawake 从未装上，撤的其实只有 timeout/stayon）。
  - `PMCOUNT_BEFORE=0`；设 timeout 后 `elapsed=81s`（sleep70）得到 **`PMCOUNT_AFTER1=7`**；`mWakefulness=Asleep mStayOn=false
    mWakeLockSummary=0x1`；`PMCOUNT_END=11`、`wakeup_count=224`。**没走 `input keyevent 223` 强制分支**（PMCOUNT 已 >0）。
  - `kmsg-a2a0e4af`：共 `PM: suspend entry` 17 / `PM: suspend exit` 17 / `PM: suspend-to-idle` 13。前 4 次：1 次
    `Freezing user space processes aborted ... (227 tasks refusing to freeze)`（是 `wakeup=true` 的 **aborted**，不是 timeout 的
    failed，属早唤醒即时退出） + 3 次 alarmtimer -16；**第 5 次 505.0s 起连续成功**：505.0→509.5，然后 509.6→569.5、569.6→629.5
    …每 59.9s 一循环，一直到 1169.6→1229.5（共 13 次 `suspend-to-idle`，每次 wake 都由 IRQ18+25）。之后脚本 restore
    screen_off_timeout 等，循环停止（05:09:13）。
  - 另一 boot 499635a9 同型：13 entry/9 suspend-to-idle，从 504.4s 开始成功，后有 123.7/152.1/108.2s 等更长睡眠；同样有 1 次
    freeze aborted + 3 次 alarmtimer -16。
- **判读**：`screen_off_timeout=30000` 一改，系统马上（旧 last-activity 已过）自己 `PM: suspend entry (s2idle)` → `PM: suspend-to-idle`
  → IRQ 唤醒 → `PM: suspend exit`，**Android SystemSuspend 自动息屏路径走通**，未用手写 `echo freeze`。中段每60s自醒一轮
  = Android 周期 timer/fd（`active wakeup source: [timerfd]`）；不是旧的 freeze-dead循环（无 failed, 无连续 abort）。
- 阶段结论：**C「待机」可睡可醒，自动路径也通过**。剩余：每60s周期唤醒的来源可追（若追低功耗）；是否把 timeout=30s 常期保留/恢复常亮由用户定。
