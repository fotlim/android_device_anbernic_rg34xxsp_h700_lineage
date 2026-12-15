#!/usr/bin/env python3
"""sd170: bypass the missing-ION crash in C2 without touching libcodec2_vndk.

Source check (sd170):
  * C2PlatformAllocatorStore ids: ION=0x10, GRALLOC=0x11, BUFFERQUEUE=0x12, BLOB=0x13
    (C2Component.h: C2AllocatorStore::PLATFORM_START = 0x10). 1<<BLOB = 0x80000 = 524288.
  * C2Store.cpp: GetPreferredLinearAllocatorId(mask) returns BLOB iff (mask>>BLOB)&1,
    else ION. C2PlatformAllocatorStoreImpl::fetchAllocator() only calls
    fetchIonAllocator() in the ION branch; all default-linear users (CCodecBufferChannel,
    CCodec, SimpleC2Interface) call GetPreferredLinearAllocatorId.  So a poolmask with
    BLOB replaces ION and no fetchIonAllocator() is reached from those paths.
  * debug.stagefright.ccodec=0 only makes Codec2InfoBuilder skip all C2 codec entries
    (Codec2InfoBuilder.cpp switch case 0: continue). It does not stop an already-created
    CCodec from calling CCodecBufferChannel::start() (and MediaCodec::GetCodecBase picks
    CCodec by owner/name independent of this property), so it cannot be the sole guard.
    Set BOTH: poolmask uses C2AllocatorBlob (gralloc-backed) instead of ION; ccodec=0
    removes C2 candidates from MediaCodecList so the OMX.google.* path is selected.

We write both properties two ways (both are read by init at boot):
  * /vendor/etc/init/88-dsh-c2-tune.rc: on early-init and on boot setprop (early-init patch)
  * /system/etc/prop.default: append debug.stagefright.c2-poolmask=786432 and
    debug.stagefright.ccodec=0 (786432 = 1<<BLOB | 1<<BUFFERQUEUE, keeps the old
    BUFFERQUEUE alternative; 1<<ION is removed).
"""
import sys

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"
CONST_NAME = "kC2TuneRc"
FUNC_ANCHOR = "void PublishServiceRcOverrides() {"
CALL_ANCHOR = '    PublishTextFile("/vendor/etc/init/89-dsh-hwc-tune.rc", kHwcTuneRc, 0644);\n'
CALL_ADD = CALL_ANCHOR + '    PublishTextFile("/vendor/etc/init/88-dsh-c2-tune.rc", kC2TuneRc, 0644);\n'

PROP_ANCHOR = '    text += "ro.control_privapp_permissions=log\\n";\n'
PROP_ADD = PROP_ANCHOR + (
    '    // sd170: C2 allocator poolmask + force OMX soft codecs (see patches/patch-c2-tune.py)\n'
    '    text += "debug.stagefright.c2-poolmask=786432\\n";\n'
    '    text += "debug.stagefright.ccodec=0\\n";\n'
)

RC_TEXT = ('on early-init\n'
           '    setprop debug.stagefright.c2-poolmask 786432\n'
           '    setprop debug.stagefright.ccodec 0\n'
           'on boot\n'
           '    setprop debug.stagefright.c2-poolmask 786432\n'
           '    setprop debug.stagefright.ccodec 0\n')

CONST = ('// sd170: C2 poolmask (BLOB=1<<19, 524288) + ccodec=0, early-init and prop.default.\n'
         'const char kC2TuneRc[] =\n'
         + ''.join('    "%s\\n"\n' % l.replace('\\', '\\\\').replace('"', '\\"')
                   for l in RC_TEXT.splitlines())
         + ';\n\n')


def fail(msg):
    sys.exit("patch-c2-tune: " + msg)


def main():
    with open(PATH, encoding="utf-8") as f:
        text = f.read()
    if CONST_NAME in text:
        print("already patched (%s present), nothing to do" % CONST_NAME)
        return 0

    if FUNC_ANCHOR not in text:
        fail("anchor for PublishServiceRcOverrides not found")
    text = text.replace(FUNC_ANCHOR, CONST + FUNC_ANCHOR, 1)

    if CALL_ANCHOR not in text:
        fail("anchor for hwc tune rc publish not found")
    text = text.replace(CALL_ANCHOR, CALL_ADD, 1)

    if PROP_ANCHOR not in text:
        fail("anchor for prop.default text line not found")
    text = text.replace(PROP_ANCHOR, PROP_ADD, 1)

    with open(PATH, "w", encoding="utf-8") as f:
        f.write(text)
    print("patched", PATH, "lines:", len(text.splitlines()),
          "; sd170 c2 poolmask/ccodec properties set")
    return 0


if __name__ == "__main__":
    sys.exit(main())
