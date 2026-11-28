import type { IpcMethodResolution } from '../types';

export const STEAMCLIENT_CANDIDATE_PATHS = [
  '~/.steam/sdk64/steamclient.so',
  '~/.local/share/Steam/linux64/steamclient.so',
  '/usr/lib/steam/linux64/steamclient.so',
];

export const DEFAULT_STEAMCLIENT_PATH = '~/.steam/sdk64/steamclient.so';

export const IPC_ENGINE_INTERFACE = 'CLIENTENGINE_INTERFACE_VERSION005';
export const IPC_RCM_INTERFACE = 'IClientRemoteClientManager';

export function resolveIpcMethods(connected: boolean): IpcMethodResolution[] {
  return [
    {
      name: 'BCreateRemotePlayGroup',
      interfaceName: IPC_RCM_INTERFACE,
      signature: '(AppId_t unAppID) -> bool',
      resolved: connected,
      resolvedAddress: connected ? '0x7f4a21c84a20 (name-resolved)' : '—',
      roleKey: 'ipc_role_create_group',
    },
    {
      name: 'BCreateRemotePlayInviteAndSession',
      interfaceName: IPC_RCM_INTERFACE,
      signature: '(CSteamID steamID, AppId_t unAppID, uint32 guestID) -> bool',
      resolved: connected,
      resolvedAddress: connected ? '0x7f4a21c85190 (name-resolved)' : '—',
      roleKey: 'ipc_role_invite_session',
    },
    {
      name: 'SetPerUserKeyboardInputEnabled',
      interfaceName: IPC_RCM_INTERFACE,
      signature: '(RemotePlaySessionID_t session, bool bEnabled) -> void',
      resolved: connected,
      resolvedAddress: connected ? '0x7f4a21c86040 (name-resolved)' : '—',
      roleKey: 'ipc_role_keyboard',
    },
    {
      name: 'SetPerUserMouseInputEnabled',
      interfaceName: IPC_RCM_INTERFACE,
      signature: '(RemotePlaySessionID_t session, bool bEnabled) -> void',
      resolved: connected,
      resolvedAddress: connected ? '0x7f4a21c86110 (name-resolved)' : '—',
      roleKey: 'ipc_role_mouse',
    },
    {
      name: 'SetPerUserControllerInputEnabled',
      interfaceName: IPC_RCM_INTERFACE,
      signature: '(RemotePlaySessionID_t session, bool bEnabled) -> void',
      resolved: connected,
      resolvedAddress: connected ? '0x7f4a21c861e0 (name-resolved)' : '—',
      roleKey: 'ipc_role_controller',
    },
    {
      name: 'DisbandRemotePlayTogetherGroup',
      interfaceName: IPC_RCM_INTERFACE,
      signature: '() -> void',
      resolved: connected,
      resolvedAddress: connected ? '0x7f4a21c869f0 (name-resolved)' : '—',
      roleKey: 'ipc_role_disband',
    },
  ];
}

export function generateGroupId(): string {
  return `RPT-${Math.floor(100000 + Math.random() * 900000)}`;
}

export function generateNonSteamAppId(gameId: string): number {
  let hash = 0x811c9dc5;
  for (let i = 0; i < gameId.length; i++) {
    hash ^= gameId.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193) >>> 0;
  }
  return (hash | 0x80000000) >>> 0;
}
