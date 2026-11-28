import React, { useMemo, useState } from 'react';
import { Keyboard, Mouse, Gamepad2, X, UserPlus } from 'lucide-react';
import type {
  ConnectedPlayer,
  Friend,
  InputPermissions,
  IpcConnectionState,
  RemotePlayGroup,
} from '../types';

interface SessionPanelProps {
  ipcState: IpcConnectionState;
  activeGroup: RemotePlayGroup | null;
  elapsedSeconds: number;
  players: ConnectedPlayer[];
  friends: Friend[];
  invitedMap: Record<string, 'sent' | 'again'>;
  guestLink: string;
  onConnectIpc: () => void;
  onDisconnectIpc: () => void;
  onDisbandGroup: () => void;
  onStopGame: () => void;
  onCreateGuestLink: () => void;
  onCopyGuestLink: () => void;
  onSimulateGuestJoin: () => void;
  onInviteFriend: (friend: Friend) => void;
  onTogglePlayerInput: (
    playerId: string,
    input: keyof InputPermissions
  ) => void;
  onRemovePlayer: (playerId: string) => void;
  t: (key: string, params?: Record<string, string | number>) => string;
}

export const SessionPanel: React.FC<SessionPanelProps> = ({
  ipcState,
  activeGroup,
  elapsedSeconds,
  players,
  friends,
  invitedMap,
  guestLink,
  onConnectIpc,
  onDisconnectIpc,
  onDisbandGroup,
  onStopGame,
  onCreateGuestLink,
  onCopyGuestLink,
  onSimulateGuestJoin,
  onInviteFriend,
  onTogglePlayerInput,
  onRemovePlayer,
  t,
}) => {
  const [friendSearch, setFriendSearch] = useState('');

  const statusConfig = useMemo(() => {
    if (ipcState === 'disconnected') {
      return {
        dot: '#fbbf24',
        title: t('Steam IPC getrennt'),
        text: t(
          'Verbinde dich lokal über steamclient.so mit dem laufenden Steam-Client – ganz ohne Donor-Spiel.'
        ),
        btnLabel: t('Mit Steam IPC verbinden'),
        showBtn: true,
        primary: true,
        onClick: onConnectIpc,
      };
    }
    if (ipcState === 'connecting') {
      return {
        dot: '#7aa2ff',
        title: t('Verbinde mit steamclient.so …'),
        text: t(
          'Lade steamclient.so per dlopen() und löse IClientRemoteClientManager-Methoden dynamisch per Namen auf …'
        ),
        btnLabel: '',
        showBtn: false,
        primary: true,
        onClick: onConnectIpc,
      };
    }
    if (activeGroup) {
      return {
        dot: '#4ade80',
        title: t('RPT-Gruppe aktiv'),
        text: t(
          'Aktive Gruppe ({groupId}) für echte AppID {appid} – kein Donor-Spiel nötig. Gäste können per Link oder Freundesliste beitreten.',
          { groupId: activeGroup.groupId, appid: activeGroup.appId }
        ),
        btnLabel: t('RPT-Gruppe auflösen'),
        showBtn: true,
        primary: true,
        onClick: onDisbandGroup,
      };
    }
    return {
      dot: '#4ade80',
      title: t('Steam IPC bereit'),
      text: t(
        'Direkt über IClientRemoteClientManager angedockt. Klick auf ein beliebiges Spiel, um eine RPT-Gruppe für seine echte AppID zu erstellen.'
      ),
      btnLabel: t('IPC trennen'),
      showBtn: true,
      primary: false,
      onClick: onDisconnectIpc,
    };
  }, [ipcState, activeGroup, onConnectIpc, onDisbandGroup, onDisconnectIpc, t]);

  const invitesEnabled = ipcState === 'connected' && Boolean(activeGroup);

  const filteredFriends = useMemo(() => {
    const q = friendSearch.trim().toLowerCase();
    return friends.filter((f) => !q || f.name.toLowerCase().includes(q));
  }, [friends, friendSearch]);

  const mins = Math.floor(elapsedSeconds / 60);
  const secs = String(elapsedSeconds % 60).padStart(2, '0');

  const friendStateLabel = (state: Friend['state']) => {
    switch (state) {
      case 'in_game':
        return { text: t('Im Spiel'), color: '#4ade80' };
      case 'online':
        return { text: t('Online'), color: '#7aa2ff' };
      case 'away':
        return { text: t('Abwesend'), color: '#7aa2ff' };
      default:
        return { text: t('Offline'), color: '#8a94a8' };
    }
  };

  return (
    <aside className="w-[356px] shrink-0 bg-[#141922] border-l border-[#263045] flex flex-col px-[18px] pt-6 pb-[18px] gap-3.5 overflow-hidden">
      {/* Steam IPC / Group status card */}
      <div className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2.5 shrink-0">
        <div className="flex items-center gap-2.5">
          <span
            className="w-2.5 h-2.5 rounded-full shrink-0"
            style={{ backgroundColor: statusConfig.dot }}
          />
          <h2 className="text-[15px] font-extrabold text-[#e8ecf3] leading-tight">
            {statusConfig.title}
          </h2>
        </div>
        <p className="text-[12px] text-[#8a94a8] leading-relaxed">
          {statusConfig.text}
        </p>
        {statusConfig.showBtn && (
          <button
            type="button"
            onClick={statusConfig.onClick}
            className={
              statusConfig.primary
                ? 'btn-primary-gradient w-full rounded-[9px] px-3.5 py-2 text-[13px] font-extrabold transition-colors cursor-pointer'
                : 'bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] w-full rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer'
            }
          >
            {statusConfig.btnLabel}
          </button>
        )}
      </div>

      {/* Now active card */}
      {activeGroup && (
        <div className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2 shrink-0">
          <div className="text-[11px] font-bold text-[#8a94a8] tracking-[1px]">
            {t('JETZT AKTIV')}
          </div>
          <div className="text-[17px] font-bold text-[#e8ecf3] leading-snug break-words">
            {activeGroup.gameName}
          </div>
          <div className="text-[11px] font-mono-code text-[#ff7a59]">
            {t('AppID {appid} · Gruppe {groupId}', {
              appid: activeGroup.appId,
              groupId: activeGroup.groupId,
            })}
          </div>
          <div className="text-[12px] text-[#8a94a8] whitespace-pre-line leading-relaxed">
            {activeGroup.summary}
            {activeGroup.note ? `\n⚠ ${activeGroup.note}` : ''}
            {'\n'}
            {t('läuft seit {min}:{sec}', { min: mins, sec: secs })}
          </div>
          <div className="flex items-center gap-2 mt-1">
            <button
              type="button"
              onClick={onDisbandGroup}
              className="flex-1 bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3 py-2 text-[12px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
            >
              {t('Gruppe auflösen')}
            </button>
            <button
              type="button"
              onClick={onStopGame}
              className="flex-1 bg-[#3a1d22] hover:bg-[#4a232a] border border-[#5b2a31] rounded-[9px] px-3 py-2 text-[12px] font-semibold text-[#ffc9c9] transition-colors cursor-pointer"
            >
              {t('Beenden')}
            </button>
          </div>
        </div>
      )}

      {/* Connected Players with per-user Keyboard / Mouse / Controller toggles */}
      <div className="flex flex-col gap-2 shrink-0">
        <div className="text-[11px] font-bold text-[#8a94a8] tracking-[1px]">
          {t('MITSPIELER & EINGABEN')}
        </div>
        {players.length === 0 ? (
          <div className="text-[12px] text-[#8a94a8]">
            {t('Noch niemand verbunden.')}
          </div>
        ) : (
          <div className="flex flex-col gap-1.5 max-h-[170px] overflow-y-auto pr-0.5">
            {players.map((p) => (
              <div
                key={p.id}
                className="bg-[#1b2230] border border-[#263045] rounded-[12px] px-3 py-2 flex items-center gap-2"
              >
                <span className="w-2 h-2 rounded-full bg-[#4ade80] shrink-0" />
                <div className="flex-1 min-w-0">
                  <div className="text-[13px] font-semibold text-[#e8ecf3] truncate">
                    {p.name}
                  </div>
                  {(p.guest || p.device) && (
                    <div className="text-[10px] text-[#8a94a8] truncate">
                      {p.guest ? t('Gast') : p.device}
                    </div>
                  )}
                </div>

                {/* Per-user input controls (SetPerUser{Keyboard,Mouse,Controller}InputEnabled) */}
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    type="button"
                    title={t('Tastatur umschalten (SetPerUserKeyboardInputEnabled)')}
                    onClick={() => onTogglePlayerInput(p.id, 'keyboard')}
                    className={`p-1.5 rounded-[7px] border transition-colors cursor-pointer ${
                      p.inputs.keyboard
                        ? 'bg-[#ff7a59]/20 border-[#ff7a59] text-[#ffb86b]'
                        : 'bg-[#141922] border-[#263045] text-[#566074] hover:text-[#8a94a8]'
                    }`}
                  >
                    <Keyboard className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    title={t('Maus umschalten (SetPerUserMouseInputEnabled)')}
                    onClick={() => onTogglePlayerInput(p.id, 'mouse')}
                    className={`p-1.5 rounded-[7px] border transition-colors cursor-pointer ${
                      p.inputs.mouse
                        ? 'bg-[#ff7a59]/20 border-[#ff7a59] text-[#ffb86b]'
                        : 'bg-[#141922] border-[#263045] text-[#566074] hover:text-[#8a94a8]'
                    }`}
                  >
                    <Mouse className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    title={t('Controller umschalten (SetPerUserControllerInputEnabled)')}
                    onClick={() => onTogglePlayerInput(p.id, 'controller')}
                    className={`p-1.5 rounded-[7px] border transition-colors cursor-pointer ${
                      p.inputs.controller
                        ? 'bg-[#4ade80]/15 border-[#4ade80] text-[#4ade80]'
                        : 'bg-[#141922] border-[#263045] text-[#566074] hover:text-[#8a94a8]'
                    }`}
                  >
                    <Gamepad2 className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    title={t('Spieler entfernen')}
                    onClick={() => onRemovePlayer(p.id)}
                    className="p-1 text-[#8a94a8] hover:text-[#f87171] transition-colors cursor-pointer ml-0.5"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Divider */}
      <div className="h-[1px] bg-[#263045] shrink-0" />

      {/* Invite section */}
      <div className="flex flex-col gap-2.5 flex-1 min-h-0">
        <div className="text-[11px] font-bold text-[#8a94a8] tracking-[1px] shrink-0">
          {t('EINLADEN')}
        </div>

        <button
          type="button"
          disabled={!invitesEnabled}
          title={t(
            'Erzeugt über BCreateRemotePlayInviteAndSession einen Gast-Slot und Gast-Link'
          )}
          onClick={onCreateGuestLink}
          className="btn-primary-gradient w-full rounded-[9px] px-3.5 py-2 text-[13px] font-extrabold transition-colors cursor-pointer disabled:cursor-not-allowed shrink-0"
        >
          {t('🔗  Gast-Link erstellen')}
        </button>

        {guestLink && (
          <div className="flex flex-col gap-1.5 shrink-0">
            <div className="flex items-center gap-2">
              <input
                type="text"
                readOnly
                value={guestLink}
                onFocus={(e) => e.target.select()}
                className="flex-1 min-w-0 bg-[#0d1016] border border-[#263045] rounded-[9px] px-2.5 py-1.5 text-[12px] text-[#e8ecf3] outline-none font-mono-code"
              />
              <button
                type="button"
                onClick={onCopyGuestLink}
                className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3 py-1.5 text-[12px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer shrink-0"
              >
                {t('Kopieren')}
              </button>
            </div>
            <button
              type="button"
              onClick={onSimulateGuestJoin}
              className="flex items-center justify-center gap-1.5 text-[11px] font-semibold text-[#8a94a8] hover:text-[#e8ecf3] bg-[#1b2230] hover:bg-[#232c3d] border border-[#263045] rounded-[8px] py-1 transition-colors cursor-pointer"
            >
              <UserPlus className="w-3.5 h-3.5" />
              <span>{t('Gast beitreten lassen (Test)')}</span>
            </button>
          </div>
        )}

        {invitesEnabled ? (
          <>
            <div className="relative shrink-0">
              <input
                type="text"
                value={friendSearch}
                onChange={(e) => setFriendSearch(e.target.value)}
                placeholder={t('Freunde filtern …')}
                className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-1.5 pr-7 text-[13px] text-[#e8ecf3] placeholder-[#8a94a8] outline-none"
              />
              {friendSearch && (
                <button
                  type="button"
                  onClick={() => setFriendSearch('')}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-[#8a94a8] hover:text-[#e8ecf3] cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            <div className="flex-1 overflow-y-auto flex flex-col gap-1 pr-0.5">
              {filteredFriends.map((friend) => {
                const st = friendStateLabel(friend.state);
                const inviteState = invitedMap[friend.steamid];
                const isSent = inviteState === 'sent';
                const btnText = isSent
                  ? t('Gesendet ✓')
                  : inviteState === 'again'
                    ? t('Erneut')
                    : t('Einladen');

                return (
                  <div
                    key={friend.steamid}
                    className="flex items-center gap-2.5 px-2 py-1.5 rounded-[10px] hover:bg-[#1b2230] transition-colors"
                  >
                    <div
                      className={`w-9 h-9 rounded-full shrink-0 flex items-center justify-center text-[13px] font-extrabold text-white/90 ${
                        friend.online ? 'opacity-100' : 'opacity-45'
                      }`}
                      style={{
                        background: `linear-gradient(135deg, ${friend.avatarColors[0]}, ${friend.avatarColors[1]})`,
                      }}
                    >
                      {friend.name.slice(0, 1).toUpperCase()}
                    </div>

                    <div className="flex-1 min-w-0">
                      <div
                        className={`text-[13px] font-bold truncate ${
                          friend.online ? 'text-[#e8ecf3]' : 'text-[#8a94a8]'
                        }`}
                      >
                        {friend.name}
                      </div>
                      <div
                        className="text-[11px] truncate"
                        style={{ color: st.color }}
                      >
                        {st.text}
                      </div>
                    </div>

                    <button
                      type="button"
                      disabled={isSent}
                      onClick={() => onInviteFriend(friend)}
                      className={`rounded-[8px] px-3 py-1 text-[12px] font-bold border transition-colors shrink-0 ${
                        isSent
                          ? 'border-[#263045] text-[#566074] bg-transparent cursor-not-allowed'
                          : 'border-[#ff7a59] text-[#ff7a59] bg-transparent hover:bg-[#ff7a59] hover:text-[#1a0f08] cursor-pointer'
                      }`}
                    >
                      {btnText}
                    </button>
                  </div>
                );
              })}
            </div>
          </>
        ) : (
          <p className="text-[12px] text-[#8a94a8] leading-relaxed">
            {ipcState !== 'connected'
              ? t(
                  'Verbinde zuerst Steam IPC und starte ein Spiel oder erstelle eine RPT-Gruppe für eine AppID.'
                )
              : t(
                  'Starte ein Spiel aus der Bibliothek oder erstelle unter »Steam IPC« eine Gruppe für eine laufende AppID, um Gäste einzuladen.'
                )}
          </p>
        )}
      </div>
    </aside>
  );
};
