/* Button finder: watches every /dev/input device and asks for one button at a time.
 * usage: finder <event dir> <tty> <result file> [beep.wav] [seconds per button]
 * MIT License. */
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

#define MAX 256
static struct pollfd p[MAX];
static char nm[MAX][64];
static int n;
static FILE *tty, *lg;
static const char *wav;

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static void out(const char *f, ...) {
    va_list a;
    va_start(a, f);
    vfprintf(lg, f, a);
    va_end(a);
    fflush(lg);
    fsync(fileno(lg));
}

static void scr(const char *f, ...) {
    va_list a;
    fputs("\033[47;30m\033[2J\033[H\n\n", tty);
    va_start(a, f);
    vfprintf(tty, f, a);
    va_end(a);
    fflush(tty);
}

static void beep(void) {
    char c[400];
    if (!wav) return;
    snprintf(c, sizeof c, "timeout 3 aplay -q '%s' >/dev/null 2>&1 &", wav);
    if (system(c)) { }
}

/* Next key press or release within tmo seconds: device index, or -1. */
static int next_event(double tmo, int *val) {
    double end = now() + tmo;
    for (;;) {
        double left = end - now();
        if (left <= 0) return -1;
        if (poll(p, n, (int)(left * 1000) + 1) <= 0) continue;
        for (int i = 0; i < n; i++) {
            struct input_event x;
            if (p[i].revents & POLLIN) {
                while (read(p[i].fd, &x, sizeof x) == (ssize_t)sizeof x)
                    if (x.type == EV_KEY && x.value != 2) { *val = x.value; return i; }
            } else if (p[i].revents & (POLLERR | POLLHUP | POLLNVAL)) {
                p[i].fd = -1;
            }
        }
    }
}

static const char *B[][2] = {
    {"DPAD-UP", "D-PAD UP"}, {"DPAD-DOWN", "D-PAD DOWN"}, {"DPAD-LEFT", "D-PAD LEFT"},
    {"DPAD-RIGHT", "D-PAD RIGHT"}, {"BTN-A", "A"}, {"BTN-B", "B"}, {"BTN-X", "X"}, {"BTN-Y", "Y"},
    {"BTN_SELECT", "SELECT"}, {"BTN_START", "START"}, {"BTN_F", "FN"},
    {"BTN_TL", "L1 (left outer, back)"}, {"BTN_TL2", "L2 (left inner, back)"},
    {"BTN_TR", "R1 (right outer, back)"}, {"BTN_TR2", "R2 (right inner, back)"},
    {"BTN_THUMBL", "LEFT STICK (click in)"}, {"BTN_THUMBR", "RIGHT STICK (click in)"},
    {"VOL-UP", "VOLUME UP"}, {"VOL-DOWN", "VOLUME DOWN"}};

int main(int c, char **v) {
    const int N = sizeof B / sizeof *B;
    int count[MAX] = {0}, val, found = 0, last = -1;
    if (c < 4) return 2;
    tty = fopen(v[2], "w");
    lg = fopen(v[3], "a");
    wav = c > 4 && *v[4] ? v[4] : NULL;
    double tmo = c > 5 ? atof(v[5]) : 15;
    if (!tty || !lg) return 3;

    DIR *d = opendir(v[1]);
    struct dirent *e;
    while (d && (e = readdir(d)) && n < MAX) {
        char q[400];
        if (strncmp(e->d_name, "event", 5) && strncmp(e->d_name, "pf-", 3)) continue;
        snprintf(q, sizeof q, "%s/%s", v[1], e->d_name);
        int f = open(q, O_RDWR | O_NONBLOCK);
        if (f < 0) f = open(q, O_RDONLY | O_NONBLOCK);
        if (f < 0) continue;
        if (ioctl(f, EVIOCGNAME(63), nm[n]) < 0) snprintf(nm[n], 64, "%.63s", e->d_name);
        out("DEV %s\n", nm[n]);
        p[n].fd = f;
        p[n].events = POLLIN;
        n++;
    }

    scr("   DEVICE CHECK\n\n   Finding your buttons.\n\n   DON'T TOUCH ANYTHING\n   for 5 seconds...\n");
    for (double end = now() + tmo / 3; now() < end;) {
        int i = next_event(end - now(), &val);
        if (i >= 0) count[i]++;
    }
    for (int i = 0; i < n; i++)
        if (count[i] > 2) { out("NOISY %s\n", nm[i]); p[i].fd = -1; }

    for (int b = 0; b < N; b++) {
        for (int z = 0; z < 20 && next_event(0.05, &val) >= 0; z++) { }
        scr("   BUTTON %d of %d\n\n   PRESS AND LET GO:\n\n   >>  %s\n\n\n   (skips by itself if\n"
            "    nothing happens)\n\n   Last one: %s\n",
            b + 1, N, B[b][1], last < 0 ? "" : last ? "GOT IT" : "nothing seen");
        int i = next_event(tmo, &val);
        last = i >= 0;
        if (i < 0) { out("BTN %s = NONE\n", B[b][0]); continue; }
        found++;
        out("BTN %s = %s\n", B[b][0], nm[i]);
        beep();
        for (double end = now() + 3; now() < end && next_event(0.4, &val) >= 0;) { }
    }
    out("FOUND %d of %d\n", found, N);
    scr("   ALL DONE!\n\n   Found %d of %d buttons.\n\n   Turning off now.\n\n   Put the card back in\n   your computer.\n", found, N);
    return 0;
}
