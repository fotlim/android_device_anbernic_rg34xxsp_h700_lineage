# USB ADB（OTG 设备口）打通 — 技术评估与路线

> 状态：进行中。内核侧已打通（musb 已切 peripheral、UDC 就绪），当前卡在 Android
> 用户态的 configfs gadget 搭建。sd139 已构建并写入卡，待下次开机验证。
> 最后更新：2026-11-20

## 1. 目标
让 PC 通过 USB-C 直连 `adb`，摆脱"每次拔卡拷 DEBUG"。本机 USB-C 是 musb + AXP717
Type-C 角色控制。**没有触摸屏**，点不了"允许 USB 调试"弹窗，所以必须走免授权（预置公钥）。

## 2. 硬件 / 内核事实（已确认）
- musb 控制器 `musb-hdrc.5.auto`，dtb 里 `usb@5100000`；PHY `phy@5100400`
  （`usb0_id_det-gpios` PI4、`usb0_vbus_power-supply=<&usb_power>`=AXP717、
  `usb0_vbus-supply=<&reg_usb0_vbus>`=PI16 控制的 5V，**无 regulator-always-on**）。
- ROCKNIX 的 DTB 里 `dr_mode="otg"` → 内核把 musb 当 **host**（dmesg：`MUSB HDRC host driver`），
  插 PC（同为 host）永远不枚举。**这就是最初"没端口"的根因。**
- 我们把两份 DTB 的 `dr_mode` 由 `otg` 改成 `peripheral` 后（fdtput 只改这一属性，
  `.usbhost-orig` 备份），dmesg 不再出现 host driver，ehci/ohci 拿走 bus 1/2，
  `ls /sys/class/udc` 有 `musb-hdrc.5.auto` → **控制器确已进入设备模式**。
- **重要旁证**：主线内核有个直接对应的补丁 *arm64: dts: allwinner: h700: Enable USB OTG*
  (Philippe Simons, 2025-01)：它对 `sun50i-h700-anbernic-rg35xx-2024.dts` 做的正是
  `- dr_mode = "peripheral"; (USB type-C 座子)` → `+ dr_mode = "otg";`，并补 `reg_usb0_vbus`
  与 PHY 的 id_det/vbus 属性。**说明主线默认语义里这块板子的 Type-C 座子本来就是 peripheral（设备口）**，
  ROCKNIX 才改成 otg 以兼作 host。我们改回 peripheral = 回到主线"设备口"语义，方向正确，且
  DTB 里 PHY 的 vbus/id 属性已具备。

## 3. 软件链路与三次失败取证
Android 用户态 USB 走 **configfs gadget**：`/config/usb_gadget/g1` + `functions/ffs.adb` +
`configs/b.1/f1→ffs.adb` + `UDC`，`adbd` 通过 `functionfs`（`/dev/usb-ffs/adb`）提供 adb 接口。
`ro.adb.secure=1`，需把 PC 公钥预置到 `/data/misc/adb/adb_keys`。

逐次取证（DEBUG 里 boot id）：
- **8f9f307a / ae7a7a16**（peripheral DTB + 旧 initrd）：旧脚本只 `setprop`，
  `/config/usb_gadget` 空、`ffs.ready=0`、从不枚举。
- **2041b8d4**（sd138，新脚本首次真跑）：
  - `skip-suw: gadget udc=[musb-hdrc.5.auto] before=[]`
  - `ln: cannot create symbolic link ... configs/b.1/f1: Operation not permitted`
  - `ffs.ready=0 after 20 s`
  - kmsg：`Config b/1 of g1 needs at least one function.` → `udc ... failed to start g1: -22`
    → `configfs-gadget.g1 gadget.0: probe ... failed with error -22` → `UDC core: g1: couldn't find
    an available UDC or it's busy`
  - **根因**：脚本先 `setprop sys.usb.config=adb`，触发了 Android 自带 `init.usb.configfs.rc`
    抢先 `write UDC`（此时 config b.1 里还没有任何 function）→ 绑定 -22；gadget 变脏后再建
    `f1` 软链就报 EPERM。这与 AOSP 官方提交描述的现象一致：*init 在 adbd ready 前就 bind f_fs，
    报 `failed to start g1: -19/-22`*，正解是等 `sys.usb.ffs.ready`。

## 4. 正确配方（sd139 已实现）
顺序必须是：**先建骨架/软链 → 挂 functionfs → 重启 adbd 等 ffs.ready=1 → 最后才写 UDC**。
```
mount -t configfs none /config                      # 若未挂
G=/config/usb_gadget/g1
mkdir -p $G/strings/0x409 $G/configs/b.1/strings/0x409 $G/functions/ffs.adb
echo 0x18d1 > $G/idVendor ; echo 0x4ee7 > $G/idProduct
# strings/configuration 省略…
ln -s $G/functions/ffs.adb $G/configs/b.1/f1        # 【关键】先挂上 function
mount -t functionfs adb /dev/usb-ffs/adb
setprop ctl.stop adbd; sleep 1; setprop ctl.start adbd   # 让 adbd 打开 ep0 写描述符
# 等 ffs.ready=1（必要时 nudge sys.usb.config=adb）
echo musb-hdrc.5.auto > $G/UDC                      # 最后绑定
```
同时预置 `adb_keys`（免授权）。**注意**：headless 预置公钥的最佳实践是
`chown 1000:2000`、`chmod 0640`、`chcon u:object_r:adb_keys_file:s0`
（我们当前 sd139 用的是 `root:root 0640`，SELinux=permissive + adbd 以 root 读，理论可行，
下一版可顺手对齐）。

## 5. sd139 待验证的判定树
开机（冷启动，等 ~1min）→ 看 `live-skip-suw.log`：
1. `b.1=[...f1 -> ...ffs.adb...]` 且 `ln abs rc=0` → 软链成功。
2. `ffs.ready=1` → adbd 打开了 functionfs。
3. `final UDC=[musb-hdrc.5.auto]` 且无 `-22` → **gadget 绑定成功**。
然后 PC 侧：
- **`adb devices` 出现 `device`** → 全通，收工。
- **出现 `unauthorized`** → 公钥没被读（改 chown/chcon 或换 `ro.adb.secure=0`）。
- **设备管理器出现 `未知设备`/黄色感叹号** → 枚举成功但缺 **WinUSB/Google USB 驱动**
  （idVendor 0x18d1, idProduct 0x4ee7；装 Google USB Driver 或用 libusb/WinUSB 绑定）。
- **PC 侧仍毫无反应（连未知设备都没有）** → 多半是 **AXP717 Type-C CC/role** 没把口子呈现为
  UFP（设备），属角色切换的硬件/驱动层（见 R1）。

## 6. 风险清单
- **R1 AXP717 Type-C 角色（最大不确定）**：musb 侧已是 peripheral，但物理口是否被 AXP717
  切到"设备/UFP"未知。若 PC 端连未知设备都不出，基本就是这里。
- **R2 Windows 驱动**：0x18d1:0x4ee7 需 WinUSB/Google USB Driver，否则"未知设备"。
- **R3 max_speed**：有资料称 adbd 仅支持 high-speed，容器/口子速率不对会"unknown device"，
  可在绑定前 `echo high-speed > /sys/class/udc/$UDC/maximum_speed` 兜底。
- **R4 授权**：`ro.adb.secure=1`，必须预置 keys（已做，权限可再对齐）。
- **R5 反向供电**：peripheral 下 `reg_usb0_vbus` 应保持关断（DTB 无 always-on），勿倒灌 PC。

## 7. 备选路线（若 USB 设备口走不通）
- **A. 先试 RNDIS/NCM 网络 gadget**：同一套 configfs 基础设施，Windows 自带 RNDIS 驱动，
  比 adb 更容易在"物理是否通"上先拿到证据；通了再谈 adb/TCP。
- **B. WiFi 调试（adb over TCP）**：需先做 WiFi（RTL8821CS，P1），比 USB 门槛高但更通用。
- **C. 退回卡内 DEBUG（已验证可用）**：adb 只是省"拔卡拷日志"，非核心；不在其上无限投入，
  并行推进 P1（音频/WiFi）与 GPU 边角 bug（HWUI `eglMakeCurrent` 崩）。
- **D. 让标准栈干活**：写一个 vendor rc，在 boot 时预建 gadget 骨架（等价于 USB Gadget HAL
  该做的事），再交由 `init.usb.configfs.rc` + adbd 绑定——更"Android 原生"，可作长期方案。

## 8. 建议（时间盒）
让 **sd139 跑一次**（一次数据能劈开 R1/R2/R4）：
- UDC 绑定成功 + PC 枚举 + `device` → 收工。
- UDC 成功但 PC 无反应 → 先切 **RNDIS gadget** 验物理层；同时评估 AXP717 CC/role。
- 仍软件 `-22` → 再修一版；**两次不过就回卡内 DEBUG 为主线**，转 P1，不让 adb 拖住整体。

## 9. 参考文献
- 主线 H700 USB OTG 补丁（dr_mode peripheral→otg、reg_usb0_vbus、PHY 属性）：
  https://lkml.iu.edu/hypermail/linux/kernel/2501.2/02847.html
- AOSP：init 在 adbd ready 前 bind f_fs 导致 `failed to start g1: -19/-22`，修法是等 ffs.ready：
  https://android.googlesource.com/platform/system/core/+/46c313b694fbeead5a7ac652d5f0fc6ff1313784%5E%21/
- 全志 SoC（T507/H616 同架构）USB Gadget configfs 结构（g1/functions/ffs.adb/UDC）：
  https://blog.csdn.net/Primary_rookie/article/details/161998394
- C3V《How to create a USB ADB Gadget》：functionfs + adbd 顺序、`max_speed=high-speed` 防
  unknown device、绑定时线缆应断开：
  https://sunplus.atlassian.net/wiki/pages/diffpagesbyversion.action?pageId=2221441029&originalVersion=8&revisedVersion=11
- MediaTek Genio EVK 上 adbd over USB gadget 实操（步骤与坑）：
  https://genio-community.mediatek.com/t/how-to-enable-adb-service-on-ubuntu-and-on-genio-evks/2936/5
- headless 预置 adb_keys（0640、1000:2000、SELinux `adb_keys_file`）：
  https://github.com/wanyoou/adbenable
- LineageOS 上的 USB 配置兜底 rc 写法（sys.usb.config / start adbd / usb_function_switch）：
  https://raw.githubusercontent.com/LineageOS/android_device_htc_msm8974-common/refs/heads/lineage-15.1/rootdir/etc/init.qcom.usb.rc

## 附：下次开机日志看点（`live-skip-suw.log`）
`b.1=[...]` / `ln abs rc=` / `ffs.ready=... after N s` / `final UDC=[...]` / `gadget tree:`；
dmesg 搜 `gadget`/`udc`/`musb` 看有无 `failed to start g1`。
