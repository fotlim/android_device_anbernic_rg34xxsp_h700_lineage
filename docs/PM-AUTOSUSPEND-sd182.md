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
