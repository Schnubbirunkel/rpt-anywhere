import React, { useState } from 'react';
import { CheckCircle2, Circle, Download, RefreshCw, Zap } from 'lucide-react';
import {
  IPC_ENGINE_INTERFACE,
  IPC_RCM_INTERFACE,
  STEAMCLIENT_CANDIDATE_PATHS,
} from '../ipc/steamIpc';
import type {
  AppConfig,
  IpcConnectionState,
  IpcMethodResolution,
  SteamApp,
} from '../types';

interface SteamIpcPageProps {
  config: AppConfig;
  ipcState: IpcConnectionState;
  methods: IpcMethodResolution[];
  steamApps: SteamApp[];
  onUpdateSteamClientPath: (path: string) => void;
  onAutoDetectLib: () => void;
  onConnectIpc: () => void;
  onDisconnectIpc: () => void;
  onReResolveSymbols: () => void;
  onCreateGroupByAppId: (appId: number, name?: string) => void;
  t: (key: string, params?: Record<string, string | number>) => string;
}

export const SteamIpcPage: React.FC<SteamIpcPageProps> = ({
  config,
  ipcState,
  methods,
  steamApps,
  onUpdateSteamClientPath,
  onAutoDetectLib,
  onConnectIpc,
  onDisconnectIpc,
  onReResolveSymbols,
  onCreateGroupByAppId,
  t,
}) => {
  const [selectedAppId, setSelectedAppId] = useState<string>('1868140');
  const [customAppId, setCustomAppId] = useState<string>('1868140');

  const handleAttach = (e: React.FormEvent) => {
    e.preventDefault();
    const numeric = Number(customAppId.trim());
    if (!Number.isFinite(numeric) || numeric <= 0) {
      onCreateGroupByAppId(0);
      return;
    }
    const matched = steamApps.find((a) => a.appid === numeric);
    onCreateGroupByAppId(numeric, matched?.name);
  };

  return (
    <div className="h-full overflow-y-auto px-8 pt-7 pb-10">
      <div className="max-w-3xl flex flex-col gap-4">
        <h1 className="text-[26px] font-extrabold text-[#e8ecf3] leading-tight">
          {t('Steam IPC')}
        </h1>
        <p className="text-[13px] text-[#8a94a8] leading-relaxed">
          {t('ipc_intro')}
        </p>

        {/* Native Linux v0.9.3 Download Card */}
        <section className="bg-[#141922] border border-[#ff7a59]/45 rounded-[14px] px-[18px] py-4 flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[17px] font-bold text-[#e8ecf3]">
              {t('Linux-Paket v0.9.3 herunterladen')}
            </h2>
            <a
              href="/downloads/rpt-anywhere-0.9.3.tar.gz"
              download="rpt-anywhere-0.9.3.tar.gz"
              className="btn-primary-gradient flex items-center gap-2 rounded-[9px] px-4 py-2 text-[13px] font-extrabold transition-opacity hover:opacity-95"
            >
              <Download className="w-4 h-4 shrink-0" />
              <span>{t('rpt-anywhere-0.9.3.tar.gz herunterladen')}</span>
            </a>
          </div>
          <p className="text-[12px] text-[#8a94a8] leading-relaxed">
            {t(
              'Native Linux-Version (Python + PySide6): Donor-Einladungen laufen wieder direkt über die In-Game-Steamworks-API des Donor-Agents (Gäste treten dem echten RPT-Raum bei statt auf „Bitte warten“ zu hängen), Wayland-Fix für „Aus einem Ordner …“ sowie direkter Proton-Start für Faugus, Kisel & Recomp.'
            )}
          </p>
          <pre className="font-mono-code text-[11px] bg-[#0d1016] border border-[#263045] rounded-[9px] px-3 py-2.5 text-[#cfd8e8] overflow-x-auto leading-relaxed">
{`tar xzf rpt-anywhere-0.9.3.tar.gz && cd rpt-anywhere-0.9.3
./install.sh && rpt-anywhere`}
          </pre>
        </section>

        {/* Step 1: steamclient.so library */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[17px] font-bold text-[#e8ecf3]">
              {t('① Steam-Client Bibliothek (steamclient.so)')}
            </h2>
            <span
              className={`rounded-[6px] px-2 py-0.5 text-[11px] font-bold ${
                ipcState === 'connected'
                  ? 'bg-[#4ade80]/15 text-[#4ade80]'
                  : ipcState === 'connecting'
                    ? 'bg-[#7aa2ff]/15 text-[#7aa2ff]'
                    : 'bg-[#fbbf24]/15 text-[#fbbf24]'
              }`}
            >
              {ipcState === 'connected'
                ? t('Verbunden')
                : ipcState === 'connecting'
                  ? t('Verbinde …')
                  : t('Getrennt')}
            </span>
          </div>

          <p className="text-[12px] text-[#8a94a8] leading-relaxed">
            {t(
              'Pfad zur 64-Bit-Bibliothek des laufenden Steam-Clients (per dlopen() geladen).'
            )}
          </p>

          <input
            type="text"
            value={config.steamclient_path}
            onChange={(e) => onUpdateSteamClientPath(e.target.value)}
            className="w-full font-mono-code text-[12px] bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[#e8ecf3] outline-none"
          />

          <div className="flex flex-wrap gap-1.5">
            {STEAMCLIENT_CANDIDATE_PATHS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => onUpdateSteamClientPath(p)}
                className={`font-mono-code text-[11px] rounded-[7px] px-2.5 py-1 border transition-colors cursor-pointer ${
                  config.steamclient_path === p
                    ? 'bg-[#232c3d] border-[#ff7a59] text-[#e8ecf3]'
                    : 'bg-[#0d1016] border-[#263045] text-[#8a94a8] hover:text-[#e8ecf3]'
                }`}
              >
                {p}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-0.5">
            <button
              type="button"
              onClick={onAutoDetectLib}
              className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
            >
              {t('Automatisch erkennen')}
            </button>
            {ipcState === 'connected' ? (
              <>
                <button
                  type="button"
                  onClick={onConnectIpc}
                  className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
                >
                  {t('Neu verbinden')}
                </button>
                <button
                  type="button"
                  onClick={onDisconnectIpc}
                  className="bg-[#3a1d22] hover:bg-[#4a232a] border border-[#5b2a31] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#ffc9c9] transition-colors cursor-pointer"
                >
                  {t('Trennen')}
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={onConnectIpc}
                className="btn-primary-gradient rounded-[9px] px-4 py-2 text-[13px] font-extrabold transition-colors cursor-pointer"
              >
                {t('Mit Steam IPC verbinden')}
              </button>
            )}
          </div>
        </section>

        {/* Step 2: Dynamic method resolution */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[17px] font-bold text-[#e8ecf3]">
              {t('② Dynamische Methoden-Auflösung (IClientRemoteClientManager)')}
            </h2>
            <button
              type="button"
              onClick={onReResolveSymbols}
              className="flex items-center gap-1.5 bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[8px] px-3 py-1.5 text-[12px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer shrink-0"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>{t('Symbole neu auflösen')}</span>
            </button>
          </div>

          <p className="text-[12px] text-[#8a94a8] leading-relaxed">
            {t(
              'Alle benötigten internen Methoden werden beim Verbinden per Symbolnamen statt über feste VTable-Indizes aufgelöst — robust gegen Steam-Client-Updates.'
            )}
          </p>

          <div className="font-mono-code text-[11px] bg-[#0d1016] border border-[#263045] rounded-[8px] px-3 py-2 text-[#8a94a8]">
            CreateInterface(&quot;{IPC_ENGINE_INTERFACE}&quot;) →{' '}
            <span className="text-[#e8ecf3]">{IPC_RCM_INTERFACE}</span>
          </div>

          <div className="flex flex-col gap-1.5">
            {methods.map((m) => (
              <div
                key={m.name}
                className="bg-[#0d1016] border border-[#263045] rounded-[10px] px-3 py-2.5 flex items-start justify-between gap-3"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    {m.resolved ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-[#4ade80] shrink-0" />
                    ) : (
                      <Circle className="w-3.5 h-3.5 text-[#566074] shrink-0" />
                    )}
                    <span className="font-mono-code text-[12px] font-semibold text-[#e8ecf3] truncate">
                      {m.name}
                    </span>
                  </div>
                  <div className="text-[11px] text-[#8a94a8] mt-0.5 pl-5.5">
                    {t(m.roleKey)}
                  </div>
                </div>
                <div className="text-right shrink-0">
                  <div
                    className={`text-[11px] font-bold ${
                      m.resolved ? 'text-[#4ade80]' : 'text-[#8a94a8]'
                    }`}
                  >
                    {m.resolved ? t('Aufgelöst') : t('Nicht verbunden')}
                  </div>
                  <div className="font-mono-code text-[10px] text-[#8a94a8] mt-0.5">
                    {m.resolvedAddress}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Step 3: Direct attach by AppID */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-3">
          <h2 className="text-[17px] font-bold text-[#e8ecf3]">
            {t('③ Direkt an laufendes Spiel andocken (BCreateRemotePlayGroup)')}
          </h2>
          <p className="text-[12px] text-[#8a94a8] leading-relaxed">
            {t(
              'Läuft ein Spiel bereits (z. B. Dave the Diver direkt über Steam)? Wähle das Spiel oder gib seine AppID ein, um sofort eine Remote-Play-Together-Gruppe dafür zu erstellen.'
            )}
          </p>

          <form
            onSubmit={handleAttach}
            className="flex flex-wrap items-center gap-2"
          >
            <select
              value={selectedAppId}
              onChange={(e) => {
                setSelectedAppId(e.target.value);
                if (e.target.value) setCustomAppId(e.target.value);
              }}
              className="flex-1 min-w-[200px] bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[13px] text-[#e8ecf3] outline-none cursor-pointer"
            >
              <option value="" className="bg-[#1b2230]">
                {t('Spiel wählen …')}
              </option>
              {steamApps.map((app) => (
                <option
                  key={app.appid}
                  value={String(app.appid)}
                  className="bg-[#1b2230]"
                >
                  {app.name} ({app.appid})
                </option>
              ))}
            </select>

            <input
              type="text"
              value={customAppId}
              onChange={(e) => setCustomAppId(e.target.value)}
              placeholder={t('AppID (z. B. 1868140)')}
              className="w-[165px] font-mono-code bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[13px] text-[#e8ecf3] placeholder-[#8a94a8] outline-none"
            />

            <button
              type="submit"
              className="btn-primary-gradient flex items-center gap-1.5 rounded-[9px] px-4 py-2 text-[13px] font-extrabold transition-colors cursor-pointer"
            >
              <Zap className="w-4 h-4" />
              <span>{t('RPT-Gruppe erstellen')}</span>
            </button>
          </form>
        </section>
      </div>
    </div>
  );
};
