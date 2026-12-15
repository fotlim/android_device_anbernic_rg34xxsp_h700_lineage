# 手柄映射 App + 联网感叹号修复（sd151/sd152）· 2026-11-23

## 1) 联网"感叹号"（sd152）

现象：连上 WiFi 但 SystemUI 显示感叹号（"已连接，无法访问互联网"）。
证据（live-logcat-late.txt）：
```
D NetworkMonitor/100: PROBE_DNS connectivitycheck.gstatic.com 21ms FAIL ...
D NetworkMonitor/100: PROBE_DNS www.google.com 20ms FAIL ...
```
原因：Android 默认用 `connectivitycheck.gstatic.com` / `www.google.com` 做联网校验，国内不可达 → 判定未验证。

修复：`patch-skip-suw.py` 在 `boot_completed` 后写入（持久化到 SettingsProvider）：
```
captive_portal_mode        0        # 忽略校验，不再显示感叹号
captive_portal_http_url    http://connect.rom.miui.com/generate_204
captive_portal_https_url   https://connectivitycheck.platform.hicloud.com/generate_204
captive_portal_fallback_url http://connect.rom.miui.com/generate_204
captive_portal_use_https   0
```
注意：首次刷入后如果还看到感叹号，**重启一次**即可（设置值下次启动即生效）。

## 2) 手柄映射 App（sd151）

### 守护进程 dsh-joymouse v2（patches/joymouse/joymouse.c）
- **抢占手柄**（EVIOCGRAB），成为唯一输入翻译器 → 任意按键都能重映射而不与 stock keylayout 叠加。
- 配置文件 `/data/misc/dsh/joymouse.conf`（0666），**每秒热加载**，App 保存后 ~1 秒生效，无需重启。
- 速度可调：`pointer_speed`(1..40)、`scroll_speed`(1..100，默认 6，比之前 30 慢很多)、`deadzone`(0..90)、`hide_ms`。
- 17 个按键各自可映射到：无/鼠标左中右/滚轮上下/回车/返回/主页/菜单/最近任务/方向键/音量±/静音/播放暂停/上下一曲/唤醒。
- 默认：A=左键 B=返回 X=菜单 Y=中键 Select=最近任务 Start=主页 L3=唤醒，十字键=方向键。

### 设置 App DshJoyConfig（patches/joyconfig/）
- 包名 `com.dsh.joyconfig`，桌面名"按键映射"。
- UI：4 条滑条（指针速度/滚轮速度/死区/空闲隐藏）+ 17 个按键的功能下拉 + 保存/重载。
- 构建：`tools/build-joy-config.sh`（AOSP `m DshJoyConfig`）→ APK 落到 initrd `dshsysapp/DshJoyConfig.apk`。
- 发布：`patch-joyconfig.py` 在 first-stage 把 APK 拷进 `/system/app/DshJoyConfig/`（复用 /system/app overlay，不用改 super）。

## 产物
- init.android `c57cbca7`，initrd `1263c3f3`（含新 dsh-joymouse 555KB + DshJoyConfig.apk 20894B）。
- 卡上只换了 initrd；F 盘整卡镜像也已同步更新（2026-11-23 15:59）。

## 注意事项 / 风险
- 守护进程 grab 手柄后，系统按键导航改由我们映射提供（十字→方向、B→返回、Start→主页）。若某键设成"无"则该键彻底无效。
- 若输入异常，物理电源键可强制重启/关机；配置文件在 /data/misc/dsh/joymouse.conf，删掉会恢复默认。
