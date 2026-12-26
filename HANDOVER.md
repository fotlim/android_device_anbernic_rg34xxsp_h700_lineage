# RG34XX-SP 项目交接文档

> 生成日期：2026-12-26　适用对象：接手本项目的新 Agent / 未来的自己
> 本机即将重置，所有本地构建树、镜像、日志均已清理。**唯一可信来源是 GitHub 仓库**。
> 本文档同时是「重建手册 + 开发史索引 + 踩坑清单」，读完这一份就能接手。

---

## 0. 给接手 Agent 的 5 分钟速览

**这是什么**：Anbernic RG34XX-SP（Allwinner H700，1GB LPDDR3，720×480 翻盖掌机，无触摸屏）的 **LineageOS 18.1 / Android 11 设备树 + 内核 DTS + 全套构建/刷机脚本**。官方没有 Android BSP，全部是从 mainline Linux + ROCKNIX 的 H700 支持反推、再用真机逐项校验出来的。

**代码在哪**：
```
https://github.com/fotlim/android_device_anbernic_rg34xxsp_h700_lineage
```
- `main` 与 `v1.1-clean-build` 都指向 **`c334074`**（v1.1-M3 阶段2：sd199 + install-initrd clean 模式）
- tag `v1.0-rg34xxsp-b3-final` → `c6ce4d5`（v1.0 日用毕业版）
- 仓库 **只有源码**（321 files，约 1.5 MB）。`Image`(内核)、`super.img`、`initrd.img` 等二进制**不在仓库**，必须本机重编。

**现在什么状态**：能开机进桌面、WiFi/GPU/音频/手柄可用；**休眠唤醒仍在打磨**——sd198 曾被判定通过，但 2026-12-22 原版复测又睡死，根因锁定为「息屏后 WifiService 抢连撞 suspend」，sd199 修复已提交但**尚未完成上机验收**（见 §6）。

**接手第一件事**：
1. 读完本文档 §0–§4；
2. `git clone` 仓库，读 `docs/BUILD.md`（8 步构建流程）；
3. 按 §3 重建环境与镜像；
4. 任何改动前先 `git status`，保留 commit 历史，不 force push。

**红线**：不 `git push --force`；不动 tag `v1.0-rg34xxsp-b3-final`；不把个人 ADB 公钥/私钥写进仓库（见 §7.14）；刷机前必须成套校验（super.raw + initrd 同批）。

---

## 1. 项目与硬件

| 项 | 值 |
|---|---|
| 设备 | Anbernic RG34XX-SP（H700 翻盖掌机，RG34XX 的 SP 版） |
| SoC | Allwinner H700（4×Cortex-A53） |
| 内存 | 1 GiB LPDDR3（因此选 Android 11 / Go 级配置，Android 13+ 内存不够） |
| 屏幕 | 720×480 MIPI-DSI，无触摸；面板有两批（v2-panel 单独 DTB） |
| 存储 | eMMC（mmcblk0）+ TF 卡启动（mmcblk0 会变，需注意 `androidboot.boot_devices`） |
| 无线 | RTL8821CS（SDIO，rtw88_8821cs），蓝牙同芯片 |
| 输入 | 方向键/ABXY/音量键 + 手柄；摇杆用 `dsh-joymouse` 映射成鼠标 |
| 目标系统 | LineageOS 18.1（Android 11），userdebug，SELinux permissive |
| 内核 | Linux 7.1.2（torvalds `03e2778d1f11de9260543f969e9e888a1c2bf830`）+ ROCKNIX 30 个 H700 补丁 + 3 mainline 补丁 + 仓库 `kernel/fragment.config` |

硬件细节（引脚、面板时序、PMIC、存储、无线）在仓库 `docs/HARDWARE.md`，是真机从原厂固件读出来逐项记录的。

---

## 2. 仓库结构与关键文件

```
anbernic-rg34xxsp/
├── device/anbernic/rg34xxsp/          # Android 设备树（核心）
│   ├── BoardConfig.mk                 # 分区、boot header、super、sepolicy、无线
│   ├── device.mk                       # 拷贝项、属性、PRODUCT_PACKAGES
│   ├── lineage_rg34xxsp.mk             # lunch 目标（含 PRODUCT_SYSTEM_SERVER_JARS）
│   ├── fstab.rg34xxsp                  # super 动态分区 + by-name + zram
│   ├── init/                           # init/ueventd/standby/sd199 脚本
│   ├── keylayout/                      # 手柄键码
│   ├── overlay/                        # 无触摸、不旋转、720x480@240dpi
│   ├── prebuilt/restored/              # drmserver、app_widgets 等预置件
│   ├── sepolicy/vendor/                # service_contexts / hwservice_contexts
│   ├── patches/                        # 16 个真实 AOSP git-diff patch + apply-aosp-patches.sh
│   └── dsh-joymouse/                   # 摇杆当鼠标源码
├── kernel/                             # DTS、fragment.config、uboot/dtb 预置件、README
├── tools/                              # 构建/打包/刷机脚本（重点）
│   ├── build.sh                        # 一键全流程（repo→补丁→m→install-initrd）
│   ├── sync-device-tree.sh             # 把仓库设备树落成 AOSP 里的 real dir
│   ├── install-initrd.sh               # 从 out+repo+helper 装配 initrd.img（v1.1-M3 重写）
│   ├── initramfs-manifest.tsv          # 35 条 cpio 白名单（26 文件 + 9 目录）
│   ├── make-initrd.py                  # gzip newc cpio 打包（--gzip-mtime）
│   ├── build-kernel.sh                 # 内核 7.1.2 + ROCKNIX 补丁 + fragment
│   ├── mk-sdcard.sh                    # 生成整卡镜像（hybrid MBR+GPT）
│   ├── build-dsh-joymouse.sh / build-gl-probe.sh / build-hwc-probe.sh / build-wifi-stub.sh
│   └── debug-init/                     # 自定义 /init：开机把 kmsg/dmesg 快照到卡 DEBUG/
├── boot/boot.scr                       # U-Boot 脚本（breadcrumb）
├── local_manifests/rg34xxsp.xml        # repo manifest（remote fotlim）
└── docs/                               # 全部报告与专题文档（见 §10）
```

**关键 commit 历史（从旧到新）**：
```
c6ce4d5  v1.0 毕业封存（main 历史，tag v1.0-rg34xxsp-b3-final）
4eda4f5  README 复现边界更新（v1.1 分支起点）
e6501fd  v1.1-M1: 脱敏 / 路径参数化 / ROCKNIX pin
9afc86b  v1.1-M2: SELinux contexts + services dexpreopt 正规化 + prop.default 销号
099e704  v1.1-M3 阶段1: initramfs 脱耦 + 零缓存 clean build
c334074  v1.1-M3 阶段2: sd199 wifi guard + install-initrd clean 模式  ← 当前 main / v1.1-clean-build
```

---

## 3. 从零重建（完整可复制命令）

### 3.1 环境

- WSL2 Ubuntu 22.04+（本机原为 `F:\wsl\Ubuntu-22.04\ext4.vhdx`，1007 G 虚拟盘；重置后需重装 WSL 并 import 或新建）
- **≥200 GB 空闲**：源码 ~70 GB + out ~83 GB + ccache 可选
- **不要把源码放在 `/mnt/f` 这类 9p 挂载点**（单文件 IO 慢 5–10 倍）

```sh
sudo apt install -y git git-lfs ccache rsync gdisk dosfstools mtools \
  python3 python3-pip openjdk-17-jdk bc bison build-essential \
  flex g++-multilib gcc-multilib lib32z1-dev libncurses5 libsdl1.2-dev \
  libssl-dev libxml2 libxml2-utils lzop pngcrush schedtool squashfs-tools \
  xsltproc zip zlib1g-dev device-tree-compiler cpio
curl https://storage.googleapis.com/git-repo-downloads/repo > ~/bin/repo && chmod +x ~/bin/repo
```

代理（中国大陆）：`git config --global http.proxy http://127.0.0.1:<proxy端口>`；**注意空值 proxy 会明确禁止代理**，若 `repo sync` 卡在 SYN-SENT，先 `git config --global --get-regexp 'http\..*proxy'` 检查。

### 3.2 拉源码 + 装设备树（docs/BUILD.md 的 8 步）

```sh
# 1 repo init
mkdir -p ~/android/lineage && cd ~/android/lineage
repo init -u https://github.com/LineageOS/android.git -b lineage-18.1 --git-lfs

# 2 local_manifests
mkdir -p .repo/local_manifests
cp ~/anbernic-rg34xxsp/local_manifests/rg34xxsp.xml .repo/local_manifests/rg34xxsp.xml

# 3 repo sync
repo sync -c -j8 --force-sync --no-clone-bundle --no-tags

# 4 设备树落成 real directory（关键！不能是 symlink）
AOSP_TREE=$PWD ~/anbernic-rg34xxsp/tools/sync-device-tree.sh

# 5 打 AOSP 补丁（16 个）
~/anbernic-rg34xxsp/device/anbernic/rg34xxsp/patches/apply-aosp-patches.sh apply "$PWD"
# 只验证不修改：... --check "$PWD" → 应输出 16 patches in 10 repos, 0 failures

# 6 lunch
source build/envsetup.sh
lunch lineage_rg34xxsp-userdebug

# 7 编（注意 tinymix/tinyplay 必须显式点名，否则 initrd 缺件）
m -j8 systemimage productimage systemextimage vendorimage superimage check-vintf-all sepolicy_tests tinymix tinyplay

# 8 打 external initrd
OUT_STAGE_DIR=$PWD/out/target/product/rg34xxsp \
  ~/anbernic-rg34xxsp/tools/install-initrd.sh --out $OUT_STAGE_DIR/initrd.img
```

`local_manifests/rg34xxsp.xml` 只把仓库检出到 `external/anbernic-rg34xxsp-repo`，**不含 linkfile**；必须走第 4 步让 `device/anbernic/rg34xxsp` 成为真实目录（LineageOS 18.1 的 lunch 不跟 symlink，会报 `Device rg34xxsp not found`）。

### 3.3 内核（仓库不含 Image，必须自己编）

```sh
cd ~/anbernic-rg34xxsp
./tools/build-kernel.sh          # JOBS=12 WORK=~/rg34xxsp-kernel 可调
```
它做的事：拉 Linux 7.1.2 → 打 30 个 ROCKNIX H700 补丁（0157 disabled）+ 3 mainline → `cp kernel/dts/*.dts` → 合并 `kernel/fragment.config` → 出 `out/Image` + 两个 DTB。
⚠️ 两个必须知道的坑：`CONFIG_INITRAMFS_SOURCE` 指向 buildroot 目录会 `usr/initramfs_data.cpio Error 1`；`CONFIG_EXTRA_FIRMWARE` 引用 `external-firmware/rtl_bt/*.bin` 会 `No rule to make target`。脚本已清空这两项。
产物 `Image` 当前约 67 MB（含 initramfs），需要 `CONFIG_ANDROID_BINDER_IPC` + `CONFIG_ANDROID_BINDERFS`，否则无限重启。

### 3.4 做卡 / 刷机

- **生成整卡镜像**（推荐，卡被任何启动盘工具重分区后都能救）：
```sh
cd ~/anbernic-rg34xxsp
sudo ./tools/mk-sdcard.sh \
  --out /root/rg34xxsp-sd.img --total-gib 8 --boot-mib 96 \
  --super  ~/android/lineage/out/target/product/rg34xxsp/super.img \
  --ramdisk ~/android/lineage/out/target/product/rg34xxsp/initrd.img \
  --kernel ~/anbernic-rg34xxsp/device/anbernic/rg34xxsp/kernel/Image \
  --force
```
`--boot-mib 96` 必须：默认 64 MiB 装不下 67 MB 的 Image（会报 `cp: error writing ... Image: No space left on device`，别误判为宿主空间不足）。
然后用 Rufus **DD 模式**把 img 写到 TF 卡（整盘会被清空）。

- **只换系统（卡结构仍是原 hybrid GPT 时）**：
  - `super.raw.img` 写 GPT p4，长度 **4,294,967,296** B。偏移看卡布局：`--boot-mib 64`（历史）时是 **290,455,552**；`--boot-mib 96`（当前 Image 需要）时是 **122,683,392**。**务必以 `lpdump`/GPT 实际值为准，写错偏移会毁卡**
  - `initrd.img` 覆盖卡上 `BOOT` 分区根目录；`Image`/`boot.scr`/2×DTB 一并核对
  - 写后 `Write-VolumeCache`、读回 sha256 复核

### 3.5 simg2img / lpdump 常用命令

```sh
H=~/android/lineage/out/host/linux-x86/bin
$H/simg2img out/.../super.img super.raw.img      # 必须正好 4,294,967,296 B
$H/lpdump super.raw.img                          # 应有 system/system_ext/product/vendor 4 个逻辑分区
```

---

## 4. 启动链与分区（生死攸关，务必看完）

```
U-Boot（SPL 在 8 KiB 偏移）→ extlinux.conf（或 boot.scr）→ Image（内核，内置 initramfs）
→ external initrd.img（cpio.gz，/init=debug-init）→ /init.android（Android first-stage init）
→ /sbin/init
```

**卡分区结构（hybrid MBR + GPT，table-length 8）**：

| 偏移 | 大小 | 名称 | 内容 |
|---|---|---|---|
| 8 KiB | ~646 KiB | — | `H700-DDR3-u-boot-sunxi-with-spl.bin`（U-Boot 2026.01，ATF sun50i_h616） |
| 1 MiB | 96 MiB（原 64） | p1 boot | FAT32，卷标 BOOT：`extlinux/extlinux.conf`、`Image`、`initrd.img`、2×DTB、`boot.scr` |
| 97 MiB* | 4 MiB | p2 misc | 全零 |
| 101 MiB* | 16 MiB | p3 metadata | ext4（vold/metadata 加密用） |
| 117 MiB* | 4 GiB | p4 super | 原样 dd 的 super.raw（**必须正好 4 GiB**，与 BOARD_SUPER_PARTITION_SIZE 一致） |
| 4181 MiB* | 剩余 | p5 userdata | ext4，首次开机会被 Android 格式化 |

\* 这些偏移随 `--boot-mib` 变化，以 `lpdump.txt` / `mk-sdcard.sh` 计算为准；Android 侧靠 **by-name** 不依赖固定偏移。

**为什么必须是 hybrid MBR**：
- U-Boot（这份 661,504 B 的 sunxi 版）只编进了 DOS/MBR 分区解析器，纯 GPT 下 `part list -bootable` 为空、`fstype mmc 0:1` 失败 → 永远不扫 extlinux，黑屏亮灯。
- Android 需要 GPT：分区名才变成 `/dev/block/by-name/*`，`fstab.rg34xxsp` 按名字挂载。
- 所以：sector 0 放 0x0C bootable（指向 boot 分区）+ LBA1 放 0xEE protective，同时 GPT 表在 LBA1/2。
- GPT 必须 `table-length: 8`：默认 128 项会覆盖 sector 16（正是 SPL 位置），静默毁掉引导。
- 纯 MBR 也不行：msdos.c 清 volname → 没有 PARTNAME → by-name 消失。

**boot header**：原厂 p4 是标准 `ANDROID!` boot.img（page_size 2048、kernel_addr 0x40080000、board `sun50i_arm64`）；`BoardConfig.mk` 已逐字节对齐。

---

## 5. 开发史与关键结论（按时间）

### 5.1 从 0 到能开机（Batch 1 / Batch 2，2026-11）
- 起点：无 BSP。用 mainline Linux 7.1.2 + ROCKNIX H700 补丁做出内核与 DTS；Android 侧自己写 BoardConfig/device.mk/fstab/init。
- 早期最大障碍：无串口、无 pstore → 自写 `tools/debug-init`（静态 aarch64 `/init`）：开机把 kmsg/dmesg/proc 快照写到卡 `DEBUG/`，再 exec `/init.android`。**真机调试从此全靠卡上日志**。
- 一连串 HAL 打通：drmserver/composer（DRM+minigbm）、Mesa 23.3.6 + Panfrost（Mali-G31）、WiFi（rtw88 + wpa_supplicant + 自写 libwifi-hal shim）、音频（tinyalsa HAL）、手柄、摇杆当鼠标。
- Batch 2 末：全功能回归通过（WiFi/音频/耳机/音量键/手柄/Jelly），确定 B3 方向。

### 5.2 Batch 3 / v1.0 毕业（2026-12-17 ~ 12-20）
- `b3-native-init` 分支：把 first-stage 要发布的所有文件（APKs、drmserver、keylayout、app_widgets）从"补 init 二进制"改成 **native init + initrd overlay 发布**，`first_stage_init.cpp` 回到原生 337 行 / 0 补丁（md5 `662c1ce74ea2f0bdd6e45f9c5599727b`）。
- 16 个真实 AOSP git-diff patch 替换 11 个占位文本，`apply-aosp-patches.sh --check` 逐 repo `git apply --reverse --check` 实检。
- **sd198 毕业包**：vendor-only 的「事件驱动息屏预断连」——监听 SurfaceFlinger `Setting power mode 0/2`，息屏时 `wpa_cli disconnect`、亮屏 `reconnect`。首次上机（`kmsg-6661e6d3`）46 分钟：22 entry/22 exit、16/16 s2i 返回（最长 381 s）、6/6 唤醒正常 → 判定通过，打 tag **`v1.0-rg34xxsp-b3-final`**（`c6ce4d5`）。
- 关键基线：`services.odex` **29,547,448 B** sha `270e877a162ba2dddb2071c4d5a3f353e7f855301cb06bffc4bcde17f5fa3394`；`services.vdex` 140,520 B `0e64316b…`；`initrd.img` 1.90 MB；VINTF 11 HAL `COMPATIBLE`。

### 5.3 v1.1-M1（脱敏 / 参数化 / pin）
- `origin/main` 暴露检查：旧 docs 与 `tools/build-image.sh` 有个人路径；ADB 公钥在 `dsh-skip-suw.sh:155`。
- 清理：`dsh-skip-suw.sh` 改为「仅当外部 `adb_keys` 文件存在才导入」，不再内嵌公钥；新增 `tools/env-defaults.sh` 统一 `AOSP_TREE`/`OUT_STAGE_DIR` 等 19+ 脚本；ROCKNIX patch/conf commit 全部 pin；新增 `local_manifests/rg34xxsp.xml`。
- 报告：`docs/V1.1-M1-REPORT.md`。

### 5.4 v1.1-M2（out-only 资产正规化）
- **SELinux contexts**：`vendor_service_contexts` / `vendor_hwservice_contexts` 原本是手工放进 out 的文件（clean build 不产）。改为在 `device/anbernic/rg34xxsp/sepolicy/vendor/` 提供源文件（= `system/sepolicy/private/` 的 249/86 条），由 `BOARD_VENDOR_SEPOLICY_DIRS` + `se_filegroup` 正规生成 → 19,272 B / 257 行（sha `0af3bc02…`）、11,320 B / 108 行（sha `1f2332e5…`）。
- **services dexpreopt 210 B shadow**：根因是 `dexpreopt.config` 的 `SystemServerJars=[]`（未设 `PRODUCT_SYSTEM_SERVER_JARS`，compile/runtime classpath 不一致 → cross-dex inline abort，产出 210 B 文本 "stale preopt"）。修复：`lineage_rg34xxsp.mk` 加
  `PRODUCT_SYSTEM_SERVER_JARS := org.lineageos.platform com.android.location.provider services`
  `PRODUCT_UPDATABLE_SYSTEM_SERVER_JARS := com.android.permission:service-permission com.android.ipsec:android.net.ipsec.ike`
  → 真实 odex 29.5 MB。
- **prop.default 销号**：8 项全在 `vendor.prop:49-57`，`live-allprops` 8/8 生效，不再搬 `prop.default`。
- **local_manifests 嵌套修复**：实测 LineageOS 18.1 lunch **不跟 symlink 设备树**（`Device rg34xxsp not found`，TARGET_PRODUCT 回落 aosp_arm）。最终删掉 `<linkfile>`，改 `project path=external/anbernic-rg34xxsp-repo`，由 `sync-device-tree.sh` rsync 成真实 `device/anbernic/rg34xxsp`。
- 报告：`docs/V1.1-M2-REPORT.md`。

### 5.5 v1.1-M3 阶段1（initramfs 脱耦 + clean build，2026-12-20~21）
- 真实 `release-b3-final/initrd.img` 是 **35 条 cpio = 26 文件 + 9 目录**（1,906,353 B，sha `19cc620d…`；解压 newc 4,339,512 B，`0d9a5cce…`）。M2 清点说的 "active 30" 是错的：其中 5 项（3× avb pubkey、cardfiles/dsh-glprobe2、cardfiles/dsh-joymouse）+ 14 个旧备份**都没进包**。
- `tools/install-initrd.sh` 重写为**只从 OUT_STAGE_DIR / repo / build helper 三源装配**，`tools/initramfs-manifest.tsv` 35 行逐条锁定 path/mode/size/sha256。空 staging 用旧 out 复建 → 与 reference **逐字节相同**（含 gzip 头 mtime 1797596721）。
- **零缓存 clean build**：全新 `OUT_DIR=out-v11-clean` + 全新 ccache，`m -j8 systemimage productimage systemextimage vendorimage superimage check-vintf-all sepolicy_tests` → exit 0、`build completed successfully (01:17:34)`、`check-vintf-all=COMPATIBLE`。跨多次中断（Harness 重启 ×4 + Windows 重装）累计 m 用时 4h41m16s。
- **⚠️ 结论：clean build 不是旧 out 的逐字节复现**。全量 3,123 文件：2,517 same / **606 diff** / 7 only-old；build fingerprint `root12202236→root12212046`；initrd 35 条里 **13 条 sha 变**（init.android 2,089,984→2,090,016 等）。
- 报告：`docs/V1.1-M3-CLEANBUILD-REPORT.md`。

### 5.6 v1.1-M3 阶段2（sd199 + install-initrd clean 模式，2026-12-22）
- **睡死根因（重要）**：三次失败日志（`kmsg-51ce5767`/`ee8a711a`/`e74278c7`，含 stage-sd198-b3 原版基线复测）共同模式 —— `SD198: mode0 disconnect rc=0` 之后 **1–3 秒 Android WifiService 自动抢连**（`wlan0: authenticate → associated`）撞进 `PM: suspend entry`。**不是 clean build 回归**：原版 sd198 基线（p4=`191fe41f…`）也睡死 → sd198 的「46 min 16/16」不能稳定复现。
- **sd199**（文件仍是 `device/anbernic/rg34xxsp/init/dsh-sd198.sh`，服务名/rc 路径不变，74 行/3,030 B/sha `998bb14b…`）：`Setting power mode 0` → `settings get global wifi_on`，仅 `=1` 时写 `RESTORE_FLAG=/data/local/tmp/dsh_wifi_restore` → `wpa_cli disconnect` → **`/system/bin/svc wifi disable`**（彻底关 WifiService 重连引擎，封死 5 秒窗口）→ 打 `SD199: mode0 wifi_on=1 disc_rc=… svc_disable_rc=… elapsed_ms=…`；亮屏仅当 flag 存在 → `svc wifi enable` 并清 flag；开机若见 flag（休眠断电）自动 `svc wifi enable`；手动关 WiFi（wifi_on≠1）只打 `SD199: mode0 skip (wifi_on=…)`，绝不擅开。
- **install-initrd 默认模式**：35 条结构（26+9）/path/mode 强制一致；**仅 `repo:` 5 条静态源校精确 size/sha256**；`out:`16 + `build:`5 编译产物改为打印实际 size/sha + 非空 + ELF（*.apk 查 ZIP magic）；`--strict-ref-sha` 保留旧逐字节核对。
- **Clean 全包**：`out-v11-clean` 增量重编 `m -j8 vendorimage superimage check-vintf-all` → 34:21、exit 0、COMPATIBLE；`super.raw.img` 4,294,967,296 B sha `ce21c20c…`；`initrd.img` 1,906,309 B sha `fa46cf9d…`；`super.img` 1,348,471,448 B `0517bebe…`。
- 成套双刷完成（p4 读回 `ce21c20c…` MATCH、G:\initrd=`fa46…`、Image/boot.scr/2DTB 未变）。
- **未完成**：sd199 的上机验收（见 §6）。

---

## 6. 已知问题与未完成项（接手优先处理）

### 6.1 【最高】sd199 尚未上机验收

最后状态（2026-12-22）是「Clean 全包 + sd199 已刷入卡，等用户上机」。**没有任何一条 sd199 的真机日志**。验收标准：

1. **29.5 MB 真 `services.odex` 正常进桌面，无 ART 崩溃**；
2. WiFi 联网后连续做 **4–6 轮**「自动息屏 / 合盖 / 电源键息屏 → 等 20–60 秒 → 唤醒」，`kmsg` 必须满足：
   - `SD199: mode0 wifi_on=1 disc_rc=0 svc_disable_rc=0 …` 出现；
   - mode0 之后 **`wlan0: authenticate` 出现 0 次**（关键指标）；
   - `PM: suspend-to-idle` / `PM: resume from suspend-to-idle` 100% 成对返回；
   - 每次亮屏有 `SD199: mode2 svc_enable_rc=0` 且 WiFi 自动重连；
3. **手动关闭 WiFi 后息屏再亮屏 → WiFi 保持关闭**（kmsg 应只有 `SD199: mode0 skip (wifi_on=0)`，无 svc enable）。

若 sd199 仍失败：先用原版 `stage-sd198-b3` 基线做对照（历史上同样会睡死），确认是 sd198 系列通病而非 sd199 回归；再考虑内核侧（rtw88 suspend 路径）或框架侧（禁 WifiService 自动重连）。

### 6.2 clean build 与旧 out 非逐字节一致（已判定可接受）
606/3,123 文件 hash 不同源于 build date/fingerprint/build-id，属正常；`docs/V1.1-M3-CLEANBUILD-REPORT.md §3.2` 有逐项清单。如果要求字节级复现，需要固定 `BUILD_DATETIME`/`BUILD_NUMBER` 并处理编译器 build-id（未验证）。

### 6.3 其它
- 历史提交（v1.0 的 `4eda4f5`/`c6ce4d5`/`e6b793b`）里 `dsh-skip-suw.sh:155` 与 `patches/patch-skip-suw.py` 仍含 **ADB 公钥**（尾注 `LinOcean@LIBERTYLIN`）。当前 HEAD 已脱敏，仅公钥非私钥；如要彻底清除需 `git filter-repo` 重写历史（会改所有 hash）并 force push。
- 仓库不含 `Image`/`super.img`/`initrd.img` 等二进制（`.gitignore`），任何"从 GitHub 直接刷"的想法都不成立，必须重编。
- `docs/B3-GRADUATION-REPORT.md §2` 的 v1.1 待办项已在 M1/M2/M3 中完成大部分，但报告本身未回填，读时以 `docs/V1.1-M3-STAGE2-REPORT.md` 为准。
- 旧文档 `docs/F-DRIVE-INVENTORY.md`、`docs/INITRAMFS-EMBED-INVENTORY.md` 是历史时点快照（路径/文件数已过期），仅作参考。

---

## 7. 踩坑清单（按被坑概率排序，都是真金白银）

1. **`repo sync` 用空值 proxy 会"卡死"**：git 配置里 `http.https://android.googlesource.com/.proxy` 空字符串 = 明确禁止代理 → 全部 SYN-SENT。检查 `git config --global --get-regexp 'http\..*proxy'` 并 `--unset-all` 后重新 `--add`。判断 sync 是否在动：`ss -tn | awk 'NR>1{print $1}' | sort | uniq -c` 有 ESTAB 才是真的。
2. **设备树不能是 symlink**：LineageOS 18.1 product discovery 不跟 linkfile，`lunch` 报 `Device rg34xxsp not found` 且 `TARGET_PRODUCT=aosp_arm`。必须 `sync-device-tree.sh` 成 real dir。
3. **initrd cpio 的 mode 必须带 `S_IFREG`**：只写 `0755` 会"解包成功但零落盘"（文件根本不出现在 rootfs）。
4. **`services.odex` 210 B / "stale preopt"**：不是编不出来，是 `dexpreopt.config` 的 `SystemServerJars=[]`。要设 `PRODUCT_SYSTEM_SERVER_JARS`（见 §5.4）。
5. **SELinux contexts 必须在 device 树里**：`vendor_service_contexts`/`vendor_hwservice_contexts` 手工放 out 的话，clean build 会退回 m4 的 379/2,636 B，导致 `checkfc`/服务域错误。放 `device/anbernic/rg34xxsp/sepolicy/vendor/`。
6. **U-Boot 只认 DOS 分区表**：必须 hybrid MBR + GPT；且 GPT `table-length: 8`（默认 128 会覆盖 sector 16 的 SPL）。
7. **`mk-sdcard.sh` 的 boot 分区默认 64 MiB 装不下 67 MB Image**：报 `cp: error writing '/tmp/sdcard-boot/Image': No space left on device`（不是宿主没空间！）。加 `--boot-mib 96`。
8. **`m` 的 build number 跨天会触发全量重编**：`out/soong/build_number.txt` 与 `build_date.txt` 每次 lunch 会按当天时间刷新 → `ro.build.fingerprint` 变 → 15k+ 步重编。做增量时先备份/恢复这两个文件并 `export BUILD_NUMBER=… BUILD_DATETIME=…`。
9. **Harness/进程被强杀会留 0 字节 `.o`/`.a`**：下一次 `m` 报 `undefined symbol main` 或 go syntax error 这种"假失败"。处理：`find out -type f -size 0 -print > 清单; find out -type f -size 0 -delete` 后重跑。
10. **`tinymix`/`tinyplay` 不在 `m systemimage` 的目标里**：clean build 后 `system/bin` 没有它们，而 initrd manifest 需要 → `install-initrd.sh` 报 missing。`m` 时显式加这两个 target。
11. **`install-initrd.sh` 的 reference sha 不能拿来校 clean build 的产物**：out/build 文件跨 build 必变（13/35 条），默认模式只校 `repo:` 源；要逐字节核对用 `--strict-ref-sha`。
12. **睡死真正机制**：`wpa_cli disconnect` 只断链，WifiService 会在 ~5 秒的 suspend 窗口内自动 `authenticate`，然后挂进 `PM: suspend entry`。必须 `svc wifi disable` 关掉重连引擎（sd199 的核心）。
13. **`svc wifi` 在 root 下可用**：`/system/bin/svc` 是 shell wrapper → `cmd wifi set-wifi-enabled enabled|disabled`；`WifiShellCommand` 把 `set-wifi-enabled` 列为 NON_PRIVILEGED，AppOps 对 `uid==ROOT_UID` 直接放行（`verifyAndGetBypass`）。脚本里用绝对路径 `/system/bin/svc`、`/system/bin/settings`。
14. **GitHub 推送**：本机全局 git 配的 `127.0.0.1:12147` 代理已失效；用 `-c http.proxy=http://127.0.0.1:12000 -c https.proxy=http://127.0.0.1:12000`，凭据走 `gh auth setup-git`（gh 已登录 `fotlim`）。
15. **WSL ext4.vhdx 压缩**：`diskpart compact vdisk` 在 vhdx 被 attach 时会报 `ERROR_SHARING_VIOLATION`；先 `Dismount-DiskImage -ImagePath <vhdx>`，若仍占用则 `Stop-Service wslservice -Force` → 杀进程 → `Start-Service wslservice`。`fstrim -av` 后（`.wslconfig` 有 `sparseVhd=true` 时）vhdx 会自动收缩。
16. **Windows 拒绝 raw 写可移动介质**：所以流程是「WSL 生成 img → Rufus DD 模式写卡」，不要在 Windows 直接 `dd` U 盘。整卡写要用管理员 + 先 `diskpart clean` 卸载卷。
17. **PowerShell 读大文件/大偏移别用 `[Math]::Min(int, [long])`**：会选 Int32 重载并抛"值对于 Int32 太大"，用 `$chunk = if($remain -lt 16MB){[int]$remain}else{16MB}`。
18. **`Start-Process -Verb RunAs` 不能和 `-RedirectStandardOutput/Error` 同用**（参数集冲突）。
19. **`sha256sum -c` 的清单被 PowerShell 写成 CRLF 会全部 FAILED**：用 WSL 里的 `sha256sum ... > SHA256SUMS.txt` 生成（LF）。
20. **`git apply --check` 的假绿**：旧 `apply-aosp-patches.sh` 曾无条件 `ok=$((ok+1))`；现版本已改为逐 repo `git apply --reverse --check`，输出 `16 patches in 10 repos, 0 failures`。

---

## 8. 上机调试方法（没有串口也能查）

- **日志通道**：`tools/debug-init` 是自定义 `/init`，开机把 `dmesg`、`/dev/kmsg` 全量、`/proc/*` 快照、`ran-<bootid>.txt`（心跳/启动 trace）写到 **卡上 `DEBUG/` 目录**（`$CARD/DEBUG/`）。开机后拔卡插电脑即可读。
- **命名**：`kmsg-<8hex>.txt`（内核日志，最重要）、`dmesg-<8hex>.txt`、`ran-<8hex>.txt`（debug-init 心跳，判断是否整机挂死）、`meta-*.txt`（上一轮从 /metadata 回传的探针）。
- **判读睡死**：
  - 看 `PM: suspend entry` / `PM: suspend exit` / `PM: suspend-to-idle` / `PM: resume from suspend-to-idle` / `Waking up from Asleep` / `WAKE_REASON_*`。
  - "睡死"典型：`Going to sleep` → `PM: suspend entry` → `Filesystems sync` → `Freezing user space processes aborted` → exit → **第二次 entry 后无日志**（老式）；或 mode0 后 wlan0 抢连 → 无 entry（sd198/sd199 观察到的变体）。
  - `ran-*.txt` 的 `tb: up=…` 心跳停止的时刻 = 整机真正冻住的时刻。
- **注意 kmsg 丢失**：debug-init 的 kmsg 写入每 200 ms 才 `fsync`，最后 <200 ms 的日志可能丢；不要把"最后一行"当绝对真相。
- **刷机前必清 `DEBUG/`**：否则 FAT 分区写满，`cp initrd.img` 直接 I/O error 并留下截断文件。

---

## 9. 关键校验值（回归基线）

| 项 | 值 |
|---|---|
| `first_stage_init.cpp` | 337 行 / md5 `662c1ce74ea2f0bdd6e45f9c5599727b` |
| `services.odex`（arm64） | 29,547,448 B / sha `270e877a162ba2dddb2071c4d5a3f353e7f855301cb06bffc4bcde17f5fa3394` |
| `services.vdex` | 140,520 B / sha `0e64316b4ee06df5e93ff07658666e118db9bf17844c23db56917bda9214f074` |
| `services.art`（旧 out） | 2,244,608 B / `ade8607f…`；clean build 为 2,240,512 B / `c1a92d3b…`（允许差异） |
| `vendor_service_contexts` | 19,272 B / 257 行 / `0af3bc029d04057aec0036b7cd3ed01af9a0b37624f424a52d62763f8bcbe44a` |
| `vendor_hwservice_contexts` | 11,320 B / 108 行 / `1f2332e5ad22cbfb545bff82c2c7fb276c84c1176eb3cf3b497c7bf43fe6bf32` |
| `initrd.img`（reference） | 1,906,353 B / `19cc620ddc9ac20449e5a14b75d6d9e13b4e2d29f5226ec64b90ca0024d335b9`，35 条 cpio |
| `initrd.img`（clean build） | 1,906,309 B / `fa46cf9dd1a78a36918d8d13dae10b1f1058bbeb994a42cdc352b683a38671e8` |
| VINTF | `check-vintf-all` → `COMPATIBLE`；`vendor/etc/vintf/manifest.xml` 11 个 HAL |
| super 分区 | 必须正好 `4,294,967,296` B，`lpdump` 应有 4 个逻辑分区 |

---

## 10. 文档索引（都在 GitHub 仓库 `docs/`）

| 文档 | 内容 |
|---|---|
| `docs/BUILD.md` | **从零构建 8 步 + 刷机 + 卡启动**（最实用） |
| `docs/HARDWARE.md` | 真机硬件实测：引脚/面板/PMIC/存储/无线 |
| `docs/B3-GRADUATION-REPORT.md` | v1.0 毕业报告（含 v1.1 待办原始列表） |
| `docs/V1.1-M1-REPORT.md` | 脱敏 / 路径参数化 / 外部依赖 pin |
| `docs/V1.1-M2-REPORT.md` | SELinux contexts / services dexpreopt / prop.default |
| `docs/V1.1-M3-CLEANBUILD-REPORT.md` | initramfs 脱耦、零缓存 clean build、非逐字节复现证据 |
| `docs/V1.1-M3-STAGE2-REPORT.md` | **sd199 / install-initrd clean 模式 / Clean 全包双刷**（最新） |
| `docs/INITRAMFS-EMBED-INVENTORY.md` | 旧的 initramfs 清点（M2 时点，顶部有 M3 修正） |
| `docs/JOURNEY.md` / `docs/ISSUES.md` | 开发历程 / 问题台账（历史长文） |
| `docs/PORTING.md` | 还缺哪些 HAL、验收标准 |

历史专题（sd1xx 到 sd198 的实验记录）在 `docs/` 下以 `PM-*.md`、`WIFI-*.md`、`BATCH2-REPORT.md` 等命名，可按需检索。

---

## 11. 术语表

| 术语 | 含义 |
|---|---|
| `sdNNN` | 第 NNN 次「编包 + 写卡 + 上机」的迭代编号（sd198 是 v1.0 毕业包，sd199 是当前待验收） |
| `dsh-joymouse` | 摇杆→鼠标的静态二进制，开机由 init 拉起 |
| `debug-init` | 自定义 `/init`，负责开机快照日志到卡 DEBUG/ 后 exec `/init.android` |
| `install-initrd` | 从 out/repo/helper 三源装配 external `initrd.img` 的脚本 |
| `stage-vX.Y-*` | 某一轮归档目录（system/vendor/super/initrd + SHA256SUMS），本机已清理，重建时自行生成 |
| `RESTORE_FLAG` | sd199 的 `/data/local/tmp/dsh_wifi_restore`，标记"息屏时关过 WiFi"，用于断电后开机恢复 |
| hybrid MBR | 混合分区表：sector 0 的 0x0C + 0xEE，兼顾 U-Boot(只认 MBR) 与 Android(需要 GPT by-name) |

---

## 12. 重置电脑后的恢复清单（给用户）

1. 装 WSL2 + Ubuntu 22.04（`wsl --install -d Ubuntu-22.04`），确认 `wsl -l -v` 是 VERSION 2。
2. 按 §3.1 装依赖、`repo` 工具；配置代理。
3. `git clone https://github.com/fotlim/android_device_anbernic_rg34xxsp_h700_lineage.git`
4. 按 §3.2 的 8 步构建；内核按 §3.3 单独编。
5. 用 §3.4 的 `mk-sdcard.sh` 做卡（记住 `--boot-mib 96`）。
6. 上机后先把 `DEBUG/` 日志读出来对照 §8。

> 需要历史开发记录时：GitHub 仓库的 commit 历史 + `docs/` 下各期报告 + 本文档 §5 的浓缩时间线，三者合起来就是完整记录。本机原有 `D:\KnowledgeBase` 知识库若在重置中保留，可再查 `AI记忆/项目现状/RG34XXSP.md`（更细的逐日实验数据）。
