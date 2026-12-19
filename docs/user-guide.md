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
identification and an **auto-rescan** every 5-60 minutes.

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
  - *Services* and *Security* findings with what to do about each one.
- **NEW** marks a device never seen before; *View › Changes since last
  scan* (Ctrl+D) lists new and missing ones.
- *View › Show devices not seen in this scan* adds, in grey, the devices
  the history knows that did not answer this time.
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

## 5. History and comparing scans

Every **complete** scan (not stopped, not partial) is saved to the history;
the newest 200 are kept. *View › Compare scans…* picks any two of them and
lists what changed: devices that appeared or left, ports opened or closed,
and risk that moved.

![Compare scans dialog](screenshots/compare.png)

## 6. Security checks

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

Each finding adds to the device's **risk score** (High ≥ 70, Medium ≥ 40,
Low above 0), which drives the Risk column, the Overview and the reports.

## 7. Monitor

![Monitor page](screenshots/monitor.png)

Watch chosen hosts continuously: type a host (and optionally a TCP port and
how often to check) and **Add host**, or **Watch all scanned devices**. The
table shows status, last and average latency, **P95** (the latency 95 % of
checks stay under), **jitter** (how much latency jumps between checks),
uptime, checks and losses. Select a host to see its latency chart. **Export
CSV** saves the table.

## 8. Alerts

When a complete scan finds **new devices**, a device's **risk goes up**
compared with the previous scan of the same range, or a watched host **goes
down**, WeftScan beeps. If the window is not in front it also flashes its
taskbar button and shows **(!)** with the reason in its title until you come
back to it. The first scan of a range never alerts: it is the baseline.

## 9. Tools

The **Tools** page bundles everyday diagnostics: ping, traceroute, port
check, shared folders, Wake-on-LAN, DNS lookup, reverse DNS, DNS summary,
mail security (SPF, DMARC, MX), zone transfer, WHOIS, TLS certificate, HTTP
security headers, subnet calculator and split, IP-in-network, network
adapters, ARP table, listening ports and local exposure (VPNs and proxies).

## 10. Results and reports

- *File › Save results as…* (Ctrl+S) writes CSV or JSON; *File › Open
  results…* (Ctrl+O) reopens a JSON file later.
- *File › Security report…* (Ctrl+P) writes an HTML or PDF report with the
  headline figures, devices by type, most exposed services and the full
  inventory, in the interface language.

## 11. Language and appearance

- *Settings › Language*: English, Español, Português, Français, Deutsch.
- *Settings › Appearance*: Light, Dark or Same as Windows.

Both apply at once, without restarting and without losing results, the
selection or a running monitor. During a scan the change waits for the scan
to end.

![Dark appearance](screenshots/dark.png)

## 12. Command line

`python -m weftscan` with arguments scans without the window and prints a
table; see the README's *Command-line mode* for examples. `--no-checks`
skips the security checks, `-o file.csv -o file.json` saves results and
`--fail-on-risk 40` makes the exit code 3 when a host scores 40 or more, for
scheduled tasks.

## 13. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Few devices found | Run as administrator for the ARP sweep; sleeping phones and TVs may not answer every scan |
| A device has no ports | It was asleep or firewalled; rescan it (Ctrl+R) |
| The range is a huge VPN network | Pick your Wi-Fi or Ethernet adapter in Options |
| No security findings | Good news, or the device's services are not reachable from your PC |
| "Windows protected your PC" | The exe is not signed: More info → Run anyway |
