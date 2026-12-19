#!/system/bin/sh
# sd195-b3 vendor-layer PM bisect. Started once by 95-dsh-pmtest.rc via
# on boot; waits for sys.boot_completed=1, then 25 s for the desktop.
# Stage A: pm_test=freezer x3 (verdict on pm_sleep_fs_sync()).
# Stage B (only if A is 3/3): unbind rtw88 SDIO WiFi, devices x2, rebind,
# devices-withwifi x1. No kernel change and no first-stage-init change.

KMSG=/dev/kmsg

while [ "$(/system/bin/getprop sys.boot_completed 2>/dev/null)" != "1" ]; do
    sleep 1
done

say() {
    echo "SD195: $*" > "$KMSG"
}

stats_dump() {
    label="$1"
    out=""
    for f in success fail last_failed_dev last_failed_errno last_failed_step failed_freeze failed_prepare failed_suspend failed_suspend_late failed_suspend_noirq failed_resume failed_resume_early failed_resume_noirq last_hw_sleep total_hw_sleep max_hw_sleep; do
        out="$out $f=$(cat /sys/power/suspend_stats/$f 2>/dev/null)"
    done
    say "STATS $label:$out"
}

pm_run() {
    seq="$1"
    level="$2"
    say "=== SD195 PM_BISECT $seq BEGIN ==="
    echo "$level" > /sys/power/pm_test
    setrc=$?
    say "STAGE $seq set pm_test=$level rc=$setrc now=$(cat /sys/power/pm_test 2>/dev/null)"
    sync
    t0=$(date +%s)
    echo mem > /sys/power/state 2>/dev/kmsg
    rc=$?
    t1=$(date +%s)
    say "=== SD195 PM_BISECT $seq RETURN rc=$rc elapsed=$((t1 - t0))s ==="
    stats_dump "AFTER $seq"
    sync
    [ "$rc" -eq 0 ]
}

sleep 25

echo "=== SD195 PM_BISECT START ===" > "$KMSG"
sync
echo s2idle > /sys/power/mem_sleep
say "CFG set mem_sleep=s2idle rc=$?"
echo 1 > /sys/power/sync_on_suspend
say "CFG set sync_on_suspend=1 rc=$?"
say "INIT /sys/power/mem_sleep=$(cat /sys/power/mem_sleep 2>&1)"
say "INIT /sys/power/sync_on_suspend=$(cat /sys/power/sync_on_suspend 2>&1)"
say "INIT /sys/power/pm_test=$(cat /sys/power/pm_test 2>&1)"
say "INIT /sys/power/pm_debug_messages=$(cat /sys/power/pm_debug_messages 2>&1)"
say "INIT /sys/power/wakeup_count=$(cat /sys/power/wakeup_count 2>&1)"
stats_dump INIT

/system/bin/svc power stayon true
src=$?
say "STAYON svc power stayon true rc=$src"
/system/bin/settings put system screen_off_timeout 2147483647
src=$?
say "SCREEN screen_off_timeout=$(/system/bin/settings get system screen_off_timeout 2>&1) rc=$src"
sync

# ---- Stage A: freezer x3, verdict on pm_sleep_fs_sync() ----
A_OK=1
if pm_run freezer-1 freezer; then say "RESULT freezer-1 PASS"; else A_OK=0; say "RESULT freezer-1 FAIL"; fi
if pm_run freezer-2 freezer; then say "RESULT freezer-2 PASS"; else A_OK=0; say "RESULT freezer-2 FAIL"; fi
if pm_run freezer-3 freezer; then say "RESULT freezer-3 PASS"; else A_OK=0; say "RESULT freezer-3 FAIL"; fi
say "STAGE A SUMMARY A_OK=$A_OK (need 3/3)"
sync

# ---- Stage B: only if Stage A is 3/3; rtw88 SDIO WiFi isolation ----
WIFI_UNBOUND=0
if [ "$A_OK" -eq 1 ]; then
    say "=== SD195 STAGE B WIFI ISOLATION BEGIN ==="
    sync
    /system/bin/svc wifi disable
    wsrc=$?
    say "WIFI svc wifi disable rc=$wsrc"
    ip link set wlan0 down 2>/dev/kmsg
    wdrc=$?
    say "WIFI ip link set wlan0 down rc=$wdrc"
    sleep 2

    RTW_DRV_DIR=""
    RTW_NODE=""
    say "WIFI scan /sys/bus/sdio/drivers/rtw*"
    for d in /sys/bus/sdio/drivers/rtw*; do
        [ -d "$d" ] || continue
        say "WIFI driver dir: $d"
        for n in "$d"/*; do
            bn="${n##*/}"
            case "$bn" in
                mmc*)
                    RTW_DRV_DIR="$d"
                    RTW_NODE="$bn"
                    say "WIFI device node: $bn path=$(readlink -f "$n" 2>&1)"
                    ;;
            esac
        done
    done
    say "WIFI FOUND dir=$RTW_DRV_DIR node=$RTW_NODE"
    sync

    if [ -n "$RTW_DRV_DIR" ] && [ -n "$RTW_NODE" ]; then
        echo "$RTW_NODE" > "$RTW_DRV_DIR/unbind" 2>/dev/kmsg
        urc=$?
        say "WIFI UNBIND $RTW_DRV_DIR/unbind node=$RTW_NODE rc=$urc"
        if [ "$urc" -eq 0 ]; then
            WIFI_UNBOUND=1
        fi
    else
        say "WIFI UNBIND SKIPPED: no rtw sdio device node found"
    fi
    sync

    NW_OK=0
    if [ "$WIFI_UNBOUND" -eq 1 ]; then
        NW_OK=1
        if pm_run devices-nowifi-1 devices; then say "RESULT devices-nowifi-1 PASS"; else NW_OK=0; say "RESULT devices-nowifi-1 FAIL"; fi
        if pm_run devices-nowifi-2 devices; then say "RESULT devices-nowifi-2 PASS"; else NW_OK=0; say "RESULT devices-nowifi-2 FAIL"; fi
    else
        say "STAGE B NOWIFI SKIPPED: WiFi unbind not completed"
    fi
    say "STAGE B NOWIFI SUMMARY NW_OK=$NW_OK (need 2/2)"
    sync

    if [ "$NW_OK" -eq 1 ]; then
        echo "$RTW_NODE" > "$RTW_DRV_DIR/bind" 2>/dev/kmsg
        brc=$?
        say "WIFI BIND $RTW_DRV_DIR/bind node=$RTW_NODE rc=$brc"
        if [ "$brc" -eq 0 ]; then
            WIFI_UNBOUND=0
        fi
        /system/bin/svc wifi enable
        werc=$?
        say "WIFI svc wifi enable rc=$werc"
        sleep 5
        say "WIFI rebind settle sleep=5 done"
        sync
        if [ "$brc" -eq 0 ]; then
            if pm_run devices-withwifi devices; then say "RESULT devices-withwifi PASS"; else say "RESULT devices-withwifi FAIL"; fi
        else
            say "STAGE B DEVICES-WITHWIFI SKIPPED: wifi bind rc=$brc"
        fi
        sync
    else
        say "STAGE B DEVICES-WITHWIFI SKIPPED: devices-nowifi was not 2/2"
        sync
    fi
else
    say "STAGE B SKIPPED: Stage A was not 3/3 (A_OK=$A_OK)"
    sync
fi

# ---- restore: if WiFi is still unbound after an early branch, try to put it back ----
if [ "$WIFI_UNBOUND" -eq 1 ]; then
    echo "$RTW_NODE" > "$RTW_DRV_DIR/bind" 2>/dev/kmsg
    brc=$?
    say "WIFI RESTORE BIND $RTW_DRV_DIR/bind node=$RTW_NODE rc=$brc"
    /system/bin/svc wifi enable
    werc=$?
    say "WIFI RESTORE svc wifi enable rc=$werc"
    sync
fi

# ---- restore normal power settings ----
echo none > /sys/power/pm_test
nrc=$?
say "RESTORE pm_test=$(cat /sys/power/pm_test 2>&1) rc=$nrc"
/system/bin/svc power stayon false
src=$?
say "RESTORE svc power stayon false rc=$src"
/system/bin/settings put system screen_off_timeout 60000
src=$?
say "RESTORE screen_off_timeout=$(/system/bin/settings get system screen_off_timeout 2>&1) rc=$src"
echo "=== SD195 PM_BISECT DONE ===" > "$KMSG"
sync
