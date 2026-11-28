# RPT Anywhere (Steam IPC Edition)

**Steam Remote Play Together for any game via direct Steam IPC (`steamclient.so` → `IClientRemoteClientManager`) — no donor game required.**

## Architecture

Instead of borrowing a donor game and rewriting `localconfig.vdf` launch options, RPT Anywhere attaches directly to the running Steam client via `steamclient.so` (Linux: `~/.steam/sdk64/steamclient.so` or `~/.local/share/Steam/linux64/steamclient.so`) / `steamclient64.dll` (Windows) and resolves `IClientEngine` → `IClientRemoteClientManager` methods dynamically by name:

- **`BCreateRemotePlayGroup(AppID)`** — creates a Remote Play Together group directly for the running game's real AppID (works for any Steam game such as *Dave the Diver* as well as non-Steam shortcuts/emulators).
- **`BCreateRemotePlayInviteAndSession`** — allocates a guest slot and generates a copyable Remote Play Together guest link or friend invite.
- **`SetPerUser{Keyboard,Mouse,Controller}InputEnabled`** — controls Keyboard, Mouse, and Controller input permissions individually per connected player.
- **`DisbandRemotePlayTogetherGroup`** — cleanly disbands the active Remote Play Together group on stop or exit.

## Running Locally

```bash
npm install
npm run dev
```

The dev server runs on `http://0.0.0.0:3000`.

## Web Sandbox Notes

In the browser preview, `dlopen(steamclient.so)` and `IClientRemoteClientManager` IPC calls are simulated locally with full IPC call logging, live per-user input toggles, and `localStorage` persistence.

## License

[GPL-3.0](LICENSE)
