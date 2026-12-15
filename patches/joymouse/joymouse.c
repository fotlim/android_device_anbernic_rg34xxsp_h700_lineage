// dsh-joymouse: gamepad -> virtual mouse/keyboard for the RG34XX-SP
// (no touchscreen, built-in "H700 Gamepad", 17 keys + 2 sticks).
//
// sd145: uinput virtual mouse; left stick -> pointer, face buttons -> clicks.
// sd148: right stick -> wheel (REL_WHEEL / REL_HWHEEL).
// sd150+: fully configurable. The daemon now GRABS the gamepad (EVIOCGRAB) and
//   becomes the sole translator, so any physical button can be remapped to any
//   action without the stock keylayout also firing. Settings live in
//   /data/misc/dsh/joymouse.conf and are hot-reloaded once per second, so the
//   DshJoyConfig app can change them without restarting anything.
//
// Config file (missing keys keep their defaults):
//   pointer_speed=5        px per 8ms tick at full deflection
//   scroll_speed=6         wheel percent: notch-per-tick factor = value/100
//   deadzone=22            percent of half-range ignored around centre
//   hide_ms=3000           idle time before the pointer is hidden
//   btn_a=mleft            action per physical button (see kActions below)
//   btn_b=back  btn_x=menu  btn_y=mmiddle
//   btn_l1=none btn_r1=none btn_l2=none btn_r2=none
//   btn_select=recents btn_start=home btn_menu=none
//   btn_l3=wake btn_r3=none
//   dpad_up=dpad_up dpad_down=dpad_down dpad_left=dpad_left dpad_right=dpad_right
//
// Build: aarch64-linux-gnu-gcc -static -O2 -o dsh-joymouse joymouse.c

#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <linux/input.h>
#include <linux/uinput.h>

#define CONF_PATH "/data/misc/dsh/joymouse.conf"
#define CONF_DIR  "/data/misc/dsh"

/* ---- actions ------------------------------------------------------------ */
enum act {
    A_NONE = 0, A_MLEFT, A_MRIGHT, A_MMIDDLE,
    A_ENTER, A_BACK, A_HOME, A_MENU, A_RECENTS,
    A_DUP, A_DDOWN, A_DLEFT, A_DRIGHT,
    A_VOLUP, A_VOLDOWN, A_MUTE, A_PLAYPAUSE, A_NEXT, A_PREV,
    A_SCROLLUP, A_SCROLLDOWN, A_WAKE
};

static const struct { const char *tok; int act; } kActions[] = {
    {"none", A_NONE}, {"mleft", A_MLEFT}, {"mright", A_MRIGHT}, {"mmiddle", A_MMIDDLE},
    {"enter", A_ENTER}, {"back", A_BACK}, {"home", A_HOME}, {"menu", A_MENU},
    {"recents", A_RECENTS},
    {"dpad_up", A_DUP}, {"dpad_down", A_DDOWN}, {"dpad_left", A_DLEFT}, {"dpad_right", A_DRIGHT},
    {"vol_up", A_VOLUP}, {"vol_down", A_VOLDOWN}, {"mute", A_MUTE},
    {"play_pause", A_PLAYPAUSE}, {"next", A_NEXT}, {"prev", A_PREV},
    {"scroll_up", A_SCROLLUP}, {"scroll_down", A_SCROLLDOWN}, {"wake", A_WAKE},
};

/* ---- slots (physical buttons) ------------------------------------------ */
enum slot {
    S_A = 0, S_B, S_X, S_Y, S_L1, S_R1, S_L2, S_R2,
    S_SELECT, S_START, S_MENU, S_L3, S_R3,
    S_DUP, S_DDOWN, S_DLEFT, S_DRIGHT, S_COUNT
};

static const struct { int code; int slot; } kButCodes[] = {
    {BTN_EAST, S_A}, {BTN_SOUTH, S_B}, {BTN_NORTH, S_X}, {BTN_WEST, S_Y},
    {BTN_TL, S_L1}, {BTN_TR, S_R1}, {BTN_TL2, S_L2}, {BTN_TR2, S_R2},
    {BTN_SELECT, S_SELECT}, {BTN_START, S_START}, {BTN_MODE, S_MENU},
    {BTN_THUMBL, S_L3}, {BTN_THUMBR, S_R3},
    {BTN_DPAD_UP, S_DUP}, {BTN_DPAD_DOWN, S_DDOWN},
    {BTN_DPAD_LEFT, S_DLEFT}, {BTN_DPAD_RIGHT, S_DRIGHT},
};

static const char *kSlotKey[S_COUNT] = {
    "btn_a", "btn_b", "btn_x", "btn_y", "btn_l1", "btn_r1", "btn_l2", "btn_r2",
    "btn_select", "btn_start", "btn_menu", "btn_l3", "btn_r3",
    "dpad_up", "dpad_down", "dpad_left", "dpad_right"
};

/* ---- config ------------------------------------------------------------ */
struct cfg {
    int pointer_speed;   /* px per tick */
    int scroll_pct;      /* notch factor = /100 */
    int deadzone_pct;    /* 0..90 */
    int hide_ms;
    int map[S_COUNT];
};

static struct cfg g_cfg;

static void cfg_defaults(struct cfg *c) {
    c->pointer_speed = 5;
    c->scroll_pct = 12;
    c->deadzone_pct = 22;
    c->hide_ms = 3000;
    c->map[S_A] = A_MLEFT;  c->map[S_B] = A_BACK;  c->map[S_X] = A_MENU;  c->map[S_Y] = A_MMIDDLE;
    c->map[S_L1] = A_NONE;  c->map[S_R1] = A_NONE; c->map[S_L2] = A_NONE; c->map[S_R2] = A_NONE;
    c->map[S_SELECT] = A_RECENTS; c->map[S_START] = A_HOME; c->map[S_MENU] = A_NONE;
    c->map[S_L3] = A_WAKE;  c->map[S_R3] = A_NONE;
    c->map[S_DUP] = A_DUP; c->map[S_DDOWN] = A_DDOWN; c->map[S_DLEFT] = A_DLEFT; c->map[S_DRIGHT] = A_DRIGHT;
}

static int act_from_token(const char *t) {
    for (size_t i = 0; i < sizeof(kActions)/sizeof(kActions[0]); i++)
        if (strcmp(kActions[i].tok, t) == 0) return kActions[i].act;
    return -1;
}

static const char *token_from_act(int a) {
    for (size_t i = 0; i < sizeof(kActions)/sizeof(kActions[0]); i++)
        if (kActions[i].act == a) return kActions[i].tok;
    return "none";
}

static void jlog(const char *fmt, ...) {
    char buf[512];
    va_list ap; va_start(ap, fmt); vsnprintf(buf, sizeof(buf), fmt, ap); va_end(ap);
    int k = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
    if (k >= 0) { dprintf(k, "dsh-joymouse: %s\n", buf); close(k); }
    int f = open("/metadata/dsh/joymouse.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    if (f >= 0) { dprintf(f, "dsh-joymouse: %s\n", buf); close(f); }
}

static long now_ms(void) {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000L + ts.tv_nsec / 1000000L;
}

static int clamp(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }

/* Write a default config (0666 so the settings app can edit it) if absent. */
static void ensure_conf(void) {
    struct stat st;
    if (stat(CONF_PATH, &st) == 0) return;
    mkdir(CONF_DIR, 0777);
    chmod(CONF_DIR, 0777);
    int fd = open(CONF_PATH, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0666);
    if (fd < 0) { jlog("cannot create %s: %d (%s)", CONF_PATH, errno, strerror(errno)); return; }
    dprintf(fd, "# dsh-joymouse config. Edited by DshJoyConfig app.\n");
    dprintf(fd, "pointer_speed=%d\nscroll_speed=%d\ndeadzone=%d\nhide_ms=%d\n",
            g_cfg.pointer_speed, g_cfg.scroll_pct, g_cfg.deadzone_pct, g_cfg.hide_ms);
    for (int s = 0; s < S_COUNT; s++)
        dprintf(fd, "%s=%s\n", kSlotKey[s], token_from_act(g_cfg.map[s]));
    close(fd);
    chmod(CONF_PATH, 0666);
    jlog("wrote default config %s", CONF_PATH);
}

/* Parse the config; unknown keys/actions ignored. Returns 1 if anything read. */
static int load_conf(void) {
    FILE *f = fopen(CONF_PATH, "r");
    if (!f) return 0;
    char line[256];
    int any = 0;
    while (fgets(line, sizeof(line), f)) {
        char *p = line;
        while (*p && isspace((unsigned char)*p)) p++;
        if (*p == '#' || *p == '\0') continue;
        char *eq = strchr(p, '=');
        if (!eq) continue;
        *eq = '\0';
        char *key = p, *val = eq + 1;
        char *e = key + strlen(key);
        while (e > key && isspace((unsigned char)e[-1])) *--e = '\0';
        while (*val && isspace((unsigned char)*val)) val++;
        e = val + strlen(val);
        while (e > val && isspace((unsigned char)e[-1])) *--e = '\0';

        if (!strcmp(key, "pointer_speed")) g_cfg.pointer_speed = clamp(atoi(val), 1, 40);
        else if (!strcmp(key, "scroll_speed")) g_cfg.scroll_pct = clamp(atoi(val), 1, 100);
        else if (!strcmp(key, "deadzone")) g_cfg.deadzone_pct = clamp(atoi(val), 0, 90);
        else if (!strcmp(key, "hide_ms")) g_cfg.hide_ms = clamp(atoi(val), 0, 60000);
        else {
            for (int s = 0; s < S_COUNT; s++) {
                if (!strcmp(key, kSlotKey[s])) {
                    int a = act_from_token(val);
                    if (a >= 0) g_cfg.map[s] = a;
                    break;
                }
            }
        }
        any = 1;
    }
    fclose(f);
    return any;
}

/* ---- uinput ------------------------------------------------------------ */
static int bit_get(unsigned long *bits, int bit) {
    return (bits[bit / (8 * sizeof(unsigned long))] >> (bit % (8 * sizeof(unsigned long)))) & 1UL;
}

static int open_uinput(void) {
    int fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd >= 0) return fd;
    if (errno == ENOENT) {
        unlink("/dev/uinput");
        if (mknod("/dev/uinput", S_IFCHR | 0666, makedev(10, 223)) != 0)
            jlog("mknod /dev/uinput failed: %d (%s)", errno, strerror(errno));
        chmod("/dev/uinput", 0666);
        fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    }
    return fd;
}

static void set_key(int ui, int code) { ioctl(ui, UI_SET_KEYBIT, code); }

static int create_dev(void) {
    int ui = open_uinput();
    if (ui < 0) { jlog("open /dev/uinput failed: %d (%s)", errno, strerror(errno)); return -1; }
    ioctl(ui, UI_SET_EVBIT, EV_KEY);
    ioctl(ui, UI_SET_EVBIT, EV_REL);
    ioctl(ui, UI_SET_EVBIT, EV_SYN);
    ioctl(ui, UI_SET_PROPBIT, INPUT_PROP_POINTER);

    set_key(ui, BTN_LEFT); set_key(ui, BTN_RIGHT); set_key(ui, BTN_MIDDLE);
    set_key(ui, KEY_ENTER); set_key(ui, KEY_BACK); set_key(ui, KEY_HOME);
    set_key(ui, KEY_MENU); set_key(ui, KEY_APPSELECT);
    set_key(ui, KEY_UP); set_key(ui, KEY_DOWN); set_key(ui, KEY_LEFT); set_key(ui, KEY_RIGHT);
    set_key(ui, KEY_VOLUMEUP); set_key(ui, KEY_VOLUMEDOWN); set_key(ui, KEY_MUTE);
    set_key(ui, KEY_PLAYPAUSE); set_key(ui, KEY_NEXTSONG); set_key(ui, KEY_PREVIOUSSONG);

    ioctl(ui, UI_SET_RELBIT, REL_X); ioctl(ui, UI_SET_RELBIT, REL_Y);
    ioctl(ui, UI_SET_RELBIT, REL_WHEEL); ioctl(ui, UI_SET_RELBIT, REL_HWHEEL);

    struct uinput_setup us; memset(&us, 0, sizeof(us));
    // sd154: use a vendor/product that does NOT match the physical gamepad
    // (0x484b/0x14df). Otherwise Android applies Vendor_484b_Product_14df.kl to
    // this virtual device, and that layout maps the raw gamepad codes (305->BACK
    // etc.) but NOT the Linux keycodes we emit (158 KEY_BACK, 172 KEY_HOME,
    // 139 KEY_MENU, 580 KEY_APPSELECT, arrows, volume...). Unmapped => dropped,
    // which is why mouse clicks/scroll worked but B (back) and other key actions
    // did nothing. A unique id makes Android fall back to Generic.kl, which maps
    // those keycodes correctly.
    us.id.bustype = BUS_USB; us.id.vendor = 0x484b; us.id.product = 0x14df; us.id.version = 1;
    snprintf(us.name, sizeof(us.name), "Dsh Joy Mouse");
    if (ioctl(ui, UI_DEV_SETUP, &us) < 0 || ioctl(ui, UI_DEV_CREATE) < 0) {
        jlog("uinput create failed: %d (%s)", errno, strerror(errno));
        close(ui); return -1;
    }
    return ui;
}

static void emit(int ui, int type, int code, int value) {
    if (ui < 0) return;
    struct input_event e; memset(&e, 0, sizeof(e));
    e.type = type; e.code = code; e.value = value;
    if (write(ui, &e, sizeof(e)) < 0) {}
}

/* action -> what to emit. For keys returns code (>0); mouse buttons negative;
 * 0 = not a key action. */
static int act_key_code(int a) {
    switch (a) {
        case A_MLEFT: return -BTN_LEFT;
        case A_MRIGHT: return -BTN_RIGHT;
        case A_MMIDDLE: return -BTN_MIDDLE;
        case A_ENTER: return KEY_ENTER;
        case A_BACK: return KEY_BACK;
        case A_HOME: return KEY_HOME;
        case A_MENU: return KEY_MENU;
        case A_RECENTS: return KEY_APPSELECT;
        case A_DUP: return KEY_UP;
        case A_DDOWN: return KEY_DOWN;
        case A_DLEFT: return KEY_LEFT;
        case A_DRIGHT: return KEY_RIGHT;
        case A_VOLUP: return KEY_VOLUMEUP;
        case A_VOLDOWN: return KEY_VOLUMEDOWN;
        case A_MUTE: return KEY_MUTE;
        case A_PLAYPAUSE: return KEY_PLAYPAUSE;
        case A_NEXT: return KEY_NEXTSONG;
        case A_PREV: return KEY_PREVIOUSSONG;
        default: return 0;
    }
}

/* ---- sticks ------------------------------------------------------------ */
static double norm_axis(int val, int center, int half, double dead) {
    if (half <= 0) return 0;
    double n = (double)(val - center) / (double)half;
    if (n > 1) n = 1; if (n < -1) n = -1;
    if (n > -dead && n < dead) return 0;
    return (n > 0) ? (n - dead) / (1 - dead) : (n + dead) / (1 - dead);
}

static int axis_step(int val, int center, int half, double dead, int speed) {
    double n = norm_axis(val, center, half, dead);
    int s = (int)(n * speed);
    if (s == 0 && n != 0) s = (n > 0) ? 1 : -1;
    return s;
}

static int find_gamepad(char *path, size_t plen, char *name, size_t nlen) {
    for (int i = 0; i < 32; i++) {
        char p[64];
        snprintf(p, sizeof(p), "/dev/input/event%d", i);
        int fd = open(p, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        char nm[128] = {0};
        ioctl(fd, EVIOCGNAME(sizeof(nm) - 1), nm);
        unsigned long absb[(ABS_MAX / (8 * sizeof(unsigned long))) + 2]; memset(absb, 0, sizeof(absb));
        unsigned long keyb[(KEY_MAX / (8 * sizeof(unsigned long))) + 2]; memset(keyb, 0, sizeof(keyb));
        ioctl(fd, EVIOCGBIT(EV_ABS, sizeof(absb)), absb);
        ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(keyb)), keyb);
        int left = bit_get(absb, ABS_X) && bit_get(absb, ABS_Y);
        int right = bit_get(absb, ABS_RX) && bit_get(absb, ABS_RY);
        int btn = bit_get(keyb, BTN_SOUTH) || bit_get(keyb, BTN_GAMEPAD) ||
                  bit_get(keyb, BTN_JOYSTICK) || bit_get(keyb, BTN_EAST);
        int namehit = (strstr(nm, "Gamepad") || strstr(nm, "H700") || strstr(nm, "joypad"));
        if ((left || right) && (namehit || btn)) {
            snprintf(path, plen, "%s", p);
            if (name && nlen) snprintf(name, nlen, "%s", nm);
            jlog("gamepad at %s name=[%s] left=%d right=%d btn=%d", p, nm, left, right, btn);
            return fd;
        }
        close(fd);
    }
    return -1;
}

int main(void) {
    jlog("start sd151");
    cfg_defaults(&g_cfg);
    ensure_conf();
    load_conf();
    struct stat cst; long conf_mtime = 0;
    if (stat(CONF_PATH, &cst) == 0) conf_mtime = (long)cst.st_mtime;

    char gp[64] = {0}, gpname[128] = {0};
    int gi = -1;
    for (int t = 0; t < 600; t++) {
        gi = find_gamepad(gp, sizeof(gp), gpname, sizeof(gpname));
        if (gi >= 0) break;
        if (t == 0) jlog("no gamepad yet, waiting...");
        sleep(1);
    }
    if (gi < 0) { jlog("no gamepad after wait, exit"); return 1; }

    /* Grab: we are now the only consumer, so remaps don't double with the
     * stock keylayout. */
    /* sd158: do NOT grab. Keeping the physical device flowing means the
     * stock keylayout still delivers ENTER/BACK/HOME/dpad, which is the
     * "previous version" control feel users preferred. joymouse only
     * adds the pointer, wheel and mouse buttons on top. */
    jlog("not grabbing gamepad (native keylayout retained)");

    struct input_absinfo ix, iy;
    memset(&ix, 0, sizeof(ix)); memset(&iy, 0, sizeof(iy));
    ioctl(gi, EVIOCGABS(ABS_X), &ix);
    ioctl(gi, EVIOCGABS(ABS_Y), &iy);
    int cx = (ix.minimum + ix.maximum) / 2, hx = (ix.maximum - ix.minimum) / 2;
    int cy = (iy.minimum + iy.maximum) / 2, hy = (iy.maximum - iy.minimum) / 2;
    if (hx <= 0) hx = 1; if (hy <= 0) hy = 1;

    int have_right = 0, rcx = 0, rhx = 1, rcy = 0, rhy = 1;
    {
        unsigned long absb[(ABS_MAX / (8 * sizeof(unsigned long))) + 2]; memset(absb, 0, sizeof(absb));
        ioctl(gi, EVIOCGBIT(EV_ABS, sizeof(absb)), absb);
        if (bit_get(absb, ABS_RX) && bit_get(absb, ABS_RY)) {
            struct input_absinfo rx, ry; memset(&rx, 0, sizeof(rx)); memset(&ry, 0, sizeof(ry));
            ioctl(gi, EVIOCGABS(ABS_RX), &rx);
            ioctl(gi, EVIOCGABS(ABS_RY), &ry);
            rcx = (rx.minimum + rx.maximum) / 2; rhx = (rx.maximum - rx.minimum) / 2;
            rcy = (ry.minimum + ry.maximum) / 2; rhy = (ry.maximum - ry.minimum) / 2;
            if (rhx <= 0) rhx = 1; if (rhy <= 0) rhy = 1;
            have_right = 1;
            jlog("right stick -> wheel: RX %d..%d RY %d..%d", rx.minimum, rx.maximum, ry.minimum, ry.maximum);
        } else {
            jlog("no right stick axes; wheel disabled");
        }
    }
    jlog("axes L X %d..%d Y %d..%d", ix.minimum, ix.maximum, iy.minimum, iy.maximum);

    int ui = create_dev();
    if (ui < 0) return 1;
    int active = 1;
    int cur_x = cx, cur_y = cy, cur_rx = rcx, cur_ry = rcy;
    long last_move = now_ms();
    double acc_v = 0.0, acc_h = 0.0;
    long rel_ev = 0, wheel_ev = 0, btn_ev = 0, tick = 0;

    for (;;) {
        struct input_event ev;
        while (read(gi, &ev, sizeof(ev)) == (ssize_t)sizeof(ev)) {
            if (ev.type == EV_ABS) {
                int woke = 0;
                if (!active && ((have_right && (ev.code == ABS_RX || ev.code == ABS_RY)) ||
                                ev.code == ABS_X || ev.code == ABS_Y)) {
                    ui = create_dev();
                    if (ui >= 0) { active = 1; cur_x = cx; cur_y = cy; cur_rx = rcx; cur_ry = rcy;
                                   acc_v = acc_h = 0.0; woke = 1; jlog("woke by stick"); }
                }
                if (ev.code == ABS_X) cur_x = ev.value;
                else if (ev.code == ABS_Y) cur_y = ev.value;
                else if (have_right && ev.code == ABS_RX) cur_rx = ev.value;
                else if (have_right && ev.code == ABS_RY) cur_ry = ev.value;
                if (active && !woke) last_move = now_ms();
            } else if (ev.type == EV_KEY) {
                int slot = -1;
                for (size_t i = 0; i < sizeof(kButCodes)/sizeof(kButCodes[0]); i++)
                    if (kButCodes[i].code == ev.code) { slot = kButCodes[i].slot; break; }
                if (slot < 0) continue;
                int a = g_cfg.map[slot];
                /* sd154: when the pointer was hidden (device destroyed) ANY
                 * button press must still work. Previously only the dedicated
                 * A_WAKE action recreated the device, so e.g. B (back) did
                 * nothing while idle. Recreate on any key-down, then act. */
                if (ev.value == 1 && !active) {
                    ui = create_dev();
                    if (ui >= 0) { active = 1; cur_x = cx; cur_y = cy; cur_rx = rcx; cur_ry = rcy;
                                   acc_v = acc_h = 0.0; jlog("woke by button"); }
                }
                if (a == A_WAKE) {
                    continue;
                }
                if (a == A_NONE) continue;
                if (a == A_SCROLLUP || a == A_SCROLLDOWN) {
                    if (ev.value == 1 && active) {
                        emit(ui, EV_REL, REL_WHEEL, a == A_SCROLLUP ? 1 : -1);
                        emit(ui, EV_SYN, SYN_REPORT, 0); wheel_ev++;
                    }
                    continue;
                }
                int kc = act_key_code(a);
                if (kc == 0) continue;
                if (active) {
                    if (kc < 0) emit(ui, EV_KEY, -kc, ev.value ? 1 : 0);
                    else        emit(ui, EV_KEY, kc, ev.value ? 1 : 0);
                    emit(ui, EV_SYN, SYN_REPORT, 0);
                    btn_ev++;
                }
            }
        }
        if (active) {
            double dead = g_cfg.deadzone_pct / 100.0;
            int dx = axis_step(cur_x, cx, hx, dead, g_cfg.pointer_speed);
            int dy = axis_step(cur_y, cy, hy, dead, g_cfg.pointer_speed);
            if (dx || dy) {
                if (dx) emit(ui, EV_REL, REL_X, dx);
                if (dy) emit(ui, EV_REL, REL_Y, dy);
                emit(ui, EV_SYN, SYN_REPORT, 0); rel_ev++; last_move = now_ms();
            }
            if (have_right) {
                double rdead = dead > 0.30 ? dead : 0.30;   /* keep wheel from drifting */
                double factor = g_cfg.scroll_pct / 100.0;
                double nv = norm_axis(cur_ry, rcy, rhy, rdead);
                double nh = norm_axis(cur_rx, rcx, rhx, rdead);
                int sent = 0;
                if (nv != 0) {
                    acc_v += nv * factor;
                    if (acc_v >= 1.0 || acc_v <= -1.0) {
                        int n = (int)acc_v; if (n == 0) n = acc_v > 0 ? 1 : -1;
                        emit(ui, EV_REL, REL_WHEEL, n); acc_v -= n; sent = 1;
                    }
                } else acc_v = 0;
                if (nh != 0) {
                    acc_h += nh * factor;
                    if (acc_h >= 1.0 || acc_h <= -1.0) {
                        int n = (int)acc_h; if (n == 0) n = acc_h > 0 ? 1 : -1;
                        emit(ui, EV_REL, REL_HWHEEL, n); acc_h -= n; sent = 1;
                    }
                } else acc_h = 0;
                if (sent) { emit(ui, EV_SYN, SYN_REPORT, 0); wheel_ev++; last_move = now_ms(); }
            }
            if (g_cfg.hide_ms > 0 && now_ms() - last_move > g_cfg.hide_ms) {
                ioctl(ui, UI_DEV_DESTROY); close(ui); ui = -1; active = 0;
                jlog("idle>%dms -> hidden (move stick or wake button)", g_cfg.hide_ms);
            }
        }
        /* hot reload config once per second */
        if ((++tick % 125) == 0) {
            struct stat st;
            if (stat(CONF_PATH, &st) == 0 && (long)st.st_mtime != conf_mtime) {
                conf_mtime = (long)st.st_mtime;
                cfg_defaults(&g_cfg); load_conf();
                jlog("config reloaded (pspd=%d scroll=%d dead=%d hide=%d)",
                     g_cfg.pointer_speed, g_cfg.scroll_pct, g_cfg.deadzone_pct, g_cfg.hide_ms);
            }
        }
        usleep(8000);
    }
    return 0;
}
