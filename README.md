# sleepbot: Pokémon Sleep chores on autopilot

A small tool that drives Pokémon Sleep on an **Android phone** from a computer over ADB. It does two chores:

- **Start sleep tracking** at bedtime: opens the app and presses the sleep buttons.
- **Catch Pokémon** in the morning: stops tracking, then taps through the sleep research results, giving biscuits and catching every Pokémon that appears.

It doesn't talk to Pokémon's servers. It takes screenshots, finds buttons by matching small pictures you save once, and taps them, just like you would.

> ⚠️ Automating the game is against the Pokémon Sleep terms of service. Use it at your own risk. This tool only taps buttons on your own phone. It doesn't fake sleep data, so you still need to sleep with the phone next to you.

## What you need

- An Android phone with **Developer options → USB debugging** turned on (wireless debugging works too).
- A computer that stays on overnight (a Raspberry Pi is fine) with [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) (`adb`) and Python 3.11+.
- Your phone **must not have a PIN/pattern lock while it runs**, or the screen has to stay on. Easiest: Developer options → **Stay awake** (screen stays on while charging), and keep the phone on the charger at night.

iPhone isn't supported: iOS doesn't let a computer tap the screen like this.

## Setup

```bash
pip install -e .
cp config.example.toml config.toml
adb devices                      # your phone should be listed as "device"
```

### 1. Teach it the buttons (one time)

Go to each screen in the app, then take a screenshot of it:

```bash
python -m sleepbot screenshot screenshots/sleep.png
```

Open the PNG in any image viewer that shows pixel coordinates (Paint, GIMP, Preview's inspector…). Note the top-left corner, width and height of the button, then save it as a template:

```bash
python -m sleepbot crop sleep_button --box 420,1850,240,120 --from screenshots/sleep.png
```

Keep the crops tight around something that **always looks the same** (the button text, not the background behind it). Names must match the ones in `config.toml`:

| Flow    | Buttons to tap (`tap`)                                           | "Finished" screen (`done`) |
|---------|------------------------------------------------------------------|----------------------------|
| `sleep` | `sleep_button`, `start_sleep`, `ok`, `close`                     | `sleeping_screen`          |
| `wake`  | `wake_button`, `ok`                                              | `research_start`, `home`   |
| `catch` | `skip`, `give_biscuits`, `biscuit_confirm`, `catch_ok`, `ok`, `next`, `close`, `tap_to_continue` | `home` |

You don't need every one. Buttons you never capture are skipped. Each flow needs at least one `done` picture so it knows when to stop. Rename or add buttons freely in `config.toml`.

Check what's missing and what it can see right now:

```bash
python -m sleepbot check
python -m sleepbot find          # scores every template against the live screen
```

### 2. Try each chore by hand

```bash
python -m sleepbot sleep         # starts tracking
python -m sleepbot morning       # stops tracking + catches everything
python -m sleepbot catch         # just the catching part
```

If it gets stuck on a screen it doesn't recognise, it stops and saves that screen to `debug/`. Crop the button you'd press there and add its name to the flow's `tap` list.

### 3. Run it every day

Set the times in `config.toml`:

```toml
[schedule]
bedtime = "23:00"
wake = "07:30"
```

```bash
python -m sleepbot run
```

Leave that running (in `tmux`, or as a service). At bedtime it starts sleep tracking. At wake time it stops tracking and catches the Pokémon.

## Safety limits

- It only taps buttons it recognises. It never taps blindly.
- It gives up after `idle_limit` screenshots with nothing recognised, and after `max_steps` taps in total.
- If `wake` fails, it won't try `catch`.

## Development

```bash
pip install -e '.[dev]'
pytest
```
