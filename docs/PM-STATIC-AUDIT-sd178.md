# PM-STATIC-AUDIT-sd178 — H700 待机/唤醒静态摸底

- 日期：2026-12-16（sd178 构建后，只读审计）
- 输入：`/root/rg34xxsp-kernel/linux`（Linux 7.1.2 + ROCKNIX 补丁），DTS
  `sun50i-h700-anbernic-rg35xx-{2024,plus,sp}.dts` / `sun50i-h616.dtsi`，
  以及此前 `Freezing user space processes aborted (N tasks refusing to freeze)`（无触摸屏→常亮绕过）的记录。
- 声明：本文只读分析，**没有改任何源码/补丁链**；所有行号是 sd178 时树的行号。

## 0. 一页结论

- H700 DTS 全树 **只有一条 `wakeup-source`**：`sun50i-h700-anbernic-rg35xx-sp.dts:25` 的
  `gpio-keys-lid`（PE7，`SW_LID`，`wakeup-event-action=EV_ACT_DEASSERTED`）。其它五类候选都没有
  `wakeup-source`，只能靠驱动自己 `device_init_wakeup()`（目前只有 axp20x-pek 这么干）。
- 六个对象的 suspend/resume 覆盖率差别很大：sun4i-codec / panfrost / sunxi-mmc / axp20x-pek
  有 SYSTEM_SLEEP PM ops；rtw88 SDIO 的 suspend 只设 `MMC_PM_KEEP_POWER`、resume 空转；
  gpio-keys-lid 有完整 `gpio_keys_suspend/resume` + wakeirq。
- **Top 5 嫌疑（按静态证据排序）**：1) rtw88 SDIO WiFi → 2) sunxi-mmc（mmc1 SDIO host）→
  3) panfrost → 4) sun4i-codec → 5) axp20x-pek。`gpio-keys-lid` 是唯一标准 wakeup-source，
  不是停摆嫌疑，反而是预期唤醒路径。
- **静态审计顺带发现（必须记）**：`kernel/power/suspend.c:583-585` 的 s2idle 分支说
  `pm_test_level != NONE && pm_test_level <= TEST_CPUS` 时直接 `-EAGAIN`：`processors` 和 `core`
  两个级别在 `echo s2idle > /sys/power/mem_sleep` 下是**内核不支持的无效级**（打印
  `Unsupported test mode for suspend to idle, please choose none/freezer/devices/platform.`）。
  sd178 的 pm-bisect 脚本按用户要求依次发五级；**能真正进入的只有 freezer、devices、platform 三级**，
  后两级的 rc 会是非 0（-EAGAIN），不能解读为“通过”。有效二分只能按前三级解读。

## 1. 待机基本盘（读过的源码）

- `kernel/power/main.c:324-384`：`CONFIG_PM_SLEEP_DEBUG` 的 `pm_test` 属性，level 名字表在
  `main.c:326-333`：`none/core/processors/platform/devices/freezer`；`suspend.c:344-360` 的
  `suspend_test()` 到级时打印 `suspend debug: Waiting for %d second(s).`，`pm_test_delay=5`，
  等 5 秒后 return 1 结束本次 suspend（所以每级应 5s 返回，不是真睡）。
- `kernel/power/suspend.c` 的检查点：`suspend_test(TEST_FREEZER)` L613（freeze 用户态后）、
  `TEST_DEVICES` L529（dpm_suspend 后）、`TEST_PLATFORM` L445（platform suspend_ops 后）、
  `TEST_CPUS` L454、`TEST_CORE` L465。`pm_debug_messages` 在 `main.c:694-724`（CONFIG_PM_DEBUG）。
- `kernel/power/suspend.c:583-585` 的 s2idle 限制是本次最重要的静态发现（见 §0/§4）。
- 旧症状 `Freezing user space processes aborted (N tasks refusing to freeze)` 是 freeze 阶段
  (`try_to_freeze_tasks`) 的 abort 文案：先查 D 状态任务/`/proc/*/stack`；但 pm_test freezer 级
  若卡也能直接复现此疑点。谁挡 freeze，谁就是第一嫌疑。

## 2. 六对象逐项审计

### 2.1 电源键 —— AXP2202 / axp20x-pek

- DTS：`sun50i-h700-anbernic-rg35xx-2024.dts:395-522` 的 `axp717: pmic@34`（`x-powers,axp717`，
  `interrupt-parent=<&nmi_intc>`, `interrupts=<0 IRQ_TYPE_LEVEL_LOW>`），**没有** `wakeup-source`
  属性（全 H700 DTS 只在 lid 有）。
- 驱动 `drivers/input/misc/axp20x-pek.c`：probe `:281 device_init_wakeup(&pdev->dev, true)`
  （无需 DTS 属性）、`.suspend = axp20x_pek_suspend` `:336-353` → 对 `irq_dbf`+`irq_dbr` 都
  `enable_irq_wake()`；`.resume` `:355-368` disable；PM ops 在 `:389-390`
  `SYSTEM_SLEEP_PM_OPS(...)` + `resume_noirq`（仅 AXP288 处理）。
- IRQ：`:199-218` dbf 边沿；`if (pm_suspend_in_progress()) return IRQ_HANDLED`（0157 补丁：不把
  唤醒按的键重报给用户态）。`device_init_wakeup=true` 保证 device_may_wakeup 真。
- 结论：**唯一带实际 wake 能力的 `device_init_wakeup` 路径**；不是“无法唤醒”的首要嫌疑。
  但若 IRQ 电平/掩码不对，会变成“按了下电再睡”；留 top5 末位（观察 resume 是否 0 秒惊回）。

### 2.2 SP 翻盖霍尔 —— gpio-keys-lid（PE7，SW_LID）

- DTS `sun50i-h700-anbernic-rg35xx-sp.dts:15-26`：`gpio-keys-lid` → `lid-switch`，
  `gpios=<&pio 4 7 GPIO_ACTIVE_LOW>`（PE7），`linux,code=<SW_LID>`、`linux,input-type=<EV_SW>`、
  `wakeup-event-action=<EV_ACT_DEASSERTED>`、**`wakeup-source`**。
- 驱动 `drivers/input/keyboard/gpio_keys.c:817-823` 读取 `wakeup-source`；`:938 device_init_wakeup(dev,wakeup)`；
  `:1049-1091 gpio_keys_suspend/resume` + `:944 enable_irq_wake()`（用 wakeirq，`:684-706`）。
- 结论：**唯一完整、符合 DTS 规范的 wakeup source**。“合盖睡、开盖醒”的预期路径。不是卡死嫌疑；
  若醒来无反应，先看 `wakeup-event-action=EV_ACT_DEASSERTED` 是否只报开盖、PE7 极性。

### 2.3 RTL8821CS WiFi —— rtw88 SDIO

- DTS `sun50i-h700-anbernic-rg35xx-plus.dts:25-39`：`&mmc1` SDIO（vmmc cldo4/vqmmc aldo4、
  `mmc-pwrseq=<&wifi_pwrseq>`、`non-removable`）→ `sdio_wifi: wifi@1`，
  `interrupts=<6 15 IRQ_TYPE_LEVEL_LOW>`（PG15，`interrupt-names="host-wake"`）；
  **无 `wakeup-source`、无 `wakeup-event-action`**。另有 pwrseq reset PG18、32k `CLK_OSC32K_FANOUT`。
- 驱动 `drivers/net/wireless/realtek/rtw88/sdio.c:1097-1117`：
  `rtw_sdio_suspend` 只 `sdio_set_host_pm_flags(func, MMC_PM_KEEP_POWER)`（失败只打
  “Failed to host PM flag MMC_PM_KEEP_POWER”）；`rtw_sdio_resume` 直接 `return 0`。
  全 rtw88 没有 `device_init_wakeup()`/`enable_irq_wake()`；`mac80211.c:863-867 rtw_ops_set_wakeup`
  仅 `device_set_wakeup_enable(rtwdev->dev, enabled)`，并无 WoW 唤醒源接线。
- 结论：**Top1**。SDIO 卡的 host-wake GPIO 没有注册成 wakeirq，suspend 只挂 keep-power；
  且 SDIO 的 suspend/irq 状态机最容易留下 D 状态等待。候选修：
  ① 暂不要求 WiFi 唤醒——`rtw_sdio_suspend` 走 `rtw_wow_suspend()/rtw_wow_resume()`（wow.c:850-915）
  并设 `device_init_wakeup`；② 或让 `mmc_pm` 关掉 sdio 的带外 host-wake irq/enable_irq_wake
  （DTS 的 `interrupts` 已是 `host-wake`）；③ 最小实验：运行时 `rfkill block wifi` 或先不 enable
  WiFi 再 pm_test，看 devices/platform 是否过去。

### 2.4 Panfrost GPU —— panfrost

- DTS `sun50i-h616.dtsi:236-244` 的 `gpu@1800000` `compatible="allwinner,sun50i-h616-mali",
  "arm,mali-bifrost"` → `panfrost_drv.c:1179` 命中 `default_pm_rt_data`（`pm_features=BIT(GPU_PM_RT)`，
  只有 RT 特性，**没有 CLK_DIS/VREG_OFF**）。无 wakeup 属性。
- `drivers/gpu/drm/panfrost/panfrost_device.c:418-470` runtime suspend：`panfrost_jm_is_idle(pfdev)`
  非空闲就 `return -EBUSY`；`:523-547` `SYSTEM_SLEEP_PM_OPS(panfrost_device_suspend,panfrost_device_resume)`，
  `suspend = pm_runtime_force_suspend(dev)`（`-EBUSY` 会原样向上→dpm 中止）；resume `pm_runtime_force_resume`；
  `.pm` 在 `panfrost_drv.c` 的 platform_driver。
- 结论：**Top3**。GPU 有活跃 job/未收尾时 system suspend 在 device 层 `-EBUSY`，最容易是
  “devices 级卡/不返回”的候选。修：`panfrost_device_suspend` 在 force_suspend 前 drain 或容忍
  -EBUSY 不 abort；检查 `PANFROST_COMP_BIT`/`is_suspended`、`pm_runtime_disable` 与重启 reset；
  pm_test=devices 若挂/报 EBUSY → 先关掉 `mali` 的 runtime PM 复测。

### 2.5 sun4i-codec（H616 Audio Codec）

- DTS `sun50i-h700-anbernic-rg35xx-2024.dts:281-290`：`&codec`，audio-routing
  `Speaker→LINEOUT / Headphone→LINEOUT`、`allwinner,pa-gpios><&pio 8 5>`、`hp-det-gpios=<&pio 8 3>`。
  无 wakeup 属性。
- `sound/soc/sunxi/sun4i-codec.c:2373-2465`（0163 的 suspend 系列）：`suspend=snd_soc_suspend`,
  `suspend_late=sun4i_codec_suspend_late`（`sun4i_codec_set_pa(false)` + read saved_regs +
  `clk_disable_unprepare` module×users + disable_apb），`resume_early` 对称、`resume` guard
  `clocks_suspended` 后 `snd_soc_resume`，`pm_suspend_ptr` in platform_driver `:2641`。
- 结论：**Top4**。整套代码是新改，suspend_late 的 `atomic_read(module_clk_users)` 若计数
  与实际不一致、或 snd_soc_suspend 的 DAPM 走 PA 100ms sleep，可在 devices 级迟滞/失败；
  候选步：先把 0163 patch 回退（只留 sink），或 `pm_test=devices` 时把 codec runtime suspend 禁掉
  (`echo 1 > .../control`/`runtime_allow` 0)看是否过。无 wakeup 不能唤醒整机。

### 2.6 sunxi-mmc（mmc0/2 + mmc1 SDIO）

- DTS `sun50i-h700-anbernic-rg35xx-2024.dts:320-338`：`&mmc0`（PF6 cd，cldo3）、`&mmc2`
  （PE22 cd，vcc3v3-mmc2—实际 TF card）、`&mmc1` 在 plus 的 25-39（SDIO）。无 wakeup 属性。
- `drivers/mmc/host/sunxi-mmc.c:1500-1546`：`sunxi_mmc_runtime_suspend` 先 `disable_irq(host->irq)`，
  `sunxi_mmc_reset_host` → `sunxi_mmc_disable`；resume 逆序；PM ops
  `SYSTEM_SLEEP_PM_OPS(pm_runtime_force_suspend, pm_runtime_force_resume)` +
  `RUNTIME_PM_OPS(...)`；probe 开了 autosuspend 50ms（:1475-1477）。
- 结论：**Top2**。SDIO WiFi 的 host controller 同一 mmc 层；`disable_irq(...)` 后 SDIO 的
  host-wake 或中断/ runtime PM 的 flag（rtw_sdio_suspend 的 MMC_PM_KEEP_POWER 设得晚）会留 D
  等待/“fake interrupts ... stall the system”恰是代码注释自己说的。候选：mmc1 suspend 改为
  `mmc_host_enable_sdio_irq` 走 `enable_irq_wake`；或把 host 挂到 `MMC_PM_KEEP_POWER` 同层；
  pm_test devices 停在这个 host 就查 `sunxi_mmc_runtime_suspend` 是否在 `disable_irq` 死等。

## 3. Top 5 嫌疑排序（按“静态证据 × 能解释 s2idle 停摆”）与修复候选

| 排名 | 嫌疑驱动 | 证据锚点 | 最可能失败层 | 第一种最小验证/修复 |
|---|---|---|---|---:|
| 1 | rtw88 SDIO WiFi | sdio.c:1097-1117 只设 KEEP_POWER、resume 空；无 device_init_wakeup/irq_wake；host-wake PG15 | devices/platform | 不启用 WiFi 再 pm_test；修 `rtw_wow_suspend/resume`+device_init_wakeup，或把 host-wake 注册 wakeirq |
| 2 | sunxi-mmc（mmc1 SDIO host） | sunxi-mmc.c:1526-1545：runtime_suspend disable_irq+reset+disable；SYSTEM_SLEEP=pm_runtime_force_suspend | devices | mmc1 不 suspend / 用 `mmc_host_enable_sdio_irq`；只对 mmc0/2 做 force_suspend |
| 3 | panfrost | panfrost_device.c:453-470 `-EBUSY` if jm not idle；:523-547 force_suspend；default_pm_rt_data | devices | force_suspend 前 drain/idle；失败不 abort；先 runtime PM off 复测 |
| 4 | sun4i-codec | sun4i-codec.c:2373-2465 新 suspend_late/resume_early；clk user 计数/PA sleep | devices | revert 0163 的 suspend 部分，或先不注册 codec PM ops |
| 5 | axp20x-pek | axp20x-pek.c:281 device_init_wakeup;336-390 irq_wake；无 DTS wakeup-source | 唤醒失败（不是卡死） | 查 IRQ wake / KE 配置；排除“按电源键不醒” |

> 说明：1~4 是“卡死/挂起不开”的方向，5 是“唤醒路径”方向。`gpio-keys-lid` 的 `wakeup-source`
> 是本板唯一合法 wakeup source，按优先级排除，不列入 Top5。

## 4. 用 sd178 pm_test 结果怎么读（先看 §0 的 s2idle 限制）

- `freezer` 返回 rc0：用户态冻结那一关过；若卡在这一步 → 看 `pm-bisect.log` 的
  dmesg（`Freezing user space processes aborted (N tasks refusing to freeze)`）与 /proc/*/stack。
- `devices` 返回 rc0：所有 dpm device 的 suspend callback 过；若上一级过这一级卡 → 看
  `suspend debug`/dmesg 最后 30 行停在哪一个 driver（Top1-4 按顺序）。
- `platform` 返回 rc0：platform_suspend_ops 过；下一级是 `processors`/`core`——**s2idle 下这两个
  级会被 suspend.c:583-585 直接 -EAGAIN，不算“过”也不能拿来做二分**；要看真 CPU/core 级只能
  换 `echo mem > /sys/power/state` 的深睡或临时开非 s2idle。
- 全部 rc0 + 5s 返回：说明五级/park 没有 suspend 失败；停摆更可能在 **s2idle 的 idle 路径**
  （cpuidle/psci、timer、wakeup source 不回线）而不是 driver suspend，改查 `s2idle` 的
  `psci_suspend_finisher`/`cpuidle` 与 wakeup 配置。
- 任一级返回 -EAGAIN/-1 或没写 `returned rc=`：那张卡就是该级卡死，前面 `level ... start` 是铁证。

## 5. 上机实测回填（boot 81749c80，sd178）

- `pm-bisect.log`：freezer rc0（5s）、devices rc0（6s，devices complete 330ms/resume 1116ms）、
  platform rc0（7s，late2.56ms/noirq2.24ms；其间 hci0 fw download -110）；processors/core rc1
  ——全是 `Unsupported test mode for suspend to idle` 的 -EAGAIN（见 §0），非失败。
- 三条有效级全过 → dpm_suspend / platform_suspend_ops 无卡点，原 Top1-4 的 device callback
  不是该路径的元凶。**但 `suspend_test(TEST_PLATFORM)` 在 `suspend.c:445-449` 处 goto
  Platform_wake，在 `if (state==PM_SUSPEND_TO_IDLE) s2idle_loop();` 之前 → s2idle_loop（CPU idle
  路）完全没被测到**；kmsg 的 `suspend entry` 只 5 条=五次 pm_test，pm_test none 后无真实 s2idle。
  下一包须 `pm_test=none` 直接 `echo freeze > /sys/power/state` 复现。Top5 静态排序保留，
  但证据优先级为：s2idle_loop/cpuidle > device suspend。
