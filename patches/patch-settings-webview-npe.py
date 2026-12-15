#!/usr/bin/env python3
"""sd159: stop Developer options from crashing on the missing WebView service.

live-logcat.txt (boot 452047cb):
    FATAL EXCEPTION: main  Process: com.android.settings
    java.lang.NullPointerException: Attempt to invoke interface method
      'android.content.pm.PackageInfo android.webkit.IWebViewUpdateService
       .getCurrentWebViewPackage(...)' on a null object reference
      at WebViewUpdateServiceWrapper.getCurrentWebViewPackage(WebViewUpdateServiceWrapper.java:46)
      at WebViewAppPreferenceController.getDefaultAppInfo(...)
      ...
      at ControllerTask... updateState
    Force finishing activity com.android.settings/.SubSettings

WebViewFactory.getUpdateService() returns null on this build (no WebView update
service registered), but the wrapper only catches RemoteException, so the NPE
escapes and kills Settings every time Developer options' "WebView implementation"
row is populated. Catch RuntimeException (which covers NPE) and return null; the
controller already prints "None" when the package is null.
"""

import sys

PATH = "/root/android/lineage/packages/apps/Settings/src/com/android/settings/webview/WebViewUpdateServiceWrapper.java"

OLD = """    public PackageInfo getCurrentWebViewPackage() {
        try {
            return WebViewFactory.getUpdateService().getCurrentWebViewPackage();
        } catch (RemoteException e) {
            Log.e(TAG, e.toString());
        }
        return null;
    }
"""

NEW = """    public PackageInfo getCurrentWebViewPackage() {
        try {
            android.webkit.IWebViewUpdateService service = WebViewFactory.getUpdateService();
            if (service == null) {
                // sd159: no webviewupdate service on this build; avoid NPE.
                Log.w(TAG, "WebViewUpdateService is null; no current WebView package");
                return null;
            }
            return service.getCurrentWebViewPackage();
        } catch (RemoteException e) {
            Log.e(TAG, e.toString());
        } catch (RuntimeException e) {
            // sd159: getUpdateService() can hand back a null and the old code only
            // caught RemoteException, so the NPE killed Settings (Developer options).
            Log.e(TAG, e.toString());
        }
        return null;
    }
"""

with open(PATH, encoding="utf-8") as f:
    text = f.read()

if "sd159" in text:
    print("already patched (WebViewUpdateServiceWrapper null-safe)")
    sys.exit(0)
if OLD not in text:
    sys.exit("anchor not found in WebViewUpdateServiceWrapper.java")

text = text.replace(OLD, NEW, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(text)
print("patched WebViewUpdateServiceWrapper.java (null-safe)")
