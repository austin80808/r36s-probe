#!/bin/bash
# One-time button finder. Restores the normal startup files first, so the next boot is normal.
B="${B:-/boot}"; T="$B/_find"; TTY="${TTY:-/dev/tty3}"; S="${SUDO-sudo}"; EV="${EV:-/dev/input}"; X="${XBIN:-/usr/local/bin}"
log(){ echo "$(cut -d' ' -f1 /proc/uptime) $*" | $S tee -a "$T/trace.txt" >/dev/null; sync; }
if [ "$1" != "run" ]; then
  $S cp "$T/normal/boot.ini" "$B/boot.ini"; $S cp "$T/normal/firstboot.sh" "$B/firstboot.sh"; sync
  $S cp "$T/finder.sh" "$X/r36finder.sh"; $S cp "$T/finder" "$X/r36finder"; $S chmod 755 "$X/r36finder.sh" "$X/r36finder"
  log "launch from: $(cat /proc/self/cgroup 2>/dev/null | tr '\n' ' ') parent: $(tr '\0' ' ' < /proc/$PPID/cmdline)"
  $S systemd-run --unit=r36finder "$X/r36finder.sh" run >/dev/null 2>&1; log "systemd-run exit $?"
  exit 0
fi
S=""; log "detached start"
{ echo "RUN $(date)"; cat /proc/bus/input/devices; ls /sys/class/net; lsusb; for f in /sys/bus/iio/devices/iio:device0/in_voltage*_raw; do echo "$f $(cat $f)"; done; systemctl list-units --type=service --no-pager; } > "$T/info.txt" 2>&1
dmesg > "$T/dmesg.txt" 2>/dev/null; sync
( while :; do pkill -9 emulationstatio; sleep 1; done ) >/dev/null 2>&1 & K=$!
systemctl mask --runtime emulationstation >/dev/null 2>&1; timeout 15 systemctl stop emulationstation >/dev/null 2>&1; log "menu stopped"
sleep "${PRE:-3}"
chvt 3 2>/dev/null; chmod 666 "$TTY" 2>/dev/null; log "vt $(cat /sys/class/tty/tty0/active 2>/dev/null)"
for f in Lat7-Terminus28x14 Lat7-Terminus24x12 Lat7-Terminus20x10; do setfont -C "$TTY" /usr/share/consolefonts/$f.psf.gz 2>/dev/null && break; done
amixer -q sset 'Playback Path' SPK 2>/dev/null; amixer -q sset Playback 85% 2>/dev/null
"$X/r36finder" "$EV" "$TTY" "$T/result.txt" "$T/start.wav" "${TMO:-15}"; log "finder exit $?"
sync; sleep "${END:-15}"; kill $K 2>/dev/null; rm -f "$X/r36finder" "$X/r36finder.sh"; sync; poweroff
