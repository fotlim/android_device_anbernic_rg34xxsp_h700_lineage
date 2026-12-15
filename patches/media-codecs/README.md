# media-codecs — sd169

两个 first-stage 发布的 VINTF 时代媒体配置文件：

- `media_codecs.xml`（9490 B，sha256 `dc6aae2a…`）：**完全自包含**的 `<MediaCodecs>` 文档，
  只有 27 个 `OMX.google.*` 软件组件（18 个 decoder + 9 个 encoder），就是
  `frameworks/av/media/libstagefright/omx/SoftOMXPlugin.cpp` 的 `kComponents` 全集；
  内容由 AOSP `frameworks/av/media/libstagefright/data/media_codecs_google_{audio,video,telephony,tv}.xml`
  的 `<Included>` 片段合并后，去掉所有包装（**无任何 `<Include href="..."/>`**）。
- `media_codecs_performance.xml`（184 B，sha256 `70352afb…`）：有效空壳（`<Decoders/><Encoders/>`），
  只为让 `MediaCodecsXmlParser` 两个默认文件名都找得到。

为什么：boot f972859c 的 VINTF 条目生效后 `OmxInfoBuilder` 对 IOmxStore 的
`listServiceAttributes()` 返回 `IOmxStore reports parsing error.`。
`OmxStore` 的 `MediaCodecsXmlParser` 在 `/product/etc` `/odm/etc` `/vendor/etc` `/system/etc`
找不到 `media_codecs.xml` → `mParsingStatus` 非 OK → `MediaCodecList` 还是 null →
`JavaMediaCodecListWrapper` SIGSEGV。补上这两个文件后，解析成功。

验证：`python3 tools/verify-media-codecs-xml.py`（xml.etree.ElementTree：语法有效、
无 Include/href、27 个名字全是 `OMX.google.*`、18 dec / 9 enc）。
