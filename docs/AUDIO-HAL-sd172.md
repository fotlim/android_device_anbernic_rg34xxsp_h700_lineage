# sd172: 修复 sd171 上机反馈「音量条无法被滑动」

上机 boot `9bb15cab`。sd171 的 `audio.primary.rg34xxsp` 已加载（`/vendor/lib/hw`、`/vendor/lib64/hw` 两份都 publish 成功），
但音量滑块拖不动。日志里的直接证据：

- `AS.AudioService: rescaleStep : index range should not be zero` ×5、`rescaleIndex` ×1
  （`live-logcat-late.txt` 14:27:44–14:27:53）。
- 失败链路：`AudioService.getIndexRange() = mStreamStates[stream].getMaxIndex() - getMinIndex()` 为 0。
  AudioService 构造时用 `AudioSystem.getMaxVolumeIndexForAttributes(attr)` 覆盖 `MAX_STREAM_VOLUME[stream]`；
  该值来自 AudioPolicyManager 的 volume group 曲线。**sd171 的最小 `audio_policy_configuration.xml`
  只写了 module，没有写 legacy volume tables**：
  `EngineBase::loadAudioPolicyEngineConfig()` 走 `gDefaultEngineConfig` 后调用
  `engineConfig::parseLegacyVolumes(config.volumeGroups)`（EngineConfig.cpp:703），它只从同一个
  `audio_policy_configuration.xml` 的 `<volume stream=… deviceCategory=…><point>…` 里读。
  没有 `<volume>` → volumeGroups 为空 → 自动生成的 default volume group indexMin=indexMax=0 →
  `getMaxVolumeIndexForAttributes()` 返回 0 → AudioService range 0 → 滑块 0 步。
- 修：把 AOSP `audio_policy_volumes.xml`（70 `<volume>`）与 `default_volume_tables.xml`（15 `<reference>`）
  的根子元素原样拍进 `audio_policy_configuration.xml` 的 `<volumes>`（文件 1,252 → 15,094 B，仍无 xi:include）。
  parseLegacyVolumeCollection() 对 public stream 的 indexMin/indexMax 给 -1（= 不覆盖 AudioService 默认 15 步），
  volume curves 按 Speaker 等 device category 生效。

第二个 sd171 遗留（也影响「设置→声音」）：`mediaextractor` SIGABRT ×20（kmsg）：
`libminijail: blocked syscall: memfd_create` ×11 → 每次 Settings 的音量 SeekBar 启动 ringtone sample 时
(`SeekBarVolumizer.postStartSample` → `IRingtonePlayer.isPlaying` → `RingtonePlayer` → `MediaPlayer.setDataSource`
→ mediaextractor) 触发，Settings main thread 卡死、`ANR in com.android.settings` ×5（5 次）。
根因：`sys.use_memfd=true` 让 libcutils `__has_memfd_support()` 第一次 `ashmem_create_region()` 就调
`memfd_create`；`patch-public-libs-filter.py` 的 `fix_policies` 把每个 policy 的 `@include` 删掉后，
mediaextractor.policy（48 行）没有本行（mediacodec.policy 原有 `memfd_create: 1`）。修：
`fix_policies` 在删完 include 后对每个 policy 补 `grep -q '^memfd_create:' || echo 'memfd_create: 1' >> $POL`。

第三个 sd171 小 bug：first-stage `fix: open /vendor/bin/dsh-audio-route.sh failed: 30 (Read-only file system)`
（`/vendor/bin` 没有 overlay；`/vendor/lib64/hw`、`/vendor/bin/hw` 才有）。修：
`patch-audio-hal.py` 把 route script 改发 `/vendor/etc/dsh-audio-route.sh`，`90-dsh-audio-hal.rc` 的
`exec - root root -- /system/bin/sh /vendor/etc/dsh-audio-route.sh` 同样改。

## sd172 其它

- 把 `diag-audio-pm.log` 的音频 survey 段搬到 snapshot 最前面（原在 45+75+170 s 之后；sd171 用户 5 分钟关机，那份
  log 从没生成过），下一轮 45 s 内就能拿到 `dumpsys media.audio_flinger | head -50` 等证据。
- `live-preload.txt` 加 `mediaextractor.policy` 行数 + `memfd_create` 计数；同时 copy `live-mediaextractor.policy`。
- `tools/verify-audio-config.py` 增加断言：`<volumes>` 70 `<volume>` / 15 `<reference>`，覆盖 MUSIC/RING/ALARM/SYSTEM。

## 构建

- 重编 `init.android`: 2,201,064 B, sha256 `52da52d00dd4894217ce9e61a494da05b418e09dd85c4e32b275ac4523d156ae`。
- `_repack.sh`: stage-sd138/initrd.img 20,776,555 B, sha256
  `b93396183e5dd06eef6ba9f76742f08212e488a09f513fc839632db7c578ee1f` → 写 G:\initrd.img（原 8ab86e16…）一致。
- `verify-patch-chain.sh`: OK byte-for-byte, 3423 lines.
