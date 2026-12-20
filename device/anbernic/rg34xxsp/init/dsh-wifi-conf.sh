#!/system/bin/sh
d=/data/vendor/wifi/wpa
mkdir -p $d/sockets 2>/dev/null
chown wifi:wifi $d $d/sockets 2>/dev/null
chmod 0770 $d $d/sockets 2>/dev/null
if [ ! -f $d/wpa_supplicant.conf ]; then
  printf 'update_config=1\nctrl_interface=/data/vendor/wifi/wpa/sockets\n' > $d/wpa_supplicant.conf
  chown wifi:wifi $d/wpa_supplicant.conf 2>/dev/null
  chmod 0660 $d/wpa_supplicant.conf 2>/dev/null
fi
