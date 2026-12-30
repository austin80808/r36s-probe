#!/bin/bash
# Steps through screen profiles, one per boot. Installed as /boot/firstboot.sh by r36s_probe.py.
B="${B:-/boot}"; T="$B/_try"; TTY="${TTY:-/dev/tty1}"; HOLD="${HOLD:-30}"
S="${SUDO-sudo}"
beep() {
  $S amixer -q sset 'Playback Path' SPK 2>/dev/null
  $S amixer -q sset Playback 85% 2>/dev/null
  $S timeout 5 aplay -q "$T/$1" >/dev/null 2>&1 || $S timeout 5 aplay -q -D plughw:0,0 "$T/$1" >/dev/null 2>&1 \
    || echo "no sound on $cur" | $S tee -a "$T/log.txt" >/dev/null
}
cur=$(cat "$T/current" 2>/dev/null || echo 01)
total=$(wc -l < "$T/list.txt")
name=$(grep "^$cur|" "$T/list.txt" | cut -d'|' -f2)
echo "BOOTED $cur $name" | $S tee -a "$T/log.txt" >/dev/null
$S dmesg 2>/dev/null | $S tee "$T/dmesg-$cur.txt" >/dev/null
sync
$S chmod 666 "$TTY" 2>/dev/null
beep start.wav
for s in $(seq "$HOLD" -1 1); do
  printf '\033[47;30m\033[2J\033[H\n\n\n   SCREEN SETTING NUMBER  %s  of %s\n\n   %s\n\n   Write this number down.\n\n   Next one in %s seconds\n' "$cur" "$total" "$name" "$s" > "$TTY" 2>/dev/null
  sleep 1
done
next=$(printf %02d $((10#$cur + 1)))
if [ ! -d "$T/$next" ]; then
  echo "END of list" | $S tee -a "$T/log.txt" >/dev/null; sync; $S poweroff; exit 0
fi
$S cp "$T/$next/"*.dtb "$B/" && $S cp "$T/$next/boot.ini" "$B/boot.ini" && echo "$next" | $S tee "$T/current" >/dev/null
echo "INSTALLED $next" | $S tee -a "$T/log.txt" >/dev/null
sync; beep next.wav; sleep 1
$S reboot
