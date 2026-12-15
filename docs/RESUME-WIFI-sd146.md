# 断点：WiFi 真链路（sd146）· 2026-11-21 15:2x

> 状态：**构建已完成，镜像已出，但还没打 initrd / 还没装配整卡镜像、没刷机验证。**
> WSL 已停用（另一个进程要用），恢复时从这里继续。

## 已确认的事实（来自 boot a50e2655 的真机日志）

- `rtw88_8821cs mmc2:0001:1: Firmware version 24.11.0` —— **RTL8821CS 驱动+固件工作正常**（SDIO 在 mmc2 上，不是 HARDWARE.md 记的 mmc1）。
- `wificond: create scanner for interface with index: 3` —— netdev 存在、wificond 在扫。
- 服务全注册：`wifi / wifiscanner / wifip2p / wifinl80211`。
- `com.android.settings` 已安装并预启动（`Pre-boot of ...SettingsInitialize`）；Etar 的 `AlertReceiver/AlertService` 正常跑（日历崩溃循环已消失）。
- 现象：Settings 打开 WiFi → 扫描 → 空 → **自动关闭**。

## 根因（今天查清）

1. `patches/patch-wpa-supplicant-stub.py` 把 `wpa_supplicant` 定义成
   `service wpa_supplicant /system/bin/sleep 1000000` —— **假服务**，所以扫描永远是空。
2. 真 `wpa_supplicant` 二进制早就装进了 `/vendor/bin/hw/wpa_supplicant`（带 HIDL），但
   - 没有 init service rc（`android.hardware.wifi.supplicant-service.rc`）
   - 没有 supplicant 的 VINTF manifest 片段
   原因是 `external/wpa_supplicant_8/.../Android.mk` 里这两个安装项受开关控制：
   `LOCAL_INIT_RC` 仅当 `WIFI_HIDL_UNIFIED_SUPPLICANT_SERVICE_RC_ENTRY == true`；实测树里两者
   都没落进 `out/target/product/rg34xxsp/vendor/etc`（`find out -name '*supplicant*service*'` 为空）。
3. 另一个大坑：`/root/android/lineage/device/anbernic/rg34xxsp` 是**独立副本**，不是 `/root/repo`
   的软链；改仓库的 `device.mk / BoardConfig.mk / init rc` **必须 `tools/sync-device-tree.sh`
   rsync 进 lineage 才生效**（今天之前的一些改动因此没进构建）。

## 今天已改的东西（都在仓库里，已同步过一次）

- `patches/apply.sh`：**移除** `patch-wpa-supplicant-stub.py`（假 supplicant），**新增**
  `patch-wifi-supplicant-rc.py`。
- `patches/patch-wifi-supplicant-rc.py`（新）：first stage 发布
  `/vendor/etc/init/android.hardware.wifi.supplicant-service.rc` +
  `/vendor/etc/vintf/manifest/android.hardware.wifi.supplicant@1.3-service.xml`
  （内容照抄 AOSP `hidl/1.3/`；`/vendor/etc` 已被 overlay 成可写）。
- `device/.../device.mk`：加
  `android.hardware.wifi@1.0-service`、`wpa_supplicant`、`wpa_cli`
  （**不要**加 `wpa_supplicant.conf`：Android 11 走 HIDL 控制接口，该模块在本树不是 ninja 目标）。
- `device/.../BoardConfig.mk`：加 `WIFI_HIDL_UNIFIED_SUPPLICANT_SERVICE_RC_ENTRY := true`。
- `device/.../init/init.rg34xxsp.rc`：补 `/data/vendor/wifi/wpa` 与 `/data/vendor/wifi/wpa/sockets`
  （真 supplicant 用 `-O/data/vendor/wifi/wpa/sockets`）。

## 构建产物（已完成）

- `/root/initramfs-embed/init.android` sha `a106c23991252237233c319f5b29bce48314359bc2de1112af860067bd138cac`
  —— 已去掉假 supplicant、已含 supplicant rc 发布逻辑。
- 镜像（15:18 一轮，含 WiFi HAL + wpa_supplicant + 三个 App）：
  `system.img 833949916 / system_ext.img 83984448 / product.img 370290824 / vendor.img 54202420 / super.img 1342065416`（sparse）。
- 校验过：`installed-files-vendor.txt` 有 `wpa_supplicant`、`android.hardware.wifi@1.0-service`、
  其 rc 与 vintf xml；`installed-files-product.txt` 有 webview.apk；system_ext 有 Settings.apk；
  installed-files 有 CalendarProvider.apk。

## 恢复后要做的三件事

1. `wsl` 里跑 `bash /root/repo/tools/build-init-first-stage.sh` 确认 `init.android` 是最新的（若已被 revert 过则重编一次）。
2. 重打 initrd：`bash /mnt/f/rg34xxsp/_repack.sh`（会排除各种 `*.bak/*.mesa*bak/*.gpubak`，含 mesa23 → GPU 保留）。
3. 装配整卡镜像：`bash /mnt/f/rg34xxsp/_assemble_img.sh`
   —— 它把 `out/target/product/rg34xxsp/super.img`(simg2img→raw) dd 进 `F:\rg34xxsp\rg34xxsp-sd-256.img` 的 p4，
   并把 `stage-sd138/initrd.img` + Image + peripheral dtb 写进 p1。
   然后让用户 Rufus(DD) 刷盘开机，验证：Settings→WiFi 能扫到网络、能连接。

## 刷机后要看的日志点（`G:\DEBUG`）

- `live-logcat.txt` 搜：`wpa_supplicant` 是否启动（`init: starting service 'wpa_supplicant'`）、
  `ISupplicant` 注册成功、`Scan results`/`WifiScanner` 有结果，
  以及有没有 `must be in VINTF manifest`／`Could not find 'wpa_supplicant'`。
- 若扫描有结果但连接失败：看 `wpa_supplicant` 的 `CTRL-EVENT-*` 与 `rtw88` 的 `dmesg`。

## 已知遗留（不阻塞 WiFi）

- `internal problem` 弹窗 = 内核 7.1.2 无 Android 11 框架 matrix 的 kernel 条目（无害，鼠标点 OK）。
- 音频仍缺 device audio HAL（内核 `h616-audio-codec` 已就绪）。
- adb-over-USB 搁置（用户态 functionfs 最后一步）。
- USB-Host 与 USB 设备口互斥（dr_mode=peripheral）。