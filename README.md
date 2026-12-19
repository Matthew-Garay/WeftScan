<img src="docs/logo.png" alt="WeftScan logo" width="96">

# WeftScan

**See the whole weave of your network.**

**[User guide](docs/user-guide.md)** · Logo files in every size and format: [branding/](branding/).

WeftScan is a free, open-source network scanner and security audit for Windows, made for IT technicians and whoever looks after a small office network. It finds every device, tells you what each one is, checks its open ports and points out the loose threads: the services that put the network at risk.

![Devices view showing a sample office network](docs/screenshots/devices.png)

![Overview page with statistics of the same sample network](docs/screenshots/overview.png)

## A. Project Title and Executive Summary

WeftScan is a Windows desktop application that scans the local network, discovers connected devices, works out what each one is (computer, phone, printer, camera, TV, router...), checks open TCP ports, identifies models and operating systems, and audits each device's security posture. It also bundles everyday network diagnostics (ping, traceroute, DNS, WHOIS, TLS, subnet maths…) and a continuous host monitor. The problem it solves is giving visibility over the devices on a local network without installing complex tools or running a server. Its technological scope is local execution on Windows with Python 3.10+, with no data sent to external servers.

## B. System Architecture

The program follows a layered architecture where each layer only imports from the layers below it. The interface layer (Tkinter/ttk, using native Windows controls) talks to the user and sends requests to the actions layer. The actions layer coordinates with the analysis layer to interpret security findings. The analysis layer relies on the network and scanning layer to obtain device data. The network and scanning layer uses the domain models defined in the core layer. Data flows from the interface to the scanning engine, and results travel back the same way to be shown on screen. Long-running work runs on a worker thread that delivers results through a queue.Queue, and the main thread consumes them so the window never freezes. See [ARCHITECTURE.md](ARCHITECTURE.md) for details.

## C. Key Technical Features

- **Network scan:** host discovery (ARP sweep, ICMP and TCP probes) plus TCP port scanning, including VPN subnets.
- **Device identification:** listens to what devices announce about themselves over **SSDP/UPnP** (friendly name, manufacturer, exact model) and **mDNS/DNS-SD** (published services such as AirPlay, Google Cast or IPP printing), combines it with NetBIOS/DNS names, MAC vendors, randomized-MAC detection, open ports and the OS fingerprint, and sorts every host into one of 18 categories, each with its own icon: computer, laptop, server, router, access point, phone, tablet, printer, camera, TV, media player, speaker, game console, network storage, smart home, network device, this computer and unknown.
- **The weave:** the address range drawn as a woven strip, one stitch per address. Devices that answered are raised stitches dyed by status; click one to jump to the device.
- **Scan profiles:** Quick, Standard (top ~100 ports), Full (1-1024 plus common services above it, such as 9100 and 8080), IoT / Cameras, Ping sweep only, and Custom port lists such as `22,80,443,8000-8100`.
- **Automatic range:** the app detects the network you are on and keeps the range up to date when you move to another network; a range you type yourself is kept.
- **Scan options:** network adapter selector, timeout, thread count, hostname resolution and model identification toggles.
- **Results:** sortable, multi-select grid with name, IP, type, **brand & model**, open ports, risk and MAC (Ctrl+C copies rows for Excel) where each device expands to its services and **shared folders**, plus a details panel with everything known about the device (including serial number, firmware and admin page when it announces them), what it announced, its services and its security findings.
- **Diagnose my connection:** one click checks the adapter, IP address (DHCP, fixed or the 169.254 "no router" address), router, DNS servers and resolution, Internet access, hotel-style sign-in pages, latency and IPv6, and says how to fix each problem in plain words.
- **Security checks** after every scan, read-only and with short timeouts: obsolete or expired TLS and self-signed certificates, login pages over plain HTTP, anonymous FTP, SMBv1, SNMP answering with the default community, ports opened on the router through UPnP, devices other than the router answering DNS, outdated software (OpenSSH, Dropbear, vsFTPd, ProFTPD, Apache, IIS) signs of ARP spoofing (router MAC changed, one MAC on several IPs) and IP address conflicts (two MACs answering for one IP). No password guessing. Skip them on the command line with `--no-checks`.
- **Overview page:** the network in numbers: devices, open ports, at risk, new and gone; bars by device type, vendor, risk level and most exposed services; and the number of devices per scan over the scan history (every complete scan is kept in `~/.weftscan/history/`, newest 200).
- **Device inventory and history:** every device's first and last sighting, times seen and IP addresses used; devices not seen in the current scan can be shown in grey; *View › Compare scans…* lists what changed between any two saved scans.
- **Network map:** the router in the middle and every device around it, grouped by type and marked by risk; click one to open it.
- **Wi-Fi analyzer:** your connection's signal, band, channel, standard and speed, the networks around (open or outdated security in red), access points per channel and which channel is least crowded.
- **Internet test:** public IP, latency, jitter and download / upload speed (speed.cloudflare.com), on demand from the Tools page.
- **Alerts:** new devices, a risk that went up or a watched host going down flash the taskbar and mark the window title while WeftScan is in the background.
- **Change detection:** devices never seen before are flagged **NEW**, devices that stopped answering are listed as **gone** (Ctrl+D), and an optional **auto-rescan** (every 5-60 min) alerts you when something changes.
- **Your own names:** give any device a custom name and a note (F2); they follow its MAC address even when its IP changes. Favorites (★) are remembered between sessions.
- **Plain-language ports:** the details panel explains what each common port is for and notes when it is unusual for that type of device.
- **Router page:** opens the router's settings page in one click.
- **Scheduled scans:** *Settings › Scheduled scans…* creates a daily or weekly Windows task that scans with the window closed, adds the scan to the history and writes an HTML report to a folder you choose.
- **Portable mode:** a `WeftScan-data` folder next to `WeftScan.exe` keeps settings and history on the USB stick instead of the computer.
- **Command line:** scan without the window and export to CSV/JSON, keep the scan in the history or write an HTML report (see below).
- **Device actions (right-click or the Actions menu):** open with HTTP, HTTPS, FTP, Remote Desktop, SSH or shared folders; rescan, scan its /24 subnet, full 1-65535 port scan, ping, traceroute, TLS certificate, HTTP security headers; **power: Wake-on-LAN, remote shut down / restart / cancel** of Windows PCs; rename, favorites, copy. Several selected devices can be rescanned, woken or copied at once.
- **Tools tab:** Diagnose my connection, Internet test, Ping, Traceroute, Port check, Wake-on-LAN, DNS lookup, Reverse DNS, DNS summary, Mail security (SPF/DMARC/MX), Zone transfer, WHOIS, TLS certificate, HTTP headers, Subnet calculator, Subnet split, IP-in-network, Network adapters, ARP table, Listening ports and Local exposure.
- **Monitor tab:** continuous reachability checks with a summary line, latency, uptime and loss statistics, p95 and jitter per host, a latency chart of the selected host, CSV export, one-click *Watch all scanned devices*, an event log and an alert sound when a host goes down.
- **Files:** save results as CSV or JSON, **reopen saved JSON results** later (File › Open results), and HTML / PDF security reports with a statistics section.
- **Languages:** English, Español, Português, Français and Deutsch (*Settings › Language*, applied at once without restarting); security reports follow the chosen language. Diagnostic tool output stays in English, except *Diagnose my connection*, which follows the chosen language.
- **Appearance:** light, dark or same as Windows (*Settings › Appearance*), applied at once.
- Remembers window size and position, recent address ranges and options; keyboard shortcuts for every main action.
- No persistent database and no network protocol of its own beyond local scanning; preferences live in `~/.weftscan/settings.json` (or in `WeftScan-data` next to the exe in portable mode).
- Responsible use: the tool probes other machines and must only be used with permission.

## D. Technology Stack Specification

| Category | Technology / Library |
|----------|----------------------|
| Language | Python 3.10+ (3.13 recommended) |
| GUI | Tkinter / ttk (standard library) with a custom flat theme and drawn icons |
| Networking | scapy, psutil, mac-vendor-lookup |
| Packaging | PyInstaller |
| Operating system | Windows |

## E. Installation, Configuration and Deployment Guide

### System prerequisites

- Windows 10 or 11 (the application is designed for the Windows desktop).
- Python 3.10 or later.
- Administrator rights for the full discovery sweep (raw sockets and ARP). Without them the app still works in a limited mode and offers *Settings › Restart as administrator*.

### Clone and install

```powershell
git clone https://github.com/Matthew-Garay/WeftScan.git
cd WeftScan
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Environment configuration

This project needs no .env file or environment variables.

### Running in development

```powershell
python -m weftscan.main
```

### Try it without scanning

Open `docs/sample-results.json` with **File › Open results** to explore the interface with a fictional small-office network.

![Tools view](docs/screenshots/tools.png)

### Command-line mode

```powershell
python -m weftscan 192.168.1.0/24 -p quick          # scan and print a table
python -m weftscan 10.0.0.1-50 --ports 22,80,443,8000-8100
python -m weftscan -o results.csv -o results.json   # local network, save both
python -m weftscan 192.168.1.0/24 --fail-on-risk 40 # exit code 3 if a host is risky
python -m weftscan --save-history --report-dir C:\Reports --lang es  # what a scheduled scan runs
python -m weftscan --list-profiles
python -m weftscan --help
```

Without arguments, `python -m weftscan` opens the window. `WeftScan.exe` accepts the same arguments.

### Keyboard shortcuts

| Key | Action |
|-----|--------|
| F5 / Esc | Start / stop the scan |
| Ctrl+R | Rescan the selected device |
| Ctrl+F | Filter the results |
| Ctrl+S / Ctrl+P | Export results / security report |
| Ctrl+T / Ctrl+M | Tools tab / Monitor tab |
| Ctrl+D / F2 | Changes since last scan / rename the selected device |
| Ctrl+O / Ctrl+C | Open saved results / copy selected rows |
| F8 / F9 | Scan options / details panel |

### Tests

```powershell
python -m unittest discover -s tests -t . -v
```

### Production build

```powershell
pip install pyinstaller
pyinstaller WeftScan.spec   # -> dist\WeftScan.exe
```

## F. Authorship Credits

Developed by: Matthew Ilveneff Garay Perez
Email: 1911.garay.perez@gmail.com
