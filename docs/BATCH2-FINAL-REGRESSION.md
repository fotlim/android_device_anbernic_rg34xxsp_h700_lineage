# Batch 2 收尾 — 全功能回归核验、黄金基线封存

日期：2026-12-18（晚） · 基线：sd187-b2c（boot c80c634e）

## 1. 真机全功能实测回执（用户口述）

| 项 | 结果 |
|---|---|
| WiFi 与 Jelly 浏览器 | 正常联网与渲染（日志佐证见下） |
| 手柄与 Joymouse | 正常 |
| 音量键 / 扬声器 / 铃声 / 3.5mm 耳机切换 | 全部正常 |
| 正常节奏合盖休眠与开盖或电源键唤醒 | 正常 |

## 2. 可复核的日志证据（G:\DEBUG\kmsg-c80c634e.txt）

- boot: `SurfaceFlinger: Boot is finished (89542 ms)`（:936）→ `init: processing action (sys.boot_completed=1)`（:937）。
- WiFi: `starting service 'wpa_supplicant'`（:354），`wlan0: authenticated` ×2 / `wlan0: associated` ×2
  （:986-991 → 00:dd:b6:07:56:60；:1056-1063 → 00:dd:b6:07:87:80，换 AP 重关联成功）。
- 无 `SIGPIPE` / `blocked syscall` / `AudioFlinger server died` / `Fatal signal`（均 0 条）。
- `received signal` 仅 3 条，均 idmap2d 正常 stop（signal 9）；无 zygote/system_server 死亡。
- dropbox: 14:20 的 32 个 SYSTEM_TOMBSTONE 全是 isPrevious:true 的 04:25-04:30 旧 zygote 记录；
  无 data_app_crash、无新 anr；只剩已存在的 NetworkStats tethering WTF（无害）。

### 2.1 日志缺口（必须如实备注）

- 本轮 `live-*` 快照没有刷新：最新 `live-audio-late.txt` 仍是 2026-12-17 04:53，`live-standby-state.txt` 是 12-18 05:37，
  `live-*` 没有 14:2x 的文件；`G:\DEBUG` 最后写入是 06:21:50（c80c634e）。
- 因此 `Frames written > 0`、耳机切换（setWiredDeviceConnectionState）、音量键、Jelly 无 crash 的**逐条文本**本轮没有
  落盘可查；只能以用户实测口述为「全部正常」的凭据。`dsh-android.log` 在 `/data/local/tmp` 仍停在 13:38 版（786432 B）。
  下一轮若要正式验收档，补采 `dumpsys media.audio_flinger` 的 `Frames written` 即可。
- **更正（BATCH2C-FIX-REPORT 笔误）**：06:21:45 `SurfaceFlinger: Setting power mode 0` = `PowerManager.POWER_MODE_OFF`，
  是 boot_completed 后 60 秒 screen_off_timeout 到点的**自动息屏**（06:20:45→06:21:45 整 60s），**不是屏亮**。
  随后 `PM: suspend entry (s2idle)` 的第一次 freeze 被 233 tasks 拒（可重试）；这在 c80 kmsg 末尾（:1136-1144）。
  该笔误已在 BATCH2C-FIX-REPORT.md / INCIDENT / WORKLOG 中更正。

## 3. B2 黄金基线封存

- 新黄金基线：`F:\rg34xxsp\stage-sd187-b2c\`（`super.raw.img` + `initrd.img`）
  - super.raw.img 4,294,967,296 B sha256 `4c960aec1237ac13c9edccec754da5ed7ced9fecb6b063c2ffaa6a5eff09c63a`
  - initrd.img 1,937,826 B sha256 `a5222d33507789048858a05700fc87b3b3532e9ae3c09cb9fd442af9f9366215`
  - 同目录另有 `super.img` 1,344,285,392 B sha `7af5d668…` 与 `SHA256SUMS.txt`（仅存档，不上卡；写卡用 super.raw）。
- 备份：`F:\rg34xxsp\backup-sd184-good\` 原样保留（C 阶段最底回滚，未动）。
- 仓库：b2-clean-super @ 0e2e7aa（含 sd186-b2b 4f8d489、sd187-b2c bd3f565、收尾 docs 提交）；`/root/repo` git status clean。
- 旧 stage-sd185-b2（0ccada…）作废，不再引用；sd186-b2b 为中间失败版（3a41…）。
