# /root/initramfs-embed 清点（v1.1-M2，2026-12-20）

> **v1.1-M3 实测修正（2026-12-20）**：`gzip -dc release-b3-final/initrd.img | cpio -tv`
> 实际只有 **35 条 = 26 文件 + 9 目录**（未压缩 newc 4,339,512 B，sha256 `0d9a5cce…`；
> 文件 1,906,353 B，sha256 `19cc620d…`）。本文的「active 30」不是实际打包清单：其中
> 25 个文件入了包（`fstab.rg34xxsp` 另派生 `first_stage_ramdisk/fstab.rg34xxsp` 1 条），
> **未入包 5 个是 3 个 `avb/*.avbpubkey`、`cardfiles/dsh-glprobe2`、`cardfiles/dsh-joymouse`**；
> 14 个 old backup 也未入包。`vendor-overlay/*` 与 `dshsysapp/*` 大多数确实在 cpio 里。
> 实际白名单以 `tools/initramfs-manifest.tsv`（35 行）为准，见 `docs/V1.1-M3-CLEANBUILD-REPORT.md`。


实际 `find /root/initramfs-embed -type f` = **44 files / 33,578,428 B**：**30 active（5,011,428 B）+ 14 old backup（28,567,000 B）**。
此前 M1 说的 31 个是 `find -maxdepth 2` 的不完整口径，不成立；本轮按全量 44 清点。


## Active 30 来源分类


### A. AOSP out 完全同字节（18）

- `avb/q-developer-gsi.avbpubkey` — 1032 B — `e53f344beb2646b4…` — AOSP out
- `avb/r-developer-gsi.avbpubkey` — 1032 B — `771cb4a48c41942f…` — AOSP out
- `avb/s-developer-gsi.avbpubkey` — 1032 B — `162e40cf394ab8a1…` — AOSP out
- `dshsysapp/DshFallbackHome.apk` — 20894 B — `6ee6e1f653970a06…` — AOSP out
- `dshsysapp/DshJoyConfig.apk` — 20894 B — `1a9cc2003d66b3ea…` — AOSP out
- `dshsysapp/android.software.app_widgets.xml` — 82 B — `198c94a828393adb…` — AOSP out
- `dshsysapp/libwebviewchromium_plat_support.so` — 16728 B — `d92d73875099c1a3…` — AOSP out
- `dshsysapp/tinymix` — 16352 B — `5e12c568ab517dc9…` — AOSP out
- `dshsysapp/tinyplay` — 11920 B — `567f6bac84c6e536…` — AOSP out
- `init.android` — 2089984 B — `745361241d34b106…` — AOSP out
- `vendor-overlay/bin/hw/android.hardware.graphics.allocator@4.0-service.minigbm` — 77648 B — `8623e94ef17f6418…` — AOSP out
- `vendor-overlay/lib/hw/audio.primary.rg34xxsp.so` — 24276 B — `77dc9161e912d1e1…` — AOSP out
- `vendor-overlay/lib64/hw/android.hardware.graphics.mapper@4.0-impl.minigbm.so` — 199640 B — `f8249c863adf45e6…` — AOSP out
- `vendor-overlay/lib64/hw/android.hardware.health@2.0-impl-2.1.so` — 78576 B — `8d158fb7031a3034…` — AOSP out
- `vendor-overlay/lib64/hw/android.hardware.memtrack@1.0-impl.so` — 16504 B — `6401adc5381e38bc…` — AOSP out
- `vendor-overlay/lib64/hw/audio.primary.rg34xxsp.so` — 42288 B — `44b2fc572af16d69…` — AOSP out
- `vendor-overlay/lib64/hw/gralloc.minigbm.so` — 80656 B — `f6775fa794184d31…` — AOSP out
- `vendor-overlay/lib64/hw/hwcomposer.drm_minigbm.so` — 192288 B — `5ca27f895ed414ea…` — AOSP out

### B. repo 源/device 件，且 out 同字节（5）

- `dshsysapp/Vendor_484b_Product_14df.kl` — 2102 B — `163fae97be40e472…` — repo device/prebuilt + out
- `dshsysapp/drmserver` — 51748 B — `aa0ee504e6b63e7f…` — repo device/prebuilt + out
- `fstab.rg34xxsp` — 1904 B — `b268843efcb035b1…` — repo device/prebuilt + out
- `vendor-overlay/bin/hw/android.hardware.graphics.composer@2.1-service` — 76320 B — `69af1dbc4cef156d…` — repo device/prebuilt + out
- `vendor-overlay/lib64/hw/memtrack.default.so` — 11328 B — `064985204ddead81…` — repo device/prebuilt + out

### C. repo 有源/构建脚本，但当前 out 无同字节（6）

- `cardfiles/dsh-glprobe2` — 24776 B — `c0057d3bdd0b4e34…` — repo patches/gl-probe/probe_ahb.c，tools/build-gl-probe.sh 的 OUT_CARD 目标
- `dshsysapp/dsh-joymouse` — 555056 B — `263aecfa1784e979…` — repo device/anbernic/rg34xxsp/dsh-joymouse/joymouse.c 的旧静态构建（源在仓库；当前 out 20616 动态构建不同）
- `init` — 695296 B — `eb00d548e2ca8973…` — repo tools/debug-init/debug-init.c，由 tools/debug-init/build.sh 编译（-static -O2）
- `vendor-overlay/bin/hw/dsh-glprobe` — 20448 B — `5fca1567a36d7f41…` — repo patches/gl-probe/probe.c，tools/build-gl-probe.sh 的 OUT_EMBED 目标
- `vendor-overlay/bin/hw/dsh-hwcprobe` — 12312 B — `4e25153ac7ba5f9e…` — repo patches/hwc-probe/probe.c，tools/build-hwc-probe.sh 的 OUT_EMBED 目标
- `vendor-overlay/bin/hw/dsh-wifi-stub` — 17136 B — `104c514afa60e2d0…` — repo patches/wifi-stub/wifi_stub.cpp，tools/build-wifi-stub.sh 的 DST 目标

### D. 未入仓/无主孤儿（1）

- `cardfiles/dsh-joymouse` — 651176 B — `15c4ae8d405eaad7…` — 未发现 build-*.sh/文档/源码对应：无主遗留副本（651176 B，静态）——建议 M3 删除或确认来源

## 14 个旧备份（非 active，不计入 30）

- `vendor-overlay/android.hardware.graphics.allocator@4.0-service.minigbm.gpubak` — 77624 B — `71a35656758e6091…` — old backup
- `vendor-overlay/android.hardware.graphics.mapper@4.0-impl.minigbm.so.gpubak` — 199664 B — `a159cfc3a423d874…` — old backup
- `vendor-overlay/gralloc.minigbm.so.gpubak` — 80648 B — `780b5dfd48392ebf…` — old backup
- `vendor-overlay/hwcomposer.drm_minigbm.so.gpubak` — 192288 B — `5ca27f895ed414ea…` — old backup
- `vendor-overlay/libglapi.so.mesa20bak` — 341920 B — `17cba1f94a0ceb16…` — old backup
- `vendor-overlay/libglapi.so.mesa23bak` — 1239224 B — `1d48d31c07e6ba46…` — old backup
- `vendor-overlay/mesa_egl.so.bak` — 130744 B — `1618319c3c31dd58…` — old backup
- `vendor-overlay/mesa_egl.so.mesa20bak` — 130744 B — `1618319c3c31dd58…` — old backup
- `vendor-overlay/mesa_egl.so.mesa23bak` — 1430312 B — `566b6beeee7fa934…` — old backup
- `vendor-overlay/mesa_glesv2.so.bak` — 130744 B — `1618319c3c31dd58…` — old backup
- `vendor-overlay/mesa_glesv2.so.mesa20bak` — 130744 B — `1618319c3c31dd58…` — old backup
- `vendor-overlay/mesa_glesv2.so.mesa23bak` — 242144 B — `9fb78c72241b32ee…` — old backup
- `vendor-overlay/mesa_panfrost_dri.so.mesa20bak` — 9591776 B — `6dc25609cc6c5f55…` — old backup
- `vendor-overlay/mesa_panfrost_dri.so.mesa23bak` — 14648424 B — `e384e7aa931237d6…` — old backup

## 第三方无 /root/initramfs-embed 时如何从零打包

1. AOSP out 18 项：`m systemimage`/`m` 已产出同名 `out/target/product/rg34xxsp/{ramdisk, system, vendor,...}`：按表逐项复制到 staging 目录的相应相对路径（`init.android` 在 `out/.../ramdisk/init`，`avb/*` 在 ramdisk，其余同名 grep 可查）。
2. repo 5 项：从 `device/anbernic/rg34xxsp/{fstab.rg34xxsp,keylayout/...,prebuilt/restored/...}` 取；`drmserver`/composer/memtrack 可由 out 或预置同字节。
3. repo-source 6 项：`tools/debug-init/build.sh -o <staging>/init`；`tools/build-gl-probe.sh`、`build-hwc-probe.sh`、`build-wifi-stub.sh` 重编；`dshsysapp/dsh-joymouse` 由 `device/.../dsh-joymouse` source 的静态构建（旧 555,056 字节；脚本命令见 HANDOVER）。
4. 1 orphan `cardfiles/dsh-joymouse` 无来源：M3 需 M3 owner 决定删除或确认；若保持 v1.0 位级可暂留但在发布中标识未知来源。
5. 14 个 `*.bak/*.gpubak/*.mesa20bak/*.mesa23bak` 只是旧备份：M3 应不打包，干净 staging 由 active30 白名单重建。
6. 打包入口 `tools/make-initrd.py --gzip --out ...` 的 ADD 需按白名单逐条 include：manifest 可写成 `SHA256` 列表（现有 verify-artifacts 快照 `docs/archive/artifact-hashes-b3-snapshot.txt` 包含 active+部分旧路径，只能当历史）。
7. 当前 `tools/install-initrd.sh` 仍假设整个 `/root/initramfs-embed` + 31/44 unmanifested：M3 要把 staging manifest 入 repo（建议 `tools/initramfs-manifest.tsv`：relpath,size,sha256,source）。

> 2026-12-20 v1.1-M3：以上第 7 条已过期——`tools/install-initrd.sh` 已改为只从 OUT_STAGE_DIR / repo / helper build 装配，并强制校验 `tools/initramfs-manifest.tsv`。本文仅作 M2 时点记录保留。
