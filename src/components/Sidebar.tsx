import React from 'react';
import { LayoutGrid, Plug, Settings, AlignLeft, Download } from 'lucide-react';
import { APP_NAME, APP_VERSION } from '../i18n';
import type { IpcConnectionState, PageTab } from '../types';

interface SidebarProps {
  activeTab: PageTab;
  onSelectTab: (tab: PageTab) => void;
  ipcState: IpcConnectionState;
  steamClientPath: string;
  activeAppId: number | null;
  userLabel: string;
  t: (key: string, params?: Record<string, string | number>) => string;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  ipcState,
  steamClientPath,
  activeAppId,
  userLabel,
  t,
}) => {
  const navItems: { id: PageTab; label: string; icon: React.ReactNode }[] = [
    { id: 'library', label: t('Bibliothek'), icon: <LayoutGrid className="w-4 h-4" /> },
    { id: 'ipc', label: t('Steam IPC'), icon: <Plug className="w-4 h-4" /> },
    { id: 'settings', label: t('Einstellungen'), icon: <Settings className="w-4 h-4" /> },
    { id: 'logs', label: t('Logs'), icon: <AlignLeft className="w-4 h-4" /> },
  ];

  const dotColor =
    ipcState === 'connected'
      ? '#4ade80'
      : ipcState === 'connecting'
        ? '#7aa2ff'
        : '#fbbf24';

  const statusText =
    ipcState === 'connected'
      ? t('Verbunden')
      : ipcState === 'connecting'
        ? t('Verbinde …')
        : t('Getrennt');

  const libShort = steamClientPath.split('/').pop() || 'steamclient.so';

  return (
    <aside className="w-[232px] shrink-0 bg-[#141922] border-r border-[#263045] flex flex-col px-4 pt-[22px] pb-[18px] select-none">
      {/* Brand header */}
      <div className="flex items-center gap-2.5 mb-6">
        <span className="text-[#ff7a59] text-[22px] font-black leading-none tracking-tight">
          ◖◗
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-[17px] font-extrabold tracking-[0.3px] text-[#e8ecf3] leading-tight">
            {APP_NAME}
          </div>
          <div className="flex items-center gap-1.5 mt-0.5">
            <span
              title={t('Installierte Version')}
              className="text-[#ff7a59] bg-[#232c3d] rounded-[6px] px-1.5 py-[1px] text-[10px] font-extrabold leading-tight"
            >
              v{APP_VERSION}
            </span>
            <span className="text-[#8a94a8] text-[11px] truncate">
              {t('Remote Play Together')}
            </span>
          </div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex flex-col gap-1">
        {navItems.map((item) => {
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectTab(item.id)}
              className={`flex items-center gap-3 w-full text-left px-3.5 py-2.5 rounded-[10px] text-[14px] font-semibold transition-colors cursor-pointer ${
                active
                  ? 'bg-[#232c3d] text-[#e8ecf3]'
                  : 'bg-transparent text-[#8a94a8] hover:bg-[#1b2230] hover:text-[#e8ecf3]'
              }`}
            >
              <span className={active ? 'text-[#e8ecf3]' : 'text-[#8a94a8]'}>
                {item.icon}
              </span>
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="flex-1" />

      {/* Direct Linux v0.9.3 package download */}
      <a
        href="/downloads/rpt-anywhere-0.9.3.tar.gz"
        download="rpt-anywhere-0.9.3.tar.gz"
        className="btn-primary-gradient mb-3 flex items-center justify-center gap-2 rounded-[10px] px-3 py-2.5 text-[12px] font-extrabold transition-opacity hover:opacity-95"
      >
        <Download className="w-3.5 h-3.5 shrink-0" />
        <span>{t('Linux v0.9.3 (.tar.gz)')}</span>
      </a>

      {/* Steam IPC status card */}
      <button
        type="button"
        onClick={() => onSelectTab('ipc')}
        className="text-left bg-[#1b2230] hover:bg-[#232c3d] transition-colors rounded-[12px] px-3.5 py-3 flex flex-col gap-1 cursor-pointer"
      >
        <div className="text-[11px] font-bold text-[#8a94a8] tracking-[1px]">
          {t('STEAM IPC')}
        </div>
        <div className="flex items-center gap-2">
          <span
            className="w-2 h-2 rounded-full shrink-0"
            style={{ backgroundColor: dotColor }}
          />
          <span className="text-[13px] font-bold text-[#e8ecf3] truncate">
            {libShort} · {statusText}
          </span>
        </div>
        <div className="text-[11px] text-[#8a94a8] font-mono-code truncate">
          {activeAppId
            ? `AppID ${activeAppId}`
            : 'IClientRemoteClientManager'}
        </div>
        {userLabel && (
          <div className="text-[11px] text-[#8a94a8] truncate">{userLabel}</div>
        )}
      </button>

      {/* Footer version */}
      <div className="text-[11px] text-[#8a94a8] pt-2.5 px-1">
        {t('Version {version}', { version: APP_VERSION })}
      </div>
    </aside>
  );
};
