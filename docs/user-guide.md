# WeftScan user guide

This guide walks through everything WeftScan does, page by page. To install
it or build it from source, see the [setup guide](setup-guide.md). All
screenshots use the fictional sample network in `docs/sample-results.json`.

> Only scan networks you own or are allowed to test. WeftScan probes other
> machines; its security checks are read-only, but they are still traffic
> the devices can log.

## 1. Starting

- **`WeftScan.exe`** (from the [releases page](https://github.com/Matthew-Garay/WeftScan/releases))
  runs without installing. The first start may show *Windows protected your
  PC*: the file is not code-signed; choose **More info → Run anyway**.
- **Administrator rights** unlock the full sweep (ARP and ICMP with raw
  sockets, operating-system fingerprint). Without them WeftScan works in
  *limited mode* and says so in the status bar; *Settings › Restart as
  administrator* relaunches it.
- Your choices (range history, options, favorites, names, language,
  appearance) are saved in `%USERPROFILE%\.weftscan\settings.json`; complete
  scans are kept in `%USERPROFILE%\.weftscan\history\`.
- **Portable mode:** create a folder named `WeftScan-data` next to
  `WeftScan.exe` (on a USB stick, for example) and WeftScan keeps its
  settings and history there instead, leaving nothing on the computer.

## 2. Your first scan

1. The **Range** box is filled with the network you are on (the one your
   default route actually uses, even with a VPN installed). Type another
   range if needed: `192.168.1.0/24`, `10.0.0.1-50`, `10.0.0.5`, or several
   separated by commas.
2. Pick a **Profile**:

   | Profile | Ports | Use it for |
   |---|---|---|
   | Quick | 11 | A fast look at what is alive |
   | Standard | ~100 | Everyday scans |
   | Full | 1-1024 + 78 common above | The complete picture |
   | IoT / Cameras | camera, NVR and MQTT ports | Finding cameras and smart devices |
   | Ping sweep only | none | Just the list of live addresses |
   | Custom | the ports you type | Specific checks |

3. Press **Scan** (F5). The status bar shows each phase: discovering hosts,
   scanning ports, identifying devices and **running security checks**.
   **Stop** (Esc) ends it early.

**Options** (F8) adds the adapter, timeout, threads, name resolution, model
identification and how often **watch mode** rescans (every 5-60 minutes).

## 3. Devices

![Devices page](screenshots/devices.png)

- **The weave** under the title is the whole range, one stitch per address.
  Raised, coloured stitches answered; click one to select that device.
- **The table** lists name, IP, type, brand and model, open ports, risk and
  MAC. Click a heading to sort; type in **Search** to filter; Ctrl+C copies
  the selected rows (ready for Excel). Expand a Windows PC to list its
  shared folders.
- **The details panel** (F9) shows everything known about the selected
  device:
  - *Device*: addresses, manufacturer, model, type, operating system, role,
    response time and how it was found.
  - *History*: first and last time it was seen, how many scans found it and
    every IP address it used.
  - *Announced by the device*: what it publishes about itself over UPnP,
    mDNS and SNMP (often the exact model, serial number, firmware and admin
    page).
  - *Services*, each with a plain-language line on what the port is for
    ("Direct printing (raw/JetDirect)") and a note when it is unusual for
    that type of device, and *Security* findings with what to do about each
    one.
- **Router page** (top right, also *Tools › Open router page*) opens your
  router's settings page: the address it announces, else its web port.
- **NEW** marks a device never seen before; *View › Changes since last
  scan* (Ctrl+D) lists new and missing ones.
- *View › Show devices not seen in this scan* adds, in grey, the devices
  the history knows that did not answer this time.
- *Rename…* (F2) also has a **Type** picker: when WeftScan guesses wrong (a
  sleeping TV that only answers like a phone), pick the right type; it sticks
  to the device's MAC for every later scan. *Automatic* goes back to the guess.
- **Right-click** a device to open its web page, Remote Desktop, SSH or
  shared folders, rescan it, run a tool against it, add it to the monitor,
  rename it (F2), or use **Power**: Wake-on-LAN, and shut down / restart /
  cancel for Windows PCs where your account is an administrator.

## 4. Overview

![Overview page](screenshots/overview.png)

The network in numbers: devices, devices with open ports, devices at risk,
new and gone; bar charts by device type, vendor, risk level and most
exposed services; and **Devices per scan** over the saved history (hover a
point to read it).

## 5. Network map

![Network map](screenshots/map.png)

The router sits in the middle and every device around it, grouped by type
(two rings on a large network). Devices with a medium or high risk get a
coloured halo and the level written under their name. Hover a device to see
its address; click it to open it in the Devices table.

## 6. History and comparing scans

Every **complete** scan (not stopped, not partial) is saved to the history;
the newest 200 are kept. *View › Compare scans…* picks any two of them and
lists what changed: devices that appeared or left, ports opened or closed,
and risk that moved. *File › Export inventory…* saves every device the
history has seen as CSV (name, type, vendor, model, first and last sighting,
times seen, IPs used, and whether the current scan found it).

![Compare scans dialog](screenshots/compare.png)

## 7. Security checks

After the port sweep WeftScan looks for common problems. Nothing guesses a
password and nothing changes a device; every probe gives up after a few
seconds.

| Check | What it means | What to do |
|---|---|---|
| Obsolete TLS, expired or self-signed certificate | The encrypted page cannot be trusted | Update the firmware; self-signed is normal on home gear |
| Login page without encryption | A password travels in clear text | Use the device's HTTPS page if it has one |
| Anonymous FTP | Anyone can read the FTP server | Turn anonymous access off |
| SMBv1 enabled | The protocol WannaCry used | Disable SMBv1 in Windows features |
| SNMP with the default community | Anyone can read the device's details | Change the community or turn SNMP off |
| Router ports opened through UPnP | Devices asked the router to open ports to the internet | Disable UPnP if you do not need it |
| Device answers DNS | Something other than the router resolves names | Fine for a Pi-hole; otherwise find out what it is |
| Outdated software | A banner shows a release with known flaws | Update it |
| Router MAC changed / one MAC on several IPs | Possible ARP spoofing | Check for a new router or a device impersonating it |
| IP address conflict | Two devices (two MACs) answer for the same IP, so both drop out at random | Give one another address, or let the router assign both (needs administrator rights to detect) |

Each finding adds to the device's **risk score** (High ≥ 70, Medium ≥ 40,
Low above 0), which drives the Risk column, the Overview and the reports.

## 8. Monitor

![Monitor page](screenshots/monitor.png)

Watch chosen hosts continuously: type a host (and optionally a TCP port and
how often to check) and **Add host**, or **Watch all scanned devices**. The
table shows status, last and average latency, **P95** (the latency 95 % of
checks stay under), **jitter** (how much latency jumps between checks),
uptime, checks and losses. Select a host to see its latency chart. **Export
CSV** saves the table.

## 9. Alerts and watch mode

When a complete scan finds **new devices**, a device's **risk goes up**
compared with the previous scan of the same range, or a watched host **goes
down**, WeftScan beeps. If the window is not in front it also flashes its
taskbar button and shows **(!)** with the reason in its title until you come
back to it. The first scan of a range never alerts: it is the baseline.

**Watch mode** tells you when a device you do not know joins your network.

1. Right-click each device you recognise and choose **Trust…** (also in
   *Edit*). Give it a name: it is the same name as *Rename*. The **Trust**
   column now says *Trusted* for it and **UNKNOWN** for the rest.
2. Tick **Watch** above the table. WeftScan scans now and then again every 5
   minutes (change it in *Options*) while the window is open.
3. When an unknown device shows up, Windows shows a notification with its
   name and address. Each device is announced once per session, so a
   neighbour's phone that stays connected does not keep interrupting you.

**Forget** takes a device off the list. Your own computer and broadcast or
multicast addresses never count as unknown, and a device without a MAC
address (behind another router, for example) cannot be trusted. The list is
`trusted.json` in the data folder (`%USERPROFILE%\.weftscan`, or
`WeftScan-data` in portable mode). It uses the format of Vigía Wi-Fi's
`conocidos.json`, so that file can be copied in under the new name.

## 10. Wi-Fi

![Wi-Fi page](screenshots/wifi.png)

The **Wi-Fi** page reads Windows' own Wi-Fi information (no extra software):

- **Your connection:** network, signal (and RSSI in dBm), band, channel,
  Wi-Fi standard, security and the negotiated receive / send speed, for each
  Wi-Fi adapter.
- **Networks around you,** strongest first. Open networks and outdated
  security (WEP, WPA, TKIP) are shown in red with the reason.
- **Access points per channel** for 2.4 and 5 GHz, and **channel advice**:
  the least crowded channel, weighed by how strong the neighbours are, and
  whether your router should move to it.

If no networks appear, Windows may need *Location* turned on for apps to
list them. Press **Refresh** to read again.

## 11. Tools

**Diagnose my connection** (first in the list, also in the *Tools* menu)
answers "why is there no Internet?". It follows the path step by step:
network adapter, IP address (from the router, set by hand, or the 169.254
address Windows uses when the router gave none), router, DNS servers, name
resolution, Internet access (and hotel-style sign-in pages), latency and
IPv6. Each line is **OK**, **!!** (worth a look), **XX** (broken) or
**--** (for information), and every problem comes with a fix in plain words.

![Diagnose my connection](screenshots/diagnose.png)

The page also bundles everyday diagnostics: **internet test** (public
IP and country, latency, jitter, download and upload speed, measured against
speed.cloudflare.com only when you run it), ping, traceroute, port
check, shared folders, Wake-on-LAN, DNS lookup, reverse DNS, DNS summary,
mail security (SPF, DMARC, MX), zone transfer, WHOIS, TLS certificate, HTTP
security headers, subnet calculator and split, IP-in-network, network
adapters, ARP table, listening ports and local exposure (VPNs and proxies).

## 12. Results and reports

- *File › Save results as…* (Ctrl+S) writes CSV or JSON; *File › Open
  results…* (Ctrl+O) reopens a JSON file later.
- *File › Security report…* (Ctrl+P) writes an HTML or PDF report with the
  headline figures, devices by type, most exposed services and the full
  inventory, in the interface language.

## 13. Language and appearance

- *Settings › Language*: English, Español, Português, Français, Deutsch. The
  first start picks the language Windows is set to.
- *Settings › Appearance*: Light, Dark or Same as Windows.

Both apply at once, without restarting and without losing results, the
selection or a running monitor. During a scan the change waits for the scan
to end.

![Dark appearance](screenshots/dark.png)

## 14. Scheduled scans and the command line

*Settings › Scheduled scans…* has Windows run a scan every day, or once a
week on the day you pick, at the time you choose, even with WeftScan closed. Each scan joins
the history (so it shows in the Overview and in *Compare scans*), and if you
pick a folder an HTML report named `weftscan-DATE.html` is written there.
Leave the range empty to scan whatever network the computer is on at the
time. The task runs without administrator rights, so it finds devices
through the ARP cache and pings. Choose *Off* to remove the task.

![Scheduled scans](screenshots/schedule.png)

`WeftScan.exe` or `python -m weftscan` with arguments scans without the
window and prints a table; see the README's *Command-line mode* for
examples. `--no-checks` skips the security checks, `-o file.csv -o
file.json` saves results, `--save-history` adds the scan to the history,
`--report-dir FOLDER --lang es` writes a Spanish HTML report there, and
`--fail-on-risk 40` makes the exit code 3 when a host scores 40 or more.

## 15. Updates, bug reports and the log

- WeftScan asks GitHub once per start whether a newer version exists and
  offers the download page when there is one. *Help › Check for updates*
  asks on demand; *Settings › Check for updates at start* turns the automatic
  check off.
- Errors are written to `weftscan.log` in the data folder
  (`%USERPROFILE%\.weftscan`, or `WeftScan-data` in portable mode).
- *Help › Report a bug…* copies the version, Windows details and the last
  log lines, then opens the bug form on GitHub: paste them there, removing any
  address you prefer not to share.

## 16. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Few devices found | Run as administrator for the ARP sweep; sleeping phones and TVs may not answer every scan |
| A device has no ports | It was asleep or firewalled; rescan it (Ctrl+R) |
| The range is a huge VPN network | Pick your Wi-Fi or Ethernet adapter in Options |
| No security findings | Good news, or the device's services are not reachable from your PC |
| "Windows protected your PC" | The exe is not signed: More info → Run anyway |
| Wi-Fi page lists no networks | Turn on Location for apps in Windows settings, then Refresh |
| A device keeps the wrong type | Rename… (F2) › Type |
| No Internet and you do not know why | Tools › Diagnose my connection |
| Something failed or froze | Help › Report a bug… |
| The scheduled scan did not run | The computer was off or asleep at that time; open the Task Scheduler and look for "WeftScan scheduled scan" |
