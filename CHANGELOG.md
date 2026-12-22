# Changelog

## [0.11.1] – 2026-12-22

### Fixed
- **Guests of a donor game had no controls after a session had ended once:** ending a session reset the connection to Steam from donor to window mode, so keyboard, mouse and controller weren't switched on for the next donor guests until the app was restarted.
- **Steam games that take longer than 5 seconds to start** (updates, shaders, cloud sync) were shown as ended and couldn't be stopped from the app. It now waits up to 90 seconds for them.
- The friends list was read only once after connecting; it is now refreshed every 30 seconds.
- *Now playing* stayed visible after a game started directly in Steam had ended.
- After an update or language change the app could fail to come back if the old instance took longer than a second to close.
- A damaged `config.json` no longer wipes the game list for good: a copy is kept as `config.json.damaged`. A single broken game entry no longer keeps the app from starting.
- Renaming a Steam game in the library was not saved.
- Proton 5.13, 6.3 and other versions with a minor number weren't recognised when chosen in Steam; another Proton version was used.
- Nothing happened when starting a game whose arguments contain a single quote (`-name don't`).
- Import: quoted Faugus arguments were broken, games found in both the native and the Flatpak version of a launcher were added twice, non-Steam shortcuts with `%command%` launch options got them as game arguments, and programs with "eac" in their name (e.g. *Peace*, *Beach*) were skipped.
- Emergency stop: leftover state of a crashed session can no longer hit an unrelated program.
- Sound output list: outputs with umlauts in their description showed up as "(null)".
- A few messages were always shown in German.

## [0.11.0] – 2026-12-03

### Added
- **Choose the sound output guests hear** (Settings → Library → *Sound for guests from*). Steam records the host's sound with a PulseAudio/PipeWire recording stream; with several sound cards or virtual outputs it can record the wrong one and guests hear nothing. While a game runs, RPT Anywhere moves Steam's recording to the monitor of the chosen output (`pactl move-source-output`); Steam's voice chat is left alone. *Automatic* keeps Steam's choice.

## [0.10.0] – 2026-12-03

### Fixed
- **Guests of a donor game had no controls:** their sessions come from the donor game's own Steamworks invite, which Steam IPC didn't see, so keyboard, mouse and controller were never switched on. Steam IPC now switches them on from Steam's *StartStreamSession* event as soon as a guest connects in donor mode.

### Added
- The IPC log shows Steam's Remote Play events (callback numbers) for troubleshooting.

## [0.9.9] – 2026-11-28

### Changed
- **Recommended setup for games outside Steam: one Proton donor.** Tested: with Brawlhalla (Proton) as donor and the launch option `--donor -- %command%`, a Windows game (Pool of Radiance) and a native Linux game (G-Diffuser) both reach guests. The donor list now shows *Only show Proton games* (on by default), the Setup page warns when a native Linux game is chosen as donor, and starting a Windows game without Steam's Proton chain shows a hint.

## [0.9.8] – 2026-11-28

### Changed
- **Windows games outside Steam run through Steam's own Proton launch chain** when the donor is a Proton game: the donor's launch option is now `"…/rpt-anywhere" --donor -- %command%` (instead of `# %command%`), so the agent gets Steam's complete command (runtime container, Proton, environment) and only swaps the donor's `.exe` for the game's, with the game's own prefix. Steam games through Proton (started by Steam itself) did reach guests, Proton games started by RPT Anywhere didn't – this starts them the same way. **Enter the new launch option once at the donor game** (Setup page).
- Donor list: *Only show native Linux games* is off by default (native donor for Linux games, Proton donor for Windows games).

## [0.9.7] – 2026-11-28

### Fixed
- **Windows games outside Steam stayed on "Please wait" for guests (donor mode):** a native Linux game inside a native donor game was streamed, the same setup with a Windows game through Proton wasn't. The difference was Steam's runtime container (`SteamLinuxRuntime_*/_v2-entry-point`): inside it Steam can't tie the picture to the donor game. Proton is now started directly, without the container. Settings → Proton → *Start Proton inside the Steam runtime container* switches back for games that need it.

## [0.9.6] – 2026-11-28

### Changed
- **Donor list shows all games of your library**, not only installed ones: games with Remote Play Together from Steam's app cache that your account owns (checked through Steam IPC, `BIsSubscribedApp`) are listed with *not installed*; picking one opens Steam's install dialog. *Only show installed games* switches back (off by default).

## [0.9.5] – 2026-11-28

### Added
- Donor list: **Only show native Linux games** (on by default). A game counts as native when it has a Linux build and no Proton version is forced for it in Steam (Properties → Compatibility). Each entry shows *Linux* or *Proton*. With a Proton game as donor, guests often got no picture.

## [0.9.4] – 2026-11-28

### Fixed
- **Repository restored.** A commit had replaced the app with a web prototype and removed the README, changelog and sources; the Python app, READMEs (English/German), screenshots and release workflow are back. Contains the changes of 0.9.2 and 0.9.3 unchanged; this release exists so the built-in updater sees a version above the 0.9.3 build that was only shipped as a file.

## [0.9.3] – 2026-11-28

### Fixed
- **Hybrid Donor mode stuck on "Please wait" / guest never joining the room:** While a donor game is running with `libsteam_api.so`, invites, guest links, Remote Play Together UI, and guest sessions now route through the donor agent's official in-game `ISteamRemotePlay` API (matching v0.4.x) instead of Steam IPC creating a separate external group that conflicts with the donor session. Regular Steam games continue to use Steam IPC directly.
- **"Import games → From a folder …" did nothing under Wayland/Qt6:** Opening `QFileDialog` synchronously inside a `QMenu` action slot while the menu popup still holds the Wayland grab caused the file portal to fail silently. The dialog is now opened on the next event-loop tick after the menu closes, and `import_folder()` also detects Kisel root folders (`prefixes/`), standalone `.AppImage` files, and non-`+x` Linux ELF binaries, showing a clear message when no games are found.
- **Proton Wayland hint:** Unset `PROTON_ENABLE_WAYLAND` instead of setting `"0"` (some Proton forks treat any non-empty value as truthy) and set `STEAM_COMPAT_APP_ID` to the donor AppID.

## [0.9.2] – 2026-11-28

### Fixed
- **Donor mode stuck on "Please wait" or PipeWire error for Faugus & Kisel games:** Faugus Launcher (`faugus-launcher --game`) and Kisel (`kisel -p`) wrappers invoke `umu-run` in a separate container that overwrites `SteamAppId` and strips Steam's overlay (`LD_PRELOAD`), so no frames ever reached the donor game. Faugus, Kisel, and folder-imported prefix games now launch directly through Steam's Proton with their real `.exe`, prefix, Proton version, and environment variables. Existing 0.9.0/0.9.1 wrapper entries are automatically upgraded on start and before launch.
- **Wayland X11 hints in Donor agent:** `agent.py` now forces XWayland (`PROTON_ENABLE_WAYLAND=0`, `SDL_VIDEODRIVER=x11`, `GDK_BACKEND=x11`, `QT_QPA_PLATFORM=xcb`) so games running inside a donor don't open native Wayland windows that trigger Steam's PipeWire fallback.
- **Mounted drives in Steam Linux Runtime (`STEAM_COMPAT_MOUNTS`):** Games and Wine/Proton prefixes located outside `$HOME` (e.g. `/mnt/Spiele`, `/mnt/Videos/Kisel/prefixes`, `/media`, `/run/media`) are now automatically exposed to Steam's `pressure-vessel` container via `STEAM_COMPAT_MOUNTS`.
- **Recomp Launcher custom drive scan:** Fixed the directory walk budget so a large `$HOME` no longer exhausts the counter before `/mnt`, `/media`, and `/run/media/<user>/*` are scanned. Also added support for `elripalda/RecompLauncher` (`library.json` with `library_dir` / `extra_libraries`) alongside `GithubLauncher` (`settings.json` with `AppsPath`).
- **Kisel custom prefixes:** Supports `pfx/drive_c` Proton prefixes in addition to `drive_c`, strips `file://` URLs in `kisel.conf`, and lowers the `.exe` size threshold to 50 KB so smaller games aren't skipped.
- **Hybrid Donor session end:** Clicking *End session* now stops both the Steam IPC group and the donor game cleanly.

### Added
- **Wayland `-pipewire` status & one-click restart** on the Setup page for cases where Steam under Wayland still asks for `-pipewire`.

## [0.9.1] – 2026-11-28

### Fixed
- **Donor mode threw guests out with a PipeWire message:** Steam's *desktop streaming* switch was still on from an earlier screen share, so Steam tried to capture the whole desktop even for a real Steam game. It is now switched off for Steam games and donor games, and when Steam IPC starts while nothing is streamed.
- `unknown command: nonsteam` when choosing *Through a donor game* in the settings.
- Kisel: games in Kisel's prefixes are found too, also when the prefix folder was moved in Kisel's settings (`prefixesDir`) – not only games with a Kisel desktop shortcut.
- Recomp Launcher: found anywhere in your home or on mounted drives (`/mnt`, `/media`, `/run/media`) and through its Steam shortcuts; its own apps folder setting is used. AppImages are made executable when started.

### Added
- *Import games → From a folder …*: a Recomp/GitHub Launcher folder, its apps folder, a Kisel prefix folder, a single Wine prefix or a folder with one game per subfolder.

## [0.9.0] – 2026-11-28

### Added
- **More imports:** Faugus Launcher (`games.json`, started with `faugus-launcher --game <id>` like its Steam shortcuts), Kisel (its `*.kisel.desktop` shortcuts), Xodus Nexus (installed games from `launcher-state.json`, started through its `launch-game` helper) and Recomp Launcher / GitHub Launcher (installed recomps, started directly). *From all launchers found* imports everything at once.
- **Games outside Steam through a donor game, while Steam games stay on Steam IPC** (Settings → *Stream games outside Steam as* → *Through a donor game*). The game then runs inside a real Steam game with Remote Play Together, like the old way where guests got a picture. The donor setup shows on the Setup page in this mode.

### Fixed
- *Non-Steam games from Steam* in the import menu did nothing; the import button showed two arrows.

## [0.8.0] – 2026-11-28

### Added
- **Import from Heroic and Lutris** (library → *Import games ▾*). Takes over start file, arguments, working folder, Wine/Proton version, prefix and environment variables, so the games start as they do there:
  - Heroic (native and Flatpak): GOG (start file from `goggame-*.info`), Epic (legendary), Amazon (nile) and games added by hand; per-game settings from `GamesConfig`, cover art from Heroic's library.
  - Lutris (native and Flatpak): Wine and Linux games from `pga.db` and the game's YAML; Lutris' own Wine builds and Proton builds (umu) are used, cover art from Lutris.
  - Importing again updates already imported games instead of adding them twice.
- Proton and Wine builds outside Steam (e.g. Heroic's GE-Proton, Lutris' Wine) can be used per game.
- A plain Wine prefix used with Proton gets a `pfx` link to itself, like umu-launcher does.

## [0.7.3] – 2026-11-28

### Fixed
- Programs that insist on Wayland (e.g. Electron apps started with `--ozone-platform=wayland`) exited right away with 0.7.2, because `WAYLAND_DISPLAY` was removed. It stays now; only the toolkit hints for XWayland are set. For such programs add `--ozone-platform=x11` to the arguments in the edit dialog.

## [0.7.2] – 2026-11-28

### Changed
- Games outside Steam are pushed onto XWayland under a Wayland session (`SDL_VIDEODRIVER=x11`, `QT_QPA_PLATFORM=xcb`, `GDK_BACKEND=x11`, `ELECTRON_OZONE_PLATFORM_HINT=x11`, …). Steam's Remote Play captures a game window through X11; a native Wayland window (e.g. Electron/Qt/SDL apps) can't be captured, so the guest got no picture. A game's own environment settings in the edit dialog take precedence; the game log shows what was changed.

## [0.7.1] – 2026-11-28

### Changed
- **Games outside Steam are streamed from their own window**, like Steam games: the Remote Play Together group and invites use the temporary shortcut's own AppID, and Steam's desktop streaming stays off. Before, the app switched on desktop streaming like Remote Play Whatever – under Wayland that only works through PipeWire and delivered about one frame every ten seconds without sound.
- Settings → Library: *Stream games outside Steam as* – game window (default) or whole desktop (old behaviour).

## [0.7.0] – 2026-11-28

### Removed
- **Share my screen.** Under Wayland Steam can only capture the whole desktop through PipeWire (`-pipewire`), and in practice that delivered about one frame every ten seconds and no sound. Games started from the library are not affected – Steam captures their window directly. A screen share still running from an older version is stopped and its temporary shortcut removed.

## [0.6.3] – 2026-11-28

### Added
- **Share my screen** checks for Wayland: there Steam can only capture the whole screen through PipeWire, which it only uses when started with `-pipewire`. Without it the guest gets no picture ("capture failed"); the app now explains how to fix it before sharing.
- The log shows whether Steam's desktop streaming is switched on for screen sharing and non-Steam games.

## [0.6.2] – 2026-11-28

### Fixed
- Steam IPC crashed (code 11) as soon as a guest connected: the name of a Remote Play session was read from the wrong slot of `ISteamRemotePlay` (`GetSessionSteamID` instead of `GetSessionClientName`). As a result the guest's stream failed and the app showed "Host active" with "?" and no players.
- After a restart of the Steam IPC helper, a running game or screen share started through a temporary shortcut is picked up again (name, screen-share state, removing the shortcut afterwards).
- Screen sharing switches Steam to desktop streaming as soon as Steam runs the placeholder, not only when the first invite is sent.

### Added
- A crash inside Steam's code now leaves a Python traceback in the log.

## [0.6.1] – 2026-11-28

### Fixed
- Steam IPC failed with "engine slot 56 does not point into steamclient.so" / "Steam's Remote Play manager was not found" on real Steam clients: the interface objects live on the heap, and the safety check only allowed reading inside steamclient.so's file mappings. Object pointers are now checked against all readable mappings of the process; vtables and methods still have to be inside steamclient.so.
- The test double of steamclient.so now allocates its interfaces on the heap like Steam does, so this case is covered.

## [0.6.0] – 2026-11-28

### Changed
- **Direct Steam IPC instead of Remote Play Whatever and the permanent shortcut.** RPT Anywhere now talks to the running Steam client itself – a Python port of [Remote Play Whatever](https://github.com/Casual-Gamer8001/RemotePlayWhatever)'s Steam connection (MIT): it loads Steam's `steamclient.so`, gets `IClientEngine` → `IClientRemoteClientManager` and finds the methods **by name** (`BCreateRemotePlayGroup`, `BCreateRemotePlayInviteAndSession`, `SetPerUser{Keyboard,Mouse,Controller}InputEnabled`, `DisbandRemotePlayTogetherGroup`, …). Nothing is downloaded any more.
- **Games outside Steam and screen sharing use a temporary shortcut** (`IClientShortcuts::AddTemporaryShortcut`), like RPW: Steam starts `rpt-anywhere --play …`, which replaces itself with the game in the same process (Steam's overlay and environment stay). The shortcut is removed when the game ends. The permanent "RPT Anywhere" shortcut of 0.5.0 is removed automatically.
- The Setup page is now **Steam IPC**: steamclient.so in use, signed-in account, number of Remote Play functions found, **Reconnect** button and an **IPC log** of every call to Steam.

### Added
- **Built-in updater:** checks GitHub for a new release at start (can be switched off) or on request (Settings → *Updates*), verifies the SHA-256 checksum, runs the release's `install.sh` and restarts the app. A button in the sidebar shows when an update is available.
- `rpt-anywhere --probe`: Steam IPC diagnostics as JSON.

### Removed
- Download and update of the Remote Play Whatever AppImage, and creating the permanent Steam shortcut.

## [0.5.0] – 2026-11-28

### Added
- **No donor game any more.** Works like [Remote Play Whatever](https://github.com/Casual-Gamer8001/RemotePlayWhatever) (RPW, MIT), which RPT Anywhere now drives in its window-less `--serve` mode:
  - **Steam games** are started by Steam itself (DRM, launch options and mods work as usual). RPW opens the Remote Play Together session, invites and guest links **for the game's own AppID** – games with Steam DRM (e.g. Dave the Diver) or their own Steam sign-in (e.g. Nivalis Nights) work now.
  - **Games outside Steam** run as a non-Steam game, like RPW's *Play a program that isn't in Steam*: Steam starts RPT Anywhere's own shortcut "RPT Anywhere", which starts the game (switching games keeps guests connected).
  - **Share my screen**, like RPW's: Steam runs the shortcut without a game and shares the whole screen – for games from other launchers.
- Setup page: download/update/pick the RPW AppImage (part A); create the Steam shortcut with one click (part B) – Steam is closed briefly, the entry is appended to `shortcuts.vdf`, your other shortcuts stay byte for byte, a backup is written first.
- Players panel: per-guest switches for keyboard, mouse and controller, and a button to remove a guest.
- Friends list from RPW, with avatars from Steam's local avatar cache.
- Stopping a game Steam started ends its whole process tree (Steam's `reaper` for that AppID).

### Changed
- The donor game is only used when Remote Play Whatever is switched off in the settings (old way); its setup is hidden otherwise.
- README: RPW uses Steam's internal, undocumented functions; the claim "only official interfaces" was removed. Log source "Donor placeholder" is now "Agent (started by Steam)".

## [0.4.11] – 2026-11-24

### Added
- `--diagnose` shows whether the Steam client runs the stable or a beta branch. New Steam data formats (sharded appinfo, `appid_…` placeholder names) usually appear in the beta first; the app supports both.

### Changed
- Releases are published automatically: every push to `main` releases the version in `rpt_anywhere/__init__.py` as soon as it has no release yet (archive, checksum and screenshots attached).

## [0.4.10] – 2026-11-20

### Fixed
- Games showed up as `appid_1234567` in the library. Newer Steam clients write such placeholders into their app manifests; the app now uses the real name from Steam's app info and remembers names, so they stay correct even when Steam's data is incomplete.
- appinfo v42 shards whose index ends with a few padding bytes (e.g. 26 apps, 2082 bytes) are read instead of being reported as unreadable.

### Added
- Warning when a game signs in to Steam with its own AppID instead of the donor's (Steam then shows that game in your friends list). Such games cannot be streamed through a donor – guests only see “Please wait”.

## [0.4.9] – 2026-11-20

### Fixed
- `WINEDLLOVERRIDES` from the game's Steam launch options (e.g. `winhttp=n,b` for BepInEx) and from the edit dialog's environment field are now combined instead of one replacing the other.

## [0.4.8] – 2026-11-20

### Added
- `rpt-anywhere --guest-link APPID` (optionally `--invite STEAMID`): creates a Remote Play Together guest link or invite for a game that Steam itself has started, using that game's AppID (like RemotePlayWhatever). For games that register with Steam under their own, hard-coded AppID and therefore show guests only “Please wait” when started through a donor.

## [0.4.7] – 2026-11-20

### Added
- Steam games now start with their own **Steam launch options**, just like in Steam: variables before `%command%` (e.g. `WINEDLLOVERRIDES` for mods/OptiScaler), wrapper programs (e.g. `gamemoderun`, `mangohud`, `gamescope`) and arguments after it. Can be switched off per game in the edit dialog, which also shows the current options. The game's own environment field takes precedence.

## [0.4.6] – 2026-11-20

### Fixed
- Some Proton games (e.g. Nivalis Nights) showed guests only “Please wait” and no sound. Proton started its controller helper Xalia, which puts an invisible window over the game – Steam streamed that window instead of the game. Proton launches now set `PROTON_USE_XALIA=0` (can be overridden per game in the environment field).

## [0.4.5] – 2026-11-20

### Added
- The donor log lists the game's processes (PID, name, program) 20 s after the start and whenever a guest connects. This shows which process Steam may be streaming when a guest only sees “Please wait”.
- `--diagnose` shows Steam's launch parameters and whether PipeWire desktop capture (`-pipewire`) is enabled.

## [0.4.4] – 2026-11-20

### Added
- Windows games protected by Steam's DRM (SteamStub) are detected before launch. Instead of Steam's cryptic “Application load error V:0000065432”, the app explains that such games only start when Steam launches them directly and cannot run through a donor.

## [0.4.3] – 2026-11-20

### Fixed
- Windows games via Proton builds that need **Steam Linux Runtime 4.0** (AppID 4183110, e.g. Proton-CachyOS “slr” builds) were started without that runtime. Guests then only saw “Please wait” instead of the game. The runtime is now located via its app manifest in every Steam library, so new runtimes are found without a hard-coded name.

### Added
- `--diagnose` lists the Steam Linux Runtime each Proton version needs and whether it was found.

## [0.4.2] – 2026-11-20

### Fixed
- Logs tab: the source selector, the auto-scroll checkbox and the buttons no longer overlap in narrow windows. Buttons moved next to the heading, auto-scroll into the footer.
- No more false “Donor connected without agent (fallback mode)” warning while the agent is still loading the Steam API. The placeholder now marks fallback mode explicitly.

### Added
- Warning when a guest link is created before a game is running – the guest would only see “Please wait”.
- The donor log now records when guests connect/disconnect (and whether a game was running), and whether Steam's overlay hooks (LD_PRELOAD, Vulkan layer, SteamGameId) reach the started game.
- Warning when a Proton version needs the Steam Linux Runtime but it was not found.

## [0.4.1] – 2026-11-20

### Fixed
- **Guest links from the app now arrive.** Steam callbacks are received through the classic `SteamAPI_RegisterCallback` mechanism, which works with every Steamworks SDK version. Before, the agent relied on "manual dispatch", which silently failed with some `libsteam_api.so` builds, so Steam created the link but the app never saw it.
- **Inviting a friend from the app works.** 64-bit Steam IDs overflowed a 32-bit Qt signal when the invite button was clicked.
- **Proton games are no longer cut off from Steam.** The leftover cleanup could terminate Proton's `steam.exe` bridge ~15 s after the start because the actual game runs in its own process group. Games are now tracked through all descendants of the agent (which acts as a child subreaper like Steam's own `reaper`); the launched process is never killed automatically while it is alive. Guests that were stuck at "Please wait" were affected by this.
- *Stop game* now also ends game processes that run in their own process group or session.

### Improved
- The agent picks the best available `libsteam_api.so` (newest Remote Play interface, libraries shipped with games preferred over `node_modules` copies) instead of keeping a previously saved one.
- The *Steam overlay* button opens Steam's own Remote Play Together window (`ShowRemotePlayTogetherUI`). If no guest link arrives within 15 s, that window opens automatically so the link can be created there.
- More diagnostics in the donor placeholder log: Remote Play interface version, callback mode, received callbacks, appinfo header values of unreadable files.

## [0.4.0] – 2026-11-20

First public release.

### Highlights
- Steam **Remote Play Together for any game** on Linux via a donor game: Steam library titles, Windows games via Proton/GE-Proton or Wine, native Linux programs, emulators and arbitrary commands.
- **Donor agent** inside Steam's process (Python standard library only, also runs inside Steam's runtime/Proton container): games start as real children of Steam with Steam's overlay, AppID and Steam Input environment.
- **Invites from the app** through the official Steamworks API: friends list with avatars and status, guest links (copied to the clipboard), list of connected players.
- **Switch games without ending the session** – friends stay connected.
- **Guided setup** that shows which installed games support Remote Play Together and sets the donor's launch option by changing exactly one line of `localconfig.vdf` (verified before saving, with backup).
- Reads Steam's app cache in all current formats, including the **split `appcache/appinfo/appinfo_XX.vdf` (v42)** introduced by newer Steam clients; case-insensitive executable resolution and a fallback search of the game folder.
- **English and German interface** (English default, switchable in the settings; command line follows the same setting).
- **Live logs** tab, **emergency stop** (`--reset`), **diagnostics** (`--diagnose`) and `--repair-steam-config` for configurations touched by earlier test builds.

### Notes
- Earlier versions (0.1–0.3.5) were internal test builds. If you used one of them and clicked *Set automatically*, run `rpt-anywhere --diagnose`; if it reports `damaged=True`, quit Steam and run `rpt-anywhere --repair-steam-config`.

### Install
Download `rpt-anywhere-0.4.0.tar.gz`, unpack it and run `./install.sh`. See the [README](https://github.com/Schnubbirunkel/rpt-anywhere#readme) for setup.
