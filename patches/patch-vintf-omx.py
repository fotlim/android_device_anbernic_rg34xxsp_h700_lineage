#!/usr/bin/env python3
"""sd168: add android.hardware.media.omx@1.0 to the vendor VINTF main manifest.

Boot 7578bb5c: android.hardware.media.omx@1.0-service starts but hwservicemanager
refuses both of its interfaces because no manifest entry exists:

  Service android.hardware.media.omx@1.0::IOmx/default must be in VINTF manifest
  Service android.hardware.media.omx@1.0::IOmxStore/default must be in VINTF manifest

Consequently MediaCodecList gets a null IMediaCodecList and WebView dies in
JavaMediaCodecListWrapper::JavaMediaCodecListWrapper(IMediaCodecList*).

This script publishes the card's real /vendor/etc/vintf/manifest.xml with just
the one missing <hal> block added.  The exact original text was dumped from the
vendor partition inside the card's super image (patches/vintf-omx/
vendor-manifest.orig.xml, 2138 bytes, sha256 f09b9f6c...); the full resulting
file is kept next to it (vendor-manifest.omx.xml).  The original manifests'
gralloc/composer entries (and the wifi fragments, which live in separate files
and are not touched) stay byte-intact.

Do NOT create a new manifest fragment file: duplicate HAL declarations across
fragments made the whole device manifest unreadable in sd147 (black screen).

Before embedding, the two files are parsed with xml.etree.ElementTree and
checked: XML syntax valid, every original <hal> block preserved, exactly one
block added (media.omx with IOmx + IOmxStore).
"""
import os
import sys
import xml.etree.ElementTree as ET

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"
HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = os.path.join(HERE, "vintf-omx", "vendor-manifest.orig.xml")
NEW = os.path.join(HERE, "vintf-omx", "vendor-manifest.omx.xml")

CONST_NAME = "kVintfManifestOmx"
FUNC_ANCHOR = "void PublishServiceRcOverrides() {"
CALL_ANCHOR = (
    '    PublishTextFile("/system/etc/permissions/android.software.webview.xml",\n'
    '                    kWebViewFeatureXml, 0644);\n'
)
CALL_ADD = CALL_ANCHOR + (
    '    PublishTextFile("/vendor/etc/vintf/manifest.xml", kVintfManifestOmx, 0644);\n'
)


def fail(msg):
    sys.exit("patch-vintf-omx: " + msg)


def block_text(h):
    return ET.tostring(h, encoding="unicode").strip()


def validate(orig, new):
    """xml.etree.ElementTree syntax + completeness check required by sd168."""
    try:
        ro = ET.fromstring(orig)
        rn = ET.fromstring(new)
    except ET.ParseError as e:
        fail("XML syntax error: %s" % e)

    if ro.attrib != rn.attrib:
        fail("root attributes changed: %r -> %r" % (ro.attrib, rn.attrib))

    old = [block_text(h) for h in ro.findall("hal")]
    cur = [block_text(h) for h in rn.findall("hal")]
    if len(old) != 10 or len(cur) != 11:
        fail("hal count: %d -> %d (expected 10 -> 11)" % (len(old), len(cur)))
    if any(b not in cur for b in old):
        fail("an original <hal> block is missing/altered")

    added = [b for b in cur if b not in old]
    if len(added) != 1:
        fail("expected exactly one added hal block, got %d" % len(added))
    # Find that added block in the parsed document and check its identity.
    for h in rn.findall("hal"):
        if block_text(h) == added[0]:
            if h.findtext("name") != "android.hardware.media.omx":
                fail("added hal is not android.hardware.media.omx")
            if (h.findtext("transport") or "") != "hwbinder":
                fail("added hal transport is not hwbinder")
            fqs = [x.text for x in h.findall("fqname")]
            if fqs != ["@1.0::IOmx/default", "@1.0::IOmxStore/default"]:
                fail("added hal fqnames wrong: %r" % fqs)
            break

    names = [h.findtext("name") for h in rn.findall("hal")]
    for req in ("android.hardware.graphics.allocator",
                "android.hardware.graphics.composer",
                "android.hardware.graphics.mapper"):
        if req not in names:
            fail("original graphics entry missing: " + req)

    # The wifi manifests are separate fragment files in vendor/etc/vintf/manifest/
    # (android.hardware.wifi@1.0-service.xml + manifest.xml) and are never touched.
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

    if CONST_NAME in text:
        print("already patched (%s present), nothing to do" % CONST_NAME)
        return 0

    with open(ORIG, encoding="utf-8", newline="") as f:
        orig = f.read()
    with open(NEW, encoding="utf-8", newline="") as f:
        new = f.read()

    validate(orig, new)

    const = (
        "// sd168: the ONE missing device-manifest HAL block for media.omx\n"
        "// (IOmx + IOmxStore); the full original vendor manifest plus this block.\n"
        "const char %s[] =\n" % CONST_NAME
        + c_literal(new)
        + ";\n\n"
    )

    if FUNC_ANCHOR not in text:
        fail("anchor for PublishServiceRcOverrides not found")
    text = text.replace(FUNC_ANCHOR, const + FUNC_ANCHOR, 1)

    if CALL_ANCHOR not in text:
        fail("anchor for the webview permission publish not found")
    text = text.replace(CALL_ANCHOR, CALL_ADD, 1)

    with open(PATH, "w", encoding="utf-8") as f:
        f.write(text)
    print("patched", PATH, "lines:", len(text.splitlines()),
          "; sd168 media.omx added to /vendor/etc/vintf/manifest.xml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
