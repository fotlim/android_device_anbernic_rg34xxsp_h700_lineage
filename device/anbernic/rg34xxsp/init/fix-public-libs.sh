#!/system/bin/sh
# Runs from /vendor/etc/init/96-system-fix.rc at early-init.
LIST=/system/etc/public.libraries.txt
SRC=/metadata/dsh/public.libraries.txt
FILT=/metadata/dsh/list.txt
LOG=/metadata/dsh/fix.log

# sd173: mediaextractor DOES NOT read /system/etc/seccomp_policy/mediaextractor.policy.
# main_extractorservice.cpp sets kSystemSeccompPolicyPath to
# /apex/com.android.media/etc/seccomp_policy/mediaextractor.policy (read-only APEX,
# 50 lines, 2 includes). SetUpMinijail() appends the optional vendor file
# /vendor/etc/seccomp_policy/mediaextractor.policy to that base text.
# Boot c3d7c778: sd172's /system copy has memfd_create at line 49, yet the process
# still dies "blocked syscall: memfd_create" every 5 s (2703/2714/2731/2740).
# Write the allowance as the vendor additional policy instead.
# sd174: ba216afd passed memfd_create but died one call later:
#   #04 ftruncate64 <- ashmem_create_region+160 <- MemoryHeapBase
# (ashmem-dev.cpp memfd_create_region: memfd_create -> ftruncate -> fcntl).
# Add ftruncate64 (and ftruncate; fcntl is in minijail's log-syscall allow list).
mkdir -p /vendor/etc/seccomp_policy 2>>$LOG
chmod 0755 /vendor/etc/seccomp_policy 2>>$LOG
{
  echo 'memfd_create: 1'
  echo 'ftruncate64: 1'
  echo 'ftruncate: 1'
  echo 'fcntl: 1'
} > /vendor/etc/seccomp_policy/mediaextractor.policy 2>>$LOG
chmod 0644 /vendor/etc/seccomp_policy/mediaextractor.policy 2>>$LOG

# Every policy in that directory ends with two @include lines:
#     @include /system/etc/seccomp_policy/crash_dump.<arch>.policy
#     @include /system/etc/seccomp_policy/code_coverage.<arch>.policy
# libminijail fopen()s them just fine and then reports 'getmultiline()
# failed', because compile_file() checks errno only AFTER the getline loop has
# hit EOF (syscall_filter.c:730) and getline does not clear errno. A stale
# EINVAL makes a healthy, 68-byte, comments-only file look unreadable,
# compile_filter() fails, die() aborts the service, and the HAL then restarts
# every 5 s dragging its neighbours with it.
#
# Boot 702a1e18 proved it was never the mremap constant; boot d85ef342 proved
# this fix works (61 lines, no includes, vendor.media.omx 58 -> 0 restarts).
# mediaextractor.policy carries the same two lines, so do the whole directory.
#
# THIS MUST RUN BEFORE ANY 'exit 0' BELOW. Boot 9ac27bf6 lost it that way: the
# first stage now overlays /system/etc, so `cp $FILT $LIST` succeeded on the
# direct path and the script exited before reaching this block -- the policy
# went back to 63 lines with both includes and vendor.media.omx aborted 159
# times. Defining it as a function and calling it first makes the order
# independent of which write path happens to work.
fix_policies() {
    for POL in /system/etc/seccomp_policy/*.policy; do
        [ -f "$POL" ] || continue
        have=$(grep -c '^@include' "$POL" 2>/dev/null)
        case "$have" in ''|0) continue ;; esac
        grep -v '^@include' "$POL" > /dev/pol.in 2>>$LOG
        if [ -s /dev/pol.in ] && cp /dev/pol.in "$POL" 2>>$LOG; then
            chmod 0644 "$POL" 2>>$LOG      # umask is 077 for init services
            # sd172: sys.use_memfd=true (sd67) makes libcutils' __has_memfd_support()
            # call memfd_create on the first ashmem_create_region() use.  The
            # mediaextractor policy has no memfd_create line, so MediaExtractor is
            # killed by SIGSYS (logcat: "libminijail: blocked syscall: memfd_create")
            # every time Settings' volume SeekBar starts its ringtone sample, which
            # then ANRs com.android.settings.  Allow the syscall in every stripped
            # policy (mediacodec.policy already listed it).
            grep -q '^memfd_create:' "$POL" || echo 'memfd_create: 1' >> "$POL"
            echo "policy: $(basename "$POL") $(wc -l < "$POL") lines, includes left: $(grep -c '^@include' "$POL")" >> $LOG
        else
            echo "policy: $(basename "$POL") postponed (/system/etc is read-only here)" >> $LOG
        fi
    done
}

echo "start" > $LOG
echo "vendor mediaextractor.policy: $(wc -c < /vendor/etc/seccomp_policy/mediaextractor.policy 2>/dev/null) bytes" >> $LOG
fix_policies
: > $FILT
while read -r lin; do
    case "$lin" in
        ''|'#'*) continue ;;
    esac
    name=${lin%% *}
    if [ -e /system/lib64/$name ] || [ -e /system/lib/$name ] || [ -e /vendor/lib64/$name ] || [ -e /vendor/lib/$name ]; then
        echo "$lin" >> $FILT
    else
        echo "skipping $name: not in this build" >> $LOG
    fi
done < $SRC
echo "kept $(wc -l < $FILT) entries" >> $LOG
if cp $FILT $LIST 2>>$LOG; then
    chmod 0644 "$LIST" 2>>$LOG      # umask is 077 for init services
    echo "wrote $LIST directly" >> $LOG
    exit 0
fi
if mount -o rw,remount /system 2>>$LOG && cp $FILT $LIST 2>>$LOG; then
    chmod 0644 "$LIST" 2>>$LOG
    echo "wrote $LIST after remounting /system rw" >> $LOG
    exit 0
fi
# The overlay fallback is a last resort and it must not change the mode of
# /system/etc. Boot 888a17de proved what happens when it does: the directory
# came out drwx------ (0700 root root), because an overlay takes the mode of its
# mountpoint from the UPPERDIR, and `mkdir -p` created that upperdir with the
# shell's umask instead of 0755. From then on no non-root process could even
# enter /system/etc, so hwservicemanager could not read the framework VINTF
# manifest, media.codec could not read its seccomp policy and zygote could not
# read its font config -- which is one cause for every HIDL abort in the log
# (getTransport() returns EMPTY on an empty manifest, so getService() yields
# null and registerAsService() yields UNKNOWN_ERROR). Hence: create the upperdir
# with an explicit mode, and chmod the mountpoint back to 0755 immediately after
# the mount succeeds, before anything else runs.
mkdir -m 0755 /dev/dsh_upper /dev/dsh_work 2>>$LOG
if mount -t overlay overlay -o lowerdir=/system/etc,upperdir=/dev/dsh_upper,workdir=/dev/dsh_work /system/etc 2>>$LOG; then
    chmod 0755 /system/etc 2>>$LOG
    chmod 0755 /dev/dsh_upper /dev/dsh_work 2>>$LOG
    # The policies were already fixed at the top of this script; call again only
    # in case that ran while /system/etc was still read-only (the case in which
    # this overlay had to be created). It is a no-op once the includes are gone.
    fix_policies
    if cp $FILT $LIST 2>>$LOG; then
        # This runs as an init service, so umask is 077 and cp creates 0600 root.
        # public.libraries.txt is read by ordinary app processes, so without this
        # chmod it is effectively empty for everyone but root.
        chmod 0644 "$LIST" 2>>$LOG
        echo "wrote $LIST through an overlay of /system/etc ($(ls -l "$LIST" | cut -d' ' -f1))" >> $LOG
        exit 0
    fi
fi
echo "FAILED, see the messages above" >> $LOG
exit 0
