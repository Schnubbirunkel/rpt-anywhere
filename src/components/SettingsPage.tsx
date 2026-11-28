import React from 'react';
import { APP_NAME, LANGUAGES } from '../i18n';
import type { AppConfig, Language, ProtonTool } from '../types';

interface SettingsPageProps {
  config: AppConfig;
  protonTools: ProtonTool[];
  hiddenCount: number;
  onUpdateConfig: (patch: Partial<AppConfig>) => void;
  onRestoreHidden: () => void;
  onOpenFolderHint: (path: string) => void;
  onEmergencyReset: () => void;
  t: (key: string, params?: Record<string, string | number>) => string;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({
  config,
  protonTools,
  hiddenCount,
  onUpdateConfig,
  onRestoreHidden,
  onOpenFolderHint,
  onEmergencyReset,
  t,
}) => {
  const detectedRoot = config.steam_root || '/home/alex/.local/share/Steam';

  return (
    <div className="h-full overflow-y-auto px-8 pt-7 pb-10">
      <div className="max-w-3xl flex flex-col gap-4">
        <h1 className="text-[26px] font-extrabold text-[#e8ecf3] leading-tight">
          {t('Einstellungen')}
        </h1>

        {/* Language */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2.5">
          <h2 className="text-[17px] font-bold text-[#e8ecf3]">
            Language / Sprache
          </h2>
          <select
            value={config.language}
            onChange={(e) =>
              onUpdateConfig({ language: e.target.value as Language })
            }
            className="w-full max-w-xs bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[13px] text-[#e8ecf3] outline-none cursor-pointer"
          >
            {(Object.entries(LANGUAGES) as [Language, string][]).map(
              ([code, native]) => (
                <option key={code} value={code} className="bg-[#1b2230]">
                  {native}
                </option>
              )
            )}
          </select>
        </section>

        {/* Default Guest Input Permissions */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2.5">
          <h2 className="text-[17px] font-bold text-[#e8ecf3]">
            {t('Standard-Eingaben für neue Gäste')}
          </h2>
          <p className="text-[12px] text-[#8a94a8]">
            {t(
              'Wird beim Beitritt automatisch über SetPerUser{Keyboard,Mouse,Controller}InputEnabled gesetzt.'
            )}
          </p>
          <div className="flex flex-wrap gap-5 pt-0.5">
            <label className="flex items-center gap-2 text-[13px] text-[#e8ecf3] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={config.default_guest_inputs.keyboard}
                onChange={(e) =>
                  onUpdateConfig({
                    default_guest_inputs: {
                      ...config.default_guest_inputs,
                      keyboard: e.target.checked,
                    },
                  })
                }
                className="w-4 h-4 accent-[#ff7a59] rounded cursor-pointer"
              />
              <span>{t('Tastatur erlauben')}</span>
            </label>
            <label className="flex items-center gap-2 text-[13px] text-[#e8ecf3] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={config.default_guest_inputs.mouse}
                onChange={(e) =>
                  onUpdateConfig({
                    default_guest_inputs: {
                      ...config.default_guest_inputs,
                      mouse: e.target.checked,
                    },
                  })
                }
                className="w-4 h-4 accent-[#ff7a59] rounded cursor-pointer"
              />
              <span>{t('Maus erlauben')}</span>
            </label>
            <label className="flex items-center gap-2 text-[13px] text-[#e8ecf3] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={config.default_guest_inputs.controller}
                onChange={(e) =>
                  onUpdateConfig({
                    default_guest_inputs: {
                      ...config.default_guest_inputs,
                      controller: e.target.checked,
                    },
                  })
                }
                className="w-4 h-4 accent-[#ff7a59] rounded cursor-pointer"
              />
              <span>{t('Controller erlauben')}</span>
            </label>
          </div>
        </section>

        {/* Library & IPC Automation */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2.5">
          <h2 className="text-[17px] font-bold text-[#e8ecf3]">
            {t('Bibliothek')}
          </h2>
          <label className="flex items-center gap-2.5 text-[13px] text-[#e8ecf3] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={config.show_steam_games}
              onChange={(e) =>
                onUpdateConfig({ show_steam_games: e.target.checked })
              }
              className="w-4 h-4 accent-[#ff7a59] rounded cursor-pointer"
            />
            <span>{t('Installierte Steam-Spiele in der Bibliothek anzeigen')}</span>
          </label>
          <label className="flex items-center gap-2.5 text-[13px] text-[#e8ecf3] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={config.auto_create_rpt_group}
              onChange={(e) =>
                onUpdateConfig({ auto_create_rpt_group: e.target.checked })
              }
              className="w-4 h-4 accent-[#ff7a59] rounded cursor-pointer"
            />
            <span>
              {t(
                'Beim Spielstart automatisch BCreateRemotePlayGroup(AppID) aufrufen'
              )}
            </span>
          </label>
          <label className="flex items-center gap-2.5 text-[13px] text-[#e8ecf3] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={config.auto_disband_on_exit}
              onChange={(e) =>
                onUpdateConfig({ auto_disband_on_exit: e.target.checked })
              }
              className="w-4 h-4 accent-[#ff7a59] rounded cursor-pointer"
            />
            <span>
              {t(
                'Beim Beenden des Spiels RPT-Gruppe automatisch auflösen (DisbandRemotePlayTogetherGroup)'
              )}
            </span>
          </label>
          {hiddenCount > 0 && (
            <div className="pt-1">
              <button
                type="button"
                onClick={onRestoreHidden}
                className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3.5 py-1.5 text-[12px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
              >
                {t('Ausgeblendete Spiele zurücksetzen ({count})', {
                  count: hiddenCount,
                })}
              </button>
            </div>
          )}
        </section>

        {/* Proton */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2">
          <h2 className="text-[17px] font-bold text-[#e8ecf3]">
            {t('Proton')}
          </h2>
          <p className="text-[12px] text-[#8a94a8]">
            {t('Standard für Windows-Spiele, die nicht aus Steam stammen.')}
          </p>
          <select
            value={config.default_proton}
            onChange={(e) =>
              onUpdateConfig({ default_proton: e.target.value })
            }
            className="w-full max-w-sm bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[13px] text-[#e8ecf3] outline-none cursor-pointer mt-1"
          >
            <option value="" className="bg-[#1b2230]">
              {t('Neueste installierte Version')}
            </option>
            {protonTools.map((tool) => (
              <option
                key={tool.internal}
                value={tool.internal}
                className="bg-[#1b2230]"
              >
                {tool.name}
              </option>
            ))}
          </select>
        </section>

        {/* Steam & steamclient.so */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2.5">
          <h2 className="text-[17px] font-bold text-[#e8ecf3]">{t('Steam')}</h2>
          <div>
            <p className="text-[12px] text-[#8a94a8] mb-1">
              {t('Steam-Ordner (leer = automatisch)')}
            </p>
            <input
              type="text"
              value={config.steam_root}
              onChange={(e) => onUpdateConfig({ steam_root: e.target.value })}
              placeholder="/home/alex/.local/share/Steam"
              className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[13px] text-[#e8ecf3] placeholder-[#8a94a8] outline-none"
            />
            <p className="text-[11px] text-[#8a94a8] mt-1">
              {t('Erkannt: {root}', { root: detectedRoot })}
            </p>
          </div>
          <div>
            <p className="text-[12px] text-[#8a94a8] mb-1">
              {t('steamclient.so Pfad')}
            </p>
            <input
              type="text"
              value={config.steamclient_path}
              onChange={(e) =>
                onUpdateConfig({ steamclient_path: e.target.value })
              }
              className="w-full font-mono-code text-[12px] bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[#e8ecf3] outline-none"
            />
          </div>
        </section>

        {/* Files */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2.5">
          <h2 className="text-[17px] font-bold text-[#e8ecf3]">
            {t('Dateien')}
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => onOpenFolderHint('~/.config/rpt-anywhere')}
              className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
            >
              {t('Konfiguration öffnen')}
            </button>
            <button
              type="button"
              onClick={() =>
                onOpenFolderHint('~/.local/share/rpt-anywhere/prefixes')
              }
              className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
            >
              {t('Prefixe öffnen')}
            </button>
            <button
              type="button"
              onClick={() => onOpenFolderHint('~/.cache/rpt-anywhere/logs')}
              className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
            >
              {t('Logs öffnen')}
            </button>
          </div>
        </section>

        {/* Troubleshooting */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2.5">
          <h2 className="text-[17px] font-bold text-[#e8ecf3]">
            {t('Fehlerbehebung')}
          </h2>
          <p className="text-[12px] text-[#8a94a8] leading-relaxed">
            {t(
              'Hängt eine Remote-Play-Gruppe oder blockiert ein Prozess? Ruft DisbandRemotePlayTogetherGroup() auf und setzt die IPC-Verbindung sauber zurück.'
            )}
          </p>
          <div>
            <button
              type="button"
              onClick={onEmergencyReset}
              className="bg-[#3a1d22] hover:bg-[#4a232a] border border-[#5b2a31] rounded-[9px] px-4 py-2 text-[13px] font-semibold text-[#ffc9c9] transition-colors cursor-pointer"
            >
              {t('RPT-Gruppe auflösen & IPC zurücksetzen')}
            </button>
          </div>
        </section>

        {/* About */}
        <section className="bg-[#141922] border border-[#263045] rounded-[14px] px-[18px] py-4 flex flex-col gap-2">
          <h2 className="text-[17px] font-bold text-[#e8ecf3]">{APP_NAME}</h2>
          <p className="text-[12px] text-[#8a94a8] leading-relaxed">
            {t('about_text')}
          </p>
        </section>
      </div>
    </div>
  );
};
