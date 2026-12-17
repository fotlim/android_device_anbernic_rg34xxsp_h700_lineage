# PM-DAILY-STANDBY-sd183 — C 阶段收官包：日常待机固化

- 日期：2026-12-17 14:10
- 目标：把待机从 sd182 的「测试脚本」改成「日常可用」；**仅更新 G:\initrd.img，不改内核、不刷 super.img**。
- 前置：sd181 手动 s2idle 成功（2c24b0f5）；sd182 自动息屏 SystemSuspend 路径成功（499635a9/a2a0e4af）。

## 改动 1：日常待机配置固化（patch-skip-suw.py + patch-live-snapshot.py）

1. **early-init `s2idle`**：patch-skip-suw.py 的 `SKIP_RC`（发布为 /vendor/etc/init/93-dsh-skip-suw.rc）增加
   `on early-init` → `write /sys/power/mem_sleep s2idle`。sysfs 不持久，故每次 early-init 都写（进入 deep 前生效）。
2. **删除强制常亮**：`patch-skip-suw.py` SKIP_SH 删除所有 `screen_off_timeout 2147483647`、`stay_on_while_plugged_in 7`、
   `svc power stayon true`、dsh-keepawake wake_lock 写入；`patch-live-snapshot.py` diag 段的
   `settings put system screen_off_timeout 2147483647` 也删除。
3. **仅首次 60s 默认**：SKIP_SH 用 global `dsh_screen_timeout_init` 标记：首次（无标记）把旧的 2147483647 sentinel 迁到
   `screen_off_timeout=60000`，并 `stay_on_while_plugged_in=0` / `svc power stayon false`，然后置标记。
   之后每 boot 不再动 screen_off_timeout（用户在「设置」里的修改得以保留）。如果原本是其他值也保留不覆写。
4. **停掉测试循环**：`patch-live-snapshot.py` 整个 sd182 pm-autosuspend 块删除，不再写 `pm-autosuspend.log`；
   新增只读 `$CARD/DEBUG/live-standby-state.txt`：mem_sleep / pm_test / pm_debug_messages / wakeup_count /
   suspend_entry_count / suspend_to_idle_count / screen_off_timeout / stay_on / dsh_screen_timeout_init + `dmesg | grep -Ei 'PM: suspend|suspend-to-idle|Triggering wakeup' | tail -30`。
   此块**只读，不写任何 /sys/power 状态**（测试干预彻底移除）。
5. **Lid 用户态联动**：SKIP_SH 设 `settings put global lid_behavior 1`（LID_BEHAVIOR_SLEEP）。
   Android 侧 `PhoneWindowManager.notifyLidSwitchChanged`: lidOpen 直接 `wakeUp(...WAKE_REASON_LID...)`（无条件，正常模式下
   theater flag 不挡）；lid close 在 `getLidBehavior()==LID_BEHAVIOR_SLEEP` 时 `goToSleep(REASON_LID_SWITCH)`，默认 config_lidControlsSleep=false→0。
   **无需改内核/DTS**。

## 改动 2：电源键 / 翻盖霍尔核查（DTS + live-input-devices）

- DTS `sun50i-h700-anbernic-rg35xx-sp.dts:15-26` `gpio-keys-lid` / `lid-switch`：`gpios=<&pio 4 7 GPIO_ACTIVE_LOW>`（PE7）、
  `linux,input-type=<EV_SW>`、`linux,code=<SW_LID>`、`wakeup-event-action=<EV_ACT_DEASSERTED>`、**`wakeup-source`** →
  已具备合法 wakeup 源。
- `axp20x-pek`：DTS 无 wakeup-source 属性但驱动 `axp20x-pek.c:281 device_init_wakeup(...,true)`、`:213-215` 上报
  `KEY_POWER`、`:252 input_set_capability(EV_KEY,KEY_POWER)` → 电源键完整可用（sd181/boot 2c24b0f5 的 IRQ25 唤醒就是这条链路）。
- `live-input-devices.txt` 现场：`axp20x-pek`（handlers=kbd event0, EV=3, KEY=...）；`gpio-keys-lid`（handlers=event3, SW=1, EV=21）。
  `live-dumpsys-input.txt` 也列 Device 4 axp20x-pek / Device 5 gpio-keys-lid。
- 结论：**用户态只需 `lid_behavior=1`（已合入）即可合盖息屏；开盖 wakeUp 在 PhoneWindowManager 无条件已有**。
  不再需要改内核/DTS；若 sd183 真机仍不合，单独记录 DTS 缺口方案（不是本轮阻塞）。

## 构建 / 产物

- `_build_init.sh` 14:11 OK → init.android **2,217,784 B** sha256 `6df52174f1bee5b5180779968d033984250160555eb9394c9560ecf7853de756`
- `_repack.sh` OK → `F:\rg34xxsp\stage-sd183\initrd.img` **25,817,221 B** sha256 `7f75b998a8490d46dee248115ae969f25d2dd6efdcd3dd51fda6e87c33779149`
- `verify-patch-chain.sh` → `OK: the patch chain reproduces the tree byte for byte (3655 lines)`；
  first_stage_init.cpp sha256 `216e4d89550ee4f67c30bf455466bd274a59cab5c7cdd6c6223b13728965239a`
- 生成物检查：`write /sys/power/mem_sleep s2idle`=1、`dsh_screen_timeout_init`=4、`lid_behavior`=2、
  `screen_off_timeout 2147483647`=0、sd182 autosuspend=0。
- `stage-sd183/{initrd.img,SHA256SUMS.txt,flash-sd183.ps1}`；G: 只写 `G:\initrd.img`（3383693b… → 7f75b998…），
  `G:\Image` 未动 `cf979f79…`，未动 super.img；已 eject。commit 见 git。

## 上机实测验收项（sd183 真机）

1. **静置 60 秒自动息屏**：进入屏保后黑屏；`dmesg | grep 'PM: suspend-to-idle'` 有行，`live-standby-state.txt` 的
   `suspend_to_idle_count` > 0（记录启动以来）；`mem_sleep` 显示 `[s2idle]`，`screen_off_timeout=60000`。
2. **休眠后短按电源键**：能正常亮屏（wake）。看 dmesg `PM: suspend exit` 和 `Triggering wakeup`。
3. **唤醒后 WiFi 连接与扬声器发声**：WiFi 不掉网（wifi-diag/live 状态），播放/铃声有声音（不是静音）。
4. **翻盖**：若 lid_behavior 生效，合盖息屏、开盖亮屏；`live-input-devices` 的 gpio-keys-lid 照旧。
- 其它：`live-standby-state.txt` 还有 suspend_entry_count / wakeup_count / dsh_screen_timeout_init=1 可看；
  `pm-autosuspend.log` 不再更新（sd182 测试块已删）。
- 下一阶段：sd183 真机验收通过后立即启动 **B 阶段**；`docs/SOLIDIFY-BLUEPRINT.md` 已就绪（确认存在）。
