# sd176: sd175 的 /tmp 路径不存在（假阳性）→ /metadata/dsh + 放宽 80 行

上机 boot `5e305071`（sd175 卡；前一次 `b7a70ca1` 同）。sd175 的 `dumpsys | head` 修复没跑到：不是 SIGPIPE 复现，而是重定向自己先失败。

## 复核：运行时没有 /tmp，sd175 是假阳性通关

- `diag-audio-pm.log:363-364` 原话：
  - `/metadata/dsh/live-snapshot.sh[146]: can't create /tmp/dsh-af.txt: No such file or directory`
  - `sed: /tmp/dsh-af.txt: No such file or directory`
- 整份 `diag-audio-pm.log` 没有 `Libraries loaded`；`live-audio-late.txt` 第 1 行
  `===== dumpsys media.audio_flinger (late) =====` 后第 2 行直接是下一个
  `===== dumpsys media.audio_policy ... =====`，flinger dump 是 0 行。
- dmesg/挂载清单只有 `devtmpfs /dev`，没有 `tmpfs` 挂在 `/tmp`（Android 根目录默认没有 /tmp）。
- 所以 `live-logcat*.txt` 无 `AudioFlinger server died` / `signal 13` 不能算通过：
  shell 在 `timeout ... > /tmp/...` 的打开阶段就报错退出，dumpsys 从未执行，SIGPIPE 根本没机会发生。
- 音频本身仍在跑：`live-audio-late.txt` 的 `/proc/asound/card0/pcm0p/sub0/status` 仍 `state: RUNNING`
  （delay 3360、avail 480、hw_ptr 382560）；只是缺 dumpsys 的 6 库证据。

## 修（sd176）

- `patch-live-snapshot.py` 两处 flinger dump 临时文件全部改到 `/metadata/dsh/`：
  `/metadata/dsh/dsh-af.txt`、`/metadata/dsh/dsh-af-late.txt`。该目录是脚本自身所在目录
  （`/metadata/dsh/live-snapshot.sh`），`LOG=/metadata/dsh/snapshot.log` 一直写成功 → 运行时存在且可写。
- 早段 `sed -n '1,50p'` → `sed -n '1,80p'`：sd174 的 `Libraries loaded` 在第 6 个库（bundle）前被 50 行截断，
  80 行可一次看全 6 库。晚段本来就是 80。
- 新增 `tools/verify-sd176.py`。

## 构建

- `verify-patch-chain.sh`: OK byte-for-byte, 3599 lines（sd175 3597）。
- `init.android`: 2,213,416 B, sha256
  `d504cebcc956f077d04a62635b41cccd15c954e8ee2dd66df8a9696119ae4fef`
  （sd175 2,213,464 B `7aec7dcd…`）。
- `_repack.sh`: stage-sd138/initrd.img 20,779,356 B, sha256
  `1dc985488345b475f039d0c26eb6d9743dde9820646fedee296b73cb3139298e`
  （sd175 20,779,379 B `169a960a…`）。
- G:\initrd.img 已写入（同 20,779,356 B / 同 sha256，Get-FileHash 一致），已 eject。
- 二进制 strings：`/tmp/dsh-af` 0 处、`/metadata/dsh/dsh-af` 6 处（早/晚各 3）。

## 上机验收（boot ba24ec10，sd176 卡）

- `ran-ba24ec10.txt:46`：`stage 8: init.android xok=1 size=2213416` → 确实是 sd176。
- **PASS** `diag-audio-pm.log:366` `Libraries loaded:` 完整 6 个：dynamics_processing、loudness_enhancer、downmix、visualizer、reverb、**bundle**（第 6 个在 417 行）；439 行 `XML effect configuration loaded successfully`；`dsh-af` 报错 0 条。
- **PASS** `live-audio-late.txt:1` 的 `dumpsys media.audio_flinger (late)` 非空（到 82 行 audio_policy 为止，共 80 行输出）。
- **PASS** live-logcat.txt / live-logcat-late.txt / live-logcat-after.txt / kmsg-ba24ec10.txt：
  `AudioFlinger server died` 0、`signal 13` 0、`blocked syscall` 0、`Fatal signal`/`am_crash` 0。
- **遗留取证小项（不阻塞，已裁定）**：`live-audio-late.txt` 没有 `Frames written` 字样（`Total writes` / `Hal stream dump` 也 0 条）。
  原因是 `sed -n '1,80p'` 的 80 行被六个 soundfx 的 `Libraries loaded` 段落占满，81 行整文件刚好停在 `Clients` 表头，
  统计段（`Frames written`）在 80 行之后被截掉；不是音频报错，也不是 0 帧。
  旁证音频在动：live-logcat.txt:719 `07:45:28.952 audio_hw_rg34xxsp: pcm_open(0,0,PCM_OUT) ok`；`live-audio-late.txt` 的 Audio event log 有 21 条 `setStreamVolume`（07:45:05–07:45:28）。
- **最终裁定（16:35，用户）：音频主线验收通过。** 依据：6 个 soundfx 库全载入、SIGPIPE 与 blocked syscall 归零、`pcm_open ok` 且此前已实锤发声（sd173 `Frames written: 909120`）。
  不为了放宽 `sed` 单独重编/刷卡。
- **待办（下次功能改动顺手带）**：`patch-live-snapshot.py` 晚段 `sed -n '1,80p' /metadata/dsh/dsh-af-late.txt` 后、`rm` 前追加
  `grep -E 'Frames written|Total writes|Hal stream dump' /metadata/dsh/dsh-af-late.txt`（或把 80 放宽到 400）。
