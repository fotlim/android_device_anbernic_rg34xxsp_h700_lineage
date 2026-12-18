# B 阶段 Batch 2 补丁（sd186-b2b）— 32-bit zygote EGL 驱动回补

- 日期：2026-12-18 12:34–13:25
- 前置：sd185-b2（super 0ccada95…）首启卡 debug-init 屏；清 /data dalvik-cache+idmap 后仍卡（reboot 49fd5965）。
- 状态：**修复已编包并写卡（G 已 Eject），等用户插卡冷启。**

## 1. 真根因（tombstone 实锤）

- 新 boot（`ran-49fd5965.txt` / `kmsg-49fd5965.txt`，04:25–04:30 UTC）仍是 zygote SIGABRT 循环。
- 从 p5 userdata 读出本轮 17 个 tombstone，全部是 `ABI: 'arm'`、同一句：
  ```
  Abort message: 'couldn't find an OpenGL ES implementation, make sure you set
  ro.hardware.egl or ro.board.platform'
  ```
  栈：#04 `libEGL.so (android::Loader::open+852)` → #06 `eglGetDisplay` →
  #08 `com.android.internal.os.ZygoteInit.preload+516` → zygote。
- 设备 `ro.hardware.egl=swiftshader`、`ro.zygote=zygote64_32`。Android 11 的 `Loader.cpp`
  在 32-bit 进程里只搜 **`/vendor/lib/egl`、`/system/lib/egl`**（LP64 才搜 lib64）。
- B2 把 external/swiftshader 的 `libEGL_swiftshader` / `libGLESv2_swiftshader` 两个
  product 包 `enabled:false`，只放 64-bit Mesa prebuilt 到 `/vendor/lib64/egl/`；
  vendor 里没有 `/lib/egl` 目录。zygote_secondary = app_process32（ABI arm）在
  ZygoteInit.preload 调 eglGetDisplay 直接 LOG_ALWAYS_FATAL；其
  `onrestart restart zygote` 再把 64-bit zygote 杀掉 → 往复循环。
- 旧 sd184 的 super 里 `/lib/egl` 有 32-bit `libEGL_swiftshader.so` 1,769,052 B、
  `libGLESv2_swiftshader.so` 11,211,276 B（sha 04e1c10d…、ebd43533…）。sd184 当时
  32-bit 走源生 SwiftShader、64-bit 被 first-stage mesa overlay 顶掉；B2 撤 overlay 时
  漏了 32-bit 这份。

## 2. 修复（device tree）

- 新增 `device/anbernic/rg34xxsp/prebuilt/swiftshader32/`：
  - `libEGL_swiftshader.so`（1,769,052 B, sha 04e1c10d…，原字节）
  - `libGLESv2_swiftshader.so`（11,211,276 B, sha ebd43533…，原字节）
  - `Android.bp`：两个 cc_prebuilt_library_shared，`compile_multilib:"32"`、`vendor:true`、
    `relative_install_path:"egl"`、`check_elf_files:false`、`strip:{none:true}`。
- `device.mk` B2 mesa 块后加 `PRODUCT_PACKAGES += swiftshader32_libEGL_swiftshader
  swiftshader32_libGLESv2_swiftshader`。64-bit 仍是 Mesa；64-bit SwiftShader 保持 disabled。
- 构建：`m -j8 vendorimage` 05:10 成功；`m -j8 superimage` 01:11 成功。
  - 新 vendor：`/lib/egl/{libEGL_swiftshader.so,libGLESv2_swiftshader.so}` 在位（已从
    super.raw 抽 vendor 分区 debugfs 验证）；`/lib64/egl` 仍是 Mesa 两件。

## 3. 新产物 / 写卡

| 文件 | 大小 | sha256 |
|---|---:|---|
| `F:\rg34xxsp\stage-sd186-b2b\super.img` | 1,344,285,392 B | `3a41a9dc3656abbf94c12419249f096421dc43826409aa41ae2ea62fd22b0685` |
| `F:\rg34xxsp\stage-sd186-b2b\super.raw.img` | 4,294,967,296 B | `b6d5b1f48bfa5d9cda21ba40057d9241af68806d4a1069b1efb7c53bf906a10f` |
| `F:\rg34xxsp\stage-sd186-b2b\initrd.img` | 1,937,826 B | `a5222d33507789048858a05700fc87b3b3532e9ae3c09cb9fd442af9f9366215`（未改） |

- 写前：`_b2b_writeprecheck.txt` — G=Disk3 Partition1；GPT sig EFI PART；p4 name=super
  firstSector=567296 lastSector=8955903 sectors=8388608 startBytes=290455552 sizeBytes=4294967296；
  P4_CHECKS True / PRECHECK_PASS=True。
- 写：`_b2b_write_p4.ps1` @290,455,552 写 4,294,967,296 B，218.6 s。
- 读回：`_b2b_p4_verify_final.txt` sha=`b6d5b1f4…` MATCH=True，block compare 全等
  （第一次同轮哈希曾瞬时读到 af58…，同轮逐块比较全等；随即单独重算即 b6d5…）。
- Write-VolumeCache → Shell Eject → G gone。等用户插卡冷启。

## 4. 备注

- 12:22 清的 dalvik-cache/idmap 不是死因（清了也好）；sd185-b2 的 Dex checksum 噪声
  与 zygote 无关，不再深入。
- sd185-b2 旧 stage（`0ccada95…`）作废，不要再用。回滚仍是 sd184 备份。

---

13:42 上机回执：`ran-27c4cd72` 确认 EGL 修复生效（无 zygote SIGABRT / EGL abort），
进入 system_server 后卡在 phase 550（WifiManager null）→ 见 `BATCH2C-FIX-REPORT.md`（sd187-b2c）。
