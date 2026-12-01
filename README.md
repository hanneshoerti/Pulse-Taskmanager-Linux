# ◉ Pulse – Task-Manager für Linux

Ein grafischer Task-Manager für Linux im Stil des Windows Task-Managers: dunkles Design, Live-Graphen und alle wichtigen Infos auf einen Blick.

![Prozesse](docs/prozesse.png)

## Funktionen

**Prozesse**
- Sortierbare Liste mit CPU, Arbeitsspeicher, Datenträger-E/A, Threads, Priorität (Nice) und Befehlszeile
- Einfärbung nach Auslastung wie bei Windows, Gesamtwerte im Spaltenkopf
- Suche nach Name, PID, Benutzer oder Befehl (Strg+F), Filter „Nur meine Prozesse“
- Task beenden (Entf), sofort beenden (SIGKILL), anhalten/fortsetzen, Priorität ändern, Dateipfad öffnen
- Fremde Prozesse über eine grafische Administratorabfrage (`pkexec`)

**Leistung**
- Live-Graphen über 60 Sekunden für CPU (gesamt oder pro Kern), Arbeitsspeicher, jeden Datenträger, jede Netzwerkkarte und die GPU (NVIDIA über `nvidia-smi`, AMD über sysfs)
- CPU-Temperatur direkt in der Übersicht, dazu Kennzahlen wie Takt, Systemlast, Betriebszeit, Swap, Lese-/Schreibrate, Belegung der Partitionen, IP- und MAC-Adresse

- Neu angesteckte Datenträger (z. B. USB-Sticks) und Netzwerkkarten erscheinen automatisch, abgezogene verschwinden – ohne Neustart

**Tray & Systemintegration**
- Symbol im Infobereich mit Live-CPU-Verlauf, Tooltip mit CPU/RAM/GPU
- Linksklick blendet Pulse ein und aus, Rechtsklick-Menü mit Leistung, Prozesse und Beenden
- Schließen des Fensters lässt Pulse im Tray weiterlaufen (dann ohne Prozessliste, spart CPU)
- „Bei Anmeldung starten“ startet Pulse unsichtbar im Tray, „Im Anwendungsmenü“ legt einen Startmenü-Eintrag an
- Nur eine Instanz: Ein erneuter Start holt das laufende Fenster nach vorne

**Dienste & Autostart**
- systemd-Dienste anzeigen, starten, beenden, neu starten
- Autostart-Einträge (`~/.config/autostart`, `/etc/xdg/autostart`) aktivieren und deaktivieren

## Screenshots

| CPU-Auslastung | Pro Kern |
|---|---|
| ![CPU](docs/leistung.png) | ![CPU-Kerne](docs/kerne.png) |
| **Arbeitsspeicher** | **Datenträger** |
| ![Arbeitsspeicher](docs/arbeitsspeicher.png) | ![Datenträger](docs/datentraeger.png) |
| **Netzwerk** | **Prozesse** |
| ![Netzwerk](docs/netzwerk.png) | ![Prozesse](docs/prozesse.png) |

## Installation

### AppImage (empfohlen)

Die aktuelle Version gibt es unter [Releases](../../releases/latest).

```bash
chmod +x Pulse-Taskmanager-x86_64.AppImage
./Pulse-Taskmanager-x86_64.AppImage
```

Benötigt ein 64-Bit-System (x86_64) mit glibc 2.35 oder neuer (z. B. Ubuntu 22.04+, Debian 12+, Fedora 36+, Arch/CachyOS).
Falls eine FUSE-Fehlermeldung erscheint: `libfuse2` installieren oder mit `--appimage-extract-and-run` starten.

Tipp: Lege das AppImage an einen festen Ort (z. B. `~/Programme/`) und aktiviere dann links unten „Im Anwendungsmenü“ und „Bei Anmeldung starten“. Verschiebst du die Datei später, aktualisiert Pulse die Einträge beim nächsten Start selbst.

Das Tray-Symbol funktioniert direkt unter KDE Plasma, Xfce, Cinnamon, MATE und Co. Unter GNOME wird dafür die Erweiterung „AppIndicator and KStatusNotifierItem Support“ benötigt.

Startoptionen: `--tray` startet Pulse unsichtbar im Infobereich.

### Direkt aus dem Quelltext

```bash
pip install -r requirements.txt
python3 taskmanager.py
```

## Selbst bauen

```bash
./build-appimage.sh
# Ergebnis: dist/Pulse-Taskmanager-x86_64.AppImage
```

Auf Debian/Ubuntu wird zusätzlich `libxcb-cursor0` benötigt, auf Arch/Fedora `xcb-util-cursor`.

GitHub Actions baut und testet das AppImage automatisch bei jedem Push (zu finden unter *Actions* → Lauf → *Artifacts*).

**Neues Release:** Versionsnummer in der Datei `VERSION` erhöhen (z. B. auf `1.0.1`) und auf `main` pushen – Tag `v1.0.1` und Release mit AppImage werden automatisch angelegt. Alternativ geht auch ein Tag:

```bash
git tag v1.0.1
git push origin v1.0.1
```

## Lizenz

[MIT](LICENSE)
