# sd170 补交：最小 tinyalsa Audio HAL 接入方案（只查，未打包）

## 结论：走 5.0 栈，只补一个 `audio.primary.default` 模块

镜像里 5.0 这一套都已经在（`device.mk:189-192` 的 PRODUCT_PACKAGES 早列了）：

| 现有文件 / 进程 | 值 |
|---|---|
| `/vendor/bin/hw/android.hardware.audio.service` | 9,264 B，`vendor.audio-hal`（rc：`/vendor/etc/init/android.hardware.audio.service.rc`）|
| `/vendor/lib64/hw/android.hardware.audio@5.0-impl.so` | 207,416 B |
| `/vendor/lib64/hw/android.hardware.audio.effect@5.0-impl.so` | 293,080 B |
| `/system/lib64/libtinyalsa.so` | 33,056 B（还有 32 位 `/system/lib/libtinyalsa.so`）|
| `live-ps.txt`：`audioserver ... android.hardware.audio.service` | 进程在跑；logcat 有 `Registered android.hardware.audio@5.0::IDevicesFactory/default` |

缺的三样（这就是 `AudioSystem::listAudioPorts error -19` 的原因）：

1. **`/vendor/lib64/hw/audio.primary.default.so` 不存在** → `android.hardware.audio@5.0-impl.so` 的
   `DevicesFactory::loadAudioInterface()` → `hw_get_module_by_class("audio", "primary")` 找不到；
2. **`/vendor/etc/audio_policy_configuration.xml` 不存在**；
3. `/vendor/etc/audio_effects.xml` 不存在（`dumpsys media.audio_flinger` 已打 `Effect configuration loading skipped.`）。

## 需编译的 module 名称与产物路径（下轮）

| 模块（`m` 目标） | 类型 | 产物路径 |
|---|---|---|
| **`audio.primary.default`**（新写，唯一必编） | `cc_library_shared`, `vendor: true`, `relative_install_path: "hw"` | `/vendor/lib64/hw/audio.primary.default.so` |
| ~~`android.hardware.audio.service`~~ | 已在镜像（generic HIDL 5.0 service） | `/vendor/bin/hw/android.hardware.audio.service` |
| ~~`android.hardware.audio@5.0-impl`~~ | 已在镜像（`hw_get_module` 包装，dlopen `audio.primary.default.so`） | `/vendor/lib64/hw/android.hardware.audio@5.0-impl.so` |
| ~~`android.hardware.audio.effect@5.0-impl`~~ | 已在镜像 | `/vendor/lib64/hw/android.hardware.audio.effect@5.0-impl.so` |
| ~~`libtinyalsa`~~ | 已在镜像 | `/system/lib64/libtinyalsa.so` |

`audio.primary.default` 的实现：以 `hardware/libhardware/modules/audio/audio_hw.c` 的 `audio_hw_device_t`
骨架为壳（它是**纯 stub**，`out_write` 只模拟时间、不能出声），把读写换成 `external/tinyalsa`
的 `pcm_open(card=0, device=0, PCM_OUT)` + `pcm_write`（48,000 Hz / PCM_16_BIT / 2ch）。
`device/generic/goldfish/audio/` 的 `talsa.cpp` 是唯一现成 tinyalsa 代码可抄（`kPcmCard=0, kPcmDevice=0`，
`util.cpp` 已列 48000/PCM_16_BIT/OUT_STEREO；其 mixer 名和 44100 的 policy 不能照抄，见上一份）。
tinymix 的 mixer 初始化继续保留（DAC Playback Switch/Volume、Line Out、Speaker Switch 等）。

## 最小自包含 `audio_policy_configuration.xml`

放到 **`/vendor/etc/audio_policy_configuration.xml`**（AudioPolicyManager 默认找这个名字），必须
**不用 `<xi:include>`**（镜像里没有 `primary_audio_policy_configuration.xml`、`audio_policy_volumes.xml`
等被引文件），一个文件全带齐，最小内容：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<audioPolicyConfiguration version="1.0" xmlns:xi="http://www.w3.org/2001/XInclude">
    <globalConfiguration speaker_drc_enabled="false"/>
    <modules>
        <module name="primary" halVersion="3.0">
            <attachedDevices>
                <item>Speaker</item>
            </attachedDevices>
            <defaultOutputDevice>Speaker</defaultOutputDevice>
            <mixPorts>
                <mixPort name="primary output" role="source" flags="AUDIO_OUTPUT_FLAG_PRIMARY">
                    <profile name="" format="AUDIO_FORMAT_PCM_16_BIT"
                             samplingRates="48000" channelMasks="AUDIO_CHANNEL_OUT_STEREO"/>
                </mixPort>
            </mixPorts>
            <devicePorts>
                <devicePort tagName="Speaker" type="AUDIO_DEVICE_OUT_SPEAKER" role="sink">
                    <profile name="" format="AUDIO_FORMAT_PCM_16_BIT"
                             samplingRates="48000" channelMasks="AUDIO_CHANNEL_OUT_STEREO"/>
                </devicePort>
            </devicePorts>
            <routes>
                <route type="mix" sink="Speaker" sources="primary output"/>
            </routes>
        </module>
    </modules>
</audioPolicyConfiguration>
```

来源：`frameworks/av/services/audiopolicy/config/primary_audio_policy_configuration.xml` 的写法
（原文件 samplingRates 是 44100，已改 48000；generic 的 `audio_policy_configuration_generic.xml`
有 5 个 xi:include——不能用）。`/vendor/etc/audio_effects.xml`：源码在
`frameworks/av/media/libeffects/data/audio_effects.xml`（7359 B），它列的
`libbundlewrapper.so` 等 soundfx 库镜像里没有 → 下轮要么发最小空壳，要么先不发（不影响出声）。
若走全量 goldfish 6.0 路线，才需 `android.hardware.audio.service.ranchu`、`android.hardware.audio@6.0-impl`、
`android.hardware.audio.effect@6.0-impl`、`android.hardware.soundtrigger@2.2-impl`、`audio.r_submix.default`。

## 需合并进主 `/vendor/etc/vintf/manifest.xml` 的 android.hardware.audio 条目

当前主 manifest 已有（**走上面的 5.0 路线就够，不用动**）：

```xml
    <hal format="hidl">
        <name>android.hardware.audio</name>
        <transport>hwbinder</transport>
        <fqname>@5.0::IDevicesFactory/default</fqname>
    </hal>
    <hal format="hidl">
        <name>android.hardware.audio.effect</name>
        <transport>hwbinder</transport>
        <fqname>@5.0::IEffectsFactory/default</fqname>
    </hal>
```

只有走 goldfish 6.0 路线才需在原来两个 `<hal>` 块里各追加一条（**不得另起碎片**）：
`<fqname>@6.0::IDevicesFactory/default</fqname>`、`<fqname>@6.0::IEffectsFactory/default</fqname>`；
其 entry.cpp 还注册 `android.hardware.soundtrigger@2.2::ISoundTriggerHw`，要么补
`@2.2::ISoundTriggerHw/default` 条目 + `android.hardware.soundtrigger@2.2-impl`，要么改掉那行。
**严禁独立 manifest 碎片（sd147 黑屏教训）。**
