# sd171: 真实 tinyalsa Primary Audio HAL（audio.primary.rg34xxsp）

目标：让 Android 全系统通过 card 0 / device 0（48 kHz / PCM_16_BIT / 2ch）真实出声。
仍走「只换 `G:\initrd.img`，不刷 super.img」闭环。

## 关键核对（sd170 实测）

- `android.hardware.audio.service` 是 **ELF 32-bit ARM**（`/vendor/bin/hw/…`，9,264 B）。
  其配套 `android.hardware.audio@5.0-impl.so`、`android.hardware.audio.effect@5.0-impl.so`
  在 `/vendor/lib/hw` 有 32 位、在 `/vendor/lib64/hw` 有 64 位；`libtinyalsa.so` 在
  `/system/lib{,64}`。所以 primary 也要 **32 + 64 两份**，32 位那份才是服务实际 dlopen 的。
- `ro.hardware.audio.primary=rg34xxsp` → `hw_get_module_by_class("audio","primary")` 先找
  `audio.primary.rg34xxsp.so`（hardware/libhardware/hardware.c）。
- 原来缺的正是 `/vendor/lib/hw/audio.primary.*.so`、`/vendor/etc/audio_policy_configuration.xml`、
  `/vendor/etc/audio_effects.xml`（`dumpsys media.audio_flinger`: `Libraries NOT loaded:`、
  `XML effect configuration failed to load.`、listAudioPorts error -19）。
- 主 `/vendor/etc/vintf/manifest.xml` 原本就有 5.0 的 `android.hardware.audio`
  (`@5.0::IDevicesFactory/default`) 与 `android.hardware.audio.effect`
  (`@5.0::IEffectsFactory/default`) 两条 → **不动 manifest，不新建碎片**。

## 新文件

- `patches/audio-hal/audio_primary_rg34xxsp.c` — 手写的最小 legacy `audio_hw_device_t` 实现。
  `out_write()` 第一次调用 `pcm_open(0, 0, PCM_OUT|PCM_MONOTONIC, &cfg)`，
  cfg = 48000 Hz / PCM_FORMAT_S16_LE / 2ch / period_size 960 / period_count 4，
  然后每次 `pcm_write(pcm, buffer, bytes)`。没有 stub 的 usleep（那永远不出声）。
- `patches/audio-hal/Android.bp` — `cc_library_shared` name `audio.primary.rg34xxsp`,
  `vendor: true`, `relative_install_path: "hw"`, `compile_multilib: "both"`,
  `static_libs: ["libtinyalsa"]`, `header_libs: ["libhardware_headers"]`。
  产物：`/vendor/lib/hw/audio.primary.rg34xxsp.so`（18,716 B，sha256
  `bebd1eec…dc03f4`）与 `/vendor/lib64/hw/audio.primary.rg34xxsp.so`（29,664 B，sha256
  `a36488d2…66abda`）。两个都放进了 initramfs 的 `vendor-overlay/{lib,lib64}/hw/`。
- `patches/audio-hal/audio_policy_configuration.xml` — 自包含（**无 xi:include**）：
  1 个 `primary` 模块 halVersion 3.0，`primary output` mixPort + Speaker devicePort
  `AUDIO_DEVICE_OUT_SPEAKER`，`AUDIO_FORMAT_PCM_16_BIT` / `48000` / `AUDIO_CHANNEL_OUT_STEREO`，一条 mix route。
- `patches/audio-hal/audio_effects.xml` — 合法空壳 `<libraries/><effects/>`（无 soundfx 库可加载）。

## first-stage 改动（patches/patch-audio-hal.py，接在 patch-c2-tune.py 后）

- `PublishServiceRcOverrides()` 里 PublishTextFile：
  `/vendor/etc/audio_policy_configuration.xml`、`/vendor/etc/audio_effects.xml`、
  `/vendor/etc/init/90-dsh-audio-hal.rc`（on early-init setprop
  ro.hardware.audio.primary；on boot chmod 0666 四个 /dev/snd 节点 + exec
  /vendor/bin/dsh-audio-route.sh 早期 tinymix 路由）、`/vendor/bin/dsh-audio-route.sh`
  （DAC Playback Switch/Volume、Line Out、Speaker Switch 的 tinymix 序列）。
- `PublishPropDefault()` 追加 `ro.hardware.audio.primary=rg34xxsp`（+ rc 的 early-init setprop）。
- `PublishAudioHalFiles(dfd)`：CopyFromRamdisk 64 位到 `/vendor/lib64/hw/`（那里已被
  PublishVendorGraphics overlay），OverlayDir `/vendor/lib/hw` 后 CopyFromRamdisk 32 位（新目录）。
- `device/anbernic/rg34xxsp/audio_hal/{audio_primary_rg34xxsp.c,Android.bp}` 由脚本装入源码树；
  `device.mk` 的 audio PRODUCT_PACKAGES 追加 `audio.primary.rg34xxsp`。

## diag-audio-pm.log 追加（sd171）

`dumpsys media.audio_flinger | head -50`、`service list | grep -i audio`、
`ps -A | grep -i audio`、`logcat -d | grep -iE "AudioFlinger|audio_hw|IDevicesFactory" | tail -40`、
`dumpsys media.audio_policy | head -80`、并 cat 两个新增 xml / ls 两个 ABI 的 audio 库。

## 校验

- `python3 tools/verify-audio-config.py`：ET 解析 policy/effects，断言无 xi:include、Speaker 48k/16bit/stereo。
- `python3 tools/verify-vintf-audio.py /tmp/vmnt/etc/vintf`：ET 解析主 manifest，audio 5.0 两条在，
  11 个 hal 块 = 原 10 + media.omx，gralloc/composer/mapper/omx 完整，wifi 碎片完好。
- `tools/verify-patch-chain.sh /root/android/lineage` → OK: byte-for-byte, 3173 lines.
- 重编 `init.android`: 2,188,720 B, sha256 `67736b015ab75f7f2760e61a2dab5899a9d3fed3c1a21115beaf4cba759a3f8c`。
- `_repack.sh`: stage-sd138/initrd.img 20,772,984 B, sha256
  `8ab86e1615332518a57abe8604cd561938045c6bdcf8413245284c411875d14f` → 写 G:\initrd.img（原
  `c6141fae…`）后一致。
