# PM-POWERKEY-WAKE-sd184 — 电源键唤醒失效修复（回退 0157 axp20x-pek 吞键）

- 日期：2026-12-17 14:46
- 症状：sd183（boot `00a54c93`）自动息屏→s2idle 正常，**休眠后短按电源键不能正常亮屏**。
- 结论：不是 sd183 的 userland 配置问题，是内核 0157 补丁在 Android 上把「唤醒用的电源键按下降落」吞了。
  **sd184：回退 0157 + 重编 Image；同时把 sd183 两个小缺口（pm_debug_messages 1、live-standby-state 早写）补上；initrd 也换新。**

## 日志证据（sd183，boot 00a54c93 / a105c2df）

- `ran-00a54c93`：`stage 8: init.android xok=1 size=2217784` → sd183。
- `live-skip-suw.log`：`screen_off_timeout=60000 stay_on=0 init=1`、`lid_behavior=1` → sd183 的日常配置已生效。
- `kmsg-00a54c93`: `PM: suspend entry` 20 / `PM: suspend exit` 20。
  - 180.3s 起自动 suspend；208–688s 稳定每 60.0s 一循环（正常自动待机）。
  - **688.4→736.2 出现 7 次很短的 suspend exit：14.5 / 4.1 / 19.2 / 2.1 / 2.3 / 3.2 / 1.8s，随后日志结束** —— 是用户多次短按电源键，
    每次内核收到 IRQ 就从 s2idle 退出（`PM: suspend exit`），但屏幕不亮。
  - 之后 boot `a105c2df`（同 size 2217784）无 PM 记录，118.79s `init: Received sys.powerctl='shutdown,userrequested' from pid: 616 (system_server)` → 用户只能关机。
  - 注：sd183 去掉了 `pm_debug_messages=1` 的写，故 sd183 kmsg 没有 `PM: suspend-to-idle` 字样（不是没进）。
- `live-standby-state.txt` 在 sd183 没生成：`dsh-live-snapshot` 的旧重活被 60s 超时反复冻结，吃不到执行机会（**sd184 改掉**）。

## 根因（内核 0157 补丁）

`/root/rg34xxsp-kernel/patches/0157-input-axp20x-pek-do-not-report-the-key-press-that-woke-the-system.patch`
在 `drivers/input/misc/axp20x-pek.c` 的 `axp20x_pek_irq()` 里加了：

```c
if (irq == axp20x_pek->irq_dbf) {
        if (pm_suspend_in_progress())
                return IRQ_HANDLED;       /* <-- 吞掉 KEY_POWER down */
        input_report_key(idev, KEY_POWER, true);
}
```

- `pm_suspend_in_progress()` = `pm_suspend_target_state != PM_SUSPEND_ON`；该值在 `suspend_devices_and_enter()` 一进来就置为
  state（suspend.c:512）、到整趟 resume 完才回 PM_SUSPEND_ON（:546）→ 整个 s2idle 等待期间都返回 true。
- 所以电源键 IRQ 只完成了硬件唤醒（pm_system_irq_wakeup→s2idle 退出、`PM: suspend exit`），**`KEY_POWER` 从不送 InputManager**
  → `PhoneWindowManager.wakeUpFromPowerKey()`→`PowerManager.wakeUp()` 没人调 → 屏不亮。
- 0157 是 ROCKNIX 给 systemd-logind 的补丁（「别把唤醒的键重报，logind 会立刻又睡」），**Android 不需要/相反**。

## 修复（sd184）

1. **回退 0157 的 IRQ 吞键 block**，恢复上流代码：
   ```c
   if (irq == axp20x_pek->irq_dbf)
           input_report_key(idev, KEY_POWER, true);
   else if (irq == axp20x_pek->irq_dbr)
           input_report_key(idev, KEY_POWER, false);
   ```
   并删 `#include <linux/suspend.h>`（源码 /root/rg34xxsp-kernel/linux/drivers/input/misc/axp20x-pek.c）。
   ⚠ 重跑 `tools/build-kernel.sh` 会再打 0157；本轮是直接改源后 `make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- -j8 Image`
   （**没有**跑 build-kernel.sh）。下次整编须从 patch 列表移除/改 0157。
2. sd184 initrd（也在 sd183 基础上）：`patch-skip-suw.py` early-init 加 `write /sys/power/pm_debug_messages 1`（为验收看
   `PM: suspend-to-idle`；sd183 没有它看不到该字）；`patch-live-snapshot.py` 把旧全量 snapshot 的入口改成
   **mount 后立刻只写轻量 `live-standby-state.txt` 并 exit**（旧 sleep 75/一大堆诊断在 60s 超时下会反过来把设备弄醒，删掉）。
   保留早期 45s/授权步骤不影响。

## 构建 / 产物（最终）

- 内核 `Linux version 7.1.2+ ... #9 SMP PREEMPT Thu Dec 17 14:45:36 CST 2026`；
  `Image` 67,287,048 B sha256 **`204126ffb75baf70de32113bc158d30cdfc930768f674d97dfe4d30dac8103a7`**（旧 cf979f79… → 新）
- `init.android` 2,217,848 B sha256 `c0efaf3c672779165b24af28f31589fba6d4a5767c9523eb9761d980bd4745d0`
- `initrd.img` 25,817,195 B sha256 **`c91cacdef35c17510b1015a322d3514ca4c587a4faa9ae260f038839f11f5b28`**
- verify-patch-chain: `OK ... byte for byte (3658 lines)`；first_stage_init.cpp sha256 `e95b4b36fda4f8d7e673eaa759eb10f151ec2534bcb410ecb9a0a021e1670c73`
- `F:\rg34xxsp\stage-sd184\{Image,initrd.img,SHA256SUMS.txt,flash-sd184.ps1}`；G: **Image 和 initrd 都写**，hash 一致后 eject；未动 super.img。

## 上机验收项（sd184）

1. 静置约 60 秒：屏自动息，dmesg/kmsg 有 `PM: suspend entry (s2idle)` → **`PM: suspend-to-idle`** → `PM: suspend exit`；
   `$CARD/DEBUG/live-standby-state.txt` 已生成（早期快照）。
2. **休眠后短按电源键：屏幕亮**（这次 KEY_POWER 能到 Android）；要求单击即可，不是按两下/长按。
3. 唤醒后 WiFi 连接、扬声器发声正常（不掉网、不静音）。
4. 翻盖：lid_behavior=1 已设 → 合盖息屏/开盖亮屏。

## 上机实测（boot e25b318f，2026-12-17 15:02 收到）——**电源键唤醒修复成功**

- `ran-e25b318f`: `stage 8: init.android xok=1 size=2217848` → sd184；`live-standby-state.txt` 已生成（1014 B）：
  mem_sleep=[s2idle] deep, pm_debug_messages=1, screen_off_timeout=60000, stay_on=0, dsh_screen_timeout_init=1,
  suspend_entry_count=4, suspend_to_idle_count=1（写入时）→ **早写 snapshot 生效**。
- `kmsg-e25b318f`: 11 entry/11 exit，3 次 `PM: suspend-to-idle`。
  - 178–186s 3 次 alarmtimer -16 后；**第4次 187.6→251.1s 成功 sit（IRQ25）**。随后 260–276s 又有 5 次 -16，279.8→354.8s 第10次成功 sit（IRQ18+25），355.8→551.45s 第11次成功 sit（IRQ25，195.7s）。
  - **第11次于 551.45s 由 IRQ25 唤醒后，没有再自动重入 suspend**（前两次成功的 fake auto-wake 后都在 0.1~10s 内马上再次 entry），到 560.3s 出现 `sys.powerctl='shutdown,userrequested'` → 用户已能操作并关机 ⇒ **电源键真唤醒（KEY_POWER 到 Android）成功**。
  - 期间 `PM: suspend-to-idle` 字样可见（pm_debug_messages=1 生效），`suspend_entry_count` 等可读。
- 结论：sd184 的 0157 回退生效，**休眠→短按电源键亮屏修复**；sd183 两处补丁也确认生效。剩下：按验收项确认唤醒后 WiFi/扬声器/翻盖即可。

## sd184 人工验收反馈（2026-12-17 15:19，boot 9fdf658c）

- 用户反馈：1 WiFi 熄屏断、亮屏重连（正常）；2 扬声器发声正常；3 前两次合盖/开盖能息/亮屏，**频繁连开关后直接黑屏无反应**。
- `live-standby-state.txt`（07:11:21）：mem_sleep=[s2idle]、pm_debug=1、timeout60000、stay_on0、init1（early snapshot 生效；当时 entry_count=0）。
- `kmsg-9fdf658c`：总共只 3 次 `PM: suspend entry`：
  - 07:11:39.757 SurfaceFlinger power mode0 → 220.69 PM entry → `Freezing user space processes aborted (240 tasks)` → exit；220.99 再 entry → 221.27 `suspend-to-idle` → 222.48 IRQ25 wake → 223.30 exit → 223.39 SF mode2（第一次≈成功，含一次 freeze-abort 过渡）。
  - 07:14:36–41 密集 SF power mode 0→2→0→2→0（5 秒内 5 次）：36.128 0 →37.294 2 →39.435 0 →40.391 2 →41.616 0 →41.754 finish → **397.748 `PM: suspend entry (s2idle)` 后 kmsg 戛然而止**（无 Filesystems sync / suspend-to-idle / exit）。`ran` 到 up397.20 停；file mtime 7:14:40 同步。→ **第三次(连续快切) suspend 卡死，黑屏无反应**。
- 判读：不是 wifi/audio；是频繁合开盖触发 suspend 入口/中途卡死（与 sd179 的偶发 device-suspend hang 同签名：最后停在 `PM: suspend entry` 后无进展）。前两次开合正常；**快速连切是压力操作，有竞态**。待下一轮研究（可优先看 sysfs/wakeup_count=13671 巨大 + 3次转场的 wake 未清状态；或改 lid_behavior 触发路径）。
