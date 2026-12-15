# sd169 Audio HAL 调研（只查源码，未塞 initrd）

状态：为下轮上机准备。今天不动 initrd。

## 现状（sd168 的 f972859c 实测）

- `/vendor/bin/hw/android.hardware.audio.service`（9,264 B）在；`/vendor/etc/init/android.hardware.audio.service.rc` 服务 `vendor.audio-hal`
  也在（`device.mk` 早列了 `android.hardware.audio.service` / `android.hardware.audio@5.0-impl` /
  `android.hardware.audio.effect@5.0-impl` / `libtinyalsa`）。
- `/vendor/lib64/hw/android.hardware.audio@5.0-impl.so`、`android.hardware.audio.effect@5.0-impl.so` 在；
  进程也从 `live-ps.txt` 看得到 `audioserver ... android.hardware.audio.service`。
- **缺** `/vendor/lib64/hw/audio.primary.default.so` → 5.0-impl 的 `hw_get_module_by_class("audio", "primary")` 找不到
  → AudioFlinger `listAudioPorts error -19`。同时 `/vendor/etc/audio_policy_configuration.xml`、
  `/vendor/etc/audio_effects.xml` 都没有（上一轮 `ls -la /vendor/etc/*audio*` 就是空）。

## 源码树里的候选（核对过）

| 位置 | 是什么 | 能否用 |
|---|---|---|
| `hardware/libhardware/modules/audio/` | `audio.primary.default` / `audio.stub.default`：**纯 stub**，`out_write` 只是模拟睡时间，不 `pcm_open`，无 tinyalsa | ❌ 不能出声，只能借 `audio_hw_device_t` 骨架 |
| `hardware/interfaces/audio/` | 只有 HIDL 定义（2.0/4.0/5.0/6.0）；`core/all-versions/default/` 的 `android.hardware.audio@5.0-impl` 等只是 `hw_get_module_by_class` 包装器，最终仍要 `audio.primary.*.so` | ❌ 没有实现本体 |
| `device/generic/goldfish/audio/` | **现成可用的 tinyalsa HIDL 6.0 实现**：`talsa.cpp` 直接调 `pcm_open/mixer_open`，`talsa.h` 固定 `kPcmCard=0, kPcmDevice=0`，`util.cpp` 支持 48000/PCM_16_BIT/OUT_STEREO | ✅ 参考实现/候选，但要改 mixer 名与 policy |
| `external/tinyalsa/` | `libtinyalsa`（`vendor_available: true`, vndk）+ tinymix/tinyplay；已装在 `/system/lib64/libtinyalsa.so` | ✅ 库已在 |

goldfish `device/generic/goldfish/audio/Android.bp`：cc_binary `android.hardware.audio.service.ranchu`，
`relative_install_path: "hw"` → `/vendor/bin/hw/android.hardware.audio.service.ranchu`；
`vintf_fragments: ["android.hardware.audio@6.0-impl.ranchu.xml"]`（**不另发碎片，按 sd147 教训要并进主 manifest**）。

## 下一轮“让 card 0 / device 0 → 48kHz/16bit/2ch 出声”的精确 module 列表

### 路线 A（推荐：复用镜像里已有的 5.0 service；只补一个 primary）

已存在（不用重编）：`android.hardware.audio.service`、`android.hardware.audio@5.0-impl.so`、
`android.hardware.audio.effect@5.0-impl.so`、`libtinyalsa`。
只缺一个实现 `audio.primary.default` 的进程序模块（新建 `device/anbernic/rg34xxsp/audio/audio_hw.c`，
以 hardware/libhardware/modules/audio 的 `audio_hw_device_t` 骨架 + `libtinyalsa` 的 `pcm_open`）：

    audio.primary.default   →  /vendor/lib64/hw/audio.primary.default.so
    链接: libtinyalsa, liblog, libhardware_headers

### 路线 B（如果能直接搬 goldfish 6.0 全套）

`m` 目标（按 `device/generic/goldfish/audio/Android.bp` 和其 `required`）：

    android.hardware.audio.service.ranchu        → /vendor/bin/hw/android.hardware.audio.service.ranchu
    android.hardware.audio@6.0-impl              → /vendor/lib64/hw/android.hardware.audio@6.0-impl.so（DevicesFactory 构造时 dlopen）
    android.hardware.audio.effect@6.0-impl        → /vendor/lib64/hw/android.hardware.audio.effect@6.0-impl.so（entry.cpp 必须注册）
    android.hardware.soundtrigger@2.2-impl        → /vendor/lib64/hw/android.hardware.soundtrigger@2.2-impl.so（entry.cpp 也必须）
    audio.r_submix.default                        → /vendor/lib64/hw/audio.r_submix.default.so（Android.bp required）
    libtinyalsa                                   → 已在 /system/lib64，vendor_available

另外它的 shared_libs 会带上：`android.hardware.audio@6.0`、`android.hardware.audio.common@6.0`、
`android.hardware.audio.common@6.0-util`、`libaudioutils`、`libfmq`、`libprocessgroup` 等。

goldfish 的三个坑（下轮改代码前要动）：PrimaryDevice 构造里找的 mixer 名是
`Master Playback Volume / Capture Volume / Master Playback Switch / Capture Switch`（本板 tinymix 没有，且
其 helper 是 NULL 不防护的）→ 要映射到本板（DAC Playback Volume/Switch、Line Out…、Speaker Switch），
其 `policy/primary_audio_policy_configuration.xml` 采样率写的是 44100 → 要改 **48000**。

## audio_policy_configuration.xml / audio_effects.xml

- `audio_policy_configuration.xml`：`frameworks/av/services/audiopolicy/config/audio_policy_configuration_generic.xml`
  （1844 B，`<xi:include>` `primary_audio_policy_configuration.xml`、`r_submix_audio_policy_configuration.xml`、
  `audio_policy_volumes.xml`、`default_volume_tables.xml`、`surround_sound_configuration_5_0.xml`）。
  下一轮要发到 `/vendor/etc/`；要么连 include 5 个文件一起发，要么像 sd169 的 media_codecs 一样**拍平自包含**。
  最小只需一个 primary module：`<module name="primary" halVersion="3.0">`，Speaker 走
  `AUDIO_DEVICE_OUT_SPEAKER`，profile 写 `AUDIO_FORMAT_PCM_16_BIT / 48000 / AUDIO_CHANNEL_OUT_STEREO`。
- `audio_effects.xml`：`frameworks/av/media/libeffects/data/audio_effects.xml`（7359 B，v2.0 schema）。
  它列的 `libbundlewrapper.so` 等 soundfx 库没在镜像里（没有 `/system/lib64/soundfx`）→ 下轮要么
  发空的最小文件只留 `<libraries/>`/`<effects/>`，要么不发让它走默认；不能原样搬（会找不到库）。
- 到 runtime 的查找名：`/vendor/etc/audio_policy_configuration.xml`、`/vendor/etc/audio_effects.xml`。

## 要并进主 /vendor/etc/vintf/manifest.xml 的 android.hardware.audio 条目

当前主 manifest 已有 5.0 的旧条目：
`android.hardware.audio` → `@5.0::IDevicesFactory/default`；`android.hardware.audio.effect` →
`@5.0::IEffectsFactory/default`。**走 5.0 路线（路线 A）不用再加**，这两个已经够。
**若走 goldfish 6.0 路线（路线 B）**，在原来两个 `<hal>` 块里各加一条（保留 5.0 的、别另起重复 hal 块）：

    <fqname>@6.0::IDevicesFactory/default</fqname>     （android.hardware.audio 块）
    <fqname>@6.0::IEffectsFactory/default</fqname>     （android.hardware.audio.effect 块）

另 goldfish entry.cpp 还注册 `android.hardware.soundtrigger@2.2::ISoundTriggerHw`：要么补
`@2.2::ISoundTriggerHw/default` 的 manifest 条目+`android.hardware.soundtrigger@2.2-impl`，要么下轮改
entry.cpp 把这行去掉。**绝不新增 manifest 碎片文件**（sd147）。
