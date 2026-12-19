#!/system/bin/sh
# sd194-b3 vendor-layer PM diagnostic. Started once by 95-dsh-pmtest.rc via
# on boot; waits for sys.boot_completed=1, then 25 s for the desktop to settle, runs the four
# pm_test rounds freezer -> devices -> devices -> core, then restores normal
# power settings and leaves the machine ready for the manual lid test.
# No kernel change and no first-stage-init change.

KMSG=/dev/kmsg

while [ "$(/system/bin/getprop sys.boot_completed 2>/dev/null)" != "1" ]; do
    sleep 1
done

say() {
    echo "SD193: $*" > "$KMSG"
}

wakeup_of() {
    name="$1"
    found=0
    for n in /sys/class/input/input*/name; do
        [ -f "$n" ] || continue
        if [ "$(cat "$n" 2>/dev/null)" = "$name" ]; then
            dev="${n%/name}"
            p="$dev/device/power/wakeup"
            [ -e "$p" ] || p="$dev/power/wakeup"
            [ -e "$p" ] || p="/sys/bus/platform/devices/$name/power/wakeup"
            say "INIT power/wakeup $name=$(cat "$p" 2>&1) path=$p"
            found=1
        fi
    done
    [ "$found" -eq 1 ] || say "INIT power/wakeup $name=NOT_FOUND"
}

irq_dump() {
    label="$1"
    say "IRQ $label begin"
    grep -Ei 'lid|pek|axp' /proc/interrupts 2>&1 | while IFS= read -r line; do
        say "IRQ $label: $line"
    done
    say "IRQ $label end"
}

stats_dump() {
    label="$1"
    out=""
    for f in success fail last_failed_dev last_failed_errno last_failed_step failed_freeze failed_prepare failed_suspend failed_suspend_late failed_suspend_noirq failed_resume failed_resume_early failed_resume_noirq last_hw_sleep total_hw_sleep max_hw_sleep; do
        out="$out $f=$(cat /sys/power/suspend_stats/$f 2>/dev/null)"
    done
    say "STATS $label:$out"
}

pm_stage() {
    stage="$1"
    seq="$2"
    say "=== SD193 PM_TEST STAGE $seq: $stage BEGIN ==="
    echo "$stage" > /sys/power/pm_test
    setrc=$?
    say "STAGE $seq set pm_test=$stage rc=$setrc now=$(cat /sys/power/pm_test 2>/dev/null)"
    t0=$(date +%s)
    echo mem > /sys/power/state 2>/dev/kmsg
    rc=$?
    t1=$(date +%s)
    say "=== SD193 PM_TEST STAGE $seq: $stage RETURN rc=$rc elapsed=$((t1 - t0))s ==="
    stats_dump "AFTER STAGE $seq $stage"
    irq_dump "AFTER STAGE $seq $stage"
    say "=== SD193 PM_TEST STAGE $seq: $stage END ==="
}

sleep 25

echo "=== SD193 PM_TEST START ===" > "$KMSG"
say "INIT /sys/power/mem_sleep=$(cat /sys/power/mem_sleep 2>&1)"
say "INIT /sys/power/sync_on_suspend=$(cat /sys/power/sync_on_suspend 2>&1)"
say "INIT /sys/power/pm_test=$(cat /sys/power/pm_test 2>&1)"
say "INIT /sys/power/pm_debug_messages=$(cat /sys/power/pm_debug_messages 2>&1)"
say "INIT /sys/power/wakeup_count=$(cat /sys/power/wakeup_count 2>&1)"
wakeup_of gpio-keys-lid
wakeup_of axp20x-pek
irq_dump INIT
stats_dump INIT

/system/bin/svc power stayon true
src=$?
say "STAYON svc power stayon true rc=$src"
/system/bin/settings put system screen_off_timeout 2147483647
src=$?
say "SCREEN screen_off_timeout=$(/system/bin/settings get system screen_off_timeout 2>&1) rc=$src"

pm_stage freezer 1
pm_stage devices 2
pm_stage devices 3
pm_stage core 4

echo none > /sys/power/pm_test
nrc=$?
say "RESTORE pm_test=$(cat /sys/power/pm_test 2>&1) rc=$nrc"
/system/bin/svc power stayon false
src=$?
say "RESTORE svc power stayon false rc=$src"
/system/bin/settings put system screen_off_timeout 60000
src=$?
say "RESTORE screen_off_timeout=$(/system/bin/settings get system screen_off_timeout 2>&1) rc=$src"
echo "=== SD193 PM_TEST DONE, READY FOR MANUAL LID TEST ===" > "$KMSG"
