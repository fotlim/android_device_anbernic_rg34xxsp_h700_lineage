# B 键修复 + Settings ANR 修复（sd154/sd155）· 2026-11-23

## 1) B 键没有返回（sd154）
### 根因（两个）
1. **虚拟设备复用手柄 vendor/product**：`dsh-joymouse` 的 uinput 设备用了 0x484b/0x14df，
   Android 于是套用 `Vendor_484b_Product_14df.kl`，那份 kl 只映射手柄原始码(305→BACK…)，**没有定义
   158(KEY_BACK)/172(HOME)/139(MENU)/580(APP_SWITCH)/方向/音量** 等 Linux keycode → 键盘类动作全被丢弃。
   鼠标左键/滚轮走鼠标通道，所以只有点击/滚动正常、B 没反应。
2. **空闲隐藏后按键被忽略**：指针闲置 3s 会销毁 uinput 设备，之前只有 A_WAKE 动作能重建，B 按下被忽略。

### 修复
- 虚拟设备改用**独立 id**（0x1209/0x0001，名 `Dsh Virtual Input`）→ Android 回落到系统 `Generic.kl`，
  KEY_BACK/HOME/MENU/APPSELECT/方向/音量 全部正确映射。
- **任意按键按下都先唤醒设备**再执行动作（不再只有 A_WAKE）。

## 2) 开发者选项/Settings 闪退（sd155）
### 根因
日志（live-anr.txt / live-window-late.txt）：
```
Reason: com.android.settings/.SubSettings (server) is not responding. Waited 5000ms
at MediaAnimationController.<init>(MediaAnimationController.java:43)
at VideoPreference.initAnimationController(VideoPreference.java:172)
at PreventRingingGesturePreferenceController.onResume(...)
```
`MediaAnimationController` 构造里 `MediaPlayer.create(context, uri)` **同步 prepare**，本机视频解码路径卡死，
主线程阻塞 >5s → Settings ANR（同一进程 wedged 后任何子页都显示"无响应"）。

### 修复
`VideoPreference.initAnimationController()` 的**媒体分支直接 return**（不创建 MediaAnimationController），
静态预览图仍显示；矢量动画（VectorAnimationController，纯 Canvas）保留。其余用到 mAnimationController 的地方
都有 null 判断，因此只会"没有内嵌视频"，不会崩。
用 `patch-settings-video-anr.py` 改源码 → `m Settings` 重编 → `patch-settings-overlay.py` 把
Settings.apk + Settings.odex + Settings.vdex（保持一致，避免首启重编译）经 first-stage 覆盖到
`/system_ext/priv-app/Settings`（复用现有 overlay，不动 super）。

## 产物
- init.android `494abf97`，initrd `00bcbdd9`（19.8MB，含 Settings 覆盖 + 新 joymouse）。
- 卡已写并弹出；F 盘整卡镜像同步更新。
- 本 initrd 同时包含：hwc 强制 GPU 合成（防闪屏 sd153）、三键导航、DshJoyConfig 底部固定保存键、
  B 键修复。

## 若开发者选项仍 ANR（下一轮）
说明另有阻塞点（可能是某 PreferenceController 调用了不存在的服务 binder）。需要 /data/anr/traces.txt
或 repro 后 harvest 的 p01。可让 first-stage 额外 harvest /data/anr 到卡。
