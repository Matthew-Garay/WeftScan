# Changelog

## Unreleased

- **Watch mode:** a trusted list of devices (by MAC, with the name you
  choose), a **Trust** column that marks every device *Trusted* or
  **UNKNOWN**, *Trust…* and *Forget* in the right-click and *Edit* menus, and a
  **Watch** switch that rescans every 5-60 minutes and sends a Windows
  notification the first time each unknown device appears in the session.
  It replaces the *Rescan every* setting (an existing auto-rescan carries
  over). The list is `trusted.json` in the data folder, in Vigía Wi-Fi's
  `conocidos.json` format.

## 5.3.0

- **First start in your language:** WeftScan follows the Windows display
  language (English, Spanish, Portuguese, French or German).
- **Update check:** once per start WeftScan asks GitHub whether a newer
  version exists and offers the download page; *Help › Check for updates*
  asks on demand and *Settings › Check for updates at start* turns it off.
- **Bug reports:** errors go to `weftscan.log` in the data folder, and
  *Help › Report a bug…* copies the version, Windows details and the last log
  lines into a GitHub bug form. Errors in the window are logged instead of lost.
- **Weekly scheduled scans on the day you pick.**
- **Diagnose my connection** shows each step as soon as it is checked.
- Tool messages and errors are translated; the command line's Type column
  follows `--lang`.
- **Faster history:** saved scans are read once and cached, and the first
  read happens in the background. With 200 saved scans the window no longer
  freezes for seconds after every scan.
- **Safer CSV:** device names that start like a spreadsheet formula are
  written as text in every CSV export, so a device naming itself `=...`
  cannot run a formula in Excel.
- Removed unused code (`audit_device`, `risk_score`).

## 5.2.0

- **Diagnose my connection** (Tools): adapter, IP address (DHCP, fixed or
  the 169.254 "no router" address), router, DNS servers and resolution,
  Internet access, hotel-style sign-in pages, latency and IPv6, each marked
  OK / !! / XX with a fix in plain words.
- **Ports explained:** every common open port in the details panel says what
  it is for, and notes when it is unusual for that type of device.
- **IP address conflict** finding: two MACs answering the ARP sweep for one
  IP (administrator mode).
- **Scheduled scans:** *Settings › Scheduled scans…* creates a daily or
  weekly Windows task that scans with the window closed, keeps the scan in
  the history and writes an HTML report to a folder of your choice. New
  command-line options `--save-history`, `--report-dir` and `--lang`;
  `WeftScan.exe` now accepts command-line arguments.
- **Portable mode:** a `WeftScan-data` folder next to `WeftScan.exe` keeps
  settings and history there.
- **Router page** button and *Tools › Open router page*.
- Long values in the details panel wrap to its real width; tool names and
  "Completed in" in the Tools console follow the interface language.

## 5.1.0

- **Wi-Fi analyzer** page: your connection (signal and RSSI, band, channel,
  standard, security, receive / send speed), the networks around with open
  or outdated security in red, access points per channel for 2.4 and 5 GHz,
  and the least crowded channel weighed by signal. Reads `netsh wlan` in any
  Windows language.
- **Internet test** in Tools: public IP and country, latency and jitter, and
  download / upload speed against speed.cloudflare.com, only when asked.
- **Network map** page: the router in the middle, devices grouped by type
  around it, risk marked with a halo and a label; click to open a device.
- **Correct a device's type** in Rename… (F2); the choice follows the MAC.
- **File › Export inventory…**: every device the history has seen, as CSV.

## 5.0.0

- **Device inventory:** the details panel shows when a device was first and
  last seen, how many scans found it and every IP it used. *View › Show
  devices not seen in this scan* adds, in grey, known devices that did not
  answer.
- **Compare scans:** *View › Compare scans…* picks any two saved scans and
  lists devices that appeared or left, ports opened or closed and risk
  changes.
- **SNMP check:** one read-only SNMPv2c request with the community
  `public`; a device that answers shows its SNMP name and description
  (often model and firmware) and gets a medium finding.
- **Dark theme:** *Settings › Appearance* — Light, Dark or Same as Windows
  (the default), applied live; both palettes keep 4.5:1 text contrast, with
  a dark icon set and a dark title bar where Windows allows.
- **Alerts:** new devices, a risk increase since the previous scan of the
  same range, or a watched host going down flash the taskbar button and
  mark the title "(!)" while the window is in the background.
- **User guide** in `docs/user-guide.md`, with screenshots.
- Inside: `ui.py` split into menus, device actions and reports modules.

## 4.3.0

- **Security checks** run after every scan (new "Running security checks"
  phase, about two seconds on a home network). Each one is read-only, never
  guesses a password and gives up after 3 s:
  - TLS on 443/8443: obsolete protocol, expired or self-signed certificate.
  - A password form served over plain HTTP (80, 8080, 8000, 8081).
  - Anonymous FTP login allowed.
  - SMBv1 still accepted.
  - Ports the router opened to the internet through UPnP, with the device
    that asked for each one.
  - A device other than the router answering DNS queries.
  - Outdated server software seen in banners (OpenSSH < 8.0, Dropbear
    < 2020, vsFTPd 2.3.4, ProFTPD < 1.3.6, Apache 2.2, IIS < 8).
  - Possible ARP spoofing: the router's MAC changed since the previous scan
    of the same range, or one MAC answers for several IPs.
- Findings are translated in all five languages and count toward the risk
  score, the Overview and the reports.
- Command line: `--no-checks` skips them.

## 4.2.0

- **Live language switch.** *Settings › Language* re-labels the whole window
  at once, with no restart: results, selection, range, search, options, the
  open page, Tools output (even a tool still running) and the Monitor, which
  keeps running, all survive. During a scan the change waits for its end.
- **Overview page** with the network in numbers: devices, open ports, at
  risk, new and gone; bar charts by type, vendor, risk level and most exposed
  services; and devices per scan over the history, with hover read-out.
- **Scan history:** every complete scan is saved to `~/.weftscan/history/`
  (newest 200, same format as *File › Save results*).
- **Monitor metrics:** p95 and jitter per watched host, and *Export CSV*.
- **Reports** gain a statistics section (devices by type, most exposed
  services) in HTML and PDF.

## 4.1.5

- **Remote shut down / restart work.** The target was sent to `shutdown /m`
  with a single backslash (`\192.168.1.5`), which Windows rejects; it is now
  `\\192.168.1.5`.
- The window no longer freezes while `shutdown.exe` waits (up to 30 s) for a
  silent host: the command runs in the background, the power commands for
  that device are disabled meanwhile, and the result appears when it ends.
- `shutdown.exe` output in the console code page (accents on a Spanish
  Windows) no longer raises.

## 4.1.4

- New logo: a **W** drawn as a network path, white links and round nodes
  over a pale band, on the app's indigo. It is the window and taskbar icon,
  the mark next to the name in the header, the `WeftScan.exe` icon and the
  README logo, all drawn by `tools/make_icons.py`.

## 4.1.3

- Smart TVs are listed as **TV**. A Samsung Q60BA announced AirPlay audio
  and DLNA rendering, which were read as "speaker" and "media player"
  before its own model name was looked at. Those generic announcements now
  decide only when the model says nothing more specific.

## 4.1.2

- **Security:** a crafted mDNS reply (any device on the LAN can send one
  during a scan) could make a name point at itself and spin a thread
  forever. Name reading now stops after 32 jumps.
- The automatic range follows the route Windows really uses (lowest
  metric). With Radmin VPN or similar installed, WeftScan suggested the
  VPN's 26.0.0.0/17 instead of the Wi-Fi network.
- The "Open ports" figure in security reports counted closed and filtered
  answers too; it now counts only devices with a port actually open.
- The port sweep hands probes to the thread pool in batches: a Full scan of
  250 hosts peaked at about 600 MB, now about 60 MB.
- The last Spanish message (WHOIS unavailable) is now English.

## 4.1.1

- **Security reports work again.** Since the rebrand the HTML and PDF
  reports asked the theme for colours it no longer had and failed; they now
  build, and their table headings follow the interface language.
- Changing the language in `WeftScan.exe` no longer leaves a copy of the app
  behind in the Windows temp folder.
- A `settings.json` saved with a BOM (PowerShell, some editors) is read
  instead of silently resetting every preference.
- Brands written with a hyphen or digits keep their spelling ("TP-LINK",
  not "Tp-Link").
- Shut down / restart confirmations and the "changes since last scan" list
  are fully translated.
- An admin page announced over mDNS is listed only when it is a web link,
  like the UPnP one.
- Secondary text is darker so it reaches 4.5:1 contrast on every surface;
  monitored hosts without a name show their device type instead of a blank.
- Releases are built by GitHub Actions from the tag, with a note about the
  Windows SmartScreen warning.

## 4.1

- Open ports no longer go missing on sleepy devices: a host that answered
  nothing during a Full sweep gets a second, slower pass over the common
  ports (before, only lists up to 256 ports were retried, so a dozing Wi-Fi
  printer was listed with no ports at all).
- **Full** profile now covers 1-1024 plus the common services above it
  (9100 printing, 8080, 3306, 5555, 8008/8009, 62078...).
- More device details: serial number, firmware, model description and the
  admin page URL when the device announces them over UPnP; filler model
  numbers such as "Huawei Device" are dropped.
- Devices table: new **Brand & model** column ("EPSON L6370 Series"), short
  brand names instead of company forms ("HUAWEI TECHNOLOGIES CO.,LTD" →
  "Huawei"), an unnamed device is described ("Samsung phone") instead of
  repeating its IP, and the columns fit without horizontal scrolling.
- Monitor: summary line (watched / up / down / average), clearer states
  (Up, Down, Checking…), device names and icons, a latency chart of the
  selected host with hover read-out, and **Watch all scanned devices**.
- **Settings › Language**: English, Español, Português, Français, Deutsch.
  Tool output and saved reports stay in English.

## 4.0.1

- Zone transfer works: name servers are read from the `nameserver =`
  lines and the zone is requested with `nslookup`'s interactive `ls -d`,
  since Windows `nslookup` has no `-type=AXFR`.
- HTTP headers: a certificate Python cannot verify no longer hides the
  headers; it is reported as a finding instead.
- Command line: the TYPE column shows the device category (Printer,
  Phone...) like the window, not the raw TTL guess.
- The last Spanish messages in the tools are now English.
- CI also runs pyflakes.

## 4.0

- New name: **WeftScan** (package `weftscan`, `WeftScan.exe`, repository
  Matthew-Garay/WeftScan). Settings from IP Scanner and IP Inspector are
  picked up on first start.
- New identity: indigo accent on cool grey, status colours taken from
  textile dyes, Bahnschrift for the wordmark and titles, and an app mark
  drawn as a piece of weave with one loose thread.
- The address map is now the weave: one stitch per address, raised and
  dyed where a device answered.

## 3.1

- System colours: white surfaces, black text and lines, one blue accent.
  Status colours (green, orange, red) only on badges and the address map;
  new devices are marked in black.
- The network range is detected automatically at start-up and re-checked
  every 15 seconds: moving to another network updates it. A range you type
  or pick is never overwritten; Settings › Detect my network range goes
  back to automatic.

## 3.0

- Renamed the project to IP Scanner (package `ip_scanner`, command
  `python -m ip_scanner`). Settings from `~/.ip_inspector` are read once
  and carried over.
- Device identification: SSDP/UPnP descriptions and mDNS/DNS-SD services are
  collected during every scan; randomized MAC addresses, this computer and
  the default gateway are recognised; every device gets one of 18
  categories with its own icon.
- New interface: navigation rail, command bar, address map, details panel
  with what each device announced, empty states, and a consistent flat
  theme with one accent colour.
- New application icon and icon set, drawn by `tools/make_icons.py`.
- Sample network (`docs/sample-results.json`) to try the app and for the
  README screenshots.
- The whole repository is English; the text catalogue keeps English only.

## 2.1

- Native interface on Tkinter/ttk instead of customtkinter.
- Shared folders under each Windows host, remote shutdown/restart,
  multi-select actions, reopening saved results.

## 2.0

- Command-line mode, device names and notes, change tracking, auto-rescan.
- Scan profiles, Tools and Monitor tabs, English interface.
