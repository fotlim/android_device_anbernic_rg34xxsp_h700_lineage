#!/usr/bin/env python3
"""sd112/115: boot-time shortcut that gets past the LineageOS setup wizard AND
keeps the panel awake.

Why the wizard has to be skipped (boot 9a3c220d proves it): the wizard itself is
healthy, but org.lineageos.setupwizard.WifiSetupActivity does

    startFirstRunActivityForResult(new Intent("android.net.wifi.SETUP_WIFI_NETWORK"), ...)

and that intent is handled by com.android.settings (Settings$WifiSetupActivity),
which this product does not build. So the wizard dies with
ActivityNotFoundException right after Locale -> DateTime -> Wifi, and every later
step in res/raw/lineage_wizard_script.xml also needs Settings activities. Rather
than stub all of them, once the framework is up we mark the device provisioned
and drop to the launcher.

Why keep the screen on (boot 3fdfccdb): this handheld has no touchscreen, so
there is never any user activity and PowerManager turns the screen off after the
60 s default. The SystemSuspend HAL then enters deep sleep and cannot freeze
userspace ("Freezing user space processes aborted ... 172 tasks refusing to
freeze"), so it aborts and retries once a second -- `PM: suspend entry/exit` in a
tight loop, which looks exactly like the device blinking then powering off.
Setting an effectively infinite screen-off timeout and stay-on keeps it awake so
the panel stays lit while we work on the launcher.

Remove this service (and re-enable org.lineageos.setupwizard) once
com.android.settings, a real WiFi stack and working suspend exist.
"""

import sys

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"
MARKER = "PublishSkipSuw"

SKIP_SH = """#!/system/bin/sh
LOG=/metadata/dsh/skip-suw.log
echo "skip-suw: start" > $LOG
# sd160: set up a zram swap device early. The device has 1 GiB RAM (~900 MB
# usable after reservations); a permanently-resident system plus our overlays
# leave it prone to reclaim stalls that feel like "卡". zram turns part of RAM
# into a compressed swap so low-memory reclaim does not thrash the SD card.
if [ -e /sys/block/zram0/disksize ]; then
    ( grep -qw lz4 /sys/block/zram0/comp_algorithm 2>/dev/null && echo lz4 > /sys/block/zram0/comp_algorithm 2>/dev/null ) || true
    echo 1 > /sys/block/zram0/reset 2>/dev/null || true
    if echo 402653184 > /sys/block/zram0/disksize 2>/dev/null; then
        mkswap /dev/block/zram0 >> $LOG 2>&1 || true
        swapon /dev/block/zram0 >> $LOG 2>&1 || true
        echo "skip-suw: swaps=[$(cat /proc/swaps 2>/dev/null | tr '\n' ' ')]" >> $LOG
    else
        echo "skip-suw: zram disabled, disksize not accepted" >> $LOG
    fi
else
    echo "skip-suw: no zram0" >> $LOG
fi
# sd120: prevent the panel from timing out AS EARLY AS POSSIBLE. On slow boots
# sys.boot_completed lands at ~100s, well past the 60s screen-off, so setting this
# only after boot_completed is too late -- the screen has already gone off and the
# broken suspend loop (175 tasks refusing to freeze) has started. Retry until the
# SettingsProvider accepts it (available well before boot_completed).
j=0
while [ $j -lt 150 ]; do
    settings put system screen_off_timeout 2147483647 >> $LOG 2>&1
    [ "$(settings get system screen_off_timeout 2>/dev/null)" = "2147483647" ] && break
    j=$((j+1)); sleep 2
done
settings put global stay_on_while_plugged_in 7 >> $LOG 2>&1
svc power stayon true >> $LOG 2>&1
# sd125: hold a kernel wakelock so the device does not autosuspend. (Stopping the
# SystemSuspend HAL caused a PowerManager nativeAcquireSuspendBlocker watchdog, so
# instead keep the wakeup reference held.)
if [ -e /sys/power/wake_lock ]; then echo dsh-keepawake > /sys/power/wake_lock; echo "skip-suw: wrote /sys/power/wake_lock rc=$?" >> $LOG; else echo "skip-suw: no /sys/power/wake_lock" >> $LOG; fi
echo "skip-suw: keep-awake after ${j} tries" >> $LOG
n=0
while [ $n -lt 180 ]; do
    [ "$(getprop sys.boot_completed)" = "1" ] && break
    n=$((n+1)); sleep 1
done
echo "skip-suw: boot_completed after ${n}s" >> $LOG
# sd152: Android's default connectivity check hits connectivitycheck.gstatic.com /
# www.google.com, which are unreachable from CN -> NetworkMonitor marks Wi-Fi as
# "no internet" and SystemUI shows a warning "!". Use a CN-reachable 204 endpoint
# and allow ignoring validation so the exclamation never appears. Values persist
# in the SettingsProvider DB, so this only takes full effect from the next boot.
settings put global captive_portal_mode 0 >> $LOG 2>&1
settings put global captive_portal_http_url http://connect.rom.miui.com/generate_204 >> $LOG 2>&1
settings put global captive_portal_https_url https://connectivitycheck.platform.hicloud.com/generate_204 >> $LOG 2>&1
settings put global captive_portal_fallback_url http://connect.rom.miui.com/generate_204 >> $LOG 2>&1
settings put global captive_portal_use_https 0 >> $LOG 2>&1
echo "skip-suw: captive_portal_mode=$(settings get global captive_portal_mode 2>/dev/null)" >> $LOG
# sd152: three-button navigation is far easier to drive with the mouse than the
# gesture pill on a no-touchscreen handheld. Enable the 3-button SystemUI overlay
# and set the secure navigation_mode accordingly (persists in the settings DB).
cmd overlay enable com.android.internal.systemui.navbar.threebutton >> $LOG 2>&1
cmd overlay disable com.android.internal.systemui.navbar.gestural >> $LOG 2>&1
cmd overlay disable com.android.internal.systemui.navbar.twobutton >> $LOG 2>&1
settings put secure navigation_mode 0 >> $LOG 2>&1
echo "skip-suw: navigation_mode=$(settings get secure navigation_mode 2>/dev/null)" >> $LOG
# sd115: keep the panel awake. No touch => no user activity => 60s screen-off =>
# SystemSuspend HAL deep-sleep loop that cannot freeze userspace and retries
# forever (boot 3fdfccdb). An effectively infinite timeout + stay-on stops it.
settings put system screen_off_timeout 2147483647 >> $LOG 2>&1
settings put global stay_on_while_plugged_in 7 >> $LOG 2>&1
svc power stayon true >> $LOG 2>&1
# sd112: mark provisioned and drop the crashing wizard, then go to the launcher.
settings put global device_provisioned 1 >> $LOG 2>&1
settings put secure user_setup_complete 1 >> $LOG 2>&1
settings put secure tv_user_setup_complete 1 >> $LOG 2>&1
pm disable-user --user 0 org.lineageos.setupwizard >> $LOG 2>&1
am force-stop org.lineageos.setupwizard >> $LOG 2>&1
sleep 1
am start -a android.intent.action.MAIN -c android.intent.category.HOME -f 0x10000000 >> $LOG 2>&1
# sd119: SystemUI's ImageWallpaper render thread SIGSEGVs on this Panfrost/minigbm
# stack (Fatal signal 11 fault addr 0x38, null deref, name ImageWallpaper), which
# crash-loops all of SystemUI and keeps the lock screen bouncing. Disable the
# ImageWallpaper component and recycle SystemUI so it runs without a wallpaper.
pm disable --user 0 com.android.systemui/com.android.systemui.ImageWallpaper >> $LOG 2>&1
pm disable-user --user 0 com.android.systemui/com.android.systemui.ImageWallpaper >> $LOG 2>&1
# sd123: use our simple View-based launcher (DshFallbackHome) instead of the
# Quickstep launcher, whose complex HWUI rendering faults panfrost. Disabling
# com.android.launcher3 makes DshFallbackHome the default HOME.
pm disable-user --user 0 com.android.launcher3 >> $LOG 2>&1
am force-stop com.android.systemui >> $LOG 2>&1
# sd116/118: no touchscreen; force the swipe keyguard away (retry while SystemUI settles).
settings put secure lockscreen.disabled 1 >> $LOG 2>&1
settings put global lockscreen.disabled 1 >> $LOG 2>&1
i=0
while [ $i -lt 8 ]; do
    sleep 3
    wm dismiss-keyguard >> $LOG 2>&1
    i=$((i+1))
done
# sd121: grab a screenshot so we can SEE the actual desktop (black empty home?
# or launcher composited black?). debug-init harvests it to DEBUG next boot.
sleep 25
screencap -p /metadata/dsh/screen.png 2>>$LOG
echo "skip-suw: screencap done rc=$?" >> $LOG
# sd126: capture Android's view of the input devices (is the gamepad seen? what
# sources/keys? is our uinput mouse present?) to diagnose the dead gamepad.
dumpsys input > /metadata/dsh/dumpsys-input.txt 2>>$LOG
# sd130: capture storage/FUSE failure evidence (MediaProvider ExternalStorageService ANR).
{
  echo "=== /dev/fuse ==="; ls -l /dev/fuse 2>&1
  echo "=== /proc/filesystems (fuse) ==="; grep -i fuse /proc/filesystems 2>&1
  echo "=== fuse/emulated/media mounts ==="; mount 2>&1 | grep -iE 'fuse|emulated|/data/media|/storage|pass_through'
  echo "=== props ==="; for p in persist.sys.fuse ro.crypto.state ro.crypto.type ro.crypto.fuse_sdcard sys.isolated_storage_snapshot; do echo "$p=$(getprop $p)"; done
  echo "=== dumpsys mount (volumes) ==="; dumpsys mount 2>&1 | head -120
  echo "=== media provider ps ==="; ps -A 2>&1 | grep -iE 'media|fuse'
  echo "=== /data/anr traces (media/fuse) ==="; ls -l /data/anr 2>&1
  for f in /data/anr/anr_* /data/anr/traces.txt; do [ -f "$f" ] && { echo "--- $f"; grep -nE 'ExternalStorage|FuseDaemon|media.module|fuse|mount|WARNING|Reason' "$f" 2>&1 | head -30; }; done
} > /metadata/dsh/storage-diag.txt 2>&1
# sd134: drop a test tune into sdcard and pre-grant storage perms, so storage/music
# can be exercised without the (GPU-black) runtime-permission dialog. Write to the
# lower /data/media directly (FUSE exposes it at /storage/emulated/0).
mkdir -p /mnt/dshboot /data/media/0/Music 2>>$LOG || true
P1MNT=$(awk '$1=="/dev/block/mmcblk0p1"{print $2; exit}' /proc/mounts 2>/dev/null)
US=0
if [ -z "$P1MNT" ]; then
    if mount -t vfat -o ro /dev/block/mmcblk0p1 /mnt/dshboot 2>>$LOG; then P1MNT=/mnt/dshboot; US=1; fi
fi
echo "skip-suw: p1-mountpoint=[$P1MNT]" >> $LOG
if [ -n "$P1MNT" ] && [ -f "$P1MNT/test.wav" ]; then
    cp "$P1MNT/test.wav" /data/media/0/Music/test.wav 2>>$LOG && chmod 0666 /data/media/0/Music/test.wav 2>>$LOG
    echo "skip-suw: copied test.wav to sdcard" >> $LOG
fi
[ "$US" = "1" ] && umount /mnt/dshboot 2>>$LOG || true
# sd136: MediaStore index the new file so Music/Eleven sees it; log what landed.
echo "skip-suw: ls /data/media/0/Music:" >> $LOG; ls -l /data/media/0/Music >> $LOG 2>&1
am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///storage/emulated/0/Music/test.wav >> $LOG 2>&1
am broadcast -a android.intent.action.MEDIA_MOUNTED -d file:///storage/emulated/0 >> $LOG 2>&1
content query --uri content://media/external/audio/media --projection _display_name >> $LOG 2>&1
for p in org.lineageos.eleven com.android.music com.android.documentsui com.android.providers.downloads.ui; do pm grant $p android.permission.READ_EXTERNAL_STORAGE 2>>$LOG; done
# sd138: the OTG port is now dr_mode=peripheral (patched DTB), so build a *manual*
# adb gadget: Android's UsbGadget HAL never brings configfs up on this product
# (no Settings/UI to pick a USB mode, usbd stopped), so /config/usb_gadget stays
# empty and ffs.ready never flips (boot 8f9f307a). We create g1 ourselves, mount
# functionfs, restart adbd so it writes the ffs descriptors, then bind the UDC.
# Also preload the PC adb public key so ro.adb.secure=1 authorises with no dialog.
UDC=$(ls /sys/class/udc 2>/dev/null | head -1)
echo "skip-suw: gadget udc=[$UDC] before=[$(ls -d /config/usb_gadget/* 2>/dev/null | tr '\n' ' ')]" >> $LOG
if [ -n "$UDC" ]; then
    mkdir -p /data/misc/adb 2>>$LOG
    # sd164: do NOT clobber an existing adb_keys (patch-adb-bringup may have just
    # installed the current PC key from the card). Only append the built-in key
    # when the file is missing or does not already contain it.
    if ! grep -q 'QAAAAD3gjiPrSFPtZOBrACmhMIKKlg6HZ' /data/misc/adb/adb_keys 2>/dev/null; then
        cat >> /data/misc/adb/adb_keys 2>>$LOG <<'ADBKEYEOF'
QAAAAD3gjiPrSFPtZOBrACmhMIKKlg6HZ+UubWOx+/jUgt2vkK4nhFXgbde2aZgZDmVd8hnmYtxAnfoNt7T36D0hHPm5Xk2iZ0XIwPaSYojO7NWGzVbn6K3SrLoxrUPFPnjeWCuH/65JL3eZWvlcyMC47Brt3RHYQ+6qqWB+VpgBIMD022qBxhrteVYr155aD1+4DYlGgMbZm6tIYF0If5AkjkQZw0GfxwOn6Wn3rJwtcQxl/na4ogCLWtD0Ef6iiim040axcNZFENMleZ4t6g72Mkdcrcx6T9/UUuIm/Q9Nj4j75ICtJ4u9tXCqRPuB4nE9YZzBIDyzuaem378UKSYJBTEkTVS2VgbI5Ctc9nX4CJJMkdSJ0JXJkfoTnb9VQau4apLUu9mME+7LyHFsEZ4EYH9L8WirQS6qNi52QNDNuJ4PrK6G4c3QHLG5WoQT654Ce4hZQ61a85ZNaAKKl3JBzTetXBh1I6TtyXI+3rds2+kg9Rzz3y7+aOTV0m2DGlKTZ8US4SR8qABSAofxJSwhEQs6O2dCkrmaOFzvyOl0OL+KIQbLpgVX4t/VCD3YjkZJKasi7k5IQeUDetvPt+GCxuviCxNPlaGdGeOdoubGoyjDowtcfbW3h6JgwayPOxuveuYcV+c9Jc01CacmUFqQWIfI59nmoG2twO+vsDy394ye4KKFRAEAAQA= LinOcean@LIBERTYLIN
ADBKEYEOF
    fi
    chown 1000:2000 /data/misc/adb/adb_keys 2>>$LOG
    chmod 0640 /data/misc/adb/adb_keys 2>>$LOG
    chcon u:object_r:adb_keys_file:s0 /data/misc/adb/adb_keys 2>>$LOG
    grep -q ' /config ' /proc/mounts || mount -t configfs none /config 2>>$LOG
    G=/config/usb_gadget/g1
    mkdir -p $G/strings/0x409 $G/configs/b.1/strings/0x409 $G/functions/ffs.adb 2>>$LOG
    echo 0x18d1 > $G/idVendor 2>>$LOG
    echo 0x4ee7 > $G/idProduct 2>>$LOG
    echo "rg34xxsp0001" > $G/strings/0x409/serialnumber 2>>$LOG
    echo "Anbernic" > $G/strings/0x409/manufacturer 2>>$LOG
    echo "RG34XXSP" > $G/strings/0x409/product 2>>$LOG
    echo "adb" > $G/configs/b.1/strings/0x409/configuration 2>>$LOG
    echo "skip-suw: skeleton functions=[$(ls $G/functions 2>&1 | tr '\n' ' ')] configs=[$(ls $G/configs 2>&1 | tr '\n' ' ')]" >> $LOG
    ln -s $G/functions/ffs.adb $G/configs/b.1/f1 2>>$LOG
    echo "skip-suw: f1link=[$(ls -l $G/configs/b.1/f1 2>&1 | tr '\n' ' ')]" >> $LOG
    mkdir -p /dev/usb-ffs/adb 2>>$LOG
    if grep -q ' /dev/usb-ffs/adb ' /proc/mounts; then echo "skip-suw: ffs already mounted" >> $LOG; else mount -t functionfs adb /dev/usb-ffs/adb 2>>$LOG; echo "skip-suw: ffs mount rc=$?" >> $LOG; fi
    echo "skip-suw: ffsdir=[$(ls -l /dev/usb-ffs/adb 2>&1 | tr '\n' ' ')]" >> $LOG
    setprop sys.usb.controller "$UDC"
    setprop sys.usb.configfs 1
    setprop persist.sys.usb.config adb
    setprop ctl.stop adbd 2>>$LOG; sleep 1; setprop ctl.start adbd 2>>$LOG
    k=0; while [ $k -lt 20 ]; do [ "$(getprop sys.usb.ffs.ready)" = "1" ] && break; sleep 1; k=$((k+1)); done
    echo "skip-suw: ffs.ready=$(getprop sys.usb.ffs.ready) after ${k}s" >> $LOG
    [ "$(getprop sys.usb.ffs.ready)" = "1" ] && setprop sys.usb.config adb 2>>$LOG
    echo "$UDC" > $G/UDC 2>>$LOG; udcrc=$?
    echo "skip-suw: manual UDC write rc=$udcrc UDC=[$(cat $G/UDC 2>/dev/null)]" >> $LOG
    echo "skip-suw: adbd ps=[$(ps -A 2>/dev/null | grep adbd | tr '\n' ' ')]" >> $LOG
    echo "skip-suw: dmesg-ffs=[$(dmesg 2>/dev/null | grep -iE 'ffs|functionfs|usb-ffs|configfs-gadget|gadget' | tail -8 | tr '\n' ' ')]" >> $LOG
    sleep 2
    echo "skip-suw: final UDC=[$(cat $G/UDC 2>/dev/null)] state=[$(getprop sys.usb.state)] ffs.ready=$(getprop sys.usb.ffs.ready)" >> $LOG
    echo "skip-suw: f1=[$(ls -l $G/configs/b.1 2>&1 | tr '\n' ' ')]" >> $LOG
    echo "skip-suw: gadget tree: $(ls -R /config/usb_gadget 2>/dev/null | tr '\n' ' ')" >> $LOG
else
    echo "skip-suw: no UDC (no gadget controller)" >> $LOG
fi
# sd149: WiFi HAL is up (v3 shim) and wpa_supplicant gets started, yet the
# framework still turns WiFi back off. Capture everything the next diagnosis
# needs into /metadata/dsh/wifi-diag.txt (harvested next boot as
# meta-dsh_wifi-diag.txt, and also copied onto the boot partition below).
{
  echo "=== ip link ==="; ip link 2>&1
  echo "=== iw dev ==="; iw dev 2>&1
  echo "=== wireless props ==="; getprop 2>&1 | grep -iE 'wifi|wlan|dhcp|interface'
  echo "=== ps (wifi stack) ==="; ps -A 2>&1 | grep -iE 'wificond|wpa|netd|wifi'
  echo "=== /vendor/etc/wifi ==="; ls -l /vendor/etc/wifi 2>&1
  echo "=== supplicant socket dir ==="; ls -l /data/vendor/wifi /data/vendor/wifi/wpa /data/vendor/wifi/wpa/sockets 2>&1
  echo "=== dumpsys wifi ==="; dumpsys wifi 2>&1 | head -c 6000
  echo
  echo "=== logcat (wifi) ==="
  logcat -d -v brief 2>&1 | grep -iE 'wifi|wpa_supplicant|wificond|nl80211|ISupplicant|SupplicantManager|WifiNative|WifiVendorHal|HalDevMgr|ClientModeImpl|WifiStateMachine' | tail -300
} > /metadata/dsh/wifi-diag.txt 2>&1
echo "skip-suw: wifi-diag bytes=$(wc -c < /metadata/dsh/wifi-diag.txt 2>/dev/null)" >> $LOG
# sd149: also drop it on the boot partition so the card carries the evidence
# without waiting for the next boot's harvest.
P1=$(awk '$1=="/dev/block/mmcblk0p1"{print $2; exit}' /proc/mounts 2>/dev/null)
if [ -z "$P1" ]; then P1=$(mount 2>/dev/null | awk '/mmcblk0p1/{print $3; exit}'); fi
if [ -n "$P1" ]; then
    mkdir -p "$P1/DEBUG" 2>>$LOG
    cp /metadata/dsh/wifi-diag.txt "$P1/DEBUG/wifi-diag.txt" 2>>$LOG && echo "skip-suw: wifi-diag copied to card ($P1)" >> $LOG
else
    echo "skip-suw: wifi-diag p1 not mounted, left on metadata" >> $LOG
fi
# sd116: record the gamepad input device ...
cat /proc/bus/input/devices > /metadata/dsh/input-devices.txt 2>>$LOG
# sd156: harvest any ANR traces (/data/anr) into /metadata/dsh so the next
# boot's debug-init copy brings them to the card as meta-dsh_anr-*.txt. Used to
# chase the "开发者选项" Settings ANR.
mkdir -p /metadata/dsh 2>>$LOG
cp -f /data/anr/traces.txt /metadata/dsh/anr-traces.txt 2>>$LOG
NEWEST_ANR=$(ls -1t /data/anr/anr_* 2>/dev/null | head -1)
[ -n "$NEWEST_ANR" ] && cp -f "$NEWEST_ANR" /metadata/dsh/anr-latest.txt 2>>$LOG
echo "skip-suw: anr-traces=$([ -f /metadata/dsh/anr-traces.txt ] && wc -c < /metadata/dsh/anr-traces.txt || echo none)" >> $LOG
echo "skip-suw: done" >> $LOG
"""

SKIP_RC = """# class core: late_start waits for vold.decrypt, which this device never reaches.
service dsh-skip-suw /system/bin/sh /metadata/dsh/dsh-skip-suw.sh
    class core
    oneshot
    user root
    group root
"""

NEW_CODE = r'''// sd112: mark the device provisioned and drop to the launcher, because
// org.lineageos.setupwizard's WiFi step needs com.android.settings which this
// product does not build; sd115 also keeps the panel awake so the no-touch
// device never enters the broken autosuspend loop. See patches/patch-skip-suw.py.
const char kSkipSuwSh[] =
%s
const char kSkipSuwRc[] =
%s
void PublishSkipSuw() {
    PublishTextFile("/metadata/dsh/dsh-skip-suw.sh", kSkipSuwSh, 0755);
    PublishTextFile("/vendor/etc/init/93-dsh-skip-suw.rc", kSkipSuwRc, 0644);
}

'''


def c_literal(text):
    out = []
    for line in text.splitlines():
        esc = line.replace("\\", "\\\\").replace('"', '\\"')
        out.append('    "%s\\n"\n' % esc)
    return "".join(out).rstrip("\n") + ";\n"


def main():
    with open(PATH, encoding="utf-8") as f:
        text = f.read()

    if MARKER in text:
        print("already patched (PublishSkipSuw present), nothing to do")
        return 0

    anchor = "void PublishRamdiskFstab(DIR* ramdisk) {"
    if anchor not in text:
        sys.exit("anchor for function insert not found")

    text = text.replace(anchor,
                        (NEW_CODE % (c_literal(SKIP_SH), c_literal(SKIP_RC))) + anchor,
                        1)

    if "    PublishLiveSnapshot();\n" in text:
        text = text.replace("    PublishLiveSnapshot();\n",
                            "    PublishLiveSnapshot();\n    PublishSkipSuw();\n", 1)
    elif "    PublishServiceRcOverrides();\n" in text:
        text = text.replace("    PublishServiceRcOverrides();\n",
                            "    PublishServiceRcOverrides();\n    PublishSkipSuw();\n", 1)
    else:
        sys.exit("anchor for call insert not found")

    with open(PATH, "w", encoding="utf-8") as f:
        f.write(text)
    print("patched", PATH, "->", text.count("\n") + 1, "lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
