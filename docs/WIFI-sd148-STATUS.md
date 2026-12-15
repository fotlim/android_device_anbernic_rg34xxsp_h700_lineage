# WiFi HAL shim v2（sd148）· 2026-11-22

## 已有结论（boot 42544bb5，新 super 已刷入）

好消息：**shim 真的被加载了**

```
I android.hardware.wifi@1.0-service: Wifi HAL started
```

（之前是 `Failed to initialize legacy HAL: NOT_SUPPORTED` + `Wifi HAL start failed`）

但紧接着崩溃，原因是 **shim 自己的指针类型错误**：

```
F wifi@1.0-servic: Fatal signal 11 (SIGSEGV), fault addr 0x306e616c77
init: Service 'vendor.wifi_hal_legacy' (pid 315) received signal 11
（随后 exit 4 times in 4 minutes）
```

`0x306e616c77` 按小端拼出来是 ASCII **`wlan0`** —— 说明上层把"接口名字符串"当成了指针去解引用。

根因：`wifi_get_ifaces(wifi_handle, int* num, wifi_interface_handle** ifaces)` 的第三个参数是
**指针数组**（数组元素是 `wifi_interface_handle`，即 `struct wifi_interface_info*`）。
`WifiLegacyHal::retrieveIfaceHandles()` 会做 `iface_handles[i]` 并把每个元素直接传给
`wifi_get_iface_name()`。而我第一版返回的是 `&ifaces[0]`（**结构体数组**的地址），于是
`iface_handles[0]` 读到的其实是结构体开头 8 字节 = 名字字符串 `"wlan0"`，随后被当作指针解引用 → 崩溃。

## 已修（代码在仓库，待编译）

`patches/wifi-hal/wifi_hal_fallback.cpp`：

- `struct shim_handle` 增加 `wifi_interface_handle handles[kMaxIfaces];`
- `shim_wifi_initialize()` 里 `h->handles[i] = (wifi_interface_handle)&h->ifaces[i];`
- `shim_wifi_get_ifaces()` 改为 `*ifaces = h->handles;`（返回指针数组）

## 待做（WSL 可用后，约 10 分钟）

```bash
# 1) 装 shim
cp /root/repo/patches/wifi-hal/wifi_hal_fallback.cpp \
   /root/android/lineage/frameworks/opt/net/wifi/libwifi_hal/wifi_hal_fallback.cpp
# 2) 编译（会重建 libwifi-hal.so 与 wifi service）
cd /root/android/lineage && source build/envsetup.sh && lunch lineage_rg34xxsp-userdebug
m android.hardware.wifi@1.0-service
# 3) 重出镜像 + super（要删 images/installed-files/PACKAGING 才认新内容）
bash /mnt/f/rg34xxsp/_img_wifi.sh
# 4) 重打 initrd（joymouse 滚轮版不变，但保持一致）
bash /mnt/f/rg34xxsp/_repack.sh
# 5) 装配整卡
bash /mnt/f/rg34xxsp/_assemble_img.sh
```
然后用户 Rufus(DD) 刷 `F:\rg34xxsp\rg34xxsp-sd-256.img`。

## 刷后要看什么（G:\DEBUG）

- `Wifi HAL started` 之后**不应**再有 `fault addr 0x306e616c77` / `received signal 11`
- `init: starting service 'wpa_supplicant'`（真 supplicant 被拉起）
- `wificond` 扫描有结果、设置里 WiFi 不再自动关闭

## 另一个线索：锁屏壁纸出现了

用户反馈"WiFi 开了也显示 off，我看到锁屏的壁纸了"。
说明 SystemUI/壁纸在渲染（之前 ImageWallpaper 是被禁用的），也可能表示**设备自己进了锁屏**——
与"状态栏局部闪"可能同源。下一轮查 `ActivityManager`/`KeyguardService` 与 SystemUI 是否反复重建。
