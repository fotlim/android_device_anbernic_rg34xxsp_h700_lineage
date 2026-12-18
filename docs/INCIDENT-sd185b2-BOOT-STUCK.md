# INCIDENT：sd185-b2 首启卡在 debug-init 屏（2026-12-18 11:48）

## 现场
- 用户插 sd185-b2 卡开机后停在 screenshot：debug-init 最后画面（`paint: black, releasing the panel to Android`），无 Android UI。
- 新 boot 记录两份：`ran-15821879.txt`（03:42:22）、`ran-4ba32aff.txt`（03:44:36）；最新 kmsg `kmsg-4ba32aff.txt` 86705 B。
- `ran-4ba32aff`: `stage 8: init.android xok=1 size=2176376 magic=7f454c46`、stage 9 execl，`tb up=21.12 pid1=init.android` → **init.android 已正常接棒并跑起来**（不是 Image/DTB/initrd 握手问题）。
- `kmsg-4ba32aff`: 03:43:25.459 起 `Fatal signal 6 (SIGABRT) ... tid 302 (main), pid 302 (main) >>> zygote <<<`，随后 03:43:55(pid800)、03:44:09(pid1217)、03:44:23(pid1525)、03:44:36(pid1834) **反复 5 次**，`init: Service 'zygote_secondary' received signal 6` → zygote 反复崩、init 重启循环。ABI=arm。
- p03（上一 boot 的 logcat）：03:41:59 `SystemServer: Entered the Android system server!` → `StartPackageManagerService` 20.8s 到 03:42:22 后日志停；此前大量
  `Dex checksum does not match for dex: /system/framework/services.jar.Expected: 2341144488, actual: 3677697450`、
  `ClassLoaderContext classpath element checksum mismatch`、`idmap2d: bad target crc: idmap version ... file system version ...`。
- 无 OOM、无 kernel panic/Oops；sd184 同镜像前次 3658 行 firststage 均无此 zygote fatal。
- `dmesg-4ba32aff` 尾部是 debug-init snapshot complete/logo，正常。

## 初判（待确认）
boot 到 Android 框架早期后失败：`system_server` 启动中途停住 → zygote（先 secondary, ABI arm）SIGABRT 循环。
最可疑：**整块 super 从旧 sd143 一代换到全新 B2 system 后，旧 /data 的 dalvik-cache / boot-image / idmap 缓存与新 system 校验不一致**（p03 的 Dex checksum / idmap crc mismatch 大量出现）。
不是 Image/DTB/initrd 链问题（init.android 正常 exec、system_server 曾进入）。

## 下一步
1. 先别动卡——保持现状（已插卡时 G 可读？只读收集）。
2. 优先回滚到 sd184 好版本：把 `F:\rg34xxsp\rg34xxsp-sd-256.img` 的 p4（sha 2ab468f4…）写回 G 的 p4 + `backup-sd184-good/initrd.img` (c91cacde…)（Image 没改）；即 C 阶段完好的 sd184。
3. 或（需用户同意动 userdata）尝试清 /data 的 dalvik-cache/boot-image 后冷启，确认是否旧 data 缓存导致。
4. 确认后，B2 根因修（可能新 system 的 bootclasspath/odex 与旧 data 的迁移逻辑）再决定是否重出 super。

## 12-18 12:22 已按用户同意清缓存并回写
- 读 p5 userdata 4,004,494,336 B -> F:\rg34xxsp\userdata_p5_work.img（备份 userdata_p5_work_before.img）。
- debugfs 通过 40 条 rm：/dalvik-cache/arm64 24 个 dex/vdex + /resource-cache 16 个 idmap；无独立 boot-image 文件。
- 整段 4,004,494,336 B 原偏移写回 PhysicalDrive3 p5，Write-VolumeCache+Eject（G gone）。等用户插卡冷启验证。

