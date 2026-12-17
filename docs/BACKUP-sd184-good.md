# sd184 回退底牌 — backup-sd184-good

- 创建时间：2026-12-17 16:13 +08:00（B 阶段启动，C 阶段正式验收通过后）
- 用途：B 阶段任何改动翻车时秒回 C 阶段终极好版本 sd184。
- 目录：`F:\rg34xxsp\backup-sd184-good\`
- `Image`：67,287,048 B，sha256 `204126ffb75baf70de32113bc158d30cdfc930768f674d97dfe4d30dac8103a7`
- `initrd.img`：25,817,195 B，sha256 `c91cacdef35c17510b1015a322d3514ca4c587a4faa9ae260f038839f11f5b28`
- 同目录另有 `boot.scr`、两份 DTB 和 `SHA256SUMS.txt`（全部逐项 sha256 已验 ALL OK）。
- 回退：把本目录 `Image` + `initrd.img` 覆盖回 `G:\`，按 `SHA256SUMS.txt` 核哈希；`boot.scr`/DTB 没改。
- 另：`/root/repo` worktree clean（commit 986e499，B1 前）。
