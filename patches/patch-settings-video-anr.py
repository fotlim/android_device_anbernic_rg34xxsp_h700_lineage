#!/usr/bin/env python3
"""sd155: stop the Settings ANR caused by video-preview MediaPlayer creation.

Evidence (live-anr.txt, live-window-late.txt on boot c036108d):

    Reason: com.android.settings/com.android.settings.SubSettings (server) is
            not responding. Waited 5000ms for FocusEvent(hasFocus=false)
    at com.android.settings.widget.MediaAnimationController.<init>(MediaAnimationController.java:43)
    at com.android.settings.widget.VideoPreference.initAnimationController(VideoPreference.java:172)
    at com.android.settings.widget.VideoPreference.onViewVisible(VideoPreference.java:142)
    at ...PreventRingingGesturePreferenceController.onResume(...)

MediaAnimationController's constructor calls MediaPlayer.create(context, uri),
which does a *synchronous* prepare on the UI thread. On this device the video
codec path stalls, so the main thread blocks >5s -> Settings ANR (shown as the
"设置无响应/闪退" for any page opened while the process is wedged).

Fix: make VideoPreference skip creating the media animation controller. The
static preview image is still shown; vector animations (VectorAnimationController,
pure Canvas) are kept because they are cheap and safe. This touches only the
media branch of initAnimationController(), and every other use of
mAnimationController is already null-guarded, so behaviour degrades to "no
inline video", never a crash.
"""

import sys

PATH = "/root/android/lineage/packages/apps/Settings/src/com/android/settings/widget/VideoPreference.java"

OLD = """        if (mAnimationId != 0) {
            mAnimationController = new MediaAnimationController(mContext, mAnimationId);
            if (mVideo != null) {
                mAnimationController.attachView(mVideo, mPreviewImage, mPlayButton);
            }
        }
"""

NEW = """        if (mAnimationId != 0) {
            // sd155: MediaPlayer.create() below does a synchronous prepare on the
            // UI thread and stalls for seconds on this device (no working video
            // codec), which ANRs Settings. Skip the media preview entirely; the
            // static preview image is still shown by the layout. Vector
            // animations above are pure-Canvas and stay enabled.
            return;
        }
"""

with open(PATH, encoding="utf-8") as f:
    text = f.read()

if "sd155" in text:
    print("already patched (VideoPreference media preview disabled)")
    sys.exit(0)

if OLD not in text:
    sys.exit("anchor not found in VideoPreference.java")

text = text.replace(OLD, NEW, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(text)
print("patched VideoPreference.java (media preview disabled)")
