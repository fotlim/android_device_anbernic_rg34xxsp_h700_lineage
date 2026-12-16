# sd177: 音频收尾（实体音量键 + 默认铃声 + PI3 耳机插拔）

sd176（boot ba24ec10）音频主线验收通过后的 A 阶段第一包；仍只改 G:\initrd.img，不动内核/super。

## 本地证据（先查，不猜）

### 实体音量键

- `G:\DEBUG\live-input-devices.txt:22-29`：`N: Name="gpio-keys-volume"`、
  `H: Handlers=kbd event2`、`B: EV=100003`、`B: KEY=c000000000000 0`（bits 114/115）。
- `dmesg-ba24ec10.txt:1205`：`input: gpio-keys-volume as /devices/platform/gpio-keys-volume/input/input2`。
- 内核 DTS（sun50i-h700-anbernic-rg35xx-sp.dts:2077-2097）：`button-vol-up` = PE1、`linux,code=0x73`
  (=115 KEY_VOLUMEUP)，`button-vol-down` = PE2、`linux,code=0x72` (=114 KEY_VOLUMEDOWN)。
  `/sys/kernel/debug/gpio` 的 gpio-129 `Key Volume Up` / gpio-130 `Key Volume Down` 对得上。
- `live-dumpsys-input.txt:225`（Device 2: gpio-keys-volume）与 `:93`（`KeyLayoutFile:
  /system/usr/keylayout/Generic.kl`）→ **没有设备专属 `.kl`**；Generic.kl 的 135-137 行已有
  `key 114 VOLUME_DOWN` / `key 115 VOLUME_UP`，但只是兜底。现行
  `Vendor_484b_Product_14df.kl` 是 H700 Gamepad 的（另一设备），不负责音量键。

### 默认铃声

- 挂载 current 镜像：`/product/media/audio/ringtones` **真实存在，100 个文件**；
  `Ring_Synth_04.ogg` 存在，43,965 B，`Ogg data, Vorbis audio, stereo, 44100 Hz`。
  `/system/media/audio/ringtones` **不存在**（/system/media 只有 bootanimation.zip）。
- `live-allprops.txt:363/366`：有 `ro.config.alarm_alert=Hassium.ogg`、
  `ro.config.notification_sound=Argon.ogg`，**没有 `ro.config.ringtone`**。
  源头：vendor/lineage/config/common_mobile.mk 只设 notification/alarm，
  ro.config.ringtone 在 telephony.mk（本 wifi-only 产品不 inherit）。
- `live-logcat.txt:674` 等：`MediaPlayerService: Couldn't open fd for content://settings/system/ringtone` →
  `RingtoneManager.ensureDefaultRingtones()` 用 `SystemProperties.get("ro.config.ringtone")` 查
  MediaStore，空串 → DISPLAY_NAME="" → 找不到 → `ringtone_set` 从未置 1。

### 耳机插拔

- `live-input-devices.txt:12-19`：`N: Name="H616 Audio Codec Headphone Jack"`，
  `/devices/platform/soc/5096000.codec/sound/card0/input1`，`H: Handlers=event1`，
  `B: EV=21`（EV_SYN|EV_SW），`B: SW=4`（bit2 = SW_HEADPHONE_INSERT）。
  `dmesg-ba24ec10.txt:1060` 的 input 注册行同；`live-dumpsys-input.txt:116` Device 6、`:126 SwitchValues: 0`。
- `diag-audio-pm.log:81-85`：`gpio-257 amux-a`、`gpio-258 amux-b`、`gpio-259 hp-det in lo IRQ`、
  `gpio-261 allwinner,pa out hi`。DTS 里 amux-a/b（<&pio 8 1>/<&pio 8 2>）属
  `rocknix-singleadc-joypad` 的 ADC 按键 mux，**与音频无关**；hp-det 是 `<&pio 8 3 GPIO_ACTIVE_HIGH>`，
  pa 是 `<&pio 8 5 GPIO_ACTIVE_HIGH>`。`allwinner,audio-routing = "Speaker", "LINEOUT",
  "Headphone", "LINEOUT"` → Speaker/Headphone 共用 LINEOUT，耳机侧无独立 amp 开关。
- `diag-audio-pm.log:145-147`：`tinymix -D 0 "Headphone Jack" 0` → `Error: invalid value rc=22` →
  该 BOOL 是只读 jack 状态，不是路由开关。有效可写开关是 `Speaker Switch`（当前 On；
  speaker 的 DAPM pin switch，同时触发 sun4i_codec_spk_event 的 PA GPIO）。
- `aapt2 dump resources .../framework-res.apk`：`config_useDevInputEventForAudioJack` 当前
  **false** → WiredAccessoryManager 的 `mUseDevInputEventForAudioJack` 为 false，不会读 evdev 的
  SW_HEADPHONE_INSERT（只会看 h2w uevent）。必须把它设为 true 才能走标准
  WiredAccessoryManager → AudioService → AudioPolicyManager → audio HAL 路由。

## 修（sd177）

- 音量键：在 first-stage 加 `kGpioKeysVolumeKl` 常量并 `PublishTextFile` 到
  `/vendor/usr/keylayout/gpio-keys-volume.kl`：`key 114 VOLUME_DOWN` / `key 115 VOLUME_UP`。
- 默认铃声：`patch-audio-hal.py` 的 `PublishPropDefault` 追加
  `ro.config.ringtone=Ring_Synth_04.ogg`（`RingtoneManager.ensureDefaultRingtones()` 自动
  查到并设 Settings.System.RINGTONE → `ringtone_set=1`）。
- 耳机：`device/.../overlay/.../config.xml` 加 `config_useDevInputEventForAudioJack=true` → 重编
  framework-res.apk（7,128,804 B；旧 5790e211… → 新 625a0dcb…）并在 first-stage overlay
  `/system/framework/framework-res.apk`；`audio_policy_configuration.xml` 加 `Headphone`
  devicePort（type＝AUDIO_DEVICE_OUT_WIRED_HEADPHONE）+ `route mix Headphone←primary output`；
  `audio_primary_rg34xxsp.c` 的 `out_set_parameters` / `adev_set_parameters` 解析 `routing=`
  （AudioFlinger 因 API v2.0 无 audio patch，用 stream->setParameters），`out_set_device` 同路，
  切换 `Speaker Switch` 0（插入）/1（拔出）；`adev_get_supported_devices` 加 wired 两种。
- 捎带待办：`patch-live-snapshot.py` 晚段 `sed -n '1,80p' ...dsh-af-late.txt` 后增加
  `grep -E 'Frames written|Total writes|Hal stream dump' /metadata/dsh/dsh-af-late.txt`；
  另加 `headphone switch state (sd177)`：input1 的 name/capabilities/sw、gpio-257/258/259/261、
  dumpsys input 的 H616/SwitchValues、dumpsys audio 的 connected/wired/headphone。
- 新脚本 `patches/patch-sd177-audio-finish.py`（接在 patch-audio-hal.py 后）；`patches/apply.sh` 登记。

## 构建

- `verify-patch-chain.sh`: OK byte-for-byte, 3632 lines（sd176 3599）。
- `init.android`: 2,213,520 B, sha256
  `6c5b3933bb7a098b297911ec4547b4a9b5bb7add19194bb839b44aed8c255103`
  （sd176 2,213,416 `d504ce…`）。
- `_repack.sh`: stage-sd138/initrd.img 25,816,742 B, sha256
  `0256b90a2b70d9aa57485e2f7094fbfd003d0c3a9f61f364fca41764452379f1`
  （sd176 20,779,356 `1dc985…`；+5,037,386 主要是 7.1 MB framework-res）。
- audio HAL：32-bit `77dc9161…` 24,276 B、64-bit `44b2fc57…` 42,288 B。
- `G:\initrd.img` 已覆盖（同 25,816,742 B / 同 sha），Get-FileHash 一致，已 eject。

## 上机验收（boot f4bcbcbe，sd177 卡）

- `ran-f4bcbcbe.txt:46`：`stage 8: init.android xok=1 size=2213520` → 确实是 sd177。
- **音量键 PASS**：`live-dumpsys-input.txt:415-420` RecentQueue 有 deviceId=2 的 KeyEvent
  `keyCode=24 scanCode=115`（VOLUME_UP）与 `keyCode=25 scanCode=114`（VOLUME_DOWN）各 DOWN/UP；
  `live-audio-late.txt:346-353` AudioService 收到 8 条 `adjustSuggestedStreamVolume(... from android/android uid:1000)`
  （09:01:10–09:01:21，ADJUST_RAISE/LOWER 都有）→ 映射与调音量路径生效。
- **默认铃声 PASS**：`live-allprops.txt:366` `[ro.config.ringtone]: [Ring_Synth_04.ogg]`；
  `Couldn't open fd for content://settings/system/ringtone` 0 条（sd176 为多条）；
  `Ringtone: Successfully created local player` 8 次、`AudioTrack: stop ... 21789 frames delivered`，试听有真实输出。
- **耳机插拔 PASS**：`live-logcat` 4 次 `setWiredDeviceConnectionState(type:8...)` 与 HAL `route: headphone=`
  一一对应：09:01:59.680 AVAILABLE→09:02:01.115 `headphone=1 Speaker Switch=0`；09:02:35.068 UNAVAILABLE→
  09:02:35.093 `headphone=0 Speaker Switch=1`；09:02:36.227 AVAILABLE→09:02:39.109 `headphone=1...`；
  09:03:25.710 UNAVAILABLE→09:03:26.545 `headphone=0...`。`WiredAccessoryManager`/`WiredHeadsetManager` 正常。
  `live-audio-late.txt:384-410` 的 sd177 状态块也有 `capabilities/sw=4`、gpio-257/258/259/261、SwitchValues、
  setWiredDeviceConnectionState 历史。
- **捎带 TODO 生效**：`live-audio-late.txt:82-84` 打出 `Total writes: 4249`、`Frames written: 4079040`（84.98 s @48k）、
  `Hal stream dump:`。`AudioFlinger server died` / `signal 13` / `blocked syscall` = 0。
- **非阻塞观察**：09:01:15 有 1 次 `ANR in com.android.settings`（Reason: Input dispatching timed out ...
  does not have a focused window）。`live-anr.txt:188-222` main 线程是 idle MessageQueue，ANR 在第一个 volume key
  事件 09:01:10 之前 09:01:06 已触发（Settings 09:01:01 START 后冷启动慢），之后 Settings 正常操作
  → 判为冷启动毛刺，不计入 A 阶段验收，不建议改代码。
