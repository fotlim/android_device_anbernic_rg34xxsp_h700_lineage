# sd177 回退底牌 — backup-sd177-good

- 创建时间：2026-12-16 17:39 +08:00
- 用途：sd178 调试内核翻车时秒级回退到已知完好 sd177（audio 主线已验收通过）。
- 目录：`F:\rg34xxsp\backup-sd177-good\`
- `Image`：35,764,232 B，sha256 `fa57280fd8eb77e7d51bfc69afc22ae74849f5f513351a27df0abdf0a729a019`
  （= `F:\rg34xxsp\bootfiles\Image` = `G:\Image`，三者一致）
- `initrd.img`：25,816,742 B，sha256 `0256b90a2b70d9aa57485e2f7094fbfd003d0c3a9f61f364fca41764452379f1`
  （= `stage-sd138/initrd.img` = `G:\initrd.img`）
- 同目录另有 `boot.scr`、两份 DTB 和 `SHA256SUMS.txt`（全部文件逐项 sha256）。
- 回退：执行 `F:\rg34xxsp\stage-sd178\flash-sd178.ps1` 之前，若 sd178 翻车 → 把本目录
  `Image` + `initrd.img` 覆盖回 `G:\` 即可；`SHA256SUMS.txt` 用 `Get-FileHash` 对得上才算。
