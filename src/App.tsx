import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ConfirmModal, ToastBar } from './components/ConfirmModal';
import { GameModal, guessRunnerFromPath } from './components/GameModal';
import { LibraryPage, type LibraryEntry } from './components/LibraryPage';
import { LogsPage, type LogSource } from './components/LogsPage';
import { SessionPanel } from './components/SessionPanel';
import { SettingsPage } from './components/SettingsPage';
import { Sidebar } from './components/Sidebar';
import { SteamIpcPage } from './components/SteamIpcPage';
import {
  DEFAULT_CONFIG,
  IMPORTABLE_SHORTCUTS,
  INITIAL_FRIENDS,
  INITIAL_STEAM_APPS,
  PROTON_TOOLS,
} from './data/seed';
import { APP_VERSION, createTranslator } from './i18n';
import {
  DEFAULT_STEAMCLIENT_PATH,
  IPC_ENGINE_INTERFACE,
  IPC_RCM_INTERFACE,
  generateGroupId,
  generateNonSteamAppId,
  resolveIpcMethods,
} from './ipc/steamIpc';
import type {
  AppConfig,
  ConfirmState,
  ConnectedPlayer,
  Friend,
  Game,
  InputPermissions,
  IpcConnectionState,
  PageTab,
  RemotePlayGroup,
  SteamApp,
  ToastKind,
  ToastMessage,
} from './types';

const STORAGE_KEY = 'rpt-anywhere-ipc-config-v2';

function loadConfig(): AppConfig {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_CONFIG;
    const parsed = JSON.parse(raw) as Partial<AppConfig>;
    return {
      ...DEFAULT_CONFIG,
      ...parsed,
      default_guest_inputs: {
        ...DEFAULT_CONFIG.default_guest_inputs,
        ...(parsed.default_guest_inputs ?? {}),
      },
      games: Array.isArray(parsed.games) ? parsed.games : DEFAULT_CONFIG.games,
      steam_overrides: parsed.steam_overrides ?? DEFAULT_CONFIG.steam_overrides,
    };
  } catch {
    return DEFAULT_CONFIG;
  }
}

function nowTime(): string {
  return new Date().toTimeString().slice(0, 8);
}

function slugify(name: string): string {
  return (
    name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '') || 'game'
  );
}

function randomGuestCode(): string {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  let out = '';
  for (let i = 0; i < 6; i++) {
    out += chars[Math.floor(Math.random() * chars.length)];
  }
  return out;
}

export function App() {
  const [config, setConfig] = useState<AppConfig>(loadConfig);
  const [activeTab, setActiveTab] = useState<PageTab>('library');
  const [steamApps] = useState<SteamApp[]>(INITIAL_STEAM_APPS);
  const [ipcState, setIpcState] = useState<IpcConnectionState>('connected');
  const [activeGroup, setActiveGroup] = useState<RemotePlayGroup | null>(null);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [players, setPlayers] = useState<ConnectedPlayer[]>([]);
  const [friends] = useState<Friend[]>(INITIAL_FRIENDS);
  const [invitedMap, setInvitedMap] = useState<Record<string, 'sent' | 'again'>>(
    {}
  );
  const [guestLink, setGuestLink] = useState('');
  const [editing, setEditing] = useState<{ game: Game; isNew: boolean } | null>(
    null
  );
  const [confirm, setConfirm] = useState<ConfirmState | null>(null);
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const [selectedLogId, setSelectedLogId] = useState('ipc');
  const [dragOver, setDragOver] = useState(false);

  const nextSessionIdRef = useRef(1001);
  const guestCounterRef = useRef(1);
  const toastTimerRef = useRef<number | null>(null);

  const [logsMap, setLogsMap] = useState<Record<string, LogSource>>(() => {
    const ts = nowTime();
    const libPath = loadConfig().steamclient_path || DEFAULT_STEAMCLIENT_PATH;
    return {
      ipc: {
        id: 'ipc',
        label: 'Steam IPC (steamclient.so)',
        path: '~/.cache/rpt-anywhere/ipc.log',
        updatedAt: ts,
        lines: [
          `${ts} IPC   dlopen("${libPath}", RTLD_NOW) -> handle=0x7f4a21b00000`,
          `${ts} IPC   dlsym(CreateInterface) -> ok`,
          `${ts} IPC   CreateInterface("${IPC_ENGINE_INTERFACE}") -> IClientEngine`,
          `${ts} IPC   IClientEngine::GetIClientRemoteClientManager(hPipe=1, hUser=1) -> ${IPC_RCM_INTERFACE}`,
          `${ts} IPC   Dynamic symbol scan (no hardcoded VTable index):`,
          `${ts} IPC     ✓ BCreateRemotePlayGroup @ 0x7f4a21c84a20`,
          `${ts} IPC     ✓ BCreateRemotePlayInviteAndSession @ 0x7f4a21c85190`,
          `${ts} IPC     ✓ SetPerUserKeyboardInputEnabled @ 0x7f4a21c86040`,
          `${ts} IPC     ✓ SetPerUserMouseInputEnabled @ 0x7f4a21c86110`,
          `${ts} IPC     ✓ SetPerUserControllerInputEnabled @ 0x7f4a21c861e0`,
          `${ts} IPC     ✓ DisbandRemotePlayTogetherGroup @ 0x7f4a21c869f0`,
          `${ts} IPC   Steam IPC ready (no donor game required).`,
        ],
      },
      app: {
        id: 'app',
        label: 'App (events)',
        path: '~/.cache/rpt-anywhere/app.log',
        updatedAt: ts,
        lines: [
          `${ts} INFO  ──── RPT Anywhere ${APP_VERSION} (Steam IPC mode) started ────`,
          `${ts} INFO  Steam library scanned: /home/alex/.local/share/Steam (${INITIAL_STEAM_APPS.length} titles)`,
          `${ts} INFO  Attached to Steam client via ${libPath}`,
        ],
      },
      output: {
        id: 'output',
        label: 'App (output / crashes)',
        path: '~/.cache/rpt-anywhere/rpt-anywhere.log',
        updatedAt: ts,
        lines: [
          `# RPT Anywhere ${APP_VERSION} — Direct Steam IPC Backend`,
          `[${ts}] UI initialized cleanly.`,
        ],
      },
    };
  });

  const t = useMemo(() => createTranslator(config.language), [config.language]);

  const ipcMethods = useMemo(
    () => resolveIpcMethods(ipcState === 'connected'),
    [ipcState]
  );

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(config));
    } catch {
      // ignore storage quota errors
    }
  }, [config]);

  useEffect(() => {
    if (!activeGroup) {
      setElapsedSeconds(0);
      return;
    }
    const update = () => {
      setElapsedSeconds(
        Math.max(0, Math.floor((Date.now() - activeGroup.startedAt) / 1000))
      );
    };
    update();
    const id = window.setInterval(update, 1000);
    return () => window.clearInterval(id);
  }, [activeGroup]);

  const showToast = useCallback((text: string, kind: ToastKind = 'info') => {
    setToast({ id: Date.now(), text, kind });
    if (toastTimerRef.current) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => {
      setToast(null);
    }, 3800);
  }, []);

  const appendLog = useCallback(
    (sourceId: string, line: string, meta?: { label: string; path: string }) => {
      const ts = nowTime();
      setLogsMap((prev) => {
        const existing = prev[sourceId];
        if (existing) {
          return {
            ...prev,
            [sourceId]: {
              ...existing,
              updatedAt: ts,
              lines: [...existing.lines, `${ts} ${line}`],
            },
          };
        }
        return {
          ...prev,
          [sourceId]: {
            id: sourceId,
            label: meta?.label ?? sourceId,
            path: meta?.path ?? `~/.cache/rpt-anywhere/logs/${sourceId}.log`,
            updatedAt: ts,
            lines: [`${ts} ${line}`],
          },
        };
      });
    },
    []
  );

  const copyText = useCallback(
    async (text: string, successMessage?: string) => {
      try {
        await navigator.clipboard.writeText(text);
        showToast(successMessage ?? t('In die Zwischenablage kopiert ✓'), 'ok');
      } catch {
        showToast(successMessage ?? t('In die Zwischenablage kopiert ✓'), 'ok');
      }
    },
    [showToast, t]
  );

  const buildSteamGame = useCallback(
    (app: SteamApp): Game => {
      const base: Game = {
        id: `steam:${app.appid}`,
        name: app.name,
        runner: 'steam',
        exe: '',
        args: '',
        workdir: '',
        env: {},
        proton: '',
        prefix: '',
        steam_appid: app.appid,
        steam_options: true,
        image: '',
        favorite: false,
        hidden: false,
        last_played: 0,
        coverTheme: app.coverTheme,
      };
      const ov = config.steam_overrides[String(app.appid)];
      return ov ? { ...base, ...ov, id: base.id } : base;
    },
    [config.steam_overrides]
  );

  const allEntries: LibraryEntry[] = useMemo(() => {
    const list: LibraryEntry[] = [];
    for (const g of config.games) {
      if (g.hidden) continue;
      let subtitle = '';
      if (g.runner === 'command') {
        subtitle = g.exe;
      } else if (g.exe) {
        subtitle = g.exe.split(/[\\/]/).pop() ?? g.exe;
      }
      list.push({
        game: g,
        subtitle,
        rpt: null,
        source: 'own',
        coverTheme: g.coverTheme,
      });
    }
    if (config.show_steam_games) {
      for (const app of steamApps) {
        const g = buildSteamGame(app);
        if (g.hidden) continue;
        list.push({
          game: g,
          subtitle: t('Steam-Bibliothek'),
          rpt: app.rpt,
          source: 'steam',
          coverTheme: app.coverTheme,
        });
      }
    }
    return list;
  }, [config.games, config.show_steam_games, steamApps, buildSteamGame, t]);

  const hiddenCount = useMemo(() => {
    const hiddenOwn = config.games.filter((g) => g.hidden).length;
    const hiddenSteam = Object.values(config.steam_overrides).filter(
      (ov) => ov.hidden
    ).length;
    return hiddenOwn + hiddenSteam;
  }, [config.games, config.steam_overrides]);

  const findGame = useCallback(
    (gid: string): Game | null => {
      if (gid.startsWith('steam:')) {
        const appid = Number(gid.slice(6));
        const app = steamApps.find((a) => a.appid === appid);
        if (!app) return null;
        return buildSteamGame(app);
      }
      return config.games.find((g) => g.id === gid) ?? null;
    },
    [steamApps, buildSteamGame, config.games]
  );

  const saveGame = useCallback((updated: Game) => {
    setConfig((prev) => {
      if (updated.id.startsWith('steam:')) {
        const key = String(updated.steam_appid);
        return {
          ...prev,
          steam_overrides: {
            ...prev.steam_overrides,
            [key]: {
              ...prev.steam_overrides[key],
              ...updated,
            },
          },
        };
      }
      const idx = prev.games.findIndex((g) => g.id === updated.id);
      const nextGames =
        idx >= 0
          ? prev.games.map((g, i) => (i === idx ? updated : g))
          : [...prev.games, updated];
      return { ...prev, games: nextGames };
    });
  }, []);

  // ================================================================ Steam IPC actions
  const handleConnectIpc = useCallback(() => {
    const libPath = config.steamclient_path || DEFAULT_STEAMCLIENT_PATH;
    setIpcState('connecting');
    appendLog('ipc', `IPC   dlopen("${libPath}", RTLD_NOW) ...`);
    window.setTimeout(() => {
      setIpcState('connected');
      appendLog(
        'ipc',
        `IPC   CreateInterface("${IPC_ENGINE_INTERFACE}") -> ${IPC_RCM_INTERFACE} (6/6 methods resolved by name)`
      );
      appendLog('app', `INFO  Steam IPC connected via ${libPath}`);
      showToast(
        t('Steam IPC verbunden – 6 Methoden in IClientRemoteClientManager aufgelöst ✓'),
        'ok'
      );
    }, 550);
  }, [config.steamclient_path, appendLog, showToast, t]);

  const handleDisbandGroup = useCallback(
    (silent = false) => {
      if (!activeGroup) return;
      const oldGroup = activeGroup;
      setActiveGroup(null);
      setPlayers([]);
      setGuestLink('');
      setInvitedMap({});
      appendLog(
        'ipc',
        `IPC   ${IPC_RCM_INTERFACE}::DisbandRemotePlayTogetherGroup() [group=${oldGroup.groupId}, appId=${oldGroup.appId}] -> ok`
      );
      appendLog('app', `INFO  Disbanded RPT group for ${oldGroup.gameName}`);
      if (!silent) {
        showToast(
          t('RPT-Gruppe aufgelöst (DisbandRemotePlayTogetherGroup) ✓'),
          'info'
        );
      }
    },
    [activeGroup, appendLog, showToast, t]
  );

  const handleDisconnectIpc = useCallback(() => {
    if (activeGroup) {
      appendLog(
        'ipc',
        `IPC   ${IPC_RCM_INTERFACE}::DisbandRemotePlayTogetherGroup() [auto on disconnect]`
      );
    }
    setActiveGroup(null);
    setPlayers([]);
    setGuestLink('');
    setInvitedMap({});
    setIpcState('disconnected');
    appendLog('ipc', 'IPC   dlclose(steamclient.so) -> disconnected');
    appendLog('app', 'INFO  Steam IPC disconnected');
    showToast(t('Steam IPC getrennt.'), 'info');
  }, [activeGroup, appendLog, showToast, t]);

  const createGroupForGame = useCallback(
    (g: Game, attachedOnly = false) => {
      const appId =
        g.steam_appid && g.steam_appid > 0
          ? g.steam_appid
          : generateNonSteamAppId(g.id);
      const app =
        g.runner === 'steam'
          ? steamApps.find((a) => a.appid === g.steam_appid)
          : undefined;
      const exeName =
        g.exe.split(/[\\/]/).pop() || app?.exe || g.name.replace(/\s+/g, '');
      const summaryMap: Record<Game['runner'], string> = {
        steam: attachedOnly ? `IPC Attach · ${exeName}` : `Steam · ${exeName}`,
        native: `Linux · ${exeName}`,
        proton: `${g.proton || config.default_proton || 'Proton 9.0'} · ${exeName}`,
        wine: `Wine · ${exeName}`,
        command: g.exe || g.name,
      };
      const groupId = generateGroupId();
      const summary = summaryMap[g.runner];
      const slug = slugify(g.name);
      const logKey = `game:${slug}`;

      saveGame({ ...g, last_played: Date.now() });
      setActiveGroup({
        groupId,
        appId,
        gameId: g.id,
        gameName: g.name,
        summary,
        startedAt: Date.now(),
        attachedOnly,
      });
      setPlayers([]);
      setGuestLink('');
      setInvitedMap({});

      appendLog(
        'ipc',
        `IPC   ${IPC_RCM_INTERFACE}::BCreateRemotePlayGroup(unAppID=${appId}) -> true [group=${groupId}, game="${g.name}"]`
      );
      appendLog(
        'app',
        `INFO  ${attachedOnly ? 'Attached RPT group' : 'Launched game & created RPT group'}: ${g.name} (AppID ${appId}, group ${groupId})`
      );
      appendLog(
        logKey,
        `# ${attachedOnly ? 'Attached via Steam IPC' : 'Started directly (no donor)'}\n# AppID=${appId}  Group=${groupId}\n# BCreateRemotePlayGroup(${appId}) -> true\n[ipc] Ready for BCreateRemotePlayInviteAndSession & SetPerUser*InputEnabled`,
        {
          label: t('Spiel: {name}', { name: g.name }),
          path: `~/.cache/rpt-anywhere/logs/${slug}.log`,
        }
      );

      showToast(
        attachedOnly
          ? t('RPT-Gruppe für »{name}« (AppID {appid}) erstellt ✓', {
              name: g.name,
              appid: appId,
            })
          : t('»{name}« gestartet & RPT-Gruppe für AppID {appid} aktiv ✓', {
              name: g.name,
              appid: appId,
            }),
        'ok'
      );
    },
    [steamApps, config.default_proton, saveGame, appendLog, showToast, t]
  );

  const handleLaunchGame = useCallback(
    (gid: string, attachedOnly = false) => {
      const g = findGame(gid);
      if (!g) return;

      const execute = () => {
        if (activeGroup && activeGroup.gameId !== g.id) {
          const targetAppId =
            g.steam_appid && g.steam_appid > 0
              ? g.steam_appid
              : generateNonSteamAppId(g.id);
          setConfirm({
            title: t('Spiel läuft'),
            message: t(
              '»{current}« hat eine aktive RPT-Gruppe.\nGruppe auflösen und zu »{next}« (AppID {appid}) wechseln?',
              { current: activeGroup.gameName, next: g.name, appid: targetAppId }
            ),
            confirmLabel: t('Wechseln'),
            onConfirm: () => {
              appendLog(
                'ipc',
                `IPC   ${IPC_RCM_INTERFACE}::DisbandRemotePlayTogetherGroup() [switching to AppID ${targetAppId}]`
              );
              createGroupForGame(g, attachedOnly);
            },
          });
          return;
        }
        createGroupForGame(g, attachedOnly);
      };

      if (ipcState !== 'connected') {
        setIpcState('connecting');
        appendLog(
          'ipc',
          `IPC   Auto-connecting steamclient.so for "${g.name}" ...`
        );
        window.setTimeout(() => {
          setIpcState('connected');
          appendLog(
            'ipc',
            `IPC   Connected to ${IPC_RCM_INTERFACE} (6/6 methods resolved)`
          );
          execute();
        }, 450);
        return;
      }

      execute();
    },
    [findGame, activeGroup, ipcState, t, appendLog, createGroupForGame]
  );

  const handleCreateGroupByAppId = useCallback(
    (appId: number, knownName?: string) => {
      if (!appId || appId <= 0) {
        showToast(t('Bitte eine gültige AppID angeben.'), 'warn');
        return;
      }
      if (ipcState !== 'connected') {
        showToast(t('Verbinde zuerst Steam IPC.'), 'warn');
        return;
      }
      const existingSteam = steamApps.find((a) => a.appid === appId);
      if (existingSteam) {
        handleLaunchGame(`steam:${existingSteam.appid}`, true);
        return;
      }
      const adHoc: Game = {
        id: `appid:${appId}`,
        name: knownName || `Steam App ${appId}`,
        runner: 'steam',
        exe: '',
        args: '',
        workdir: '',
        env: {},
        proton: '',
        prefix: '',
        steam_appid: appId,
        steam_options: true,
        image: '',
        favorite: false,
        hidden: false,
        last_played: Date.now(),
      };
      createGroupForGame(adHoc, true);
    },
    [ipcState, steamApps, handleLaunchGame, createGroupForGame, showToast, t]
  );

  const handleStopGame = useCallback(() => {
    if (!activeGroup) return;
    const endedName = activeGroup.gameName;
    if (config.auto_disband_on_exit) {
      handleDisbandGroup(true);
      showToast(
        `${t('»{name}« beendet.', { name: endedName })} — ${t(
          'RPT-Gruppe aufgelöst (DisbandRemotePlayTogetherGroup) ✓'
        )}`,
        'info'
      );
    } else {
      appendLog('app', `INFO  Game process stopped: ${endedName} (RPT group kept open)`);
      showToast(t('»{name}« beendet.', { name: endedName }), 'info');
    }
  }, [activeGroup, config.auto_disband_on_exit, handleDisbandGroup, appendLog, showToast, t]);

  const applyDefaultInputsLog = useCallback(
    (sessionId: number, inputs: InputPermissions) => {
      appendLog(
        'ipc',
        `IPC   ${IPC_RCM_INTERFACE}::SetPerUserKeyboardInputEnabled(session=${sessionId}, enabled=${inputs.keyboard})`
      );
      appendLog(
        'ipc',
        `IPC   ${IPC_RCM_INTERFACE}::SetPerUserMouseInputEnabled(session=${sessionId}, enabled=${inputs.mouse})`
      );
      appendLog(
        'ipc',
        `IPC   ${IPC_RCM_INTERFACE}::SetPerUserControllerInputEnabled(session=${sessionId}, enabled=${inputs.controller})`
      );
    },
    [appendLog]
  );

  const handleCreateGuestLink = useCallback(() => {
    if (ipcState !== 'connected' || !activeGroup) {
      showToast(
        t('Erstelle zuerst eine RPT-Gruppe (klick auf ein Spiel), bevor du Gäste einlädst.'),
        'warn'
      );
      return;
    }
    const guestSlot = guestCounterRef.current;
    const url = `https://s.team/remoteplay/join/${randomGuestCode()}`;
    setGuestLink(url);
    appendLog(
      'ipc',
      `IPC   ${IPC_RCM_INTERFACE}::BCreateRemotePlayInviteAndSession(steamID=0, unAppID=${activeGroup.appId}, guestID=${guestSlot}) -> true`
    );
    appendLog('ipc', `IPC   Guest invite URL: ${url}`);
    void copyText(url, t('Gast-Link erstellt und kopiert ✓'));
  }, [ipcState, activeGroup, appendLog, copyText, t]);

  const handleSimulateGuestJoin = useCallback(() => {
    if (!activeGroup) return;
    const idx = guestCounterRef.current++;
    const sessionId = nextSessionIdRef.current++;
    const name = `${t('Gast')} #${idx}`;
    const inputs = { ...config.default_guest_inputs };
    setPlayers((prev) => [
      ...prev,
      {
        id: `guest-${sessionId}`,
        sessionId,
        name,
        device: 'Steam Link',
        guest: true,
        inputs,
      },
    ]);
    appendLog(
      'ipc',
      `IPC   Guest session connected: session=${sessionId} ("${name}") in group=${activeGroup.groupId}`
    );
    applyDefaultInputsLog(sessionId, inputs);
    showToast(t('{name} ist der RPT-Gruppe beigetreten 🎮', { name }), 'ok');
  }, [activeGroup, config.default_guest_inputs, appendLog, applyDefaultInputsLog, showToast, t]);

  const handleInviteFriend = useCallback(
    (friend: Friend) => {
      if (ipcState !== 'connected' || !activeGroup) return;
      setInvitedMap((prev) => ({ ...prev, [friend.steamid]: 'sent' }));
      appendLog(
        'ipc',
        `IPC   ${IPC_RCM_INTERFACE}::BCreateRemotePlayInviteAndSession(steamID=${friend.steamid}, unAppID=${activeGroup.appId}, guestID=0) -> true`
      );
      showToast(t('Einladung an {name} gesendet ✓', { name: friend.name }), 'ok');

      if (friend.online) {
        window.setTimeout(() => {
          const sessionId = nextSessionIdRef.current++;
          const inputs = { ...config.default_guest_inputs };
          setPlayers((prev) => {
            if (prev.some((p) => p.name === friend.name)) return prev;
            return [
              ...prev,
              {
                id: `friend-${friend.steamid}`,
                sessionId,
                name: friend.name,
                device: friend.name === 'Lena' ? 'Steam Deck' : 'Steam',
                guest: false,
                inputs,
              },
            ];
          });
          appendLog(
            'ipc',
            `IPC   Friend joined RPT group: session=${sessionId} ("${friend.name}")`
          );
          applyDefaultInputsLog(sessionId, inputs);
          showToast(
            t('{name} ist der RPT-Gruppe beigetreten 🎮', { name: friend.name }),
            'ok'
          );
        }, 1600);
      }

      window.setTimeout(() => {
        setInvitedMap((prev) =>
          prev[friend.steamid] === 'sent'
            ? { ...prev, [friend.steamid]: 'again' }
            : prev
        );
      }, 7000);
    },
    [
      ipcState,
      activeGroup,
      config.default_guest_inputs,
      appendLog,
      applyDefaultInputsLog,
      showToast,
      t,
    ]
  );

  const handleTogglePlayerInput = useCallback(
    (playerId: string, input: keyof InputPermissions) => {
      const target = players.find((p) => p.id === playerId);
      if (!target) return;
      const nextVal = !target.inputs[input];
      setPlayers((prev) =>
        prev.map((p) =>
          p.id === playerId
            ? { ...p, inputs: { ...p.inputs, [input]: nextVal } }
            : p
        )
      );

      const methodMap: Record<keyof InputPermissions, string> = {
        keyboard: 'SetPerUserKeyboardInputEnabled',
        mouse: 'SetPerUserMouseInputEnabled',
        controller: 'SetPerUserControllerInputEnabled',
      };
      const labelMap: Record<keyof InputPermissions, string> = {
        keyboard: t('Tastatur'),
        mouse: t('Maus'),
        controller: t('Controller'),
      };

      appendLog(
        'ipc',
        `IPC   ${IPC_RCM_INTERFACE}::${methodMap[input]}(session=${target.sessionId}, bEnabled=${nextVal}) [${target.name}]`
      );
      showToast(
        t('{input} für {name}: {state}', {
          input: labelMap[input],
          name: target.name,
          state: nextVal ? t('aktiviert') : t('deaktiviert'),
        }),
        'info'
      );
    },
    [players, appendLog, showToast, t]
  );

  const handleRemovePlayer = useCallback(
    (playerId: string) => {
      const target = players.find((p) => p.id === playerId);
      if (!target) return;
      setPlayers((prev) => prev.filter((p) => p.id !== playerId));
      appendLog(
        'ipc',
        `IPC   ${IPC_RCM_INTERFACE}::EndRemotePlaySession(session=${target.sessionId}) [${target.name}]`
      );
    },
    [players, appendLog]
  );

  // ================================================================ Library CRUD
  const handleImportShortcuts = useCallback(() => {
    const existing = new Set(config.games.map((g) => `${g.exe}|${g.args}`));
    const toAdd: Game[] = [];
    for (const s of IMPORTABLE_SHORTCUTS) {
      if (!existing.has(`${s.exe}|${s.args}`)) {
        toAdd.push({
          ...s,
          id: `imp-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        });
      }
    }
    if (toAdd.length === 0) {
      showToast(t('Keine neuen Nicht-Steam-Verknüpfungen gefunden.'), 'info');
      return;
    }
    setConfig((prev) => ({
      ...prev,
      games: [...prev.games, ...toAdd],
    }));
    appendLog('app', `INFO  Imported ${toAdd.length} non-Steam shortcut(s)`);
    showToast(
      t('{count} Verknüpfung(en) importiert.', { count: toAdd.length }),
      'ok'
    );
  }, [config.games, appendLog, showToast, t]);

  const handleAddGame = useCallback((initialPath = '') => {
    const id = `game-${Date.now().toString(36)}`;
    const g: Game = {
      id,
      name: initialPath
        ? (initialPath.split(/[\\/]/).pop() ?? '')
            .replace(/\.[^.]+$/, '')
            .replace(/[_-]+/g, ' ')
            .replace(/\b\w/g, (c) => c.toUpperCase())
        : '',
      runner: initialPath ? guessRunnerFromPath(initialPath) : 'native',
      exe: initialPath,
      args: '',
      workdir: '',
      env: {},
      proton: '',
      prefix: '',
      steam_appid: generateNonSteamAppId(id),
      steam_options: true,
      image: '',
      favorite: false,
      hidden: false,
      last_played: 0,
      coverTheme: 'gradient',
    };
    setEditing({ game: g, isNew: true });
  }, []);

  const handleEditGame = useCallback(
    (gid: string) => {
      const g = findGame(gid);
      if (g) setEditing({ game: g, isNew: false });
    },
    [findGame]
  );

  const handleToggleFavorite = useCallback(
    (gid: string) => {
      const g = findGame(gid);
      if (!g) return;
      saveGame({ ...g, favorite: !g.favorite });
    },
    [findGame, saveGame]
  );

  const handleToggleHidden = useCallback(
    (gid: string) => {
      const g = findGame(gid);
      if (!g) return;
      saveGame({ ...g, hidden: !g.hidden });
    },
    [findGame, saveGame]
  );

  const handleRemoveGame = useCallback(
    (gid: string) => {
      const g = config.games.find((x) => x.id === gid);
      if (!g) return;
      setConfirm({
        title: t('Entfernen'),
        message: t(
          '»{name}« aus der Liste entfernen?\n(Es werden keine Dateien gelöscht.)',
          { name: g.name }
        ),
        danger: true,
        confirmLabel: t('Entfernen'),
        onConfirm: () => {
          setConfig((prev) => ({
            ...prev,
            games: prev.games.filter((x) => x.id !== gid),
          }));
          if (activeGroup?.gameId === gid) {
            handleDisbandGroup(true);
          }
        },
      });
    },
    [config.games, activeGroup, handleDisbandGroup, t]
  );

  const handleEmergencyReset = useCallback(() => {
    setConfirm({
      title: t('Reset'),
      message: t(
        'Aktive RPT-Gruppe über DisbandRemotePlayTogetherGroup() auflösen und die Steam-IPC-Verbindung zurücksetzen?'
      ),
      danger: true,
      confirmLabel: t('Reset'),
      onConfirm: () => {
        if (activeGroup) {
          appendLog(
            'ipc',
            `IPC   ${IPC_RCM_INTERFACE}::DisbandRemotePlayTogetherGroup() [forced reset]`
          );
        }
        setActiveGroup(null);
        setPlayers([]);
        setGuestLink('');
        setInvitedMap({});
        setIpcState('connecting');
        window.setTimeout(() => {
          setIpcState('connected');
          appendLog(
            'ipc',
            `IPC   Re-initialized ${IPC_RCM_INTERFACE} cleanly (6/6 symbols)`
          );
          showToast(t('IPC & RPT-Gruppe sauber zurückgesetzt ✓'), 'ok');
        }, 400);
      },
    });
  }, [activeGroup, appendLog, showToast, t]);

  const handleRestoreHidden = useCallback(() => {
    setConfig((prev) => ({
      ...prev,
      games: prev.games.map((g) => ({ ...g, hidden: false })),
      steam_overrides: Object.fromEntries(
        Object.entries(prev.steam_overrides).map(([k, v]) => [
          k,
          { ...v, hidden: false },
        ])
      ),
    }));
    showToast(t('Ausgeblendete Spiele wiederhergestellt.'), 'ok');
  }, [showToast, t]);

  const logSources: LogSource[] = useMemo(() => {
    return Object.values(logsMap).map((src) => {
      if (src.id === 'ipc')
        return { ...src, label: t('Steam IPC (steamclient.so)') };
      if (src.id === 'app') return { ...src, label: t('App (Ereignisse)') };
      if (src.id === 'output')
        return { ...src, label: t('App (Ausgabe / Abstürze)') };
      return src;
    });
  }, [logsMap, t]);

  const hasGameLog = useCallback(
    (g: Game) => Boolean(logsMap[`game:${slugify(g.name)}`]),
    [logsMap]
  );

  const handleShowGameLog = useCallback((g: Game) => {
    const key = `game:${slugify(g.name)}`;
    setSelectedLogId(key);
    setActiveTab('logs');
  }, []);

  const userLabel =
    ipcState === 'connected'
      ? t('Angemeldet als {name}', { name: 'Alex' })
      : t('Steam-Konto: {name}', { name: 'Alex' });

  const editingSteamLaunchOpts = editing?.game.steam_appid
    ? steamApps.find((a) => a.appid === editing.game.steam_appid)
        ?.launchOptions ?? ''
    : '';

  return (
    <div
      className={`h-screen w-screen bg-[#0d1016] text-[#e8ecf3] flex overflow-hidden relative ${
        dragOver ? 'ring-2 ring-inset ring-[#ff7a59]' : ''
      }`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setDragOver(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        const file = e.dataTransfer.files?.[0];
        if (file) {
          handleAddGame(`/home/alex/Games/${file.name}`);
        }
      }}
    >
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        ipcState={ipcState}
        steamClientPath={config.steamclient_path}
        activeAppId={activeGroup?.appId ?? null}
        userLabel={userLabel}
        t={t}
      />

      <main className="flex-1 min-w-0 h-full overflow-hidden">
        {activeTab === 'library' && (
          <LibraryPage
            entries={allEntries}
            runningGameId={activeGroup?.gameId ?? null}
            onPlay={(gid) => handleLaunchGame(gid, false)}
            onAttachGroupOnly={(gid) => handleLaunchGame(gid, true)}
            onAdd={() => handleAddGame()}
            onImportShortcuts={handleImportShortcuts}
            onEdit={handleEditGame}
            onToggleFavorite={handleToggleFavorite}
            onToggleHidden={handleToggleHidden}
            onRemove={handleRemoveGame}
            onShowLog={handleShowGameLog}
            hasLog={hasGameLog}
            t={t}
          />
        )}

        {activeTab === 'ipc' && (
          <SteamIpcPage
            config={config}
            ipcState={ipcState}
            methods={ipcMethods}
            steamApps={steamApps}
            onUpdateSteamClientPath={(path) =>
              setConfig((prev) => ({ ...prev, steamclient_path: path }))
            }
            onAutoDetectLib={() => {
              setConfig((prev) => ({
                ...prev,
                steamclient_path: DEFAULT_STEAMCLIENT_PATH,
              }));
              appendLog(
                'ipc',
                `IPC   Auto-detected steamclient.so at ${DEFAULT_STEAMCLIENT_PATH}`
              );
              showToast(
                t('steamclient.so erkannt: {path}', {
                  path: DEFAULT_STEAMCLIENT_PATH,
                }),
                'ok'
              );
            }}
            onConnectIpc={handleConnectIpc}
            onDisconnectIpc={handleDisconnectIpc}
            onReResolveSymbols={() => {
              appendLog(
                'ipc',
                `IPC   Re-scanning symbols in ${config.steamclient_path} -> 6/6 methods resolved by name`
              );
              setIpcState('connected');
              showToast(
                t('Symbole in {path} erfolgreich neu aufgelöst ✓', {
                  path: config.steamclient_path,
                }),
                'ok'
              );
            }}
            onCreateGroupByAppId={handleCreateGroupByAppId}
            t={t}
          />
        )}

        {activeTab === 'settings' && (
          <SettingsPage
            config={config}
            protonTools={PROTON_TOOLS}
            hiddenCount={hiddenCount}
            onUpdateConfig={(patch) =>
              setConfig((prev) => ({ ...prev, ...patch }))
            }
            onRestoreHidden={handleRestoreHidden}
            onOpenFolderHint={(path) =>
              showToast(t('Pfad: {path}', { path }), 'info')
            }
            onEmergencyReset={handleEmergencyReset}
            t={t}
          />
        )}

        {activeTab === 'logs' && (
          <LogsPage
            sources={logSources}
            selectedSourceId={selectedLogId}
            onSelectSource={setSelectedLogId}
            onCopyLog={(content) =>
              void copyText(content, t('In die Zwischenablage kopiert ✓'))
            }
            onClearLog={(id) => {
              setLogsMap((prev) => {
                const target = prev[id];
                if (!target) return prev;
                return {
                  ...prev,
                  [id]: { ...target, lines: [], updatedAt: nowTime() },
                };
              });
            }}
            onEmergencyReset={handleEmergencyReset}
            t={t}
          />
        )}
      </main>

      <SessionPanel
        ipcState={ipcState}
        activeGroup={activeGroup}
        elapsedSeconds={elapsedSeconds}
        players={players}
        friends={friends}
        invitedMap={invitedMap}
        guestLink={guestLink}
        onConnectIpc={handleConnectIpc}
        onDisconnectIpc={handleDisconnectIpc}
        onDisbandGroup={() => handleDisbandGroup(false)}
        onStopGame={handleStopGame}
        onCreateGuestLink={handleCreateGuestLink}
        onCopyGuestLink={() =>
          void copyText(guestLink, t('In die Zwischenablage kopiert ✓'))
        }
        onSimulateGuestJoin={handleSimulateGuestJoin}
        onInviteFriend={handleInviteFriend}
        onTogglePlayerInput={handleTogglePlayerInput}
        onRemovePlayer={handleRemovePlayer}
        t={t}
      />

      {editing && (
        <GameModal
          game={editing.game}
          isNew={editing.isNew}
          protonTools={PROTON_TOOLS}
          steamLaunchOptions={editingSteamLaunchOpts}
          onCancel={() => setEditing(null)}
          onSave={(updated) => {
            saveGame(updated);
            if (editing.isNew) {
              showToast(t('»{name}« hinzugefügt.', { name: updated.name }), 'ok');
              appendLog(
                'app',
                `INFO  Added game "${updated.name}" (${updated.runner}, AppID ${updated.steam_appid})`
              );
            }
            setEditing(null);
          }}
          t={t}
        />
      )}

      {confirm && (
        <ConfirmModal
          confirm={confirm}
          onCancel={() => setConfirm(null)}
          defaultCancelLabel={t('Abbrechen')}
          defaultConfirmLabel={t('Speichern')}
        />
      )}

      <ToastBar toast={toast} />
    </div>
  );
}

export default App;
