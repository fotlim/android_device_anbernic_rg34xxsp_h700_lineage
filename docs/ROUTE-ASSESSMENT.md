# 待修项 理论验证与路线（P0-1 残留 / P1 / P2 / P3）

> 目的：在不占用真机的前提下，对每个待修项做**可行性判定 + 推荐路线 + 依据**。
> 依据优先用本机实测（HARDWARE.md / dmesg / 内核 `.config`），其次 upstream 补丁与社区。
> 更新：2026-11-20。配合 [USB-ADB-NOTES.md](USB-ADB-NOTES.md) 一起看。

## 本机内核关键配置（已核对 `/root/rg34xxsp-kernel/linux/.config`）
- 音频：`CONFIG_SND_SUN4I_CODEC=y`、`CONFIG_SND_SUN50I_CODEC_ANALOG=y`；启动日志已有
  `ALSA device list: #0: h616-audio-codec` → **内核 ALSA 卡是好的**。
- WiFi：`CONFIG_RTW88=y / RTW88_SDIO=y / RTW88_8821C=y / RTW88_8821CS=y`，
  固件 `rtw8821c_fw.bin` 已内建 → **驱动/固件都在，只差 DTS 接线 + 一个已知内核 bug 的补丁**。
- USB gadget：`CONFIG_USB_CONFIGFS=y / CONFIG_USB_CONFIGFS_F_FS=y / CONFIG_USB_F_RNDIS=y /
  CONFIG_USB_CONFIGFS_RNDIS=y` → adb(ffs) 和 **RNDIS 网络 gadget 都具备**（`CONFIG_USB_CONFIGFS_ACM`
  未开，无 ACM 串口，不需要）。

---

## P0-1（残留）GPU：HWUI 应用 `eglMakeCurrent` 崩 / RenderEngine EGLImage(RGBA) 失败
**现状**：mesa 23.3.6 已让 `panfrost js fault = 0`（基本渲染 OK，G31 属 Bifrost v7，panfrost
官方支持）。残留：部分 HWUI 应用在 `eglMakeCurrent → dri2_make_current` 空指针崩；SF 日志
`RenderEngine: failed to create EGLImage ... fmt=1(RGBA)` → GPU 合成回退 device 合成，截图坏。

**判定：可修，问题是 mesa↔minigbm 的 EGLImage/dma-buf 导入不匹配，不是 GPU 硬件问题。**
- 我们自建的 minigbm `sun4i` 后端给的 buffer（format/stride/modifier）与 mesa23 panfrost 建
  EGLImage 时的期望不一致。AOSP 自带的 mesa3d 就专门有 `HAVE_DRM_GRALLOC` 的
  `createImageFromDmaBufs` 兼容 hack，用来吃不同 minigbm 版本。
- `dri2_make_current` 空指针这类崩溃在 mesa 也有历史补丁（display 未初始化时 MakeCurrent）。

**路线**（按成本）：
1. 对齐 minigbm `sun4i` 的 RGBA/linear 格式与 modifier，让 mesa23 能 `EGLImage` 导入（先看
   `gralloc` 上报的 format/modifier，与 panfrost `native_handle` 解析对表）。
2. 把 AOSP 那条 `HAVE_DRM_GRALLOC / createImageFromDmaBufs` hack 打进我们的 mesa 构建。
3. 复现用 HWUI 测试 App + `logcat` 看 `eglMakeCurrent` 前后；`debug.hwui.renderer` 可临时切
   `opengl/skiagl` 定位。
**参考**：panfrost 支持表 <https://docs.mesa3d.org/drivers/panfrost.html>；AOSP mesa3d EGLImage hack
<https://android.googlesource.com/platform/external/mesa3d/+/347027d2587b26834b1f370c77e00ada0efe1ddd%5E%21/src/egl/drivers/dri2>；
dri2_make_current 空 display 补丁 <https://lists.freedesktop.org/archives/mesa-stable/2016-July/004823.html>。

---

## P1-1 音频：kernel 好，缺 Android audio HAL 的接线
**判定：可行性高。内核 ALSA 卡已存在，只差用户态 HAL 把 PCM/路由接到卡上，并开功放。**
- 硬件：codec@0x05096000（`allwinner,sunxi-snd-codec`）+ AHUB；功放供电 `axp2202-cldo1`、
  功放使能 **PI5**、耳机检测 **PI3**（HARDWARE.md §6）。
- 现在 `vendor.audio-hal` 在跑，但多半是空实现（没声音）。
**路线**：
1. 先用 tinyalsa 直接验证内核出声：`tinyplay /data/local/tmp/test.wav -D 0 -d 0`（确认 /dev/snd 与
   功放使能 PI5/cldo1 起来有声）。
2. 写/移植基于 tinyalsa 的 audio HAL（primary out + 耳机路由），或在 audio_policy 里指向该卡；
   功放 GPIO/cldo1 的上电时序放进 HAL 的 open。
3. 验证外放/耳机切换（PI3）。
**参考**：ASoC H616 音频 codec 支持（作者明说在 H700 实测）
<https://android-kvm.googlesource.com/linux/+/7fc18ae2283d379f9f59935bd95a0e15b5d033f7>；
全志 Linux 音频开发指南（tinyalsa / soundcard-mach 结构）。

## P1-2 WiFi（RTL8821CS SDIO）+ BT
**判定：可行，但有两个"必须"：DTS 接线 + rtw88 SDIO 已知 bug 补丁。**
- 驱动/固件已内建（见上）；Android `wificond/wpa_supplicant` 已起。
- **必须补 DTS**：目前我们的 DTB 没把 `&mmc1` SDIO WiFi 接上。upstream `rg35xx-plus.dts` 的标准写法：
  `&mmc1 { vmmc=<&reg_cldo4>; vqmmc=<&reg_aldo4>; mmc-pwrseq=<&wifi_pwrseq>; bus-width=<4>;
  non-removable; wifi@1 { interrupts=<&pio 6 15 IRQ_TYPE_LEVEL_LOW>; } }`，
  `wifi_pwrseq` = `mmc-pwrseq-simple`，`reset-gpios=<&pio 6 18>`（PG18），`clocks=<&rtc CLK_OSC32K_FANOUT>`
  （PCF8563 提供 32k）。我们 HARDWARE 记录与之一致（PG18 reset、PG15 irq、cldo4 供电）。
- **必须打补丁**：本机 `rtw88/sdio.c` 是**未修**版本——中断处理里 `hisr &= ~REG_SDIO_HISR_RX_REQUEST`
  在回写 HISR 前把这位置 0，导致 3081 芯片（RTL8821CS）收到包后中断风暴、RCU stall、整机卡死。
  需并入 Alastair D'Silva 的 rtw88 SDIO 修复系列（2026-09/10）。
**路线**：① DTB 加 mmc1+pwrseq+wifi 节点（改 fdtput 或从机编译 DTS）；② 把 rtw88 sdio 修复
patch 打进内核重建 Image；③ 验证 `ip link`/`wpa_supplicant` 扫描→连接；④ BT（UART1 ttyS1、
PG19 rst/PG17 wake/PG16 hostwake、`rtl_bt/rtl8821cs_fw.bin` 已内建）随后接 Android BT HAL。
**参考**：upstream rg35xx-plus DTS（SDIO WiFi 原文）
<https://android.googlesource.com/kernel/common/+/18f528a553e4500993c29639d4edc7a576f4195b/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-plus.dts>；
rtw88 SDIO 中断风暴修复 <https://lkml.rescloud.iu.edu/2610.0/07970.html> 与
<https://patchew.org/linux/20261011220755.1673367-1-alastair@d-silva.org/>。

## P1-3 电源管理 / 真待机
**判定：可修，属内核级排查；当前靠 wakelock 常亮只是绕过。**
- 现象：`Freezing user space processes aborted (N tasks refusing to freeze)` 每秒重试。
- 分析：有任务停在**不可中断睡眠(D)**，freezer 冻不住 → 整个 suspend abort。常见元凶：某驱动
  workqueue/GPU/DRM job 卡住、mmc/sdio 传输挂死。注意内核也会把"唤醒源待处理"误报成
  "tasks refusing to freeze"（有官方补丁消除这种噪声）。
**路线**：`echo mem > /sys/power/state` 触发时，抓 `/proc/*/stack`、`/proc/*/wchan`、`dmesg` 找
拒绝冻结的 PID/调用栈 → 定点修驱动；无触摸屏还要用合盖(hall PE7)触发待机、按键唤醒。
**参考**：内核 "Avoids bogus error messages for the suspend aborts"
<https://android.googlesource.com/kernel/common.git/+/1adb5b403433616585cae7fa22a61ede2400319a>；
mm/vmscan 冻结期 reclaim 讨论 <https://lkml.indiana.edu/hypermail/linux/kernel/2607.1/12778.html>。

---

## P2-1 Settings App（com.android.settings 缺失）
**判定：可行，标准编译工作。** 把 `Settings` 加进设备 `PRODUCT_PACKAGES`（连带 SettingsLib
依赖）、补 privapp 权限与 overlay；编进 system_ext。装好后可去掉 skip-suw 的 setupwizard 绕过。
**参考**：AOSP Settings 模块编译 <https://stackoverflow.com/feeds/question/52463906>。

## P2-2 浏览器 / WebView
**判定：多半随 P0-1 一起好。** 先确认 WebView 提供者（`com.android.webview`/trichrome apex）存在
并被设为默认 provider；再靠 GPU 修好硬件加速。
## P2-3 性能
随 GPU；否则调 zram/lmkd、裁后台。

---

## P3 打磨/外设（简评）
- **P3-1 M 键→下拉状态栏**：joypad 已发 `BTN_MODE(0x138)`；用我们的 DshFallbackHome 或 root 服务
  接到 `cmd statusbar expand-notifications`。小。
- **P3-2 亮度/音量键**：`gpio-keys-volume`(PE1/PE2) 已有；亮度走 `pwm-backlight`(PD28) 的
  `/sys/class/backlight/*/brightness`，映射按键到亮度增减。小。
- **P3-3 截图**：`screencap` 走 GPU/PWL 现在坏；GPU 修好即好，或切 CPU 路径。小。
- **P3-4 USB-Host（U盘/外接手柄）**：⚠️ **与本 adb 设备口是同一个口、互斥**。要 host 就得
  `dr_mode=otg` + 软件切模式（无 ID 脚时用 `allwinner,usb0-usb-a-connector`/extcon），此时当不了
  adb 设备；二者需 OTG 角色切换取舍。中。
- **P3-5 蓝牙**：RTL8821CS BT @ UART1(ttyS1)，见 P1-2；需 Android BT HAL（libbt-vendor）。中。
- **P3-6 震动**：rumble 是 PWM2(PH2)，现由 joypad forcefeedback 驱动；暴露 Android Vibrator
  可走 sysfs `timed_output`/直接写 PWM。小。
**参考**：musb 无 ID 脚的 host/device 软件切换
<https://marc.info/?l=linux-arm-kernel&m=147197533109548&q=raw>；
Android Vibrator timed_output <https://topic.alibabacloud.com/a/detailed-explanation-of-vibrator-system-on-font-classtopic-s-color00c1deandroidfont-font-classtopic-s-color00c1deplatformfont_1_21_32000768.html>；
PWM sysfs 用法 <https://github.com/sipeed/sipeed_wiki/blob/70d8b083ca057c4d8c4f82350b49237333a68d88/docs/soft/Lichee/zh/Zero-Doc/Drive/PWM.md>。

---

## 投入产出排序（建议）
1. **P0-1 残留（EGLImage/EGLImage RGBA）**：修好则浏览器/图片/视频/截图/游戏一票全活，回报最高，但需
   minigbm↔mesa 对表，中等偏难。
2. **P1-1 音频**：回报高（掌机没声音半残），工作量中；内核已就绪，先 tinyplay 验证再写 HAL。
3. **P1-2 WiFi**：回报高（联网），两个明确动作（DTS + rtw88 patch）即可推进，风险是 SDIO 中断风暴。
4. **P2-1 Settings**：解锁设置/权限/装应用，标准活。
5. **P1-3 待机**、**P3 打磨**：随后。
