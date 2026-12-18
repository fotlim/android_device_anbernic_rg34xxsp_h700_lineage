# B 阶段 Batch 2 补丁二（sd187-b2c）— 恢复 FEATURE_WIFI 声明

- 日期：2026-12-18 13:42–14:06
- 前置：sd186-b2b（super 3a41a9dc…）修掉 32-bit zygote EGL 缺失后可过 zygote 阶段；
  新 boot ran-27c4cd72 又卡死：system_server 在 boot phase 550 崩。
- 状态：**修复已编包并写卡（G 已 Eject），等用户插卡冷启。**

## 1. 现象与根因

- `ran-27c4cd72.txt` / `kmsg-27c4cd72.txt`（05:34–05:38 UTC）：本轮无 zygote SIGABRT、
  无 EGL 报错；上轮修复生效。但 system_server 反复死亡，kmsg 只有大量
  `init: Service 'zygote' (pid N) received signal 9`。
- after27 logcat（/data/local/tmp/dsh-android.log*，已 dump F:\rg34xxsp\after27-*）：
  ```
  05:35:10.361 SystemServiceRegistry: No service published for: wifi
  05:35:10.364 SystemServiceRegistry: Manager wrapper not available: wifi
  05:35:11.411 RuntimeException: Failed to boot service
        org.lineageos.platform.internal.ProfileManagerService:
        onBootPhase threw an exception during phase 550
      Caused by: NullPointerException: ... WifiManager.getConnectionInfo() on a null object reference
        at org.lineageos.platform.internal.ProfileTriggerHelper.getActiveSSID(:192)
        at ...ProfileManagerService.initialize(:303) -> onBootPhase(:289)
  ```
  同时全日志无 `SystemServerTiming: StartWifi` → SystemServer 的
  `if (mPackageManager.hasSystemFeature(FEATURE_WIFI)) startService(WifiService)` 没进。
- 根因：`device/anbernic/rg34xxsp/permissions/android.hardware.wifi.xml` 是 B1 从 **sd79
  的中间态** 抄的（内容只有 `<!-- sd79: intentionally declares no feature -->`，无 feature）。
  sd184 时 first-stage 里还留有 sd80 修正版 `kWifiFeatureXml`（含两条 feature）并
  `PublishTextFile` 覆盖它 → 所以 feature=true，一切正常。B2 的 `patch-b2-clean.py`
  把 `PublishTextFile(...android.hardware.wifi.xml)` 和 `kWifiFeatureXml` 常量都删了
  （STATIC_CONSTS 有它）→ 陈旧无 feature 的 device-tree 文件成为唯一来源 →
  hasSystemFeature false → 不启 WifiService → getSystemService(WIFI_SERVICE)=null →
  Lineage ProfileManagerService phase 550 NPE → system_server 死循环。

## 2. 修复

- `device/anbernic/rg34xxsp/permissions/android.hardware.wifi.xml` 改为 sd80 的完整内容：
  ```xml
  <?xml version="1.0" encoding="utf-8"?>
  <permissions>
      <feature name="android.hardware.wifi" />
      <feature name="android.hardware.wifi.direct" />
  </permissions>
  ```
- 不改 Java 的 patch-lineage-wifi-npe（sd79 老路）；按 sd80 之后的正常状态恢复 FEATURE_WIFI
  声明即可（sd150 真 WiFi 已通，WifiService 可正常起）。
- 构建：`m -j8 systemimage` 01:00 成功 → `m -j8 superimage` 00:40 成功。
  新 super system 分区：`/system/etc/permissions/android.hardware.wifi.xml` 已含两条 feature。

## 3. 新产物 / 写卡

| 文件 | 大小 | sha256 |
|---|---:|---|
| `F:\rg34xxsp\stage-sd187-b2c\super.img` | 1,344,285,392 B | `7af5d66890f76a24c6cf5a77dc514fd47fa8019a97d07cc57c963907c26071b5` |
| `F:\rg34xxsp\stage-sd187-b2c\super.raw.img` | 4,294,967,296 B | `4c960aec1237ac13c9edccec754da5ed7ced9fecb6b063c2ffaa6a5eff09c63a` |
| `F:\rg34xxsp\stage-sd187-b2c\initrd.img` | 1,937,826 B | `a5222d33507789048858a05700fc87b3b3532e9ae3c09cb9fd442af9f9366215`（未改） |

- 写前：`_b2c_writeprecheck.txt` — GPT EFI PART；p4 name=super firstSector=567296
  lastSector=8955903 sectors=8388608 startBytes=290455552 sizeBytes=4294967296；
  P4_CHECKS True / PRECHECK_PASS=True；P5 仍 8955904/+7821278。
- 写：`_b2c_write_p4.ps1` @290,455,552 写 4,294,967,296 B，218.2 s；先 Write-VolumeCache
  再读回 `4c960aec…` MATCH=True、block compare 全等（`_b2c_p4_verify.txt`）。
- Write-VolumeCache → Eject → G gone。等用户插卡冷启。

---

## 4. 14:44 上机回执：sd187-b2c 成功

- 新 boot `ran-c80c634e.txt` / `kmsg-c80c634e.txt`（06:18–06:21 UTC）。
- `kmsg-c80c634e.txt:936`：`12-18 06:20:45.121 319 961 I SurfaceFlinger: Boot is finished (89542 ms)`；
  紧接着 `init: processing action (sys.boot_completed=1)`；06:21:45 `SurfaceFlinger: Setting power mode 0`
  —— **更正：power mode 0 = PowerManager.POWER_MODE_OFF，是 boot 后 60 秒 screen_off_timeout 到点自动息屏（不是屏亮）**。
- 全篇无 `Fatal signal`、无 `zygote` 死亡、无 system_server 崩溃；`received signal` 仅 3 条
  都是 `idmap2d` 正常 stop（signal 9）。`wpa_supplicant` 正常 start。
- **sd187-b2c 验收通过：Android 已 boot_completed。**

