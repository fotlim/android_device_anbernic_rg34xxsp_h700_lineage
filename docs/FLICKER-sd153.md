# 闪屏根因与修复（sd153）· 2026-11-23

## 现象
使用中偶发闪屏 / 早前"状态栏局部闪"。

## 根因（boot ff10eddf 日志实证）
```
E SurfaceFlinger: [Sprite#0] rejecting buffer: bufWidth=33, bufHeight=33,
                  front.active_legacy.{w=29, h=37}
E hwc-platform-drm-generic: failed to import prime fd 31 ret=-1
E hwc-drm-two: Failed to import layer, ret=-1        (每秒重复很多次)
```
`drm_hwcomposer` 试图把小图层（鼠标光标 Sprite、其它 overlay 候选）直接送 DRM overlay 平面，
但它的 gralloc 导入器 `DrmGenericImporter` 无法导入这些 dma-buf（`failed to import prime fd ret=-1`）。
每次导入失败，图层就在"GPU 合成 / 平面合成"之间来回切换 → 可见闪烁。
33×33 的 `Sprite#0` 就是光标层，颜色/尺寸不匹配被 `rejecting buffer`，进一步加剧。

## 修复
`drmhwctwo.cpp:265` 读取属性 `hwc.drm.use_overlay_planes`（默认 1）。设 0 后只保留 PRIMARY 平面，
SurfaceFlinger 全部走 GPU 合成、HWC 只做一次整帧 flip。720×480 下代价很小，是这类闪烁的标准解法。

`patch-hwc-tune.py` 在 first-stage 发布 `/vendor/etc/init/89-dsh-hwc-tune.rc`：
```
on early-init
    setprop hwc.drm.use_overlay_planes 0
on boot
    setprop hwc.drm.use_overlay_planes 0
```
early-init 早于 composer 服务（class hal）启动，确保生效。

## 顺带
- **三键导航**（sd152）：skip-suw 里 `cmd overlay enable ...navbar.threebutton` +
  `cmd overlay disable ...gestural`/`twobutton` + `settings put secure navigation_mode 0`。
- **App 保存键**：DshJoyConfig 改为"顶部标题 + 中间可滚动 + 底部固定保存/重载栏"，
  避免 480 高屏幕把保存键挤到滚动区外（用户只看到黑带）。

## 产物
- init.android `ea693726`，initrd `2eb462b6`（含 DshJoyConfig 新版、hwc-tune rc、三键导航）。
- 卡上只换 initrd；F 盘整卡镜像同步。

## 若仍闪的备选手段（下一轮）
1. `hwc.drm.exclude_non_hwfb_imports=1`（让导入器直接跳过非 hwfb 缓冲，强制这些层 client 合成）。
2. 关闭光标硬件层 / 用软件光标。
3. 若与 joymouse 光标重建有关，把空闲隐藏改成"仅隐藏不销毁"或延长 hide_ms。
4. 检查 panfrost GPU 合成偶发错误（dmesg）。
