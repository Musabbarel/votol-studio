# VotolStudio

> **This project was developed by Ömer Musab Barel as part of the Gebze Technical University
> Alfa Eta Electric Vehicle Team.**
>
> VotolStudio is an independent project. It is not affiliated with, endorsed by or supported by
> VOTOL. The software is provided "as is", without any warranty (see [LICENSE](LICENSE)).
> Writing wrong values to a motor controller can damage the motor, the battery or the
> controller; checking the values before writing them is the user's responsibility.

## What it does

VotolStudio is a desktop application for configuring VOTOL EM series motor controllers
(EM-30S, EM-50, EM-100, EM-150, EM-200) from a computer and for watching their live data.
It replaces the manufacturer's Windows-only tool (EM_V60) with a modern interface that runs
on Linux, Windows and macOS and speaks the same serial protocol: for the same settings it
sends the controller byte-for-byte the same packets as the original tool, and `.ini`
settings files can be shared between the two programs.

The user interface is in Turkish.

**Settings**
- Reads, edits and writes every controller parameter: battery and voltage protection, phase
  and bus current, throttle range, gears, motor and hall settings, and the 16 I/O ports.
- Every field has an explanation of what it does and the recommended value.
- A changed field shows the value stored in the controller next to it, with a **Revert**
  button; the sidebar shows how many unwritten changes each page has. `Ctrl+F` searches the
  settings.
- Before writing, the list of changes (old → new, with units) is shown for confirmation;
  current and voltage limits are highlighted as risky.
- The controller's settings are backed up automatically before every write, and you can go
  back to the settings from before the last write. Named setting profiles can be saved, and
  an `.ini` file can be compared side by side with the controller's settings.

**Live data**
- Speed (rpm), voltage, current, controller and motor temperature, gear and state, updated
  every 250 ms.
- Active faults are listed with a description and a suggestion of what to check.
- Instant power, net energy (Wh) and session peak values.
- Multi-series live chart, CSV recording, and a log viewer that opens saved recordings.
- **Drive mode:** a full-screen view with large numbers, readable from a distance on the
  test bench.

**Safety**
- Nothing is written before the parameters have been read from the controller, so the
  controller's own calibration bytes are preserved.
- Bytes of fields you did not change are written back unchanged.
- Writing is refused while the motor is turning.
- When the application starts, every value is 0 and every selection is empty; no real value
  is shown until it has been read from the controller.

## Download (no installation needed)

Ready-to-run apps for Windows, macOS and Linux are on the
[Releases](https://github.com/Musabbarel/votol-studio/releases) page.

- **Windows:** download `VotolStudio-Windows.exe` and run it (the same program is also in
  `VotolStudio-Windows.zip` together with the README and license).
  The app is not code-signed, so Windows SmartScreen may warn about an unknown publisher:
  click *More info* → *Run anyway*.
- **macOS:** download `VotolStudio-macOS.zip`, unzip it and move `VotolStudio.app` to
  *Applications*. The app is not signed by Apple, so the first time right-click it, choose
  *Open*, then confirm with *Open*. The build is for Apple Silicon (M1 or newer) Macs; on an
  Intel Mac run it from source (below).
- **Linux:** download `VotolStudio-Linux.tar.gz`, extract it and run `./VotolStudio`.

## Run from source

Requires Python 3 (tested with 3.11, 3.12 and 3.13), PyQt6 and pyserial.

```bash
git clone https://github.com/Musabbarel/votol-studio.git
cd votol-studio
```

| System | How to start |
| --- | --- |
| Windows | Install Python from [python.org](https://www.python.org/downloads/) (tick *Add python.exe to PATH*), then double-click `run.bat`. |
| macOS | Install Python from [python.org](https://www.python.org/downloads/), then double-click `run.command` (or run `./run.command` in Terminal). |
| Linux | `python3 -m pip install -r requirements.txt`, then `./run.sh`. |

On Windows and macOS the first start creates a private Python environment in the `.venv`
folder and installs the required packages; later starts are quick. On Linux, if your
distribution refuses `pip install` (*externally-managed-environment*), use a virtual
environment:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

On Linux, `./kisayol_kur.sh` adds a desktop and application-menu shortcut.

### Serial port access

- **Linux:** your user must be in the `dialout` group:
  `sudo usermod -aG dialout $USER`, then log out and back in.
- **Windows:** the cable appears as a `COM` port in Device Manager. If it does not, install
  the driver for the USB-serial chip in your cable (often CH340/CH341 or CP210x).
- **macOS:** the cable appears as `/dev/cu.usbserial-…` or `/dev/cu.wchusbserial-…`. Recent
  macOS versions include drivers for the common chips; older ones may need the chip
  vendor's driver.

## Usage

1. Choose the port and baud rate: **9600** for the non-CAN cable, **115200** for the CAN cable.
2. Click **Bağlan** (Connect); the parameters are read automatically.
3. Change settings and click **Sürücüye yaz** (Write to controller) to confirm.
4. Switch the ignition off and on for the changes to take effect.

To try the app without hardware, choose **Sanal Sürücü** (virtual controller) in the port
list, or start it with `--simulator`.

Shortcuts: `Ctrl+R` read, `Ctrl+Shift+W` write, `Ctrl+O` open `.ini`, `Ctrl+S` save `.ini`,
`Ctrl+F` search settings.

Backups and profiles are stored in `~/.local/share/VotolStudio` (Linux),
`%APPDATA%\VotolStudio` (Windows) or `~/Library/Application Support/VotolStudio` (macOS).

## Self-test

`python main.py --self-test` (or `VotolStudio --self-test` for the downloaded app) checks the
app against the built-in virtual controller: reading, writing and reading back, backups,
live data, search, the log viewer and drive mode. It never opens a real serial port. Every
push to this repository runs it automatically on Linux, Windows and macOS (see the
*Actions* tab).

## License

GNU General Public License v3.0. See [LICENSE](LICENSE).
