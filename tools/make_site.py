"""
Build ``docs/index.html`` (the GitHub Pages site) from the fictional sample network.

No JavaScript and no web fonts. Run from anywhere after changing the site text::

    python tools/make_site.py
"""
import json
from pathlib import Path

repo = Path(__file__).resolve().parent.parent
docs = repo / "docs"
REPO = "https://github.com/Matthew-Garay/WeftScan"
devices = json.loads((docs / "sample-results.json").read_text(encoding="utf-8"))["devices"]
risk = {int(d.get("ip_address", d.get("ip")).rsplit(".", 1)[1]): d.get("risk_score", 0) for d in devices}

# The weave: one stitch per address of 192.168.50.0/24 in four rows of 64, raised and
# dyed where a device answered (the app draws the same thing as a single strip).
W, GAP, ROW, COLS = 12, 5, 34, 64
stitches = []
order = 0
for host in range(1, 255):
    col, row = (host - 1) % COLS, (host - 1) // COLS
    x, base = col * (W + GAP), row * ROW + 26
    if host in risk:
        score = risk[host]
        dye = "madder" if score >= 70 else "weld" if score >= 40 else "indigo"
        stitches.append(f'<rect class="up {dye}" style="--i:{order}" x="{x}" y="{base - 24}" '
                        f'width="{W}" height="24" rx="2"><title>192.168.50.{host}</title></rect>')
        order += 1
    else:
        stitches.append(f'<rect class="bare" x="{x}" y="{base - 10}" width="{W}" height="10" rx="2"/>')
width, height = COLS * (W + GAP) - GAP, 4 * ROW
wefts = "".join(f'<line class="weft" x1="0" x2="{width}" y1="{r * ROW + 28}" y2="{r * ROW + 28}"/>'
                for r in range(4))
weave = (f'<svg class="weave" viewBox="0 0 {width} {height}" role="img" '
         f'aria-label="A woven strip of 254 addresses; 17 are raised because a device answered">'
         f'{wefts}{"".join(stitches)}</svg>')

logo = (docs.parent / "branding" / "weftscan-icon.svg").read_text(encoding="utf-8")
logo = logo.replace('width="512" height="512"', 'width="40" height="40" aria-hidden="true"')
logo = logo.replace("<title>WeftScan</title>", "")

FEATURES = (
    ("Find", (
        ("Every device, named", "Computers, phones, printers, cameras, TVs, routers: often with the exact brand and model they announce."),
        ("Open ports, explained", "What each port is for in plain words, and a note when it does not belong on that kind of device."),
        ("A map and an overview", "The network around its router, statistics by type and vendor, and how it changed scan after scan."),
    )),
    ("Protect", (
        ("Security checks that touch nothing", "Weak or expired TLS, logins without encryption, anonymous FTP, SMBv1, default SNMP, ports the router opened through UPnP, outdated software."),
        ("Watch mode", "Keep a list of the devices you trust. WeftScan rescans every few minutes and a Windows notification tells you when an unknown device joins your network."),
        ("Signs of trouble", "ARP spoofing, IP address conflicts, new devices and risk that went up since the last scan."),
        ("Reports", "HTML and PDF security reports in five languages, and scheduled scans that write one for you."),
    )),
    ("Fix", (
        ("Diagnose my connection", "Adapter, IP address, router, DNS, Internet, hotel sign-in pages, latency and IPv6, with a fix for each problem."),
        ("Wi-Fi analyzer and speed test", "Your signal and channel, the networks around you, the least crowded channel, and your real download and upload speed."),
        ("Everyday tools", "Ping, traceroute, DNS, WHOIS, TLS certificates, subnet maths, Wake-on-LAN and a live monitor for the hosts you care about."),
    )),
)
features = "".join(
    f'<section class="group" aria-labelledby="g-{name.lower()}"><h3 id="g-{name.lower()}">{name}</h3><dl>'
    + "".join(f"<div><dt>{t}</dt><dd>{d}</dd></div>" for t, d in items) + "</dl></section>"
    for name, items in FEATURES)

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>WeftScan: network scanner and security audit for Windows</title>
<meta name="description" content="WeftScan finds every device on your network, tells you what each one is, checks its open ports and points out what puts the network at risk. Free and open source, for Windows.">
<meta property="og:title" content="WeftScan">
<meta property="og:description" content="See the whole weave of your network. A free network scanner and security audit for Windows.">
<meta property="og:image" content="https://matthew-garay.github.io/WeftScan/screenshots/devices.png">
<link rel="icon" href="logo.png">
<style>
:root {{
  --paper: #FFFFFF; --steel: #EEF0F4; --thread: #E3E6EC; --hairline: #D3D7E0;
  --ink: #1B2033; --ink-2: #454B5E; --indigo: #2B3F96; --indigo-dark: #1F2F78;
  --weld: #A86B00; --madder: #B03A2E;
  --display: "Bahnschrift", "DIN Alternate", "Arial Narrow", system-ui, sans-serif;
  --text: "Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, sans-serif;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--paper); color: var(--ink); font: 1.0625rem/1.6 var(--text); }}
a {{ color: var(--indigo); text-underline-offset: .18em; }}
a:hover {{ color: var(--indigo-dark); }}
:focus-visible {{ outline: 3px solid var(--indigo); outline-offset: 3px; border-radius: 4px; }}
.wrap {{ max-width: 70rem; margin: 0 auto; padding: 0 1.5rem; }}
header.top {{ display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding-block: 1.25rem; }}
.brand {{ display: flex; align-items: center; gap: .6rem; font: 600 1.35rem var(--display); color: var(--ink); text-decoration: none; }}
nav a {{ margin-left: 1.25rem; color: var(--ink-2); text-decoration: none; }}
nav a:hover {{ color: var(--indigo); text-decoration: underline; }}
.hero {{ padding-block: 3.5rem 2rem; }}
h1 {{ font: 600 clamp(2.6rem, 7vw, 5.25rem)/0.98 var(--display); font-stretch: 87.5%; letter-spacing: -0.01em; margin: 0 0 1.25rem; max-width: 12ch; }}
.lede {{ font-size: 1.25rem; color: var(--ink-2); max-width: 36rem; margin: 0 0 2rem; }}
.cta {{ display: flex; flex-wrap: wrap; align-items: center; gap: .75rem 1.5rem; }}
.button {{ display: inline-block; background: var(--indigo); color: #fff; font: 600 1.125rem var(--display);
  padding: .85rem 1.6rem; border-radius: 6px; text-decoration: none; }}
.button:hover {{ background: var(--indigo-dark); color: #fff; }}
.cta small {{ color: var(--ink-2); font-size: .95rem; }}
.loom {{ background: var(--steel); padding: 2.25rem 0 1.5rem; margin-top: 2.5rem; }}
.weave {{ display: block; width: 100%; height: auto; }}
.weft {{ stroke: var(--hairline); stroke-width: 2; }}
.bare {{ fill: var(--thread); }}
.up {{ fill: var(--indigo); transform-box: fill-box; transform-origin: bottom; }}
.up.weld {{ fill: var(--weld); }}
.up.madder {{ fill: var(--madder); }}
.loom p {{ margin: .9rem 0 0; color: var(--ink-2); font-size: .95rem; }}
.key {{ display: block; margin-top: .35rem; }}
.key i {{ display: inline-block; width: .7rem; height: .7rem; border-radius: 2px; margin: 0 .35rem 0 0; vertical-align: -.05rem; }}
@media (prefers-reduced-motion: no-preference) {{
  .up {{ animation: lift .45s cubic-bezier(.2,.7,.3,1) both; animation-delay: calc(var(--i) * 70ms + 200ms); }}
  @keyframes lift {{ from {{ transform: scaleY(.45); opacity: .25; }} to {{ transform: none; opacity: 1; }} }}
}}
.tour {{ padding-block: 3.5rem 1rem; margin-block: 0; }}
.window {{ border: 1px solid var(--hairline); border-radius: 8px; overflow: hidden; box-shadow: 0 18px 40px -24px rgba(27,32,51,.45); }}
.window img {{ display: block; width: 100%; height: auto; }}
.tour figcaption {{ color: var(--ink-2); font-size: .95rem; margin-top: .75rem; }}
h2 {{ font: 600 2.25rem/1.1 var(--display); font-stretch: 87.5%; margin: 0 0 2rem; }}
.features {{ padding-block: 4rem 2rem; }}
.group {{ display: grid; grid-template-columns: 9rem 1fr; gap: 1.5rem; padding: 1.75rem 0; border-top: 2px solid var(--ink); }}
.group h3 {{ font: 600 1.5rem var(--display); margin: 0; color: var(--indigo); }}
.group dl {{ margin: 0; display: grid; grid-template-columns: repeat(3, 1fr); gap: 1.5rem 2rem; }}
dt {{ font-weight: 600; margin-bottom: .3rem; }}
dd {{ margin: 0; color: var(--ink-2); }}
.trust {{ background: var(--steel); padding: 3.5rem 0; margin-top: 3rem; }}
.trust .wrap {{ display: grid; grid-template-columns: 1fr 1fr; gap: 3rem; }}
.trust h2 {{ font-size: 1.75rem; margin-bottom: .75rem; }}
.trust p {{ margin: 0 0 1rem; max-width: 34rem; }}
code {{ font: .95em Consolas, monospace; background: var(--paper); padding: .05em .3em; border-radius: 3px; }}
.start {{ padding-block: 4rem; }}
.start ol {{ padding-left: 1.25rem; max-width: 42rem; }}
.start li {{ margin-bottom: .75rem; }}
footer {{ border-top: 1px solid var(--hairline); padding: 2rem 0 3rem; color: var(--ink-2); font-size: .95rem; }}
footer .wrap {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 1rem; }}
footer a {{ display: inline-block; margin-right: 1.25rem; white-space: nowrap; }}
@media (max-width: 52rem) {{
  .group {{ grid-template-columns: 1fr; gap: .75rem; }}
  .group dl {{ grid-template-columns: 1fr; }}
  .trust .wrap {{ grid-template-columns: 1fr; gap: 1.5rem; }}
  nav a:not(.gh) {{ display: none; }}
}}
</style>
</head>
<body>
<header class="wrap top">
  <a class="brand" href="./">{logo}WeftScan</a>
  <nav aria-label="Main"><a href="{REPO}/blob/master/docs/user-guide.md">User guide</a><a href="{REPO}/blob/master/CHANGELOG.md">What's new</a><a class="gh" href="{REPO}">GitHub</a></nav>
</header>
<main>
<section class="wrap hero">
  <h1>See the whole weave of your network.</h1>
  <p class="lede">WeftScan finds every device on your network, tells you what each one is, checks its open ports and points out what puts the network at risk. Free and open source, for Windows.</p>
  <div class="cta">
    <a class="button" href="{REPO}/releases/latest/download/WeftScan.exe">Download WeftScan.exe</a>
    <small>For Windows 11 (not yet tested on Windows 10). One file, nothing to install.</small>
  </div>
</section>
<div class="loom">
  <div class="wrap">
    {weave}
    <p>This is how WeftScan draws a network: one stitch per address. The raised stitches answered the scan; the colour says how exposed each device is.<span class="key"><i style="background:var(--indigo)"></i>fine &nbsp; <i style="background:var(--weld)"></i>needs attention &nbsp; <i style="background:var(--madder)"></i>at risk</span></p>
  </div>
</div>
<figure class="wrap tour">
  <div class="window"><img src="demo.gif" width="960" height="585" alt="WeftScan showing a sample office network: the device list with details, the overview, the network map, the Wi-Fi analyzer and the connection diagnosis"></div>
  <figcaption>A tour of a fictional small-office network: devices, overview, map, Wi-Fi and connection diagnosis.</figcaption>
</figure>
<section class="wrap features" aria-labelledby="what">
  <h2 id="what">What it does</h2>
  {features}
</section>
<section class="trust">
  <div class="wrap">
    <div>
      <h2>Your scans stay with you</h2>
      <p>WeftScan has no account, no telemetry and no server of its own. Results are saved on your disk and nowhere else.</p>
      <p>It asks GitHub once per start whether a newer version exists (you can turn that off). Otherwise it goes online only when you ask: the Internet test measures against <code>speed.cloudflare.com</code>, the connection diagnosis uses the same check Windows does, and the DNS and WHOIS tools ask the servers you name.</p>
    </div>
    <div>
      <h2>Scan only what is yours</h2>
      <p>WeftScan probes other machines. Use it on networks you own or are allowed to test.</p>
      <p>Its security checks only read: nothing guesses a password and nothing changes a device. They are still traffic the devices can log.</p>
    </div>
  </div>
</section>
<section class="wrap start" aria-labelledby="start">
  <h2 id="start">Getting started</h2>
  <ol>
    <li><a href="{REPO}/releases/latest/download/WeftScan.exe">Download WeftScan.exe</a> and open it. The file is not code-signed yet, so Windows may say it protected your PC: choose <b>More info</b>, then <b>Run anyway</b>.</li>
    <li>Press <b>Scan</b>. WeftScan works out your network range by itself.</li>
    <li>For the most complete results, use <b>Settings › Restart as administrator</b>.</li>
  </ol>
  <p>The <a href="{REPO}/blob/master/docs/user-guide.md">user guide</a> explains every page. WeftScan speaks English, Spanish, Portuguese, French and German.</p>
</section>
</main>
<footer>
  <div class="wrap">
    <div><a href="{REPO}">Source code</a><a href="{REPO}/issues/new/choose">Report a bug</a><a href="{REPO}/blob/master/SECURITY.md">Security</a><a href="{REPO}/blob/master/LICENSE">MIT license</a></div>
    <div>Made by Matthew Garay.</div>
  </div>
</footer>
</body>
</html>
"""
(docs / "index.html").write_text(html, encoding="utf-8")
(docs / ".nojekyll").write_text("", encoding="utf-8")
print("ok", len(html) // 1024, "KB")
