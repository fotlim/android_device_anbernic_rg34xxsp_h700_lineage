# sd175: dumpsys audio_flinger | head 把 audio HAL 弄死（audio_effects 全量后）

上机 boot `83fdffc9`（sd174 卡）。

## sd174 的验收

- `live-vendor-mediaextractor.policy`（53 B）：`memfd_create: 1`、`ftruncate64: 1`、`ftruncate: 1`、`fcntl: 1` 都在；
  `live-preload.txt` 的 vendor 行：4 lines, 1 memfd_create, 1 ftruncate64, 1 ftruncate, 1 fcntl。
- 本 boot 无 blocked syscall、无 mediaextractor 崩溃；`audio_effects.xml` 7,359 B 生效，
  `diag-audio-pm.log` 的 `Libraries loaded` 有 dynamics_processing / loudness_enhancer / downmix /
  visualizer / reverb 等 6 个库；无 AudioFxService FATAL（sd174 的 audiofx 崩解了）。
- 07:20:09–07:20:23 有大量 `APM::AudioPolicyEngine: getDevicesForStrategy() unknown strategy: -1`
  与 07:20:22.792 `createTrack_l ... usage:13` → 用户又在拖音量条。

## 新问题：07:20:33.685 audioserver 被重启（HAL 收 SIGPIPE）

- logcat：07:20:33.647 `HalHidl: Stream 0x... dump: Status(EX_TRANSACTION_FAILED): 'DEAD_OBJECT: ' (from rpc)`
  → 07:20:33.648 `HalDeathHandler: HAL server crashed, audio server is restarting`
  → 07:20:33.685 `AudioSystem: AudioFlinger server died!` → `AS.AudioService: Audioserver died.`
  → 07:20:33.881 新 audioserver 2645 起（audioserver 恢复）；`live-logcat.txt` 到 07:20:34.44 结束（用户拉卡）。
- kmsg：`init: Service 'vendor.audio-hal' (pid 306) received signal 13`（SIGPIPE）→ 杀 audioserver 316。
- 根因是**我们自己的早期 diag 命令**：`patch-live-snapshot.py` 的 `timeout 20 dumpsys media.audio_flinger 2>&1 | head -50`。
  sd174 把 6 个 soundfx 库加载后，dumpsys 的 `Libraries loaded` 一大段把输出撑过 50 行 → `head` 提前退出、
  管道读端关闭 → audioflinger 的 stream dump 走 HAL 的 fd 写回已断的 pipe → 对端 HAL 收 SIGPIPE 死，
  AudioFlinger 的 HalDeathHandler 又把 audioserver 拉死重启。sd173 之前 Library 列表为空，输出 <50 行，
  从未触发。证据时间也对上：diag 的 dumpsys 就在 07:20:33.6，`HalHidl ... dump ... DEAD_OBJECT` 紧接 647ms。
- 修：`patch-live-snapshot.py` 里两处 `dumpsys media.audio_flinger ... | head -N` 都改为
  `timeout 20 dumpsys ... > /tmp/dsh-af*.txt 2>&1; sed -n '1,Np' /tmp/dsh-af*.txt; rm -f ...`
  （先落文件再截取，进程写完前读端不关闭，不会再 SIGPIPE）。不再把 `| head` 接在 dumpsys 后面。

## 构建

- `verify-patch-chain.sh`: OK byte-for-byte, 3597 lines（sd174 3593）。
- `init.android`: 2,213,464 B, sha256
  `7aec7dcdd9cb78201605d73524f7a00da459dc4379f15ce40a5a81a5f94c806d`
  （sd174 2,213,424 B `a441c8b3…`）。
- `_repack.sh`: stage-sd138/initrd.img 20,779,379 B, sha256
  `169a960aebfa3dc7490f63dd13dbbda8278bc08e240a835eb73c7028261445f6`
  → G:\initrd.img 一致，已 eject。
