# vintf-omx — sd168

`vendor-manifest.orig.xml` 是卡上 `super.img` 内 vendor 分区
`/vendor/etc/vintf/manifest.xml` 的**完整原件**（2138 B，
sha256 `f09b9f6c4d2fb135267555665fd80134834b1f39440daada5b23f2af6e229e71`）。

`vendor-manifest.omx.xml` 是仅在原件中插入下面这一个 `<hal>` 块后的完整文件
（2354 B，sha256 `aa941259264261d88254b89aec3933665e675fd711a58bab0751879c8f278905`）：

	<hal format="hidl">
		<name>android.hardware.media.omx</name>
		<transport>hwbinder</transport>
		<fqname>@1.0::IOmx/default</fqname>
		<fqname>@1.0::IOmxStore/default</fqname>
	</hal>

为什么要它：boot 7578bb5c 里 media.codec 的
`android.hardware.media.omx@1.0-service` 已经启动，但 hwservicemanager 因为
「must be in VINTF manifest in order to register/get」拒绝
`android.hardware.media.omx@1.0::IOmx/default` 与
`...::IOmxStore/default` 的注册；`MediaCodecList` 拿到 null 后 WebView 在
`JavaMediaCodecListWrapper::JavaMediaCodecListWrapper(IMediaCodecList*)` 里
SIGSEGV。

**绝对不能**把这份条目做成独立 manifest 碎片文件。sd147 的教训：碎片与自带
`vendor/etc/vintf/manifest/manifest.xml` 重复 → 整份 device manifest 解析失败
→ 全部 HAL 注册失败 → 黑屏。这里只覆盖**主 manifest 原文件本身**。

验证：`python3 tools/verify-vintf-omx.py`（xml.etree.ElementTree，检查语法、
10 个原 hal 块原样保留，graphics allocator/composer/mapper 齐全，仅新增一块）。
wifi 的条目在两个独立碎片里（`/vendor/etc/vintf/manifest/android.hardware.wifi@1.0-service.xml`
与 `manifest.xml`），本次不动。
