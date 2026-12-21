#!/usr/bin/env python3
"""Build a cpio (newc) initrd -- no compiler, no root needed.

The kernel unpacks the built-in initramfs first and then, if U-Boot handed it
one, the external initrd *into the same rootfs*, so any file the initrd carries
replaces the copy that came from the built-in ramdisk.  That makes an external
initrd a cheap way to swap a single ramdisk file (e.g. /init.android) without
rebuilding the kernel Image.

    tools/make-initrd.py --out initrd.img /path/on/host/init.android:/init.android:0755

Prints the entry list and the archive size, and refuses to emit an archive the
kernel would reject (bad name length, non-4-byte padding, missing TRAILER!!!).
"""

import argparse
import gzip
import os
import stat
import sys


def newc_entry(ino, name, data, mode, mtime=0, uid=0, gid=0):
    name_b = name.encode() + b"\0"
    # c_mode must carry the file-type bits (S_IFREG), not just the permission
    # bits: init/initramfs.c's do_name() dispatches on S_ISREG()/S_ISDIR() and
    # silently drops an entry whose mode has no type bits. Writing "0755"
    # instead of "0100755" makes the archive unpack without a single error
    # message and without a single byte reaching the rootfs.
    #
    # sd111b: but a *directory* entry must keep S_IFDIR and must NOT be OR'ed
    # with S_IFREG. 0o040755 | 0o100000 == 0o140755, and 0o140755's type field
    # (0o140000) is S_IFSOCK -- do_name() then mknod()s a *socket node* instead
    # of mkdir()ing a directory. This went unnoticed for months because the
    # only dir entries we shipped (vendor-overlay/...) already existed in the
    # kernel's built-in initramfs, so the bogus mknod just got EEXIST and the
    # real directory survived. The moment sd111 added a brand-new subtree
    # (dshsysapp/, to carry DshFallbackHome.apk) the socket node won:
    #   sysapp: dshsysapp/FusedLocation.apk missing (dirfd=4 errno=20)
    #   sysapp: dshsysapp/SystemUI.apk missing (dirfd=4 errno=20)  ... ENOTDIR
    # i.e. /dshsysapp existed but was a socket, so nothing could be staged into
    # it, SystemUI never landed, and boot fell back to the console screen.
    # Only synthesise S_IFREG when the caller did not already pick a type.
    if name != "TRAILER!!!" and not (mode & 0o170000):
        mode |= stat.S_IFREG
    fields = [
        ino,            # ino
        mode,           # mode
        uid,
        gid,
        1,              # nlink
        mtime,
        len(data),      # filesize
        0, 0,           # devmajor, devminor
        0, 0,           # rdevmajor, rdevminor
        len(name_b),    # namesize (includes the trailing NUL)
        0,              # check
    ]
    header = b"070701" + b"".join(b"%08X" % f for f in fields)
    assert len(header) == 110, len(header)
    out = header + name_b
    out += b"\0" * (-len(out) % 4)
    out += data
    out += b"\0" * (-len(out) % 4)
    return out


def build(entries):
    """entries: list of (archive_path, data, mode)

    Emits a directory entry for every missing ancestor, in order.

    Why this is not optional: the kernel's initramfs unpacker creates a file
    only if its parent directory already exists in the rootfs. Because the
    external initrd is unpacked into the same rootfs as the kernel's built-in
    one, a path that already exists there works by accident -- that is why
    vendor-overlay/lib64/hw/... was fine for months -- while a *new* subtree
    fails with ENOENT at open(). Boot dd077509 is exactly that: lib64/egl/ and
    lib64/dri/ did not exist in the built-in cpio, mesa's three files were
    never unpacked, and the first stage logged

        sysapp: vendor-overlay/lib64/egl/libEGL_swiftshader.so missing (dirfd=4 errno=2)

    while the sibling vendor-overlay/lib64/libglapi.so, whose parent does
    exist, copied fine.
    """
    blob = b""
    ino = 1
    seen = set()
    ordered = []
    for path, data, mode in entries:
        parts = path.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            if d and d not in seen:
                seen.add(d)
                ordered.append((d, b"", 0o040755))
        if path not in seen:
            seen.add(path)
            ordered.append((path, data, mode))
    for path, data, mode in ordered:
        blob += newc_entry(ino, path, data, mode)
        ino += 1
    blob += newc_entry(ino, "TRAILER!!!", b"", 0)
    return blob


def parse_spec(spec):
    """local:archive[:mode] -- mode is octal like 0755.

    Splits from the right so that Windows paths such as C:\\tmp\\init.android
    (which contain a colon of their own) still work.
    """
    head, sep, last = spec.rpartition(":")
    if not sep:
        raise SystemExit(f"bad --add value {spec!r}, want local:archive[:mode]")
    if head and all(c in "01234567" for c in last) and 3 <= len(last) <= 4:
        mode = last
        local, sep2, archive = head.rpartition(":")
        if not sep2 or not local or not archive:
            raise SystemExit(f"bad --add value {spec!r}, want local:archive[:mode]")
    else:
        mode = "0644"
        local, archive = head, last
    if not local or not archive:
        raise SystemExit(f"bad --add value {spec!r}, want local:archive[:mode]")
    with open(local, "rb") as f:
        data = f.read()
    return archive.lstrip("/"), data, int(mode, 8) | stat.S_IFREG


def verify(blob):
    """Re-read our own archive the way the kernel does, and report.

    The mode check is the one that matters: do_name() silently ignores any
    entry whose c_mode carries no file-type bits, so an archive can unpack
    "successfully" and still change nothing on the rootfs.
    """
    pos = 0
    entries = 0
    while True:
        if blob[pos:pos + 6] != b"070701":
            raise SystemExit(f"bad magic at {pos}")
        f = [int(blob[pos + 6 + i * 8:pos + 14 + i * 8], 16) for i in range(13)]
        mode, filesize, namesize = f[1], f[6], f[11]
        name = blob[pos + 110:pos + 110 + namesize - 1].decode()
        if name == "TRAILER!!!":
            return entries, (pos + 110 + namesize + 3) & ~3
        if not (mode & 0o170000):
            raise SystemExit(
                f"entry {'/' + name} has no file-type bits (c_mode=0{mode:o}); "
                "the kernel would drop it without an error")
        body = (pos + 110 + namesize + 3) & ~3
        pos = (body + filesize + 3) & ~3
        entries += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--gzip", action="store_true", help="gzip the archive")
    ap.add_argument("--gzip-mtime", type=int, default=None,
                    help="fixed gzip header mtime; use 1797596721 for the B3/M3 reference archive")
    ap.add_argument("--add", action="append", default=[], metavar="LOCAL:ARCHIVE[:MODE]")
    args = ap.parse_args()

    if not args.add:
        raise SystemExit("nothing to add")

    entries = [parse_spec(s) for s in args.add]
    blob = build(entries)
    count, end = verify(blob)
    print(f"entries={count} archive={len(blob)} bytes (re-read end={end})")

    if args.gzip:
        payload = gzip.compress(blob, 9, mtime=args.gzip_mtime)
    else:
        payload = blob
    with open(args.out, "wb") as f:
        f.write(payload)
    for path, data, mode in entries:
        print(f"  {mode:04o} {len(data):>9}  /{path}")
    print(f"wrote {args.out} ({len(payload)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
