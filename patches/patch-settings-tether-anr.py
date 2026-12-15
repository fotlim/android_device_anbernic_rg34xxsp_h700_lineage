#!/usr/bin/env python3
"""sd157: stop Settings from ANRing in TetherEnabler.onStop.

live-anr.txt (boot b4d6ae60) main-thread stack:

    at com.android.settings.network.TetherEnabler.onStop(TetherEnabler.java:173)
    at com.android.settingslib.core.lifecycle.ObservablePreferenceFragment.onStop(...)
    at com.android.settings.dashboard.DashboardFragment.onStop(DashboardFragment.java:244)

with WindowManager reporting "SubSettings ... not responding. Waited 5000ms for
FocusEvent(hasFocus=false)". onStop() synchronously calls
    mTetheringManager.unregisterTetheringEventCallback(mTetheringEventCallback)
which is a blocking binder call to TetheringManager. On this device that binder
stalls for seconds (earlier dropboxes even had
"problem parsing tethering stats ... -1"), so every Settings page transition
where a TetherEnabler is alive ANRs the whole process.

Fix: keep the cheap receiver unregister on the main thread, but move the tethering
callback unregister to a background thread and swallow any error. The main
thread never waits on that binder, so no ANR.
"""

import sys

PATH = "/root/android/lineage/packages/apps/Settings/src/com/android/settings/network/TetherEnabler.java"

OLD = """    @OnLifecycleEvent(Lifecycle.Event.ON_STOP)
    public void onStop() {
        mBluetoothTetheringStoppedByUser = false;
        mDataSaverBackend.remListener(this);
        mSwitchWidgetController.stopListening();
        mContext.unregisterReceiver(mTetherChangeReceiver);
        mTetheringManager.unregisterTetheringEventCallback(mTetheringEventCallback);
        mTetheringEventCallback = null;
    }
"""

NEW = """    @OnLifecycleEvent(Lifecycle.Event.ON_STOP)
    public void onStop() {
        mBluetoothTetheringStoppedByUser = false;
        mDataSaverBackend.remListener(this);
        mSwitchWidgetController.stopListening();
        try {
            mContext.unregisterReceiver(mTetherChangeReceiver);
        } catch (Throwable t) {
            // sd157: ignore
        }
        // sd157: unregisterTetheringEventCallback() is a synchronous binder call to
        // TetheringManager that can stall for seconds on this device, ANRing the
        // whole Settings process on every page transition. Do it off the main
        // thread and never let it block the UI.
        final TetheringManager tm = mTetheringManager;
        final TetheringManager.TetheringEventCallback cb = mTetheringEventCallback;
        mTetheringEventCallback = null;
        if (tm != null && cb != null) {
            new Thread(() -> {
                try {
                    tm.unregisterTetheringEventCallback(cb);
                } catch (Throwable t) {
                    // sd157: ignore
                }
            }, "dsh-tether-stop").start();
        }
    }
"""

with open(PATH, encoding="utf-8") as f:
    text = f.read()

if "sd157" in text:
    print("already patched (TetherEnabler.onStop offloaded)")
    sys.exit(0)

if OLD not in text:
    sys.exit("anchor not found in TetherEnabler.java")

text = text.replace(OLD, NEW, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(text)
print("patched TetherEnabler.java (onStop offloaded)")
