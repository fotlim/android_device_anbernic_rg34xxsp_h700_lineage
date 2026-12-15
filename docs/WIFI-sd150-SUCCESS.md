# WiFi 打通（sd150）· 2026-11-23

## 结果：可扫描、可连接 ✅

用户实测：「能扫描到网络并连接上了」。

## 完整故障链（从最初的"扫描空→自动关"一路修下来）

| 阶段 | 症状 | 根因 | 修法 |
|---|---|---|---|
| 假 supplicant | 扫描永远为空、WiFi 自动关 | `patch-wpa-supplicant-stub.py` 把 wpa_supplicant 定义成 `sleep 1000000` | 删掉假 stub，用真 binary |
| 缺服务 rc | `ctl.start("wpa_supplicant")` 找不到服务，system_server 崩 | makefile 的 `WIFI_HIDL_UNIFIED_SUPPLICANT_SERVICE_RC_ENTRY` 没生效，rc 没装 | first-stage 自发布 `android.hardware.wifi.supplicant-service.rc` |
| 黑屏（sd147） | 全 HAL `registerAsService=-2147483648`、`gralloc-mapper is missing` | 我多发布了一份 supplicant VINTF 碎片，与 `manifest/manifest.xml` 重复 → 整份 device manifest 解析失败 | 只发 rc，不发 manifest 碎片 |
| HAL 起不来 | `Failed to initialize legacy HAL: NOT_SUPPORTED` | `libwifi-hal.so` 用 fallback `init_wifi_vendor_hal_func_table()` 返回 NOT_SUPPORTED | 自写 shim：实现 `wifi_initialize/get_ifaces/get_iface_name` |
| SIGSEGV（sd148） | `fault addr 0x306e616c77`（="wlan0"） | `wifi_get_ifaces` 返回结构体数组，调用方按指针数组解引用 | `shim_handle.handles[]` 存接口指针 |
| SIGABRT（sd149） | `Legacy HAL event loop terminated, but HAL was not stopping` | `wifi_event_loop` 立刻返回，上层 CHECK 失败 | `wifi_event_loop` 阻塞 + `wifi_cleanup` 解除 |
| **缺配置（sd150）** | `setupIface got null iface`、WiFi 使能失败被关回 | wpa_supplicant 缺 `/data/vendor/wifi/wpa/wpa_supplicant.conf` | `dsh-wifi-conf` 服务开机生成最小配置 |

## sd150 关键实现（仅改 initrd，不动 super）

`patches/patch-wifi-supplicant-rc.py` 新增：
- `/metadata/dsh/wifi-conf.sh`（0755）：若 `/data/vendor/wifi/wpa/wpa_supplicant.conf` 不存在则写
  ```
  update_config=1
  ctrl_interface=/data/vendor/wifi/wpa/sockets
  ```
  并 chown wifi:wifi / chmod 0660；已存在则不动（保住保存的网络）。
- `/vendor/etc/init/94-dsh-wifi-conf.rc`：`service dsh-wifi-conf`，`on post-fs-data: start dsh-wifi-conf`。

证据（上一轮 logcat `p01.txt`）：
```
WifiVendorHal: Vendor Hal started successfully
wificond: create scanner for interface index: 3
WifiNative: Successfully setup Iface{Name=wlan0,...} isUp=true
E wpa_supplicant: Conf file does not exists: /data/vendor/wifi/wpa/wpa_supplicant.conf
E SupplicantStaIfaceHal: Failed to create ISupplicantIface 1
```

## 产物
- init.android `d53f0477`，initrd `88cd59fd`，整卡镜像 `F:\rg34xxsp\rg34xxsp-sd-256.img`（2026-11-23 15:40）。
- 卡上只换了 initrd（super 为 v3，含可用 shim）。

## 遗留 / 下一步
- **状态栏局部闪 / 自进锁屏**：未查（用户之前反馈；WiFi 修完后下一个目标）。
- 音频：仍缺 device audio HAL（内核 `h616-audio-codec` 就绪）。
- adb-over-USB：搁置。
- `internal problem` 弹窗：内核 7.1 vs Android 11 VINTF，无害已接受。
- 右摇杆滚轮：已在 initrd（sd148）；待用户确认手感。
- 检测到 `wifi-conf.sh` 之前的 sd149 诊断块里 `dumpsys wifi` 可能阻塞 skip-suw 尾部（不影响 WiFi），后续可给 dumpsys 加超时。
