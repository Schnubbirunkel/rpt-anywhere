<div align="center">

<img src="rpt_anywhere/assets/icon.svg" width="96" alt="RPT-Anywhere-Symbol">

# RPT Anywhere

**Steam Remote Play Together für _jedes_ Spiel unter Linux**

Steam-Spiele ohne Remote-Play-Together-Unterstützung – auch mit Kopierschutz, Mods oder eigener Steam-Anmeldung –, dazu Windows-Spiele von GOG/Epic/itch.io über Proton, native Linux-Spiele, Emulatoren oder beliebige Befehle: Streame sie mit Steams Remote Play Together an deine Freunde, lade sie mit einem Klick ein oder schick einen Gast-Link.

[![Release](https://img.shields.io/github/v/release/Schnubbirunkel/rpt-anywhere)](https://github.com/Schnubbirunkel/rpt-anywhere/releases/latest)
[![Lizenz: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
![Plattform: Linux](https://img.shields.io/badge/platform-Linux-orange)

[English](README.md) · **Deutsch**

![Bibliothek mit laufender Session, verbundenem Mitspieler und Gast-Link](docs/screenshots/01-library-de.png)

</div>

## Funktionen

- **Jedes Steam-Spiel** – Steam startet das Spiel selbst (Kopierschutz, Mods und Startoptionen funktionieren); RPT Anywhere eröffnet über Steams eigene interne Funktionen die Remote-Play-Together-Session dafür, auch wenn das Spiel es offiziell nicht unterstützt
- **Spiele außerhalb von Steam** – Windows-Spiele über Proton (auch GE-Proton), Wine, native Linux-Programme, AppImages, Emulatoren oder beliebige Shell-Befehle; Steam startet sie als **temporäre** Nicht-Steam-Verknüpfung, die danach wieder verschwindet – ohne Donor-Spiel, ohne Eintrag in Steam
- **Einladen mit einem Klick** – Freundesliste mit Online-Status, Gast-Links für Leute ohne Steam-Account (landen automatisch in der Zwischenablage), verbundene Mitspieler mit Schaltern für Tastatur/Maus/Controller pro Gast und Entfernen-Knopf
- **Nichts herunterzuladen** – die Verbindung zu Steam (Steam IPC) ist eingebaut; kein Zusatzprogramm, keine feste Verknüpfung
- **Eingebauter Updater** – findet neue Releases auf GitHub, prüft die Prüfsumme und installiert sie mit einem Klick
- **Schöne Bibliothek** – Cover, Favoriten, Suche und Filter, Spiele per Drag & Drop hinzufügen, **Import aus Heroic, Lutris, Faugus, Kisel, Xodus Nexus und Recomp Launcher** und deiner Nicht-Steam-Verknüpfungen aus Steam
- **Live-Logs** in der App, ein **IPC-Log** aller Aufrufe an Steam, ein **Notaus** und ein **Diagnose**-Befehl für die Fehlersuche
- Oberfläche auf **Englisch und Deutsch** (in den Einstellungen umschaltbar, weitere Sprachen willkommen)

## So funktioniert's

Steam bietet Remote Play Together nur für Spiele an, die es selbst gestartet hat und die es unterstützen. RPT Anywhere spricht **direkt mit dem laufenden Steam-Client** – genauso wie [Remote Play Whatever](https://github.com/Casual-Gamer8001/RemotePlayWhatever) (RPW, MIT), nach Python portiert:

1. Ein kleiner Hilfsprozess lädt Steams eigene `steamclient.so`, verbindet sich mit dem laufenden Client (`CreateSteamPipe`, `ConnectToGlobalUser`) und holt sich die interne Schnittstelle `IClientEngine` → **`IClientRemoteClientManager`**.
2. Deren Methoden findet er **über ihre Namen**: Jede Methode lädt ihren eigenen Namen als Text, also liest der Helfer die vtable und vergleicht die Namen – Steam-Updates, die Methoden verschieben, machen nichts kaputt.
3. Er ruft `BCreateRemotePlayGroup`, `BCreateRemotePlayInviteAndSession` (Einladungen und Gast-Links), `SetPerUser{Keyboard,Mouse,Controller}InputEnabled` und `DisbandRemotePlayTogetherGroup` / `StopStreamingSession` auf – für das laufende Spiel, unter seiner **eigenen AppID**.
4. **Spiele außerhalb von Steam** nutzen `IClientShortcuts::AddTemporaryShortcut`: Steam startet `rpt-anywhere --play …` als temporäres Nicht-Steam-Spiel, das sich durch dein Spiel ersetzt (gleicher Prozess, Steams Overlay bleibt). Gruppe und Einladungen laufen über die AppID der Verknüpfung, Steam überträgt also das Spielfenster und nicht den Desktop (in den Einstellungen umschaltbar). Nach Spielende wird die Verknüpfung wieder entfernt.

```
 Steam-Spiel:       RPT Anywhere ──steam://rungameid/<AppID>──▶ Steam ──▶ Spiel (eigene AppID)
 Anderes Spiel:     RPT Anywhere ──AddTemporaryShortcut──▶ Steam ──▶ rpt-anywhere --play ──exec──▶ dein Spiel
                    RPT Anywhere ──steamclient.so (IPC)──▶ IClientRemoteClientManager: Gruppe, Einladungen, Gast-Links, Eingaben
```

## Installation

**Voraussetzungen:** Linux, der Steam-Client (am besten das Paket deiner Distribution), Python 3.9+. PySide6 wird automatisch installiert, falls dein System es nicht mitbringt.

1. `rpt-anywhere-<version>.tar.gz` vom [neuesten Release](https://github.com/Schnubbirunkel/rpt-anywhere/releases/latest) herunterladen.
2. Entpacken und den Installer starten:
   ```sh
   tar xzf rpt-anywhere-*.tar.gz
   cd rpt-anywhere-*/
   ./install.sh
   ```

Installiert wird nach `~/.local/share/rpt-anywhere/app`, mit dem Befehl `rpt-anywhere` in `~/.local/bin` und einem Eintrag im Anwendungsmenü. Root-Rechte sind nicht nötig. **Updates** kommen über die App selbst (Einstellungen → *Updates*, Suche beim Start); `uninstall.sh` entfernt alles wieder.

Aus dem Quellcode: `git clone https://github.com/Schnubbirunkel/rpt-anywhere && cd rpt-anywhere && ./install.sh` (oder direkt `./bin/rpt-anywhere` starten).

## Einrichtung

Nichts einzurichten: Steam starten (angemeldet), dann RPT Anywhere. Die Seite **Einrichtung** zeigt den Status von Steam IPC – welche `steamclient.so` benutzt wird, wer angemeldet ist, wie viele Remote-Play-Funktionen gefunden wurden – und ein **IPC-Log** aller Aufrufe. **Neu verbinden** baut die Verbindung neu auf, z. B. nach einem Neustart von Steam.

Hast du Version 0.5.0 benutzt, wird deren feste Verknüpfung „RPT Anywhere“ automatisch aus Steam entfernt.

![Einrichtung](docs/screenshots/02-setup-de.png)

## Benutzung

- **Klick auf ein Steam-Spiel:** Steam startet es; sobald es läuft, kannst du einladen. Die Session gehört zu diesem Spiel, Steam zeigt es deinen Freunden also wie gewohnt an.
- **Klick auf ein anderes Spiel:** Steam startet es als temporäres Nicht-Steam-Spiel; sobald es läuft, kannst du einladen. Nach Spielende verschwindet die Verknüpfung wieder.
- **Einladen** im rechten Bereich: Freunde direkt einladen oder einen **Gast-Link erstellen**. Verbundene Mitspieler stehen unter *Mitspieler*; du kannst pro Gast Tastatur, Maus und Controller freigeben oder einen Gast entfernen.
- **Spiele importieren:** **Spiele importieren** → *Aus allen gefundenen Launchern* oder einzeln aus *Heroic* (GOG, Epic, Amazon, von Hand hinzugefügte), *Lutris* (Wine- und Linux-Spiele), *Faugus Launcher*, *Kisel* (dessen Desktop-Verknüpfungen), *Xodus Nexus* (Xbox/Game Pass), *Recomp Launcher* (GitHub/N64 Recomp Launcher), *Aus einem Ordner …* (z. B. ein verschobener Recomp-Apps-Ordner oder Kisel-Prefix-Ordner) oder *Nicht-Steam-Spiele aus Steam*. Verschobene Ordner werden gefunden: Kisels Prefix-Ordner aus dessen Einstellungen, der Recomp Launcher irgendwo im Home-Ordner oder auf eingehängten Laufwerken, samt seiner eigenen Einstellung für den Apps-Ordner. Bei Heroic und Lutris übernimmt RPT Anywhere Startdatei, Argumente, Wine-/Proton-Version, Prefix und Umgebungsvariablen; Faugus-, Kisel- und Xodus-Nexus-Spiele startet es über den Launcher selbst (wie deren eigene Steam-Verknüpfungen), damit alle ihre Einstellungen gelten. Erneutes Importieren aktualisiert bereits importierte Spiele.
- **Spiele von Hand hinzufügen:** **＋ Spiel hinzufügen** oder Datei ins Fenster ziehen. Startarten: *Linux nativ*, *Proton* (eigener Prefix pro Spiel, Steam Linux Runtime wie bei Steam selbst), *Wine*, *Befehl / Skript*. Installierte Steam-Spiele erscheinen automatisch.
- **Rechtsklick auf ein Spiel:** bearbeiten, Favorit, Ordner öffnen, Log anzeigen, ausblenden.
- Schaltest du Steam IPC in den Einstellungen aus, läuft alles wie in früheren Versionen über ein Donor-Spiel.

### Kommandozeile

```
rpt-anywhere --run "Name oder ID"    # Spiel starten (Steam-Spiele direkt, andere als temporäre Verknüpfung)
rpt-anywhere --run 413150            # Steam-Spiel per AppID
rpt-anywhere --list                  # eigene Spiele auflisten
rpt-anywhere --diagnose              # Steam-Erkennung prüfen: Bibliotheken, Startdateien, Proton
rpt-anywhere --reset                 # Notaus: Session, Agent und letztes Spiel beenden
rpt-anywhere --probe                 # Diagnose von Steam IPC als JSON (steamclient.so, Anmeldung, gefundene Funktionen)
rpt-anywhere --repair-steam-config   # localconfig.vdf aus der ersten Sicherung von RPT Anywhere wiederherstellen
rpt-anywhere --guest-link APPID      # Gast-Link über die öffentliche API für ein von Steam gestartetes Spiel (nur Spiele mit RPT)
```

Die Ausgabe der Kommandozeile folgt der in der App eingestellten Sprache; mit `RPTA_LANG=de` lässt sie sich auch direkt wählen.

## Fehlersuche

- **„Steam IPC findet Steams Remote-Play-Funktionen nicht“ / Einladungen scheitern nach einem Steam-Update:** Steam hat Funktionen umbenannt oder entfernt. Nach einem Update von RPT Anywhere schauen (Einstellungen → *Updates*). Ziel ist der **stabile** Steam-Client; mit dem Steam-Beta kann es zuerst kaputtgehen. `rpt-anywhere --diagnose` zeigt, welchen Zweig du nutzt.
- **Einrichtung zeigt „Steam läuft nicht“ / „nicht angemeldet“:** Steam starten und anmelden, dann **Neu verbinden**. Bei einem eigenen Speicherort `RPTA_STEAMCLIENT=/pfad/zu/steamclient.so` setzen.
- **Gäste hören keinen Ton:** unter Einstellungen → *Ton für Gäste von* die Ausgabe wählen, auf der deine Spiele laufen – RPT Anywhere hängt Steams Aufnahme dann daran. Sind auch Steam-Spiele stumm, kann ein alter Audio-Zustand schuld sein: `~/.config/pulse` und `~/.local/state/wireplumber` löschen und neu anmelden hat anderen geholfen.
- **Gast sieht „Bitte warten“ oder „Host ist beschäftigt“:** Steam zeigt Gästen das Spiel nur, solange es bei dir im Vordergrund ist, und pausiert ihre Eingaben, während das Steam-Overlay offen ist. Spiel anklicken bzw. Overlay mit Shift+Tab schließen.
- **Nach dem Klick auf ein Nicht-Steam-Spiel passiert nichts:** Im *IPC-Log* auf der Einrichtungsseite steht, ob die temporäre Verknüpfung angelegt wurde; der Reiter *Logs* zeigt die Ausgabe des Spiels.
- **Steam zeigt ein Spiel weiter als laufend an:** Ein Prozess der letzten Session lebt noch. Notaus (Einstellungen oder Reiter Logs) oder `rpt-anywhere --reset`.
- **Startdatei nicht gefunden:** `rpt-anywhere --diagnose` zeigt, welche Datei für jedes Spiel erkannt wurde. Im Bearbeiten-Dialog kannst du die Datei immer selbst angeben.
- **Die Maus des Gasts reagiert träge:** Eingaben überträgt Steam selbst; die Stream-Statistik zeigt meist die Netzwerk-Latenz als Ursache. Am meisten helfen eine Kabelverbindung oder ein Gamepad für den Gast.

## Grenzen

- Das Spiel braucht **lokalen Mehrspielermodus** – Gäste kommen als (virtuelle) Controller bzw. Maus/Tastatur an, genau wie bei normalem Remote Play Together.
- **Steam IPC nutzt Steams interne, undokumentierte Funktionen.** Die Suche über Namen übersteht die meisten Steam-Updates, eine größere Änderung kann es aber kaputt machen, bis RPT Anywhere aktualisiert ist.
- **Flatpak-Steam** läuft in einer Sandbox; die Verbindung klappt am zuverlässigsten mit dem nativen Steam-Paket deiner Distribution.
- **Kein Bildschirm teilen:** Den ganzen Desktop zu teilen (wie bei Remote Play Whatever) wurde entfernt – unter Linux/Wayland nimmt Steam ihn nur über PipeWire auf, und das ergab etwa ein Bild alle paar Sekunden und keinen Ton.
- **Spiele außerhalb von Steam brauchen ein Donor-Spiel** (Einstellungen → *Spiele außerhalb von Steam übertragen als* → *Über ein Donor-Spiel*): ein Spiel aus deiner Steam-Bibliothek mit Remote Play Together, das Steam **über Proton** startet (z. B. Brawlhalla), mit der Startoption `"…/rpt-anywhere" --donor -- %command%` von der Einrichtungsseite. RPT Anywhere startet Windows-Spiele dann über genau Steams eigene Proton-Startkette dieses Donors, nur mit der `.exe` und dem Prefix deines Spiels – sonst sehen Gäste nur „Bitte warten“. Native Linux-Spiele laufen mit demselben Donor. Manche Spiele werden trotzdem nicht übertragen – Spiele, die direkt über Vulkan zeichnen (z. B. mit Bevy/wgpu gebaut), und Electron-Programme.
- **Anti-Cheat und DRM-Launcher** (EA App, Ubisoft Connect) können Eingaben der Gäste oder den Start außerhalb ihres Launchers weiterhin verweigern.

## Weitere Sprache hinzufügen

1. `rpt_anywhere/locale/en.json` z. B. nach `fr.json` kopieren und die Werte übersetzen (die Schlüssel sind die deutschen Ausgangstexte; `{Platzhalter}` und `%s` unverändert lassen).
2. Die Sprache in `LANGUAGES` in `rpt_anywhere/i18n.py` eintragen.
3. `python3 tools/i18n_check.py` ausführen – meldet fehlende Texte und kaputte Platzhalter.

## Danke

Die Steam-IPC-Anbindung ist eine Python-Portierung von [Remote Play Whatever](https://github.com/Casual-Gamer8001/RemotePlayWhatever) von Casual-Gamer8001 (Fork von [m4dEngis RemotePlayWhatever](https://github.com/m4dEngi/RemotePlayWhatever), MIT-Lizenz) – Aufbau der Schnittstellen, die Methodensuche über Namen und die Session-Logik stammen daher. Der Agent des alten Donor-Wegs ist inspiriert von [RemotePlayDetached](https://github.com/smaTc/RemotePlayDetached) und [cooplauncher](https://github.com/MBaliver/cooplauncher). Die Formatbeschreibung von [SteamAppInfo](https://github.com/ValveResourceFormat/SteamAppInfo) war sehr hilfreich.

## Lizenz

[GPL-3.0](LICENSE). RPT Anywhere steht in keiner Verbindung zu Valve. Steam und Remote Play Together sind Marken der Valve Corporation.
