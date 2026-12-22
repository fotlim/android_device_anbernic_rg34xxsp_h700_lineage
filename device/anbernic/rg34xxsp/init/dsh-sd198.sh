#!/system/bin/sh
# sd199: screen-off WiFi guard -- pre-disconnect + WifiService disable to close
# the 5-second auto-reconnect window. Same service name / path as sd198
# (service dsh-sd198 runs /vendor/bin/dsh-sd198.sh; file name unchanged).
#
# sd199 changes vs sd198:
#   * RESTORE_FLAG=/data/local/tmp/dsh_wifi_restore is written before a
#     screen-off WiFi disable. If the device is powered off while asleep,
#     the next boot sees the flag and re-enables WiFi (power-loss recovery).
#   * mode0: only if Settings.Global wifi_on == 1: write flag, wpa_cli
#     disconnect (fast path), then /system/bin/svc wifi disable stops
#     WifiService auto-reconnect during the 5s suspend window.
#   * mode2: if the flag exists, /system/bin/svc wifi enable and clear it.
#   * manual WiFi OFF (wifi_on != 1) is never touched: one skip line only.

umask 0007

PATH=/system/bin:/vendor/bin:/bin
KMSG=/dev/kmsg
SOCK_DIR=/data/vendor/wifi/wpa/sockets
WPA_CLI=/vendor/bin/wpa_cli
SETTINGS=/system/bin/settings
SVC=/system/bin/svc
RESTORE_FLAG=/data/local/tmp/dsh_wifi_restore

# Boot self-recovery: the flag survives a power loss during sleep.
if [ -f "$RESTORE_FLAG" ]; then
    /system/bin/svc wifi enable >/dev/null 2>&1
    rc=$?
    rm -f "$RESTORE_FLAG"
    echo "SD199: boot restored wifi rc=$rc" > "$KMSG"
fi

# One-shot non-blocking startup probe: control socket directory and wpa_state.
ls -ld "$SOCK_DIR" "$SOCK_DIR/wlan0" 2>&1 | while IFS= read -r l; do
    echo "SD199: startup $l" > "$KMSG"
done
st=$($WPA_CLI -p "$SOCK_DIR" -i wlan0 status 2>&1 | grep wpa_state | head -n 1)
echo "SD199: startup wpa_cli_status=$st" > "$KMSG"

while true; do
    logcat -v brief -T 1 -s SurfaceFlinger | while IFS= read -r line; do
        case "$line" in
        *"Setting power mode 0 on display 0"*)
            WIFI_ON=$(/system/bin/settings get global wifi_on 2>/dev/null)
            if [ "$WIFI_ON" = "1" ]; then
                t0=$(awk '{print $1}' /proc/uptime)
                echo 1 > "$RESTORE_FLAG"
                disc_rc=-1
                if [ -e "$SOCK_DIR/wlan0" ]; then
                    $WPA_CLI -p "$SOCK_DIR" -i wlan0 disconnect >/dev/null 2>&1
                    disc_rc=$?
                fi
                /system/bin/svc wifi disable >/dev/null 2>&1
                svc_rc=$?
                t1=$(awk '{print $1}' /proc/uptime)
                elapsed_ms=$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%d", (b - a) * 1000 }')
                echo "SD199: mode0 wifi_on=1 disc_rc=$disc_rc svc_disable_rc=$svc_rc elapsed_ms=$elapsed_ms" > "$KMSG"
            else
                echo "SD199: mode0 skip (wifi_on=$WIFI_ON)" > "$KMSG"
            fi
            ;;
        *"Setting power mode 2 on display 0"*)
            if [ -f "$RESTORE_FLAG" ]; then
                /system/bin/svc wifi enable >/dev/null 2>&1
                rc=$?
                rm -f "$RESTORE_FLAG"
                echo "SD199: mode2 svc_enable_rc=$rc" > "$KMSG"
            fi
            ;;
        esac
    done
    sleep 1
done
