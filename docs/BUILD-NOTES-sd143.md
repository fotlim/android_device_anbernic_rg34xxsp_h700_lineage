# sd143：补系统包（Settings + WebView + CalendarProvider）并出整卡镜像

## 背景
GPU 渲染修好后（sd142），常用 App 仍缺：
- 浏览器 Jelly **打开即闪退** → 缺 WebView 提供者（产物里无 libwebviewchromium/webview）
- 日历 Etar **黑屏+崩溃** → 缺 CalendarProvider（`Failed to find provider com.android.calendar`）
- 无设置入口 / SetupWizard 崩 → 缺 Settings

## 改动
- `device/anbernic/rg34xxsp/device.mk`：新增
  ```
  PRODUCT_PACKAGES += webview CalendarProvider Settings
  ```
  - `webview`：用仓库 `external/chromium-webview/prebuilt/arm64/webview.apk`（模块名 `webview`）
  - `CalendarProvider` → `system/priv-app/CalendarProvider`
  - `Settings` → `system_ext/priv-app/Settings`

## 构建
- `m webview CalendarProvider Settings` → 单编通过（8:57）
- `m systemimage productimage systemextimage superimage` → 全量成功（1h29m）
- 产物：system.img 834MB / system_ext.img 84MB / product.img 370MB / vendor.img 67MB /
  super.img 1.36GB（sparse）
- 三包确认在镜像内：`Settings`(system_ext/priv-app)、`webview`(product/app)、
  `CalendarProvider`(system/priv-app)

## 出整卡镜像
- 底图 `F:\rg34xxsp\rg34xxsp-sd-256.img`（8GiB GPT：p1 boot 256M / p2 misc / p3 metadata /
  p4 super 4G @ sector 567296 / p5 userdata）
- `simg2img` 把 sparse super 转 raw（4 GiB）→ `dd` 进 p4；p1 boot 换 新 Image +
  sd142 initrd（sha `885e7c17…`）+ peripheral dtbs（50629/50641）
- 校验：GPT 5 分区完好、p4 的 LP geometry magic `67 44 6c 61`、`lpdump` 见
  system/system_ext/product/vendor 四分区

## 刷写（用户操作）
1. Rufus → 选 TF 卡 → 选 `F:\rg34xxsp\rg34xxsp-sd-256.img` → **DD 模式** → 开始（整卡会被清空）
2. 卡插回机器开机
3. 验证：计算器正常；**浏览器(Jelly)能打开**；**日历(Etar)能打开**；应用列表出现"设置"

## 备注
- 仍是 peripheral DTB（USB 设备口）；adb 未通（已搁置）、USB-Host 未启用——如需要可另做。
- 本次同时把旧 `DEBUG` 日志清过一轮；刷机后 `DEBUG` 会重新生成。
- 若开机/应用异常，取 `G:\DEBUG`（日志重点看 `logcat` 里 webview/CalendarProvider/Settings 相关）。
