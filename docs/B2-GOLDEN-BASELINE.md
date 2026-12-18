# B2 黄金基线 — stage-sd187-b2c（2026-12-18 封存）

- 基线目录：`F:\rg34xxsp\stage-sd187-b2c\`
- 写卡用的两个文件：
  - `super.raw.img` 4,294,967,296 B，sha256 `4c960aec1237ac13c9edccec754da5ed7ced9fecb6b063c2ffaa6a5eff09c63a`
  - `initrd.img` 1,937,826 B，sha256 `a5222d33507789048858a05700fc87b3b3532e9ae3c09cb9fd442af9f9366215`
- 存档同目录：`super.img` 1,344,285,392 B。sha `7af5d668…`；`SHA256SUMS.txt`；`GOLDEN-B2-BASELINE.txt`。
- boot 验证：c80c634e — `SurfaceFlinger: Boot is finished (89542 ms)` → `sys.boot_completed=1` → 60s 自动息屏。
- 功能回执：用户全功能实测 4 项正常，详见 `docs/BATCH2-FINAL-REGRESSION.md`。
- 代码点：b2-clean-super 分支（sd186-b2b `4f8d489` 32-bit EGL + sd187-b2c `bd3f565` FEATURE_WIFI + docs）。
- 回滚底牌：`F:\rg34xxsp\backup-sd184-good\`（C 阶段 sd184）原样保留。
- 作废：stage-sd185-b2（0ccada95…，首启卡死）、stage-sd186-b2b（3a41a9dc…，phase 550 NPE）。
