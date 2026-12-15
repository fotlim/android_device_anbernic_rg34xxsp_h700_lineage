# F 盘项目文件清单（清理参考）

> 生成时间：2026-11-22 20:45　路径：`F:\rg34xxsp`　总占用 ≈ **9114 MB**
>
> 注意：真正需要保留的主力只有 **1 个整卡镜像 + bootfiles + 最新 initrd**，其余多是历史快照。

## 必留（≈ 8259 MB，其中镜像占 8192 MB）

| 项目 | 大小 | 为什么留 |
|---|---|---|
| `rg34xxsp-sd-256.img` | **8192 MB** | 刷机用的整卡镜像（当前最新：新 super + wifi shim + 滚轮鼠标 + peripheral DTB）。删了就得从头 rebuild。 |
| `bootfiles\` | 58.1 MB | boot 分区源文件：Image、initrd、两份 DTB、extlinux.conf、随卡 APK |
| `stage-sd138\initrd.img` | 8.2 MB | **最新 initrd**（`dbe39385`，滚轮鼠标 + supplicant rc + mesa23） |
| `test.wav` | 0.5 MB | 音乐测试音轨（skip-suw 会拷进 sdcard） |
| `dtbwork\` | 0.3 MB | 含 `*.dtb.orig`（ROCKNIX 原始 otg 版 DTB）与卡上旧副本，回滚用 |
| `adbkey` / `adbkey.pub` | ~0 MB | 预置进 /data/misc/adb/adb_keys 的那对密钥 |

## 可删（≈ 1077 MB）

| 项目 | 数量 | 大小 | 说明 |
|---|---|---|---|
| `stage-sd*`（除 sd138） | 26 个目录 | **215.8 MB** | 每一版 initrd 的历史留档；只留最新的 sd138 即可 |
| `debug-archive-*` | 19 个目录 | **77.9 MB** | 早期 G:\DEBUG 的归档快照，已分析完，可全删 |
| `ndk\` | 1 | **505 MB** | NDK r25c 的 F 盘副本；WSL 里已有 `/root/ndk/android-ndk-r25c`（mesa 交叉编译用的是它） |
| `mesa-src\` | 4 个文件 | **38.3 MB** | mesa 源码包副本；WSL 里已有 `/root/mesa-src/` |
| `SystemUI.apk` | 1 | 11.4 MB | 早期替换用的 SystemUI，bootfiles 里有同名文件 |
| `initrd.img`（根目录） | 1 | 4.8 MB | 旧的 initrd 散件（真正的在 stage-sd138） |
| `android.software.app_widgets.xml` | 1 | ~0 MB | 早期临时补丁文件，已由仓库补丁生成 |
| `_*.sh` / `_*.py` | 77 个 | ~0 MB | 我这几天写的临时调试脚本（正式版本都在仓库 `tools/` 与 `patches/`） |

> 删除前请确认：`ndk`/`mesa-src` 只在 F 盘、且 WSL 里确实还有副本（`ls /root/ndk /root/mesa-src`）。

## 与项目无关、但占大头（勿动）

| 路径 | 大小 | 说明 |
|---|---|---|
| `F:\wsl\` | **757 GB** | 你的 WSL 发行版镜像，本次开发全靠它 |
| `F:\thor\` | 4.1 GB | 与本项目无关 |

## 一键清理参考命令（PowerShell，先看清楚再执行）

```powershell
$root='F:\rg34xxsp'
# 1) 旧 initrd 暂存（保留 sd138）
Get-ChildItem $root -Directory -Filter 'stage-sd*' | Where-Object Name -ne 'stage-sd138' | Remove-Item -Recurse -Force
# 2) 旧调试快照
Get-ChildItem $root -Directory -Filter 'debug-archive-*' | Remove-Item -Recurse -Force
# 3) F 盘重复源码（确认 WSL 里有副本后再删）
Remove-Item "$root\ndk","$root\mesa-src" -Recurse -Force
# 4) 零散与临时脚本
Remove-Item "$root\SystemUI.apk","$root\initrd.img","$root\android.software.app_widgets.xml" -Force
Get-ChildItem $root -File -Include '_*.sh','_*.py' | Remove-Item -Force
```
