export type RunnerType = 'native' | 'proton' | 'wine' | 'command' | 'steam';

export type Language = 'en' | 'de';

export type PageTab = 'library' | 'ipc' | 'settings' | 'logs';

export type LibraryFilter = 'all' | 'fav' | 'own' | 'steam';

export type IpcConnectionState = 'disconnected' | 'connecting' | 'connected';

export type CoverTheme =
  | 'synth-red'
  | 'moon-amber'
  | 'bricks-dark'
  | 'stars'
  | 'leaves-green'
  | 'moon-night'
  | 'synth-purple'
  | 'waves'
  | 'gears'
  | 'clouds'
  | 'bricks-purple'
  | 'leaves-teal'
  | 'gradient';

export interface Game {
  id: string;
  name: string;
  runner: RunnerType;
  exe: string;
  args: string;
  workdir: string;
  env: Record<string, string>;
  proton: string;
  prefix: string;
  steam_appid: number;
  steam_options: boolean;
  image: string;
  favorite: boolean;
  hidden: boolean;
  last_played: number;
  coverTheme?: CoverTheme;
}

export interface SteamApp {
  appid: number;
  name: string;
  rpt: boolean | null;
  exe: string;
  path: string;
  launchOptions: string;
  coverTheme: CoverTheme;
}

export interface ProtonTool {
  internal: string;
  name: string;
}

export interface Friend {
  steamid: string;
  name: string;
  state: 'in_game' | 'online' | 'away' | 'offline';
  online: boolean;
  playingAppId?: number;
  avatarColors: [string, string];
}

export interface InputPermissions {
  keyboard: boolean;
  mouse: boolean;
  controller: boolean;
}

export interface ConnectedPlayer {
  id: string;
  sessionId: number;
  name: string;
  device: string;
  guest: boolean;
  inputs: InputPermissions;
}

export interface RemotePlayGroup {
  groupId: string;
  appId: number;
  gameId: string;
  gameName: string;
  summary: string;
  note?: string;
  startedAt: number;
  attachedOnly?: boolean;
}

export interface IpcMethodResolution {
  name: string;
  interfaceName: string;
  signature: string;
  resolved: boolean;
  resolvedAddress: string;
  roleKey: string;
}

export interface AppConfig {
  steamclient_path: string;
  steam_root: string;
  default_proton: string;
  show_steam_games: boolean;
  auto_create_rpt_group: boolean;
  auto_disband_on_exit: boolean;
  default_guest_inputs: InputPermissions;
  language: Language;
  games: Game[];
  steam_overrides: Record<string, Partial<Game>>;
}

export type ToastKind = 'info' | 'ok' | 'warn' | 'err';

export interface ToastMessage {
  id: number;
  text: string;
  kind: ToastKind;
}

export interface ConfirmState {
  title: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
  onConfirm: () => void;
}
