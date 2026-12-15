# sd170 C2AllocatorIon 源码核实（决定属性组合）

## ① `debug.stagefright.c2-poolmask=524288`（1<<BLOB）位值正确

- `C2Component.h`: `C2AllocatorStore::PLATFORM_START = 0x10`；`C2PlatformAllocatorStore` 枚举
  `ION=0x10, GRALLOC=0x11, BUFFERQUEUE=0x12, BLOB=0x13` → **1<<BLOB = 0x80000 = 524288**。✓
- `C2Store.cpp` `GetCodec2PoolMask()` 默认 `1<<ION | 1<<BUFFERQUEUE`（=327680）；
  `GetPreferredLinearAllocatorId(mask)` 的判别是 `(mask >> BLOB) & 1 ? BLOB : ION`。
  `C2PlatformAllocatorStoreImpl::fetchAllocator()` 里 **只有 switch 的 `case ION` 才调用
  `fetchIonAllocator()`**；默认线性分配路径都走 `GetPreferredLinearAllocatorId`（C2Store.cpp:106-111、
  CCodecBufferChannel.cpp:920-921、CCodec.cpp:2069-2070、SimpleC2Interface.cpp:99-101）。
- `CCodecBufferChannel::start()` 用 `preferredLinearId` 作为 input/output 的 `default allocator id`，
  并用 `(poolMask >> pools->inputAllocatorId) & 1` 做门槛；只把 mask 设 `1<<BLOB` 时
  inputAllocatorId=BLOB 能过门槛，走 `C2AllocatorBlob` → `C2AllocatorGralloc`，不碰 ION。
  全树 grep `fetchIonAllocator` 只有 `C2Store.cpp` 的 `fetchIonAllocator()` 定义和 switch 一处调用；
  其他 `C2PlatformAllocatorStore::ION` 出现均在同一个 switch/判断；没有 component 显式报 ION。
- 实际写 `debug.stagefright.c2-poolmask=786432` = `1<<BLOB | 1<<BUFFERQUEUE`（保留原默认的
  BUFFERQUEUE 位；不加 ION 位）。**524288 是精确的 1<<BLOB 位值**，我们加上原 BUFFERQUEUE
  262144 得 786432，既走 BLOB 又不丢旧分支。

## ② 仅 `debug.stagefright.ccodec=0` 不能作为唯一护栏

- 该属性只在 `Codec2InfoBuilder.cpp:317` 读取，`switch (option) case 0: continue` 让 Codec2InfoBuilder
  **不把 C2 codec 条目加进 MediaCodecList**（list 只剩 OMX.google.* 的 OmxInfoBuilder 条目）。
- 它不触碰 `CCodecBufferChannel::start()` / `CCodec::start()` / `CCodec.cpp` 的取路径；`MediaCodec.cpp`
  `GetCodecBase(name, owner)` 仍会按 owner(`codec2::*`) 或 name(`c2.*`) 返回 `new CCodec`；
  `MediaCodecList::GetBuilders()` 的 `CCodec::CreateInputSurface()` 也不看这个属性
  （它先看 `debug.stagefright.c2inputsurface`，默认 0→null）。
- 所以它是「让 list 里只剩 OMX 软解」的加分项，不能单独证明本次 `CCodecBufferChannel::start`
  崩溃一定消失；和 poolmask BLOB 互补：**两者都设**（poolmask 兜住仍被创建的 CCodec，ccodec=0
  让默认选路回到已配好的 OMX.google.* soft codec）。
- 不改/不覆盖 APEX 内 `libcodec2_vndk.so`：只写属性。

## 落盘位置（sd170 补丁）

`patch-c2-tune.py` 在 `PublishServiceRcOverrides()` 里发布
`/vendor/etc/init/88-dsh-c2-tune.rc`：
```
on early-init
    setprop debug.stagefright.c2-poolmask 786432
    setprop debug.stagefright.ccodec 0
on boot
    ... 同上 ...
```
并在 `PublishPropDefault()` 的 prop.default 文本追加
`debug.stagefright.c2-poolmask=786432` / `debug.stagefright.ccodec=0`（双保险）。
