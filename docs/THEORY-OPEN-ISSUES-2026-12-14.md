# 未解问题理论深化 + 社区检索线索（2026-12-14，离线版）

> 基准：`HANDOVER-2026-12-14.md` 的进度（最新相关 boot c0541a14：boot_completed=1，zram 393212k swap 已生效）。
> 以下每节：现象原句 → 现有证据/机理假设 → 下一步实验 → **可拿去搜的关键词**。

## 0. 优先级总表（按 HANDOVER §7）

| # | 问题 | 一句话现状 | 建议去找的社区问题 |
|---|---|---|---|
| 1 | 闪屏 / 合成二选一 | use_overlay_planes=1 闪（import 失败）；0 不闪但 GPU 合成慢 | drm_hwcomposer `failed to import prime fd` / `exclude_non_hwfb_imports` |
| 2 | 音频 HAL 缺 | 内核都编了，无 Android audio_hw | sun50i-codec / H616 / sun4i-codec Android 11 audio HAL |
| 3 | memcg 没挂 | CONFIG_MEMCG=y 但无 /dev/memcg，lmkd 81 条 errno=2 | Android 11 cgroups.json task_profiles.json /dev/memcg lmkd |
| 4 | WebView 崩 | 缺 android.software.webview → getProvider():242 抛 UnsupportedOperationException | android.software.webview.xml / WebViewUpdateService null |
| 5 | 待机 | suspend 冻结 tasks refusing to freeze，现 wakelock 常亮 | "tasks refusing to freeze" allwinner android suspend |
| 6 | 开机动画 | debug.sf.nobootanimation=1 为防 bootanim 死锁 | BootAnimation readyToRun failed / bootanim 死锁 WMS wait |
| 7 | USB adb | ffs.ready=0/UDC=[] 旧失败；本轮补丁有竞态已回滚 | adb ffs.ready 0 configfs gadget UDC -22 |
| 8 | 其它 | 无线调试、joymouse 全键映射、internal problem 弹窗 | — |

---

## 1. 闪屏（最高频、当前状态最纠结）

**原句（live-logcat-late / live-sf-late，boot ff10eddf 等）**
```
E SurfaceFlinger: [Sprite#0] rejecting buffer: bufWidth=33, bufHeight=33, front.active_legacy.{w=29, h=37}
E hwc-platform-drm-generic: failed to import prime fd 31 ret=-1
E hwc-drm-two: Failed to import layer, ret=-1        ← 每秒大量重复
```
**机理假设**
- `drm_hwcomposer` 的 `DrmGenericImporter`（platformdrmgeneric.cpp `ConvertBoInfo`/import 路径）对某些
  minigbm（sun4i backend）buffer 的 import 返回 -1（dma-buf `drmPrimeFDToHandle` 失败 or format 映射失败）。
- 这些层被反复在「overlay plane / GPU client 合成」之间来回切 → 闪烁；`Sprite#0` 33x33 是鼠标光标层。
- `hwc.drm.use_overlay_planes=0`：只留 primary 平面→所有 client 合成（GPU，Mali-G31 累）→不闪但卡。
- 还有一个未用的开关：`hwc.drm.exclude_non_hwfb_imports=1`（platformdrmgeneric.cpp:69）→
  让 importer 直接跳过“非 hwfb”的 buffer，不被导入的层自动走 GPU 合成，**保留其余 overlay 平面**。

**下一步实验（依次，不需重编）**
1. 先用 `setprop hwc.drm.exclude_non_hwfb_imports 1` + `use_overlay_planes=1` 启动，看 import 报错/闪屏是否少、是否比 0 流畅。
2. 若无效：读 drm_hwcomposer 的 `drmPrimeHandleToFD`/`ConvertBoInfo` 代码，把我们 minigbm 的
   `gralloc_handle_t`（format/modifier/stride）对齐到它支持的 path（如 DRM_FORMAT_* / modifier 0）。
3. 光标层（Sprite#0 33x33 vs 29x37）单独处理：不使用硬件光标或让 SF 不把它送 overlay。

**搜索关键词**
- `drm_hwcomposer "failed to import prime fd"`
- `hwc-platform-drm-generic "failed to import layer"`
- `hwc.drm.exclude_non_hwfb_imports`
- `hwc.drm.use_overlay_planes`
- `drm_hwcomposer allwinner sun4i minigbm import buffer`
- `SurfaceFlinger "rejecting buffer" sprite cursor size`

---

## 2. 音频 device HAL 缺失

**现状**：全静音。内核 `CONFIG_SND=y / SND_SOC=y / SND_SUN4I_CODEC=y / SND_SUN50I_CODEC_ANALOG=y` 已编，
`CONFIG_SND_SUN50I_CODEC_ANALOG` 是 H616/H700 的 codec analog；DTS 用 include 上游 rg35xx-sp dts。
`device.mk` 已列 `android.hardware.audio.service / android.hardware.audio@5.0-impl / audio.effect@5.0-impl / libtinyalsa`
（都是 AOSP 通用占位，不认这块 codec）。

**硬件事实**（docs/HARDWARE.md）：codec@0x05096000 (sunxi-snd-codec) + AHUB；功放供电 axp2202-cldo1、
功放使能 **PI5**、耳机检测 **PI3**。

**下一步实验**
1. shell 里 `tinymix` 看 controls（若有）；`tinyplay /data/...wav`（48k 16bit）看有无声。
2. 若无声：看 `/proc/asound/cards` 有无 `sun4i-codec`；`dmesg | grep -i codec`。
3. 写最小 audio HAL（`audio.primary.*.so` 或 Android 11 `android.hardware.audio@5.0` 的
   `IDevicesFactory` 实现）：tinyalsa 打开 pcm、按 codec 的 DAPM/mixer 路径 set route（功放 cldo1/PI5）。
4. 参考：其他 sunxi（H616/A64）Android 设备的 audio_hw 实现。

**搜索关键词**
- `sun50i-codec-analog android audio hal`
- `allwinner h616 android audio HAL tinyalsa`
- `sun4i-codec audio_hw mixer path android 11`
- `h616 ahub audio route`
- `allwinner h700 audio codec gpio amplifier PI5`

---

## 3. /dev/memcg 缺失（lmkd 软限报错）

**原句**：`lowmemorykiller: Error opening /dev/memcg/apps/uid_10021/pid_1540/memory.soft_limit_in_bytes; errno=2` ×81；
`CONFIG_MEMCG=y`（fragment.config:25）、`CONFIG_PSI=y`(24)，但 fragment 里 **无 CONFIG_CGROUP 条目**；
device tree 里 `cgroups.json` / `task_profiles.json` **0 命中**（无文件）。

**机理假设**：Android 11 的 libprocessgroup 通过 `/system/etc/cgroups.json` + `task_profiles.json` 建 cgroup 层级
（v1: /dev/memcg 等）。没这两个文件 → 未挂 memory cgroup → lmkd 的 soft_limit_in_bytes 打不开（errno 2）。
（lmkd 仍靠 PSI 监测；报错多数无害，但内存管理弱。）

**下一步实验**
1. 看 `ls /dev | grep -i memcg`、`cat /proc/mounts | grep cgroup`；看 `/system/etc/cgroups.json` 是否存在。
2. 最小试法：`mount -t cgroup -o memory none /dev/memcg` 看能否手工挂上 + lmkd 报错是否消失。
3. 长期：从 AOSP 的 system/core/libprocessgroup 拷一份 `cgroups.json`/`task_profiles.json` 放进 device tree。

**搜索关键词**
- `Android 11 cgroups.json task_profiles.json device tree`
- `lmkd "memory.soft_limit_in_bytes" errno=2`
- `android 11 /dev/memcg missing`
- `libprocessgroup cgroups.json format`
- `CONFIG_MEMCG android lmkd soft limit`

---

## 4. WebView / WebViewUpdateService

**原句（live-logcat-late, boot 452047cb/863510fd）**
```
FATAL EXCEPTION: main  Process: com.android.settings
NullPointerException: IWebViewUpdateService.getCurrentWebViewPackage(...) on null
...
java.lang.RuntimeException: Unable to start activity org.lineageos.jelly/.MainActivity
Caused by: android.view.InflateException: ... Error inflating class org.lineageos.jelly.webview.WebViewExt
  at android.webkit.WebViewFactory.getProvider(WebViewFactory.java:242)
```
**已核实（AOSP 11 172）**：`WebViewFactory.java:242` = `if (!isWebViewSupported()) throw new UnsupportedOperationException();`
`isWebViewSupported()` = `PackageManager.hasSystemFeature(FEATURE_WEBVIEW)`；device tree 里 **`android.software.webview` 0 命中**
（无 `/system/etc/permissions/android.software.webview.xml`）→ feature=false → 崩；SystemServer 也不会起
`webviewupdate` 服务（所以 Settings 那边拿到 null）。
**修法候选**：first-stage 发布 `/system/etc/permissions/android.software.webview.xml`：
```
<permissions><feature name="android.software.webview" /></permissions>
```
+ 确认 WebView provider APK 在镜像里（`webview` 已在 PRODUCT_PACKAGES；`config_webViewPackageName` 默认 `com.android.webview`）。
**搜索关键词**
- `android.software.webview.xml feature missing`
- `WebViewFactory.getProvider UnsupportedOperationException isWebViewSupported`
- `WebViewUpdateService null`
- `android.webkit.WebViewUpdateService FEATURE_WEBVIEW`

---

## 5. 待机 / suspend
**原句**：`Freezing user space processes aborted (N tasks refusing to freeze)`，重试每秒 → 看似闪；
现靠 wakelock（dsh-keepawake）+ screen_off_timeout=MAX 常亮(费电)。
**下一步**：`cat /sys/power/state`；`for p in /proc/[0-9]*; do cat $p/stack` 找 D 状态 `D` 任务；
`echo mem > /sys/power/state` 试；看是不是 panfrost 或 SDIO wifi 的线程。
**关键词**：`allwinner h616 suspend "tasks refusing to freeze"`、`android suspend freeze failed D state driver`、
`panfrost suspend freeze`、`rtw88 suspend freeze`。

## 6. 开机动画
`debug.sf.nobootanimation=1`（sd85）是防 bootanim 死锁：`BootAnimation::readyToRun()` 失败后 Thread::run 假成功→
main joinThreadPool 挂住→WMS checkBootAnimationCompleteLocked 永远等→boot_completed 不下发。
**方案 A（零风险）**：去 `console=tty0`（留 ttyS0）+ debug-init 在 fb0 画静态 splash。
**方案 B**：去 nobootanimation 再试（若 fail 需重刷回滚）。
**关键词**：`android BootAnimation readyToRun failed bootanim stuck`、`debug.sf.nobootanimation`。

## 7. USB adb / 无线调试 / 其它
USB：`ffs.ready=0 after 15s`、`final UDC=[] state=[adb]`；根因候选：缺 `configs/b.1/f1` 软链；`sys.usb.config=adb`
早设触发 init.usb.configfs.rc 提前绑 UDC→-22（docs/USB-ADB-NOTES.md）。**已回滚竞态补丁**，勿直接挂回。
无线调试：开发者选项有入口，电脑需同网段；`adb pair` 需 1.0.41。**关键词**：`adb pair wireless debugging android 11`。
joymouse 全键映射：回退到不 grab 版本；想兼顾需新方案（只改 kl/选择性 grab）。
internal problem：内核 7.1.2 无 Android 11 framework compatibility matrix kernel 条目（无害）。
