#!/usr/bin/env python3
"""sd169: publish self-contained media_codecs.xml (+ performance) for IOmxStore.

Boot f972859c: the sd168 VINTF entry made android.hardware.media.omx@1.0-service
register, but OmxInfoBuilder then reports

    E OmxInfoBuilder: IOmxStore reports parsing error.

OmxStore's MediaCodecsXmlParser (default search dirs: /product/etc, /odm/etc,
/vendor/etc, /system/etc) found no media_codecs.xml nor media_codecs_performance.xml,
so listServiceAttributes() returns a non-OK status and MediaCodecList stays
null (same JavaMediaCodecListWrapper SIGSEGV).

This patch publishes both files with PublishTextFile from first stage.  The
media_codecs.xml is FULLY SELF-CONTAINED: a single <MediaCodecs> document with
only the 27 OMX.google.* software components that SoftOMXPlugin enumerates
(18 decoders + 9 encoders), merged from the AOSP media_codecs_google_*.xml
fragments.  It contains NO <Include href="..."> anywhere (those files do not
exist in the image and were the reason for the "parsing error" family).

The content is validated with Python xml.etree.ElementTree before embedding:
  * both files parse as XML; root is <MediaCodecs>;
  * no Include/href nodes at all;
  * every MediaCodec name starts with OMX.google. (27 names in all).
"""
import os
import sys
import xml.etree.ElementTree as ET

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "media-codecs")
MEDIA_XML = os.path.join(DATA, "media_codecs.xml")
PERF_XML = os.path.join(DATA, "media_codecs_performance.xml")

CONST_MEDIA = "kMediaCodecsXml"
CONST_PERF = "kMediaCodecsPerformanceXml"
FUNC_ANCHOR = "void PublishServiceRcOverrides() {"
CALL_ANCHOR = (
    '    PublishTextFile("/vendor/etc/vintf/manifest.xml", kVintfManifestOmx, 0644);\n'
)
CALL_ADD = CALL_ANCHOR + (
    '    PublishTextFile("/vendor/etc/media_codecs.xml", kMediaCodecsXml, 0644);\n'
    '    PublishTextFile("/vendor/etc/media_codecs_performance.xml",\n'
    '                    kMediaCodecsPerformanceXml, 0644);\n'
)


def fail(msg):
    sys.exit("patch-media-codecs: " + msg)


def validate(media_text, perf_text):
    try:
        root = ET.fromstring(media_text)
        perf = ET.fromstring(perf_text)
    except ET.ParseError as e:
        fail("XML syntax error: %s" % e)

    if root.tag != "MediaCodecs":
        fail("media_codecs.xml root is not MediaCodecs: %r" % root.tag)
    if perf.tag != "MediaCodecs":
        fail("media_codecs_performance.xml root is not MediaCodecs: %r" % perf.tag)

    for tree in (root, perf):
        if list(tree.iter("Include")) or list(tree.iter("include")):
            fail("found <Include> in generated XML -- must be fully self-contained")
        if "href" in ET.tostring(tree, encoding="unicode"):
            fail("found href= in generated XML -- must be fully self-contained")

    names = [e.get("name") for e in root.iter("MediaCodec")]
    if len(names) != 27:
        fail("expected 27 OMX.google components, got %d" % len(names))
    bad = [n for n in names if not (n or "").startswith("OMX.google.")]
    if bad:
        fail("non-OMX.google components: %r" % bad)
    if len(set(names)) != len(names):
        fail("duplicate component names")
    if len(list(root.findall("Decoders/MediaCodec"))) != 18 or \
       len(list(root.findall("Encoders/MediaCodec"))) != 9:
        fail("decoder/encoder count is not 18/9")
    return True


def c_literal(text):
    out = []
    for line in text.splitlines():
        esc = line.replace("\\", "\\\\").replace('"', '\\"')
        out.append('    "%s\\n"\n' % esc)
    return "".join(out)


def main():
    with open(PATH, encoding="utf-8") as f:
        text = f.read()

    if CONST_MEDIA in text:
        print("already patched (%s present), nothing to do" % CONST_MEDIA)
        return 0

    with open(MEDIA_XML, encoding="utf-8", newline="") as f:
        media_xml = f.read()
    with open(PERF_XML, encoding="utf-8", newline="") as f:
        perf_xml = f.read()

    validate(media_xml, perf_xml)

    const = (
        "// sd169: self-contained media_codecs.xml for IOmxStore (27 OMX.google.* only,\n"
        "// no <Include>).  See patches/media-codecs/ and patches/patch-media-codecs.py.\n"
        "const char %s[] =\n" % CONST_MEDIA + c_literal(media_xml) + ";\n\n"
        "const char %s[] =\n" % CONST_PERF + c_literal(perf_xml) + ";\n\n"
    )

    if FUNC_ANCHOR not in text:
        fail("anchor for PublishServiceRcOverrides not found")
    text = text.replace(FUNC_ANCHOR, const + FUNC_ANCHOR, 1)

    if CALL_ANCHOR not in text:
        fail("anchor for the vintf manifest publish not found")
    text = text.replace(CALL_ANCHOR, CALL_ADD, 1)

    with open(PATH, "w", encoding="utf-8") as f:
        f.write(text)
    print("patched", PATH, "lines:", len(text.splitlines()),
          "; sd169 media_codecs.xml + media_codecs_performance.xml published")
    return 0


if __name__ == "__main__":
    sys.exit(main())
