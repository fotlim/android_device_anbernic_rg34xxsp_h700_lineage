# sd174: 过 memfd_create 后死在 ftruncate64；audiofx 因空 audio_effects 崩

上机 boot `ba216afd`（sd173 卡）。**sd173 的两个目标都兑现了：**

- `blocked syscall: memfd_create` 0 条（sd172 4 条）。`live-preload.txt`：
  `apex mediaextractor.policy: 50 lines, 0 memfd_create, 2 includes`、
  `vendor mediaextractor.policy: 1 lines, 1 memfd_create`。
- **真的出声**：`live-audio-late.txt`（03:31:32 dump，用户 03:29:57 开 Eleven、
  03:30:01.160 `audio_hw_rg34xxsp: pcm_open(0,0,PCM_OUT) ok`）：
  `Total writes: 947`、`Frames written: 909120`（18.94 s @48k）、
  `Hal stream dump: rg34xxsp out: ... frames=909120`、
  Signal power history 有 -55.5 ~ -15.7 dB 的采样。
  无 `write blocked`、无 ANR、无 rescaleStep。

## 新发现 1：memfd_create 之后，mediaextractor 被 ftruncate64 杀

`live-logcat-after.txt` 03:28:30.254（PID 452 mediaextractor，SIGABRT）：
backtrace #04 `libc.so (ftruncate64+4)` → #05 `libcutils.so (ashmem_create_region+160)` →
#06 `MemoryHeapBase` → #08 `RemoteDataSource` → #10 `MediaExtractorService::makeIDataSource`。

根因：`libcutils/ashmem-dev.cpp` 的 memfd 路径 `__has_memfd_support()` 过了之后，
`memfd_create_region()` 在 `ftruncate(fd,size)` 处被媒体提取器的原 policy 挡住
（base/base includes 都没有 ftruncate64）。所以 sd173 的 vendor 附加 policy 还要加：
`ftruncate64: 1`（以及 `ftruncate: 1`、`fcntl: 1`；fcntl 本来在 minijail 的
log-syscalls 自动放行表里，顺手写上）。这就是下一步的全部 syscall 缺口。
（该 crash 只发生 1 次 03:28:30，之后 media.extractor 新 pid 1482 在跑；没有反复重启。）

## 新发现 2：AudioFxService 因 audio_effects.xml 是空壳而崩

03:30:06.253（Eleven 刚放完、退出时）`AudioFlinger: getEffectDescriptor(): Effect not found
by type.` → `createEffect() error -2` → `AudioEffect: set(): ... 0bed4300-... /
ec7178ec-...` → `AudioFxService: Failed to initialize defaults!` → `FATAL EXCEPTION: main,
Process: org.lineageos.audiofx` → `am_crash` (NullPointerException, AudioFxService.java:172)。

根因：sd171 的 `patches/audio-hal/audio_effects.xml` 是空 `<libraries/><effects/>`（当时以为没
soundfx 库）。实际 `/vendor/lib/soundfx`、`/vendor/lib64/soundfx` 有 7 个库（libbundlewrapper、
reverb、visualizer、downmix、ldnhncr、dynproc 等）。把 AOSP
`frameworks/av/media/libeffects/data/audio_effects.xml`（7,359 B，6 library / 12 effect，
含 equalizer/bassboost）原样换上即可让 Equalizer 创建成功，消掉 audiofx 崩溃。

## 改动

- `patches/patch-public-libs-filter.py`：vendor 附加 policy 由一行变四行
  `memfd_create: 1` + `ftruncate64: 1` + `ftruncate: 1` + `fcntl: 1`。
- `patches/audio-hal/audio_effects.xml`：195 B 空壳 → 7,359 B AOSP 全量（sha256
  ff84ec7b…13f4）。
- `patches/patch-live-snapshot.py`：多拷 `live-vendor-mediaextractor.policy`，
  `live-preload` vendor 行补 ftruncate64/ftruncate/fcntl 计数。
- `tools/verify-audio-config.py`：断言 6 library / 12 effect、有 bundle 与 equalizer。

## 构建

- `verify-patch-chain.sh`: OK byte-for-byte, 3593 lines（sd173 3459）。
- `init.android`: 2,213,424 B, sha256
  `a441c8b3b75f1a848515f786bbfa8af3413b8e0d253ac3eb9345f90cc8de8d2f`
  （sd173 2,205,288 B `0a0fa4ee…`）。
- `_repack.sh`: stage-sd138/initrd.img 20,779,376 B, sha256
  `b2348aa5c615e85342b77de2fd052c7090adc6f28294baa239dfeb0135f5b377`
  → G:\initrd.img 一致，已 eject。
