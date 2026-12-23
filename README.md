<div align="center">

# BatesPosture

**A local-first desktop posture monitor. Webcam in, private posture feedback out.**

[![Checks](https://github.com/wtbates99/batesposture/actions/workflows/data-checks.yml/badge.svg)](https://github.com/wtbates99/batesposture/actions/workflows/data-checks.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MediaPipe](https://img.shields.io/badge/pose-MediaPipe-e07830)](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker)
[![License](https://img.shields.io/badge/license-PolyForm%20Noncommercial-c9a84c)](LICENSE)

[**Download**](#download) · [**How it works**](#how-it-works) · [**Privacy**](#privacy) · [**License**](#license)

</div>

![BatesPosture: the live dashboard with a posture skeleton over the camera picture, a score with its breakdown and a two-minute trend, beside the menu-bar popover with the same score](docs/assets/hero.jpg)

BatesPosture watches a webcam locally, scores posture from 0–100, and sends a
native notification when you have slumped away from the way you chose to sit.
The score compares you with your own baseline, not with an ideal posture. There are no accounts,
cloud uploads, or telemetry.

## What it provides

| Capability | Behavior |
| --- | --- |
| Live score | How far your head, neck and shoulders are from your own baseline, as one 0–100 score |
| Menu-bar popover | Score ring, ten-minute trend, and pause, dashboard and snooze controls one click from the menu bar |
| Personal calibration | A six-second baseline, taken only once head and shoulders are in frame |
| Session dashboard | Auto-framed camera view, colour-coded skeleton, per-measurement breakdown, trend, average and best streak |
| Calm alerts | Notify only after a sustained slump, with cooldown, focus mode and a one-hour snooze |
| Scheduling | Continuous or interval tracking plus configurable break reminders |
| Local history | Optional SQLite logging and CSV export |
| Light on the CPU | 2 FPS while the dashboard is closed, and no pose inference while you sit still |
| Auto-pause | Away-from-desk time is excluded when no person is detected |

### In the menu bar

A template icon that matches the menu bar until posture needs attention, and a
popover with the score, recent trend and the controls used day to day.

![The menu-bar popover in light, with an excellent score and a steady trend, and in dark, with a poor score after a slump below the dashed line](docs/assets/menubar.png)

### Live dashboard

![The live dashboard during a slump: the skeleton and breakdown show which parts moved from the baseline, the trend drops below the dashed line, and a tip says how to sit back up](docs/assets/dashboard.png)

## Download

| | File | First launch |
| --- | --- | --- |
| **Mac** (Apple silicon, macOS 13+) | [BatesPosture-mac.dmg](https://github.com/wtbates99/batesposture/releases/latest/download/BatesPosture-mac.dmg) | Drag it to Applications and open it. Dismiss the warning, then choose **Open Anyway** in System Settings → Privacy & Security. |
| **Windows** (x64) | [BatesPosture-windows-setup.exe](https://github.com/wtbates99/batesposture/releases/latest/download/BatesPosture-windows-setup.exe) | Run it. If Windows warns you, choose **More info → Run anyway**. |
| **Linux** (x86-64) | [BatesPosture-linux.tar.gz](https://github.com/wtbates99/batesposture/releases/latest/download/BatesPosture-linux.tar.gz) | Install the [system packages](#linux-system-packages), unpack it and run `BatesPosture/BatesPosture`. |

The warnings appear because the apps aren't signed with a paid developer certificate.
You can [check that your download was built from this source](SECURITY.md#check-a-download).

Then allow the camera and hold still for six seconds. BatesPosture lives in the menu bar
or system tray.

On a Mac, also allow notifications when asked. If you said no, turn them on in System
Settings → Notifications → BatesPosture, or alerts won't appear.

### Run from source

Requires Python 3.11 or newer, [uv](https://docs.astral.sh/uv/), and a webcam.

```bash
git clone https://github.com/wtbates99/batesposture.git
cd batesposture
uv sync --locked --all-groups
uv run batesposture
```

Grant camera permission and complete the calibration when prompted.

### Linux system packages

On Debian or Ubuntu:

```bash
sudo apt-get update
sudo apt-get install -y \
  libgl1 libglib2.0-0 \
  libxcb-xinerama0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 \
  libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 \
  libxcb-xfixes0 libxkbcommon-x11-0 libegl1 libgles2
```

GNOME users may also need an AppIndicator extension for the tray icon.

## How it works

<img align="right" width="320" alt="Calibration mid-capture: the staged camera preview with a live skeleton, three seconds remaining and a progress bar" src="docs/assets/onboarding.png">

1. **Calibrate** — sit the way you'd like to sit and hold still for six seconds.
2. **Track** — your ears and shoulders give five measurements, scaled by shoulder width.
3. **Score** — the distance from your baseline becomes one 0–100 score.
4. **Alert** — a slump that lasts triggers a notification; a quick lean doesn't.
5. **Review** — the dashboard shows the current session and optional saved history.

<br clear="right">

## Configuration

Settings are available in the desktop UI and through environment variables:

```bash
POSTURE_RUNTIME_DEFAULT_CAMERA_ID=1 uv run batesposture
POSTURE_RUNTIME_DEFAULT_FPS=15 uv run batesposture
POSTURE_RUNTIME_NOTIFICATION_COOLDOWN=600 uv run batesposture
```

Environment names follow `POSTURE_<SECTION>_<FIELD>` for runtime, ML, and
profile settings.

## Privacy

- Video frames are processed locally and are not uploaded.
- Posture data does not leave the machine.
- There are no accounts, analytics, or telemetry.
- The downloaded apps include the default pose model and work offline. From source, or if
  you choose another model, it is downloaded once from Google's model storage.
- SQLite logging is opt-in and disabled by default.
- README screenshots show an illustrated person.

Data locations vary by platform:

| Data | Location |
| --- | --- |
| Database, lock, and pose models | Linux `~/.local/share/BatesPosture/`; macOS application support; Windows `%APPDATA%` |
| Logs | macOS `~/Library/Logs/BatesPosture/app.log`; other platforms `~/.batesposture_logs/app.log` |
| CSV exports | `~/posture_export_YYYYMMDD_HHMMSS.csv` |

## Development

```bash
uv sync --locked --all-groups
QT_QPA_PLATFORM=offscreen uv run python -m pytest
uv run pre-commit run --all-files
uv build
```

## Troubleshooting

- **Camera does not open:** close other camera applications or try camera index `1`.
- **Tracking pauses:** make sure the head and shoulders are visible and evenly lit.
- **Performance is poor:** choose the Lite model; with the dashboard closed tracking already
  drops to 2 FPS.
- **CSV export is empty:** enable database logging before recording a session.

## License

BatesPosture is **source available** under the
[PolyForm Noncommercial License 1.0.0](LICENSE). Personal and noncommercial
use is permitted under those terms. Commercial use requires a
[separate license](COMMERCIAL-LICENSE.md).

Earlier revisions remain governed by the terms under which they were
published; see [license history](LICENSE_HISTORY.md).
