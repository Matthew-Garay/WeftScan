# Launch posts

Ready-to-paste texts for sharing WeftScan. Post in one community per day and
answer comments during the first hours.

- r/homelab and r/opensource welcome your own projects.
- r/sysadmin and r/networking are strict about self-promotion; skip them at first.
- On LinkedIn, attach `docs/demo.gif` or `docs/screenshots/devices.png` as the image.

---

## Reddit: r/homelab (also r/opensource)

**Title:** I made a free, open-source network scanner for Windows that also explains what it finds

I look after a few small networks (home, family, a small office) and kept juggling several tools: one to list devices, another for open ports, another to figure out why "the Internet doesn't work". So I built **WeftScan**, a Windows desktop app that does it in one place, and I'm sharing it in case it's useful to someone else.

**What it does**

- Finds every device and works out what it is (router, printer, camera, TV, phone…), often with the exact model it announces over UPnP/mDNS
- Scans ports and explains each one in plain words, with a note when a port is unusual for that kind of device
- Read-only security checks: weak/expired TLS, logins over plain HTTP, anonymous FTP, SMBv1, default SNMP, ports the router opened via UPnP, outdated software, ARP spoofing and IP conflicts. No password guessing
- Watch mode: keep a list of the devices you trust, and it rescans every few minutes and sends a Windows notification when an unknown device joins your network
- "Diagnose my connection": adapter → IP → router → DNS → Internet → captive portal → latency → IPv6, with a fix for each failing step
- Scan history, comparison between two scans, a network map, a Wi-Fi channel analyzer, a speed test and a live host monitor
- Scheduled scans through Task Scheduler that write an HTML report
- Portable: one .exe, and a `WeftScan-data` folder next to it keeps everything on a USB stick

**Privacy:** no account, no telemetry, no server of its own. It only goes online for the tools that need to (speed test, connection diagnosis, WHOIS/DNS) and for an update check at start, which you can turn off.

**Honest caveats**

- The .exe isn't code-signed yet, so SmartScreen will warn you. The source and the GitHub Actions build are public if you'd rather check or build it yourself.
- Windows only.
- The full ARP sweep needs admin rights; without them it falls back to the ARP cache and pings.

It's MIT-licensed and written in Python (Tkinter). Feedback is very welcome, especially devices it misidentifies.

- Website: https://matthew-garay.github.io/WeftScan/
- Code and download: https://github.com/Matthew-Garay/WeftScan

Please only scan networks you own or are allowed to test.

---

## Reddit: r/Python (flair "Showcase")

r/Python requires the three sections below.

**Title:** WeftScan: a Windows network scanner and security audit built with Tkinter

**What My Project Does**

WeftScan scans your local network, identifies each device (category, brand and model from UPnP/mDNS/NetBIOS, MAC vendor, TTL), scans TCP ports and runs read-only security checks (TLS, plain-HTTP logins, anonymous FTP, SMBv1, SNMP, UPnP port mappings, outdated banners, ARP spoofing, IP conflicts). It also has a watch mode that rescans every few minutes and sends a Windows notification when a device that isn't on your trusted list joins, a step-by-step "why is there no Internet" diagnosis, scan history and diffs, a network map, a Wi-Fi analyzer, a speed test, scheduled scans with HTML reports, and a command line.

**Target Audience**

IT technicians and anyone who looks after a home or small-office network on Windows. It's a finished tool I use myself, not a toy project.

**Comparison**

Advanced IP Scanner and Angry IP Scanner are great at listing hosts and ports. WeftScan tries to go a step further and explain the results: what each port is for, what is risky and how to fix it, plus connectivity diagnosis and history between scans. It's open source (MIT).

Some technical bits that might interest this sub:

- Tkinter/ttk only, with a custom flat theme, a dark mode that follows Windows, and a live language switch in five languages, without restarting
- A worker thread plus a `queue.Queue` keep the UI responsive; asyncio handles the reachability probes
- Hand-written BER encoding for the SNMP check and a manual DNS name parser, both with fuzz-style guards
- Layered architecture (core → analysis → actions → nettools → interface), 279 tests in CI on windows-latest, and a PyInstaller one-file build published by GitHub Actions on each tag

- Code: https://github.com/Matthew-Garay/WeftScan
- Website: https://matthew-garay.github.io/WeftScan/

Feedback on the code is very welcome.

---

## LinkedIn (español)

Hoy publico **WeftScan**, un escáner de red y auditor de seguridad para Windows, gratuito y de código abierto. 🧵

Nació de algo muy cotidiano: cuidar redes pequeñas (casa, familia, una oficina) obliga a usar varias herramientas distintas. Una para ver qué equipos hay, otra para los puertos y otra para averiguar por qué "no hay internet". Quería todo en un solo lugar y explicado en palabras claras.

**Qué hace:**

- 🔍 Encuentra todos los equipos de la red y dice qué es cada uno, muchas veces con la marca y el modelo exactos
- 🔐 Revisa la seguridad sin tocar nada: certificados débiles, contraseñas sin cifrar, SMBv1, puertos abiertos por UPnP, software desactualizado, suplantación ARP y conflictos de IP
- 👀 Modo vigilancia: guarda la lista de equipos de confianza, vuelve a escanear cada pocos minutos y avisa con una notificación de Windows cuando se conecta un equipo desconocido
- 🩺 "Diagnosticar mi conexión": recorre paso a paso el camino hasta internet y explica cómo arreglar lo que falle
- 📊 Historial, comparación entre escaneos, mapa de la red, analizador Wi-Fi, test de velocidad e informes en HTML y PDF
- 🌎 En español, inglés, portugués, francés y alemán, con tema claro u oscuro

Por dentro: Python y Tkinter, arquitectura por capas, 279 pruebas automáticas y una compilación que GitHub Actions publica en cada versión. Sin cuentas, sin telemetría y sin servidores propios: los resultados se quedan en tu equipo.

Si administras redes, das soporte técnico o simplemente te interesa la seguridad, me encantaría que lo probaras y me dieras tu opinión.

🔗 Web y descarga: https://matthew-garay.github.io/WeftScan/
💻 Código: https://github.com/Matthew-Garay/WeftScan

#Ciberseguridad #Redes #Python #OpenSource #SoporteTI #Windows

### LinkedIn (short English version)

I just released **WeftScan**, a free, open-source network scanner and security audit for Windows. It finds every device on your network, explains its open ports, flags what puts the network at risk, warns you when an unknown device joins, and diagnoses "no Internet" step by step. Built with Python and Tkinter, with no telemetry and available in five languages. Feedback welcome!

https://matthew-garay.github.io/WeftScan/

#Cybersecurity #Networking #Python #OpenSource
