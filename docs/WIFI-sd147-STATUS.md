# WiFi 进展：sd147 之后（boot b186dea3）

## 已修复：VINTF 解析失败导致的全 HAL 崩溃（sd147）

- 症状（boot d853bb91）：黑代码界面。日志里 health/audio/wifi/keymaster/cas/gatekeeper/gralloc
  全部 `registerAsService() = -2147483648`，SurfaceFlinger 报 `gralloc-mapper is missing`。
- 根因：`patches/patch-wifi-supplicant-rc.py` 除了 rc 还发布了一份
  `/vendor/etc/vintf/manifest/android.hardware.wifi.supplicant@1.3-service.xml`；
  而构建系统**本来就已经装了同一份**（`vendor/etc/vintf/manifest/manifest.xml`，
  因为 `LOCAL_VINTF_FRAGMENTS := hidl/1.3/manifest.xml` 的文件名就是 manifest.xml）。
  重复 → hwservicemanager `Cannot add manifest fragment ... has a conflict` →
  **整份 device manifest 解析失败** → 所有 HAL 注册失败。
- 修复：`patch-wifi-supplicant-rc.py` 只发布 rc，不再发布任何 manifest 碎片。
- 验证：boot b186dea3 正常开机（`skip-suw: boot_completed after 42s`），无 Fatal、无 conflict。

## 当前 WiFi 阻塞点：legacy HAL 函数表缺失

日志（live-logcat-late）：

```
E android.hardware.wifi@1.0-service: Failed to initialize legacy hal function table
E android.hardware.wifi@1.0-service: Failed to initialize legacy HAL: NOT_SUPPORTED
E android.hardware.wifi@1.0-service: Wifi HAL start failed
```

含义：`hardware/interfaces/wifi/1.4/default` 的 `android.hardware.wifi@1.0-service`
默认链接的是 `wifi_legacy_hal_stubs.cpp`（全是 NOT_SUPPORTED 的弱桩）；真实现要由 vendor 提供
一个同名符号的 `libwifi-hal.so`（导出 `init_wifi_hal_fn`）。本树没有这份，所以 HAL 起不来，
WifiService 就把它关掉 —— 这正是"扫描空、自动关 WiFi"的直接原因。

### 下一步（可选路线）

A. **最小 shim（推荐先试）**：自己编一个 `libwifi-hal.so`，`init_wifi_hal_fn` 填表但返回
   `WIFI_SUCCESS`（具体操作仍返回 NOT_SUPPORTED）。Android 9+ 下扫描走 wificond(nl80211)、
   连接走 supplicant HIDL，HAL 只剩少量查询；只要初始化成功，WiFi 就可能真的能用。
B. 用 rtw88 的 nl80211 实现一份真正的 legacy HAL（工作量大，但最正统）。
C. 先确认 `wpa_supplicant` 服务是否被拉起来（`init: starting service 'wpa_supplicant'`），
   因为 HAL 失败时 WifiService 可能根本不去启动它。

## 另：屏幕闪烁（用户反馈，未定位）

排查结果：**没有** suspend 循环（kmsg 里 `suspend entry/exit` = 0）、**没有** SystemUI 崩溃循环
（只被 skip-suw force-stop 1 次）、无 HAL 崩溃、无 `Aborting GPU composition`。
需要用户补充现象：闪的频率、是整屏黑一下还是局部/状态栏、是否伴随鼠标指针出现/消失。
（注意 `dsh-joymouse` 3 秒隐藏会销毁并重建 uinput 设备，每次重建会在
`/devices/virtual/input/inputN` 新增一个设备，可能被误认为闪。）
