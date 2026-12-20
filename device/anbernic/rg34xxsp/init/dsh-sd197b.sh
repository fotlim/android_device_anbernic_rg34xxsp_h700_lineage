#!/system/bin/sh
# sd197-B: keep wlan0 power_save off for the whole boot.
# Started by init at sys.boot_completed=1 (service dsh-sd197b).
# One sleep-2 poll loop only; no wakelock, freezer may stop it normally.

KMSG=/dev/kmsg
IW=/system/bin/iw

v=$(cat /sys/module/rtw88_core/parameters/disable_lps_deep 2>/dev/null)
echo "SD197B: disable_lps_deep=$v" > "$KMSG"

while [ ! -e /sys/class/net/wlan0 ]; do
    sleep 1
done

$IW dev wlan0 set power_save off >/dev/null 2>&1
ps=$($IW dev wlan0 get power_save 2>&1)
echo "SD197B: init_ps=$ps" > "$KMSG"

while true; do
    sleep 2
    [ -e /sys/class/net/wlan0 ] || continue
    ps=$($IW dev wlan0 get power_save 2>&1)
    if [ "$ps" != "Power save: off" ]; then
        $IW dev wlan0 set power_save off >/dev/null 2>&1
        new=$($IW dev wlan0 get power_save 2>&1)
        echo "SD197B: re-disabled ps -> $new (was: $ps)" > "$KMSG"
    fi
done
