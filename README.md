# r36s-probe

Got an R36S-style handheld with a black screen or dead buttons, and no working stock card to tell you which model it is? This finds the right screen and button wiring for you.

It adds two tests to a card flashed with [ArkOS4Clone](https://github.com/lcdyk0517/arkos4clone):

1. **Screen test.** The handheld steps through up to 20 screen settings by itself, restarting about once a minute. When one works, you see a big number. No swapping the card between tries.
2. **Button test.** It names one button at a time. You press it, and it records which pin that button is wired to.

> **Experimental.** This has been used on one handheld so far. It tries settings meant for other models, so use a spare card, keep your original cards untouched, and accept the risk. It only works with RK3326 handhelds that have a 640x480 screen.

## What you need

- A microSD card flashed with ArkOS4Clone (made with release 20261126)
- Python 3 on your computer
- For the button test, one small helper program built for 64-bit ARM Linux:

  ```
  docker run --rm --platform linux/arm64 -v "$PWD":/w -w /w gcc:13 \
    sh -c 'mkdir -p build && gcc -O2 -static -o build/finder src/finder.c'
  ```

In the commands below, replace `/Volumes/BOOT` with wherever your card's BOOT drive shows up.

## 1. Find the screen

Do this on a freshly flashed card, **before** its first start in the handheld.

```
python3 r36s_probe.py screen /Volumes/BOOT
```

Eject the card, put it in the OS slot, plug in the charger, and turn it on. You should hear one long beep as each setting starts and two short ones before it restarts, if the speaker works with that setting.

- **White screen with a number:** write the number down, turn it off, and run `pick`:

  ```
  python3 r36s_probe.py pick /Volumes/BOOT 9
  ```

- **No restart for 5 minutes:** that setting froze. Turn it off, run `python3 r36s_probe.py skip /Volumes/BOOT`, and carry on.

Then start the handheld and let ArkOS finish setting itself up. **Don't cut the power during that first setup.** On our test unit, doing so left the card unable to start until it was flashed again.

## 2. Find the buttons

Only needed if the picture works but the buttons don't.

```
python3 r36s_probe.py buttons /Volumes/BOOT
```

Start the handheld, wait for the white "Device check" screen, and press each button it names. It turns itself off at the end, and the next start is back to normal. Then:

```
python3 r36s_probe.py read /Volumes/BOOT --out my-buttons.json
python3 r36s_probe.py apply /Volumes/BOOT my-buttons.json
```

The test doesn't find the thumbstick wiring. If your button pins match a known board, copy that board's `stick_select` pins, as the profile below does.

## Known handhelds

| Handheld | Screen | Buttons | Profile |
|---|---|---|---|
| WUDS "Game Master R36S", clear purple | ArkOS4Clone's `sauce panel2` | Same pins as the genuine R36S, except X and Y are swapped | [`wuds-game-master-r36s.json`](profiles/wuds-game-master-r36s.json) |

For that one, skip both tests:

```
python3 r36s_probe.py apply /Volumes/BOOT profiles/wuds-game-master-r36s.json
```

Its screen, sound and button pins were found by testing. The stick, charger and light pins come from the genuine R36S profile and still need confirming.

## How it works

- The screen test replaces `firstboot.sh` on BOOT with a script that shows a number, installs the next profile, and restarts.
- The button test makes a copy of the current device tree (`.dtb`) in which every unused pin is a separate key, then watches which key fires. Pins used by the memory card, power chip, sound and screen are left out.
- Your original `firstboot.sh` is kept in `_probe/original` on the card.

## Tests

```
ARKOS_BOOT=/path/to/a/copy/of/BOOT python3 -m unittest discover tests
```

## Credits

The screen profiles, kernel and system are all from [ArkOS4Clone](https://github.com/lcdyk0517/arkos4clone) by lcdyk and contributors. None of their files are included here. Not affiliated with that project.

MIT License.
