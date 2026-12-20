#!/system/bin/sh
# sd198: zero-kernel screen-off pre-disconnect (event-driven, no polling, no wakelock).
# Started by init at sys.boot_completed=1 as service dsh-sd198.

umask 0007

PATH=/system/bin:/vendor/bin:/bin
KMSG=/dev/kmsg
SOCK_DIR=/data/vendor/wifi/wpa/sockets
WPA_CLI=/vendor/bin/wpa_cli
IW=/system/bin/iw
STATE_FILE=/data/local/tmp/dsh-sd198.state
WE_DISCONNECTED=0
echo 0 > "$STATE_FILE"

# One-shot non-blocking startup probe: control socket directory and wpa_state.
ls -ld "$SOCK_DIR" "$SOCK_DIR/wlan0" 2>&1 | while IFS= read -r l; do
    echo "SD198: startup $l" > "$KMSG"
done
st=$($WPA_CLI -p "$SOCK_DIR" -i wlan0 status 2>&1 | grep wpa_state | head -n 1)
echo "SD198: startup wpa_cli_status=$st" > "$KMSG"

while true; do
    [ -f "$STATE_FILE" ] && WE_DISCONNECTED=$(cat "$STATE_FILE" 2>/dev/null)
    logcat -v brief -T 1 -s SurfaceFlinger | while IFS= read -r line; do
        case "$line" in
        *"Setting power mode 0 on display 0"*)
            if [ -e "$SOCK_DIR/wlan0" ]; then
                stline=$($WPA_CLI -p "$SOCK_DIR" -i wlan0 status 2>/dev/null | grep wpa_state | head -n 1)
                state=${stline#wpa_state=}
                case "$state" in
                DISCONNECTED|INACTIVE)
                    ;;
                *)
                    rc=0
                    $WPA_CLI -p "$SOCK_DIR" -i wlan0 disconnect >/dev/null 2>&1 || rc=$?
                    stline2=$($WPA_CLI -p "$SOCK_DIR" -i wlan0 status 2>/dev/null | grep wpa_state | head -n 1)
                    state2=${stline2#wpa_state=}
                    echo "SD198: mode0 disconnect rc=$rc state=$state2" > "$KMSG"
                    if [ "$rc" -ne 0 ]; then
                        echo "SD198: mode0 wpa_cli_failed rc=$rc" > "$KMSG"
                        $IW dev wlan0 disconnect >/dev/null 2>&1
                        irc=$?
                        echo "SD198: mode0 iw_fallback rc=$irc" > "$KMSG"
                    fi
                    WE_DISCONNECTED=1
                    echo 1 > "$STATE_FILE"
                    ;;
                esac
            fi
            ;;
        *"Setting power mode 2 on display 0"*)
            if [ "$WE_DISCONNECTED" = "1" ] && [ -e "$SOCK_DIR/wlan0" ]; then
                rc=0
                $WPA_CLI -p "$SOCK_DIR" -i wlan0 reconnect >/dev/null 2>&1 || rc=$?
                echo "SD198: mode2 reconnect rc=$rc" > "$KMSG"
                WE_DISCONNECTED=0
                echo 0 > "$STATE_FILE"
            fi
            ;;
        esac
    done
    sleep 1
done
