# PM-WIFI-ISOLATION-sd180 — devices 级 WiFi 隔离对照实验

- 日期：2026-12-17 09:10
- 输入：sd179 上机 boot 576fd585 在旧 pm_test `devices` 级挂死（freezer 过，devices 无返回）。
- 约束：只重建/写 `G:\initrd.img`；**不动 Image（同一份 sd178 PM_DEBUG 内核）与 super.img**。
- 方案来自用户纠偏：**严禁现在跳 pm_test=none 直跑**，先把 devices 级和 WiFi 做隔离对照。

## 改动（patch-live-snapshot.py 的 LIVE_SH，删掉旧五级 loop 和 sd179 s2idle block）

全程固定：`echo 1 > /sys/power/pm_debug_messages`、`echo s2idle > /sys/power/mem_sleep`、`echo devices > /sys/power/pm_test`。
日志仍为 `$CARD/DEBUG/pm-bisect.log`，每天固定行为都是先写标记+sync 再 echo。

- **阶段 A — WiFi 隔离，连测 3 次**
  1. `svc wifi disable`（记 rc）、`ip link set wlan0 down`（记 rc）、sleep 2。
  2. 扫描 `/sys/bus/sdio/drivers/rtw*`：log driver dir + `ls -la`，找 `mmc*` 设备节点并记 `readlink -f` 路径；
     向该 driver 的 `unbind` 写节点名（记 rc），sync。
  3. for i=1,2,3：该轮 start 标记 → pre dmesg（`grep -iE "PM:|dpm|rtw|mmc|suspend|fail|error" | tail -25`）→ `echo freeze > /sys/power/state` →
     记 `returned rc=$rc elapsed=$n s at $(date)` → post dmesg tail-25 → sync。
     通过 = 3/3 rc=0 且 elapsed ≤15s（pm_test_delay 5s）；否则 `A_OK=0`。
- **阶段 B — 仅当 A_OK=1**：向 driver `bind` 写回节点名 → `svc wifi enable` → sleep 5 →
  再 1 次 `pm_test=devices`，同样前后记录 dmesg/rc/elapsed。
  卡死 ⇒ **rtw88 SDIO 是唯一凶手**（stage C skipped）；返回 rc0 且 ≤15s ⇒ 进入阶段 C。
- **阶段 C — 仅当 B 过**：`echo none > /sys/power/pm_test` → 设 RTC wakealarm +30s → 1 次 `echo freeze` 真 s2idle，
  记 rc/elapsed/dmesg（`PM:|suspend|s2idle|dpm|fail|error` tail 40）/state。
- 结束：`echo none > /sys/power/pm_test` + `settings put system screen_off_timeout 2147483647` +
  `settings put global stay_on_while_plugged_in 7` + `svc power stayon true`，写 end 标记。
- 若阶段 A 非 3/3：跳过 B，尽量 `bind` 回节点 + `svc wifi enable` 恢复 WiFi。

## 构建 / 产物

- `_build_init.sh` OK（09:09），init_first_stage 2,221,920 B；init.android 2,221,920 B sha256 `04f1478f8ace517f6fb0d6e253d9b56afa18ce92e8e813728c4a32fde330240c`。
- `_repack.sh` OK：`F:\rg34xxsp\stage-sd180\initrd.img` 25,818,204 B sha256
  `a42eebc391e9d2b340fd66fd15bac476d33e083e803548ea11839371fd487f17`
- `verify-patch-chain.sh` → `OK: the patch chain reproduces the tree byte for byte (3747 lines)`；
  first_stage_init.cpp sha256 `59d436be445ccf1279278343cf262c01c550f4188830272e4d14dba9bd06fdf7`
- Image 未动：`G:\Image` hash 前后 `cf979f79...`；stage-sd180 仅 `initrd.img`+`SHA256SUMS.txt`+`flash-sd180.ps1`
  （脚本前后比对 Image hash，变了就 throw）。G: 已写 initrd 并校验 hash，eject。
- 没跑 `_build_kernel`，没动 super.img，没动 DTB/boot.scr。

## 上机判读（看 `G:\DEBUG\pm-bisect.log`）

- 找 `sd180 pm-bisect start`；`STAGE A result: A_OK=?`
- A 3/3 过 → 看 `STAGE B`：无 `returned rc=`（卡死） ⇒ WiFi 唯一凶手；有 returned → 看 `STAGE C`。
- A 没 3/3 → 看哪一轮 rc/elapsed 不对（阶段 B skipped，非 WiFi 方向）。
- 全程没有 `pm-s2idle.log`（旧 sd179 的名字已删）。

## 上机实测（boot 1e37122e，2026-12-17 09:22 收到）

- `ran-1e37122e.txt`：`stage 8: init.android xok=1 size=2221920` → **sd180 已加载**（另见下文 5491cf80）。`pm-bisect.log` 01:22:10 → 01:22:52 GMT。
- **阶段 A（WiFi 隔离）3/3 全过**：`svc wifi disable rc=0`、`ip link set wlan0 down rc=0`；
  `/sys/bus/sdio/drivers/rtw88_8821cs/mmc2:0001:1` 找到并 `unbind ... rc=0`；
  round1 01:22:13→19 rc=0 6s；round2 01:22:20→26 rc=0 6s；round3 01:22:26→33 rc=0 6s → `STAGE A result: A_OK=1`。
- **阶段 B（rebind + svc wifi enable，1 次）也过**：`bind ... rc=0`、`svc wifi enable rc=0`、sleep 5；
  01:22:38→01:22:45 rc=0 6s → **stage B passed → 进入 Stage C**。
  ⇒ **WiFi 不是凶手**：无 WiFi 3/3 过、WiFi 回绑也 1/1 过（4/4 devices 都过，跟 sd179 的 1 次挂死相反，说明是偶发、与 WiFi 无关）。
- **阶段 C（pm_test=none）没进 s2idle_loop，被 alarmtimer 早唤醒挡掉，不是 hang**：
  01:22:45→01:22:50 `returned rc=1 elapsed=4s`；dmesg：`alarmtimer alarmtimer.0.auto: PM: dpm_run_callback():
  platform_pm_suspend returns -16` → `PM: failed to suspend: error -16` → `PM: suspend of devices aborted after
  92.274 msecs` → `PM: Some devices failed to suspend, or early wake event detected`。
  解释：`kernel/time/alarmtimer.c:261-263`，有 alarmtimer 在 <2s 内到期就 `pm_wakeup_event(dev,2000); return -EBUSY`。
  `wakealarm missing`（/sys/class/rtc/rtc0/wakealarm 不存在）；`wakeup_count` 151→160；结束已恢复 `pm_test=[none]`、
  `screen_off_timeout=2147483647`。
- 另一 boot `5491cf80`：`stage 8 init.android size=2221920`（也是 sd180）但 uptime 只到 86.76s 就停，无 pm-bisect → 用户当时提前关机/重启，未到快照点（无结论）。
- **下一步**：不 jump；用 Stage C 重试（每次 rc=1 后 sleep 数秒再试，记录 rc/elapsed/dmesg）绕过这个瞬时 <2s alarmtimer，直到真正 `echo freeze` 跑进 s2idle_loop。
