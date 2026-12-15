#!/usr/bin/env python3
"""sd146/sd147: publish ONLY the wpa_supplicant init service rc.

Background (why the rc is needed at all):

  external/wpa_supplicant_8 installs its LOCAL_INIT_RC only when
  WIFI_HIDL_UNIFIED_SUPPLICANT_SERVICE_RC_ENTRY == true.  With this tree that
  file never reached out/target/product/rg34xxsp/vendor/etc, so on device
  WifiService's SystemService.start("wpa_supplicant") hit
  "Could not find 'wpa_supplicant' for ctl.start" (EPERM) and system_server
  crashed in WifiHandlerThread.  sd80 worked around it with a fake
  `/system/bin/sleep 1000000` service, which made every scan come back empty.

  The real binary is installed (/vendor/bin/hw/wpa_supplicant, built with
  CONFIG_CTRL_IFACE_HIDL=y); it only lacked the init service stanza.
  /vendor/etc is already overlaid writable by the first stage, so publishing
  the rc from the ramdisk is enough.

sd147 LESSON -- never duplicate the supplicant VINTF fragment here:

  sd146 also published /vendor/etc/vintf/manifest/
  android.hardware.wifi.supplicant@1.3-service.xml.  Boot d853bb91 (2026-11-22)
  then showed hwservicemanager failing to parse the WHOLE device manifest:

      VINTF parse error: Cannot add manifest fragment ...wifi.supplicant@1.3-
      service.xml: HAL "android.hardware.wifi.supplicant" has a conflict.

  because the build had ALREADY installed that HAL's fragment -- under the name
  /vendor/etc/vintf/manifest/manifest.xml (LOCAL_VINTF_FRAGMENTS is literally
  `hidl/1.3/manifest.xml`, so the fragment lands as manifest.xml instead of a
  HAL-named file).  A failed device-manifest parse means *no* HAL can register:
  health, audio, wifi, keymaster, cas, gatekeeper and gralloc all aborted with
  registerAsService() = -2147483648, SurfaceFlinger died with
  "gralloc-mapper is missing", and the panel only showed the console.

  So: rc yes, manifest fragment never.  The supplicant HAL entry is already
  present in vendor/etc/vintf/manifest/manifest.xml.
"""

import sys

PATH = "/root/android/lineage/system/core/init/first_stage_init.cpp"

CODE = r'''// sd146: real wpa_supplicant init service. The binary is in the vendor image;
// only its service stanza was missing (see patches/patch-wifi-supplicant-rc.py).
// sd147: DO NOT publish a supplicant VINTF manifest fragment from here -- the
// build already ships one (vendor/etc/vintf/manifest/manifest.xml) and a
// duplicate makes hwservicemanager reject the WHOLE device manifest, which
// takes down every HAL (boot d853bb91).
const char kWpaSupplicantRc[] =
    "service wpa_supplicant /vendor/bin/hw/wpa_supplicant -O/data/vendor/wifi/wpa/sockets -dd -g@android:wpa_wlan0\n"
    "    interface android.hardware.wifi.supplicant@1.0::ISupplicant default\n"
    "    interface android.hardware.wifi.supplicant@1.1::ISupplicant default\n"
    "    interface android.hardware.wifi.supplicant@1.2::ISupplicant default\n"
    "    interface android.hardware.wifi.supplicant@1.3::ISupplicant default\n"
    "    class main\n"
    "    socket wpa_wlan0 dgram 660 wifi wifi\n"
    "    disabled\n"
    "    oneshot\n";

// sd150: wpa_supplicant refuses to create the STA interface without a config
// file. Boot 93bea3e5 (p01.txt, the previous boot's logcat tail) showed:
//
//   E wpa_supplicant: Conf file does not exists:
//         /data/vendor/wifi/wpa/wpa_supplicant.conf
//   E SupplicantStaIfaceHal: Failed to create ISupplicantIface 1
//   E SupplicantStaIfaceHal: setupIface got null iface
//   E WifiNative: Failed to setup iface in supplicant
//
// The Wi-Fi HAL, wificond and the scanner were all fine by then
// ("Successfully setup Iface{Name=wlan0,...} isUp=true"), so this one missing
// file is what kept the framework from ever turning Wi-Fi on. This script
// seeds a minimal HIDL-mode config on first boot (never clobbering an existing
// one, so saved networks in /data survive a reboot).
const char kDshWifiConfSh[] =
    "#!/system/bin/sh\n"
    "d=/data/vendor/wifi/wpa\n"
    "mkdir -p $d/sockets 2>/dev/null\n"
    "chown wifi:wifi $d $d/sockets 2>/dev/null\n"
    "chmod 0770 $d $d/sockets 2>/dev/null\n"
    "if [ ! -f $d/wpa_supplicant.conf ]; then\n"
    "  printf 'update_config=1\\nctrl_interface=/data/vendor/wifi/wpa/sockets\\n'"
    " > $d/wpa_supplicant.conf\n"
    "  chown wifi:wifi $d/wpa_supplicant.conf 2>/dev/null\n"
    "  chmod 0660 $d/wpa_supplicant.conf 2>/dev/null\n"
    "fi\n";

// Ran as a core-class oneshot from post-fs-data, long before the framework
// starts the supplicant at user unlock.
const char kDshWifiConfRc[] =
    "service dsh-wifi-conf /system/bin/sh /metadata/dsh/wifi-conf.sh\n"
    "    class core\n"
    "    user root\n"
    "    group root wifi\n"
    "    oneshot\n"
    "\n"
    "on post-fs-data\n"
    "    start dsh-wifi-conf\n";

'''

FUNC_ANCHOR = "void PublishServiceRcOverrides() {"

PUBLISH_ANCHOR = """    PublishTextFile("/vendor/etc/init/93-wifi-stub.rc", kWifiStubRcOff, 0644);
"""

PUBLISH_ADD = PUBLISH_ANCHOR + """    PublishTextFile("/vendor/etc/init/android.hardware.wifi.supplicant-service.rc",
                    kWpaSupplicantRc, 0644);
    PublishTextFile("/metadata/dsh/wifi-conf.sh", kDshWifiConfSh, 0755);
    PublishTextFile("/vendor/etc/init/94-dsh-wifi-conf.rc", kDshWifiConfRc, 0644);
"""

with open(PATH, encoding="utf-8") as f:
    text = f.read()

if "kWpaSupplicantRc" in text:
    print("already patched (supplicant rc published), nothing to do")
    sys.exit(0)

if FUNC_ANCHOR not in text:
    sys.exit("anchor for the consts not found")
if PUBLISH_ANCHOR not in text:
    sys.exit("anchor for the wifi stub rc publish not found")

text = text.replace(FUNC_ANCHOR, CODE + FUNC_ANCHOR, 1)
text = text.replace(PUBLISH_ANCHOR, PUBLISH_ADD, 1)

with open(PATH, "w", encoding="utf-8") as f:
    f.write(text)

print("patched", PATH, "lines:", len(text.splitlines()))