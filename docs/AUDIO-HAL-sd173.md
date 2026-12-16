# sd173: mediaextractor 的 memfd_create 仍被拦 —— /system 那份 policy 它根本不读

上机 boot `c3d7c778`（sd172 卡）。

## sd172 的验收结果

- **音量条已经可以滑动**：`rescaleStep : index range should not be zero` 0 条；
  `live-logcat-late.txt` 有 `volume_changed: [...com.android.settings]` 35 条
  （02:51:20–02:51:44，level 1–7 来回变），说明 AudioService 的 index range 已非 0，滑块真的能动。
- Audio HAL 正常加载：`dumpsys media.audio_flinger` 的 Output thread 有
  `Hal stream dump: rg34xxsp out: rate=48000 channels=00000003 format=1 frames=0`；
  4 次 `audio_hw_rg34xxsp: pcm_open(0,0,PCM_OUT) ok: 48000 Hz 2 ch, period 960 x 4`
  （02:51:22.704 / 30.199 / 35.118 / 51.684）。
- `AudioFlinger: write blocked for 883 msecs` / `838 msecs` 不是新 bug：来自
  `sun4i_codec_spk_event()` 的 `msleep(700)` + `SUN4I_CODEC_PA_SETTLE_MS 100`（首次打开 Speaker
  DAPM 路径的固定延迟，`sun4i-codec.c`），随后 throttle end 就正常了。
- `createTrack_l(): mismatch ... flags (00000004) vs output flags (00000002)` = FAST 请求落到
  primary 输出，非致命；`APM::AudioPolicyEngine: getDevicesForStrategy() unknown strategy: -1`
  ×172（02:51:23 起，volume_changed 同款时段）= 已知 log 噪音，留待以后查。

## 仍被拦：memfd_create（根因是读错了 policy 文件）

`live-logcat-late.txt` / `live-logcat-after.txt`：

- `libminijail[2703]: blocked syscall: memfd_create`（02:51:17.554）
- 2714 @ 02:51:22.207、2731 @ 02:51:27.523、2740 @ 02:51:32.191：每 ~5 s 一轮 mediaextractor SIGABRT
  （tombstone 栈 #05 `__has_memfd_support()` → #06 `ashmem_create_region()`，同 sd171）。
- `live-preload.txt` 里 `mediaextractor.policy: 49 lines, 1 memfd_create`：说明 sd172 给
  `/system/etc/seccomp_policy/mediaextractor.policy` 加的 `memfd_create: 1` 确实在，但**它不读这份**。

根因（`frameworks/av/services/mediaextractor/main_extractorservice.cpp:40-42`）：

- `kSystemSeccompPolicyPath = /apex/com.android.media/etc/seccomp_policy/mediaextractor.policy`
  （只读 APEX 里的真 base：50 行，2 个 `@include`，0 个 `memfd_create`）
- `kVendorSeccompPolicyPath = /vendor/etc/seccomp_policy/mediaextractor.policy` 是「附加策略」。
  `SetUpMinijail()` → `SetUpMinijailList()` → `WritePolicyToPipe()` 会把附加文件内容拼到 base 后面。
- sd172 的 `fix_policies` 只遍历了 `/system/etc/seccomp_policy/*.policy`，这份从来没人看。

## sd173 修法

`patches/patch-public-libs-filter.py` 的 `FIX_SH` 开头（`echo start > $LOG` 之后）加：

    mkdir -p /vendor/etc/seccomp_policy
    chmod 0755 /vendor/etc/seccomp_policy
    echo 'memfd_create: 1' > /vendor/etc/seccomp_policy/mediaextractor.policy
    chmod 0644 /vendor/etc/seccomp_policy/mediaextractor.policy

这是 `kVendorSeccompPolicyPath`，`SetUpMinijail` 把它追加到 APEX base 原文之后；无需改只读 APEX。
目录还要 `chmod 0755`（init service 的 umask 是 077，不 chmod 目录是 0700 root，mediaextractor 的 media 用户读不到）。
`fix.log` 首行加 `vendor mediaextractor.policy: N bytes` 确认写出。

## 下轮诊断补充（patch-live-snapshot.py）

- 多拷 `live-apex-mediaextractor.policy`（APEX 真 base）和 live-preload 里的
  `apex ... lines / memfd_create / includes`、`vendor ... lines / memfd_create` 两行。
- 在 `live-logcat-after.txt` 之后新增 `live-audio-late.txt`：`dumpsys media.audio_flinger | head -80`、
  `dumpsys media.audio_policy | head -200`、`dumpsys audio | grep -iE 'volume|stream' | head -80`、
  `/proc/asound/card0/pcm0p/sub0/{status,hw_params}`、tinymix、regulator（late）。
  原 diag-audio-pm 的 survey 在 ~45 s（用户操作前），`Frames written: 0` 永远看不到播放后的状态。

## 构建

- `verify-patch-chain.sh`: OK byte-for-byte, 3459 lines（sd172 时 3423）。
- 重编 `init.android`: 2,205,288 B, sha256 `0a0fa4ee130d86c51e908645b670a1cda6ff72487912224e6b6ea5e910b24d1b`
  （sd172: 2,201,064 B `52da52d0…`）。`strings` 里有 5 处 `vendor/etc/seccomp_policy/mediaextractor.policy`。
- `_repack.sh`: stage-sd138/initrd.img 20,777,670 B, sha256
  `59a5bff5239a49845cafe18ced0c5cd86d139864867b7c5c1837ca5f8a0080da` → 写 G:\initrd.img
  （原 `b9339618…`）一致后已 eject。
