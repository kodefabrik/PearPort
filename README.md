> [!IMPORTANT]
> **This is PearPort for desktop, which controls an iPhone or iPad from your computer over USB or Wi-Fi.**
> To set the location on the iPhone itself, away from your computer, use [PearPort for iOS](https://github.com/kodefabrik/PearPort-iOS), a standalone app for iOS 27 or newer. It also works on mobile data and in Airplane Mode.


# <picture><source media="(prefers-color-scheme: dark)" srcset="src/static/img/favicon-dark.svg"><img src="src/static/img/favicon.svg" alt="" height="36"></picture> PearPort

**Computer-based GPS spoofing for iPhone and iPad — no extra hardware, no jailbreak, no distance limits.** Teleport anywhere, simulate realistic driving or walking routes along real roads, and move freely across the map. Works with every app on the device, including Find My.

PearPort is a standalone GUI wrapper around [pymobiledevice3](https://github.com/doronz88/pymobiledevice3) that packages everything into a single executable — no Python installation, no pip, no dependencies. Download, run, and spoof. Available for Windows, macOS, and Linux.

Connect over **USB cable** or **Wi-Fi** (both devices on the same network — first-time trust must be established over USB). A premium glassmorphic UI — frosted glass, fluid animations, dark mode — works beautifully on desktop and mobile browsers alike, consistent across all platforms.

---

## Demo

### Connect and spoof

Switch between Standard, Hybrid and Satellite maps, connect to your iPhone, and teleport its GPS.

![PearPort switching map views, connecting to an iPhone and spoofing its GPS location](docs/media/connect-and-spoof.webp)

### Loop a route

Draw a circular route and repeat it continuously.

![Drawing a circular route in PearPort and playing it on repeat](docs/media/route-loop.webp)

### Move back and forth

On an open-ended route, Repeat walks to the end, turns around and comes back.

![The spoofed position walking to the end of a line and back again](docs/media/route-back-and-forth.webp)

### Change speed on the fly

Switch between walking, running, riding and driving without stopping.

![Switching between walk, run, ride and drive speeds while a route is playing](docs/media/movement-speeds.webp)

---

## How It Works

Apple devices determine location differently than Android. Instead of relying solely on GPS satellites, iPhone triangulates its position using nearby Wi-Fi access points — it scans for networks, sends the list to Apple's location services, and Apple returns the known positions of those access points. The device then triangulates its coordinates from that data, supplemented by GPS and cell tower signals.

PearPort bypasses all of this at the system level — entirely from your computer, with no extra hardware. It connects to the device over USB or Wi-Fi (same network, after initial USB trust) and communicates through Apple's own Developer Tools (DVT) framework using the `DvtSecureSocketProxyService`. Through this channel, it calls `LocationSimulation.set(latitude, longitude)` — the same internal API that Xcode uses for location simulation during development. This overrides the entire location stack: GPS, Wi-Fi positioning, cell triangulation — everything. Every app on the device sees the spoofed coordinates, including Find My, Maps, and any location-based service. There is no distance limit.

The spoofed location is held by keeping one session to the device open; routes send a new position through it every ~500ms. When you stop, `LocationSimulation.clear()` is called and the device returns to real GPS.

### Connection Flow

1. PearPort discovers the device via `usbmuxd` (USB) or network discovery (Wi-Fi)
2. Pairs with the device using Apple's lockdown protocol
3. Checks Developer Mode status (enables it if needed)
4. Establishes a tunnel to the device — QUIC or TCP via `CoreDeviceTunnelProxy`
5. Opens a `RemoteServiceDiscoveryService` connection through the tunnel
6. Wraps it with `DvtSecureSocketProxyService` for DVT commands
7. Calls `LocationSimulation.set()` to override the device's GPS

For devices on iOS versions below 17, PearPort uses a direct lockdown connection instead of the RSD tunnel.

---

## Features

- **Pure Software — No Extra Hardware** — Runs entirely on your computer. No external GPS dongles, no Bluetooth devices, no special cables — just your computer and your iPhone
- **Teleport Anywhere** — Long-press the map or search for any location, then teleport. No distance restrictions, no cooldowns
- **Route Simulation** — Draw walking/driving routes on the map with automatic road-snapped routing (OSRM). Simulate realistic movement along real roads at walking (6 km/h), running (12 km/h), riding (20 km/h), driving (50 km/h), or custom speeds up to 15,000 km/h — not just static point spoofing
- **Repeat & Reverse** — Circular routes loop seamlessly back to the start. Non-circular routes walk back and forth between A and B like a human — no teleporting to the start
- **Real-time Movement** — Use arrow keys to nudge the spoofed position in real-time
- **Works Everywhere** — Find My, Apple Maps, Google Maps, ride-sharing apps, fitness trackers, games — every app sees the spoofed location
- **USB & Wi-Fi** — Connect over USB cable, or wirelessly when both devices are on the same Wi-Fi network. First-time pairing requires USB to establish trust, then Wi-Fi works for all subsequent sessions
- **Glassmorphic UI** — Premium frosted-glass design with fluid animations, swipeable mobile sheet with momentum physics, long-press marker placement, satellite/hybrid/standard map switching — all modeled after Apple Maps
- **Mobile-First Design** — Full-featured on iPhone and iPad Safari. Swipeable sheet sidebar with three snap positions, touch-optimized controls, and tile-preview map type picker
- **GeoJSON Import/Export** — Load and save tracks as GeoJSON files
- **Auto-Geolocation** — Map centers on your country automatically via IP geolocation — no manual panning on first launch
- **Developer Mode** — PearPort detects whether Developer Mode is enabled and can activate it for you. If your device doesn't have Developer Mode enabled, you'll need to temporarily remove your passcode so PearPort can enable it — the app will guide you through this when needed
- **Dark Mode** — Follows system theme automatically. Satellite and hybrid map views force dark mode for contrast
- **Cross-Platform** — Runs on Windows, macOS, and Linux as a single-file executable
- **Zero Dependencies for End Users** — Download the executable, plug in your iPhone, done. No Python, no pip. Windows needs iTunes and Linux needs `usbmuxd` for USB

---

## Compatibility

- **iOS 17.0 and above**, including iOS 27.2.1+
- iPhone and iPad

### Why pymobiledevice3 8.2.4?

Version 9.x+ of pymobiledevice3 removed `DvtSecureSocketProxyService` and `LocationSimulation` — the only APIs that allow GPS spoofing through the DVT framework. PearPort pins to 8.2.4, the last version that includes them. Do not upgrade.

---

## Quick Start — Standalone Executable

**No Python, no dependencies, no setup.** Download the executable for your platform, plug in your iPhone, and go.

### Windows

1. Install [iTunes](https://www.apple.com/itunes/) (required for USB drivers)
2. Download `PearPort.exe` from [Releases](https://github.com/kodefabrik/PearPort/releases/latest)
3. Double-click `PearPort.exe`. If Windows says it protected your PC, click **More info**, then **Run anyway** (the file isn't signed)
4. Accept the admin prompt
5. Your browser opens automatically to the PearPort UI

### macOS

Works on macOS 11 and later. To see which file you need, open **Apple menu > About This Mac**.

1. Download it from [Releases](https://github.com/kodefabrik/PearPort/releases/latest):
   - **Chip: Apple M1 or newer:** `PearPort-macos-apple-silicon`
   - **Processor: Intel:** `PearPort-macos-intel`
2. Open Terminal and run these commands. On an Intel Mac, use the other file name:
   ```bash
   cd ~/Downloads
   chmod +x PearPort-macos-apple-silicon
   xattr -c PearPort-macos-apple-silicon
   sudo ./PearPort-macos-apple-silicon
   ```
3. Open **http://localhost:7654** if your browser doesn't open by itself

> macOS blocks downloaded apps that aren't signed with an Apple developer account. The `xattr` command allows this one. `sudo` is needed to create the device tunnel.

### Linux

Works on Ubuntu 22.04 and later, Debian 11 and later, and other 64-bit Intel/AMD distros with glibc 2.31 or newer.

Linux requires two system packages that PearPort cannot bundle — they provide kernel-level USB and networking support:

```bash
# 1. Install usbmuxd (handles USB communication with iOS devices)
sudo apt install usbmuxd        # Ubuntu / Debian
sudo zypper install usbmuxd     # openSUSE
sudo pacman -S usbmuxd          # Arch

# On most distros usbmuxd is socket-activated (starts when a device is plugged in).
# If your device isn't detected, start it manually:
sudo systemctl start usbmuxd

# 2. Load TUN kernel module (required for iOS 17+ device tunnel)
sudo modprobe tun

# Load automatically on every boot:
echo "tun" | sudo tee /etc/modules-load.d/tun.conf
```

Then download `PearPort-linux` from [Releases](https://github.com/kodefabrik/PearPort/releases/latest) and run:

```bash
# 3. Make it executable
chmod +x PearPort-linux

# 4. Run as root (required for device tunnel access)
sudo ./PearPort-linux --no-browser
```

Open **http://localhost:7654** in your browser.

> Use `--no-browser` on Linux since root has no browser session.

### All Platforms

**First time (USB — establishes trust):**

1. Connect your iPhone via USB cable
2. Tap **Trust** on the iPhone when prompted
3. Click **Refresh** in PearPort to detect the device
4. Select the device and click **Connect**
5. Drop a pin: **long-press** the map (click or tap and hold without moving — double-clicking doesn't work), or search for a location
6. Click **Teleport** to spoof the GPS
7. Use arrow keys to nudge the position in real-time
8. Click **Stop** to restore real GPS

**Subsequent sessions (Wi-Fi — no cable needed):**

Once trust is established over USB, you can connect wirelessly. Both your computer and iPhone must be on the **same Wi-Fi network** (a regular router — iPhone hotspot won't work as Apple disables service discovery on hotspot interfaces). PearPort discovers the device automatically via Bonjour/mDNS. Select the Wi-Fi device from the dropdown and connect as usual.

### Route Simulation

PearPort doesn't just set a static point — it can simulate realistic movement along real roads, making your device appear to be walking, running, or driving.

1. Click the **Draw Track** button in the sidebar and click points on the map — routes snap to real roads automatically via OSRM
2. Choose a speed preset (walking, running, riding, driving) or set a custom speed
3. Press **Play** to start moving along the route
4. Toggle **Repeat** for continuous movement — circular routes loop seamlessly back to the start, non-circular routes reverse direction at each end and walk back and forth like a real person

### Options

```
--no-browser     Don't auto-open the browser
--port 8080      Use a custom port (default: 7654)
--udid <UDID>    Target a specific device
--wifihost <IP>  Connect to a device at this Wi-Fi address
--debug          Enable debug logging and print system diagnostics
```

---

## Running from Source

If you prefer to run from source instead of the standalone executable:

### Windows

1. Install [iTunes](https://www.apple.com/itunes/) (required for USB drivers)
2. Install [Python 3.11–3.15](https://www.python.org/downloads/)
3. Install [Visual Studio Build Tools for C++](https://visualstudio.microsoft.com/visual-cpp-build-tools/) with the **Desktop Development with C++** workload — required to compile `lzfse`, a pymobiledevice3 dependency

Open an **x64 Native Tools Command Prompt for VS** — the C++ compiler must be on PATH for `lzfse` to build. You can launch it from Start Menu, or from any terminal (no admin required):

```bat
"C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
```

Then:

```bat
git clone https://github.com/kodefabrik/PearPort.git
cd PearPort
py -3.15 -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python run.py
```

Replace `3.15` with the Python version you have. `py -0p` lists them.

### macOS

```bash
git clone https://github.com/kodefabrik/PearPort.git && cd PearPort
python3 -m venv venv
venv/bin/pip install --prefer-binary -r requirements.txt
sudo venv/bin/python run.py
```

Open **http://localhost:7654** if your browser doesn't open by itself. `--prefer-binary` avoids having to compile a package on Intel Macs.

### Linux

Install system prerequisites first:

```bash
# usbmuxd
sudo apt install usbmuxd                     # Ubuntu / Debian
# On most distros usbmuxd is socket-activated (starts when a device is plugged in).
# If your device isn't detected, start it manually:
sudo systemctl start usbmuxd

# Python dev headers (needed to build lzfse from source)
sudo apt install python3 python3-dev python3-venv   # Ubuntu / Debian
sudo zypper install python313 python313-devel        # openSUSE
sudo pacman -S python                                # Arch

# TUN kernel module
sudo modprobe tun
echo "tun" | sudo tee /etc/modules-load.d/tun.conf
```

Then:

```bash
git clone https://github.com/kodefabrik/PearPort.git && cd PearPort
python3 -m venv venv
venv/bin/pip install -r requirements.txt
sudo venv/bin/python run.py --no-browser
```

---

## Building the Executable

Build a standalone executable for your platform. The same build process works on Windows, macOS, and Linux — PyInstaller produces a native binary for whichever OS you build on.

```bat
:: Windows (from the venv)
venv\Scripts\python -m pip install pyinstaller
venv\Scripts\python build_exe.py
```

```bash
# macOS / Linux (from the venv)
venv/bin/pip install pyinstaller
venv/bin/python build_exe.py
```

Output: `dist/PearPort` (Linux/macOS) or `dist/PearPort.exe` (Windows), about 40 to 55 MB. Bundles Python, all dependencies, and the web UI into a single file.

### Linux release build

A Linux executable only runs on systems as new as the one it was built on. To build one that also runs on older distros, use Docker:

```bash
./build_linux.sh
```

This builds inside Debian 11 and writes `dist/PearPort-linux`, which runs on Ubuntu 22.04 and later, Debian 11 and later, and other distros with glibc 2.31 or newer.

### macOS release build

You don't need a Mac. The **Build for macOS** workflow in the repository's **Actions** tab builds and tests both macOS files. It needs a repository secret named `CARTO_KEY` with your [map key](#standard-map-api-key).

### Standard map API key

The Standard map comes from CARTO, which requires a free API key. The Hybrid and Satellite maps work without one.

1. Request a key at [carto.com/basemaps/apikey](https://carto.com/basemaps/apikey)
2. Create a file named `carto_key.txt` in the project folder containing only the key
3. Run from source or build as usual

Git ignores this file, so your key stays out of your commits. You can limit where the key works in your CARTO account.

---

## Architecture

```
run.py                  Entry point — argparse, port selection, browser launch
src/
  app.py                Flask app factory, index/exit routes
  device.py             Device management, tunnels, DeviceState dataclass
  location.py           Location simulation routes + threading
  utils.py              Platform detection, port binding, process management
  templates/
    map.html            HTML shell (Jinja2)
  static/
    css/pearport.css     Apple Maps-inspired design system
    js/pearport.js      Frontend logic (IIFE)
    img/favicon.svg     App icon (light)
    img/favicon-dark.svg App icon (dark)
pearport.spec           PyInstaller configuration
build_exe.py            Builds the executable for the current platform
build_linux.sh          Builds the Linux release in Docker
```

### Key Dependencies

| Package | Purpose |
|---------|---------|
| `pymobiledevice3==8.2.4` | iOS device communication, DVT framework, location simulation |
| `Flask` + `flask[async]` | Web server with async route support |
| `psutil` | Process management and cleanup |
| `pyuac` + `pywin32` | Windows admin elevation |

### Frontend Stack

| Library | Purpose |
|---------|---------|
| Leaflet 1.9.4 | Interactive map with touch gesture support |
| leaflet-providers | Tile layer presets (CartoDB, Stadia, Esri) |
| leaflet-geosearch | Address/place search via OpenStreetMap Nominatim |
| leaflet-routing-machine | Road-snapped route calculation via OSRM |
| Font Awesome 6.5.2 | UI icons |
| Inter (Google Fonts) | Typography |

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| No device appears | Check USB connection. On Linux, verify `usbmuxd` is running. On Windows, make sure iTunes is installed. |
| Device not detected on Linux despite USB connected | `usbmuxd` may be stuck from a previous session. Restart it: `sudo systemctl restart usbmuxd`, then replug the cable and tap Trust on the device |
| `PearPort-linux` fails with `GLIBC_... not found` or `Exec format error` | Your distro is too old, or your computer isn't 64-bit Intel/AMD. [Run from source](#running-from-source) instead |
| macOS says it can't verify or open PearPort | Run `xattr -c` on the file, as shown in the [macOS steps](#macos) |
| `Bad CPU type in executable` on a Mac | You have the file for the other type of Mac. Download the one that matches your chip |
| "Trust This Computer" never appears | Unlock the device, unplug and replug the cable |
| "PearPort needs root access" or `Operation not permitted` | Quit PearPort and start it with `sudo` (Linux and macOS) — creating the iOS 17+ device tunnel requires root |
| Tunnel fails to start | On Linux, load the TUN module: `sudo modprobe tun` |
| The Standard map says "API KEY REQUIRED" | Happens when you run from source or build without a map key. [Add one](#standard-map-api-key), or use the Hybrid or Satellite map |
| Developer Mode won't enable | Temporarily remove your device passcode, then retry |
| No pin appears when clicking the map | Press and hold on the spot without moving the pointer. Single and double clicks don't place a pin |
| Location set but Maps shows real position | Force-close and reopen the app — Maps caches location aggressively |
| `ModuleNotFoundError: pymobiledevice3.services.dvt...` | Wrong version installed — must be exactly `pymobiledevice3==8.2.4` |
| `RuntimeError: Install Flask with the 'async' extra` | Run `pip install flask[async]` inside the venv |
