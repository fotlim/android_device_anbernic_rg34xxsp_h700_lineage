/*
 * Copyright 2016, The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

/*
 * sd148 (RG34XX-SP / Allwinner H700, RTL8821CS):
 *
 * This device has no vendor WiFi legacy HAL: the driver is mainline rtw88
 * (SDIO, nl80211), scanning is done by wificond and association by the
 * wpa_supplicant HIDL daemon. Upstream's fallback here returns
 * WIFI_ERROR_NOT_SUPPORTED, which makes
 *
 *     WifiLegacyHal::initialize()  ->  "Failed to initialize legacy hal function table"
 *     HwService (wifi@1.0-service) ->  "Failed to initialize legacy HAL: NOT_SUPPORTED"
 *     WifiService                 ->  "Wifi HAL start failed"  -> WiFi switches itself off
 *
 * which is exactly the "scan, find nothing, turn WiFi back off" symptom.
 *
 * The legacy HAL is still asked for three things on the start path
 * (see WifiLegacyHal::start() and retrieveIfaceHandles()):
 *   wifi_initialize(handle)                     -- must produce a global handle
 *   wifi_get_ifaces(handle, &n, &handles)       -- must list the wlan netdevs
 *   wifi_get_iface_name(handle, name, size)     -- must name each of them
 * Everything else in the table may keep returning NOT_SUPPORTED; the parts of
 * the stack that actually move packets never call into it.
 *
 * So this shim implements exactly those three over getifaddrs() and leaves the
 * rest of HalTool's stub table untouched.
 */

#include <ifaddrs.h>
#include <net/if.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

#include "hardware_legacy/wifi_hal.h"

// No android/log.h here: libwifi-hal-fallback is a plain static library that
// does not link liblog. stderr is enough for bring-up (init forwards a
// service's stderr to the kernel log).
#define LOGI(...) fprintf(stderr, __VA_ARGS__), fprintf(stderr, "\n")
#define LOGE(...) fprintf(stderr, __VA_ARGS__), fprintf(stderr, "\n")

namespace {

constexpr int kMaxIfaces = 8;

// The legacy HAL event loop must BLOCK until cleanup() asks it to stop.
// WifiLegacyHal::runEventLoop() does, after wifi_event_loop() returns,
//   CHECK(awaiting_event_loop_termination_) <<
//       "Legacy HAL event loop terminated, but HAL was not stopping"
// so the HalTool stub (which returns immediately) aborts the whole HAL service
// (boot 3ba641fe: SIGABRT 'Legacy HAL event loop terminated, but HAL was not
// stopping'). This flag is what our cleanup() flips.
volatile int g_event_loop_running = 0;

struct shim_iface {
    char name[IFNAMSIZ];
};

struct shim_handle {
    int num;
    shim_iface ifaces[kMaxIfaces];
    // wifi_get_ifaces() hands back an ARRAY OF HANDLE POINTERS, not an array of
    // interface structs: the caller does `iface_handles[i]` and passes each
    // element straight to wifi_get_iface_name(). Returning &ifaces[0] made the
    // caller read the first 8 bytes of shim_iface (the name string) as a
    // pointer, and it segfaulted at fault addr 0x306e616c77 == "wlan0" little
    // endian (boot 42544bb5: Wifi HAL started, then SIGSEGV).
    wifi_interface_handle handles[kMaxIfaces];
};

// Collect the names of "wlan*" netdevs. The driver is probed before HIDL
// services start, so wlan0 normally exists already; if it does not (or has a
// different name), fall back to "wlan0" so the stack still has an interface to
// bind to.
int find_wlan_ifaces(char (*out)[IFNAMSIZ], int max) {
    int n = 0;
    struct ifaddrs* list = nullptr;
    if (getifaddrs(&list) == 0) {
        for (struct ifaddrs* it = list; it != nullptr && n < max; it = it->ifa_next) {
            if (it->ifa_name == nullptr) {
                continue;
            }
            if (strncmp(it->ifa_name, "wlan", 4) != 0) {
                continue;
            }
            bool dup = false;
            for (int i = 0; i < n; i++) {
                if (strcmp(out[i], it->ifa_name) == 0) {
                    dup = true;
                    break;
                }
            }
            if (dup) {
                continue;
            }
            strncpy(out[n], it->ifa_name, IFNAMSIZ - 1);
            out[n][IFNAMSIZ - 1] = '\0';
            n++;
        }
        freeifaddrs(list);
    }
    if (n == 0) {
        strncpy(out[0], "wlan0", IFNAMSIZ - 1);
        out[0][IFNAMSIZ - 1] = '\0';
        n = 1;
        LOGE("no wlan netdev yet, falling back to wlan0");
    }
    return n;
}

}  // namespace

extern "C" {

static wifi_error shim_wifi_initialize(wifi_handle* handle) {
    if (handle == nullptr) {
        return WIFI_ERROR_INVALID_ARGS;
    }
    shim_handle* h = static_cast<shim_handle*>(calloc(1, sizeof(shim_handle)));
    if (h == nullptr) {
        return WIFI_ERROR_OUT_OF_MEMORY;
    }
    char names[kMaxIfaces][IFNAMSIZ] = {};
    h->num = find_wlan_ifaces(names, kMaxIfaces);
    for (int i = 0; i < h->num; i++) {
        strncpy(h->ifaces[i].name, names[i], IFNAMSIZ - 1);
        h->ifaces[i].name[IFNAMSIZ - 1] = '\0';
        h->handles[i] = reinterpret_cast<wifi_interface_handle>(&h->ifaces[i]);
        LOGI("legacy shim iface[%d]=%s", i, h->ifaces[i].name);
    }
    *handle = reinterpret_cast<wifi_handle>(h);
    return WIFI_SUCCESS;
}

static wifi_error shim_wifi_get_ifaces(wifi_handle handle, int* num_ifaces,
                                       wifi_interface_handle** ifaces) {
    if (handle == nullptr || num_ifaces == nullptr || ifaces == nullptr) {
        return WIFI_ERROR_INVALID_ARGS;
    }
    shim_handle* h = reinterpret_cast<shim_handle*>(handle);
    *num_ifaces = h->num;
    *ifaces = h->handles;  // array of handle POINTERS, see struct comment
    return WIFI_SUCCESS;
}

static wifi_error shim_wifi_get_iface_name(wifi_interface_handle iface, char* name, size_t size) {
    if (iface == nullptr || name == nullptr || size == 0) {
        return WIFI_ERROR_INVALID_ARGS;
    }
    shim_iface* i = reinterpret_cast<shim_iface*>(iface);
    strncpy(name, i->name, size - 1);
    name[size - 1] = '\0';
    return WIFI_SUCCESS;
}

// Blocks until cleanup() clears the flag. WifiLegacyHal runs this on a detached
// thread and CHECKs that it only returns when a stop is in progress.
static void shim_wifi_event_loop(wifi_handle handle) {
    (void)handle;
    g_event_loop_running = 1;
    while (g_event_loop_running) {
        sleep(1);
    }
}

static void shim_wifi_cleanup(wifi_handle handle, wifi_cleaned_up_handler handler) {
    g_event_loop_running = 0;
    // The legacy API expects the cleaned-up handler to be invoked once the
    // event loop has drained; WifiLegacyHal::stop() waits on that callback.
    if (handler != nullptr) {
        handler(handle);
    }
}

wifi_error init_wifi_vendor_hal_func_table(wifi_hal_fn* fn) {
    if (fn == nullptr) {
        return WIFI_ERROR_INVALID_ARGS;
    }
    fn->wifi_initialize = shim_wifi_initialize;
    fn->wifi_get_ifaces = shim_wifi_get_ifaces;
    fn->wifi_get_iface_name = shim_wifi_get_iface_name;
    fn->wifi_event_loop = shim_wifi_event_loop;
    fn->wifi_cleanup = shim_wifi_cleanup;
    LOGI("legacy HAL shim installed (initialize/get_ifaces/get_iface_name/event_loop/cleanup)");
    return WIFI_SUCCESS;
}

}  // extern "C"
