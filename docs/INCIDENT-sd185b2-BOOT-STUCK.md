# INCIDENT：sd185-b2 首启卡在 debug-init 屏（2026-12-18 11:48）

## 现场
- 用户插 sd185-b2 卡开机后停在 screenshot：debug-init 最后画面（`paint: black, releasing the panel to Android`），无 Android UI。
- 新 boot 记录两份：`ran-15821879.txt`（03:42:22）、`ran-4ba32aff.txt`（03:44:36）；最新 kmsg `kmsg-4ba32aff.txt` 86705 B。
- `ran-4ba32aff`: `stage 8: init.android xok=1 size=2176376 magic=7f454c46`、stage 9 execl，`tb up=21.12 pid1=init.android` → **init.android 已正常接棒并跑起来**（不是 Image/DTB/initrd 握手问题）。
- `kmsg-4ba32aff`: 03:43:25.459 起 `Fatal signal 6 (SIGABRT) ... tid 302 (main), pid 302 (main) >>> zygote <<<`，随后 03:43:55(pid800)、03:44:09(pid1217)、03:44:23(pid1525)、03:44:36(pid1834) **反复 5 次**，`init: Service 'zygote_secondary' received signal 6` → zygote 反复崩、init 重启循环。ABI=arm。
- p03（上一 boot 的 logcat）：03:41:59 `SystemServer: Entered the Android system server!` → `StartPackageManagerService` 20.8s 到 03:42:22 后日志停；此前大量
  `Dex checksum does not match for dex: /system/framework/services.jar.Expected: 2341144488, actual: 3677697450`、
  `ClassLoaderContext classpath element checksum mismatch`、`idmap2d: bad target crc: idmap version ... file system version ...`。
- 无 OOM、无 kernel panic/Oops；sd184 同镜像前次 3658 行 firststage 均无此 zygote fatal。
- `dmesg-4ba32aff` 尾部是 debug-init snapshot complete/logo，正常。

## 初判（待确认）
boot 到 Android 框架早期后失败：`system_server` 启动中途停住 → zygote（先 secondary, ABI arm）SIGABRT 循环。
最可疑：**整块 super 从旧 sd143 一代换到全新 B2 system 后，旧 /data 的 dalvik-cache / boot-image / idmap 缓存与新 system 校验不一致**（p03 的 Dex checksum / idmap crc mismatch 大量出现）。
不是 Image/DTB/initrd 链问题（init.android 正常 exec、system_server 曾进入）。

## 下一步
1. 先别动卡——保持现状（已插卡时 G 可读？只读收集）。
2. 优先回滚到 sd184 好版本：把 `F:\rg34xxsp\rg34xxsp-sd-256.img` 的 p4（sha 2ab468f4…）写回 G 的 p4 + `backup-sd184-good/initrd.img` (c91cacde…)（Image 没改）；即 C 阶段完好的 sd184。
3. 或（需用户同意动 userdata）尝试清 /data 的 dalvik-cache/boot-image 后冷启，确认是否旧 data 缓存导致。
4. 确认后，B2 根因修（可能新 system 的 bootclasspath/odex 与旧 data 的迁移逻辑）再决定是否重出 super。

## 12-18 12:22 已按用户同意清缓存并回写
- 读 p5 userdata 4,004,494,336 B -> F:\rg34xxsp\userdata_p5_work.img（备份 userdata_p5_work_before.img）。
- debugfs 通过 40 条 rm：/dalvik-cache/arm64 24 个 dex/vdex + /resource-cache 16 个 idmap；无独立 boot-image 文件。
- 整段 4,004,494,336 B 原偏移写回 PhysicalDrive3 p5，Write-VolumeCache+Eject（G gone）。等用户插卡冷启验证。

## 12-18 12:34–13:25 真根因：32-bit zygote 没有 EGL 驱动 → sd186-b2b 修复

- 12:34 用户报“还是卡在这个界面”并回传全量 DEBUG。新 boot `ran-49fd5965.txt`/`kmsg-49fd5965.txt`
  （04:25–04:30 UTC）仍 zygote SIGABRT 循环。清 dalvik-cache 后 Dex checksum 噪声已消失 → 之前那条是假线索。
- 从 p5 读 `/data/tombstones`：本轮 17 个 tombstone 全部 `ABI: 'arm'`、同一句
  `Abort message: 'couldn't find an OpenGL ES implementation, make sure you set ro.hardware.egl or ro.board.platform'`；
  栈 #04 `libEGL.so (Loader::open+852)` → #06 eglGetDisplay → #08 `ZygoteInit.preload+516` → zygote。
- 根因：B2 把外部 SwiftShader 两个 product 包 disabled、只装 64-bit Mesa 到
  `/vendor/lib64/egl`。`ro.zygote=zygote64_32` 的 zygote_secondary=app_process32 只搜
  `/vendor/lib/egl`（Loader.cpp，32-bit 路径），B2 vendor 无此目录 → LOG_ALWAYS_FATAL；
  `onrestart restart zygote` 又杀 64-bit zygote → 循环。旧 sd184 `/lib/egl` 有
  32-bit `libEGL_swiftshader.so` 1,769,052 / `libGLESv2_swiftshader.so` 11,211,276。
- 修复：device tree 新 `prebuilt/swiftshader32/`（原 sd184 两件原字节 + Android.bp
  compile_multilib:"32" vendor egl）→ device.mk 两个 PRODUCT_PACKAGES → m vendorimage 05:10
  → m superimage 01:11 → stage-sd186-b2b：super.img 1,344,285,392 B sha `3a41a9dc…`，
  super.raw 4,294,967,296 B sha `b6d5b1f4…`，initrd 同 a5222d33…。已写 p4（218.6 s），
  读回 sha 一致、block compare 全等，Write-VolumeCache → Eject → G gone。等用户插卡冷启。
  详见 `docs/BATCH2B-FIX-REPORT.md`。

## 12-18 13:42–14:06 第二轮：FEATURE_WIFI 丢失 → sd187-b2c

- sd186-b2b 上机（`ran-27c4cd72`）：32-bit EGL 修好了（无 zygote SIGABRT / 无 EGL abort），
  但 system_server 反复在 boot phase 550 死: after27 logcat
  `SystemServiceRegistry: No service published for: wifi` → `Manager wrapper not available: wifi`
  → `RuntimeException: Failed to boot service ...ProfileManagerService ... phase 550` →
  `NullPointerException ... WifiManager.getConnectionInfo() ... ProfileTriggerHelper.getActiveSSID(:192)`。
  日志无 `SystemServerTiming: StartWifi` → hasSystemFeature(FEATURE_WIFI)=false。
- 根因：B1 的 `permissions/android.hardware.wifi.xml` 抄的是 sd79 中间态（无 feature 的注释）；
  sd184 靠 first-stage 的 sd80 修正 `kWifiFeatureXml` + PublishTextFile 覆盖才为 true。
  B2 `patch-b2-clean.py` 删掉该 PublishTextFile 与常量 → 陈旧 device-tree 文件生效 → 无 WifiService。
- 修复：`device/.../permissions/android.hardware.wifi.xml` 改回 sd80 内容（feature wifi +
  wifi.direct）。m systemimage 01:00 → m superimage 00:40 → stage-sd187-b2c：
  super.img 1,344,285,392 B sha `7af5d668…`、super.raw sha `4c960aec…`、initrd 同。
  已写 p4（218.2 s）、读回一致、block compare 全等，Write-VolumeCache → Eject → G gone。
  详见 `docs/BATCH2C-FIX-REPORT.md`。

## 14:44 上机回执：sd187-b2c 成功，事故关闭

- 新 boot `ran-c80c634e.txt` / `kmsg-c80c634e.txt`。`kmsg:936` `SurfaceFlinger: Boot is finished (89542 ms)`
  → `init: processing action (sys.boot_completed=1)` → 06:21:45 Setting power mode 0 = POWER_MODE_OFF（60s 自动息屏，非屏亮）。
- 全篇无 Fatal signal、无 zygote 死亡、无 system_server 崩溃（received signal 仅 idmap2d 正常 stop）。
  **sd187-b2c 验收通过，sd185-b2 卡死事故闭环。**

