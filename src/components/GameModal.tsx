import React, { useState } from 'react';
import { RUNNER_LABELS } from '../i18n';
import type { Game, ProtonTool, RunnerType } from '../types';

export function guessRunnerFromPath(path: string): RunnerType {
  const low = path.toLowerCase();
  if (
    low.endsWith('.exe') ||
    low.endsWith('.bat') ||
    low.endsWith('.msi') ||
    low.endsWith('.lnk')
  ) {
    return 'proton';
  }
  if (
    low.endsWith('.sh') ||
    low.endsWith('.x86_64') ||
    low.endsWith('.appimage')
  ) {
    return 'native';
  }
  return path.includes(' ') ? 'command' : 'native';
}

interface GameModalProps {
  game: Game;
  isNew: boolean;
  protonTools: ProtonTool[];
  steamLaunchOptions?: string;
  onCancel: () => void;
  onSave: (updated: Game) => void;
  t: (key: string, params?: Record<string, string | number>) => string;
}

export const GameModal: React.FC<GameModalProps> = ({
  game,
  isNew,
  protonTools,
  steamLaunchOptions = '',
  onCancel,
  onSave,
  t,
}) => {
  const isSteam = game.runner === 'steam';
  const [name, setName] = useState(game.name);
  const [runner, setRunner] = useState<RunnerType>(game.runner);
  const [exe, setExe] = useState(game.exe);
  const [args, setArgs] = useState(game.args);
  const [workdir, setWorkdir] = useState(game.workdir);
  const [proton, setProton] = useState(game.proton);
  const [prefix, setPrefix] = useState(game.prefix);
  const [steamAppId, setSteamAppId] = useState(
    game.steam_appid ? String(game.steam_appid) : ''
  );
  const [image, setImage] = useState(game.image);
  const [envText, setEnvText] = useState(
    Object.entries(game.env)
      .map(([k, v]) => `${k}=${v}`)
      .join('\n')
  );
  const [steamOptions, setSteamOptions] = useState(game.steam_options);
  const [error, setError] = useState('');

  const handleExeChange = (val: string) => {
    setExe(val);
    setError('');
    if (!name.trim() && val.trim() && runner !== 'command') {
      const base = val.split(/[\\/]/).pop() ?? val;
      const stem = base.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ');
      const titled = stem.replace(/\b\w/g, (c) => c.toUpperCase());
      setName(titled);
    }
    if (!isSteam && val.trim() && (runner === 'native' || runner === 'proton')) {
      const guessed = guessRunnerFromPath(val);
      if (guessed === 'native' || guessed === 'proton') {
        setRunner(guessed);
      }
    }
  };

  const handleImageUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setImage(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (runner !== 'steam' && !exe.trim()) {
      setError(t('Bitte ein Programm bzw. einen Befehl angeben.'));
      return;
    }
    const env: Record<string, string> = {};
    for (const line of envText.split('\n')) {
      const idx = line.indexOf('=');
      if (idx > 0) {
        const k = line.slice(0, idx).trim();
        const v = line.slice(idx + 1).trim();
        if (k) env[k] = v;
      }
    }
    const parsedAppId = Number(steamAppId.trim());
    onSave({
      ...game,
      name: name.trim() || t('Unbenannt'),
      runner,
      exe: exe.trim(),
      args: args.trim(),
      workdir: workdir.trim(),
      proton,
      prefix: prefix.trim(),
      steam_appid:
        Number.isFinite(parsedAppId) && parsedAppId > 0
          ? Math.floor(parsedAppId)
          : game.steam_appid,
      image: image.trim(),
      env,
      steam_options: steamOptions,
    });
  };

  const showProton = runner === 'proton' || runner === 'steam';
  const showPrefix = runner === 'proton' || runner === 'wine' || runner === 'steam';
  const runnerHint = t(`hint_${runner}`);

  const availableRunners: RunnerType[] = isSteam
    ? ['steam']
    : ['native', 'proton', 'wine', 'command'];

  return (
    <div
      className="fixed inset-0 z-50 bg-black/65 flex items-center justify-center p-4"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-[640px] max-h-[90vh] overflow-y-auto bg-[#141922] border border-[#263045] rounded-[14px] px-7 py-5 shadow-2xl flex flex-col gap-3.5"
      >
        <h2 className="text-[17px] font-bold text-[#e8ecf3]">
          {isNew
            ? t('Spiel hinzufügen')
            : t('{name} bearbeiten', { name: game.name })}
        </h2>

        <div className="grid grid-cols-[125px_1fr] items-center gap-x-3.5 gap-y-2.5 text-[13px]">
          <label className="text-right text-[#e8ecf3]">{t('Name')}</label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoFocus
            className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[#e8ecf3] outline-none"
          />

          <label className="text-right text-[#e8ecf3]">{t('Starten mit')}</label>
          <select
            value={runner}
            disabled={isSteam}
            onChange={(e) => setRunner(e.target.value as RunnerType)}
            className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] disabled:opacity-60 rounded-[9px] px-3 py-2 text-[#e8ecf3] outline-none"
          >
            {availableRunners.map((r) => (
              <option key={r} value={r} className="bg-[#1b2230]">
                {t(RUNNER_LABELS[r])}
              </option>
            ))}
          </select>

          <label className="text-right text-[#e8ecf3]">
            {runner === 'command' ? t('Befehl') : t('Programm')}
          </label>
          <input
            type="text"
            value={exe}
            onChange={(e) => handleExeChange(e.target.value)}
            placeholder={
              isSteam
                ? t('leer = automatisch aus Steam')
                : t('/pfad/zum/spiel  oder  /pfad/zum/Spiel.exe')
            }
            className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[#e8ecf3] placeholder-[#8a94a8] outline-none"
          />

          <label className="text-right text-[#e8ecf3]">
            {t('Steam AppID')}
          </label>
          <input
            type="text"
            value={steamAppId}
            disabled={isSteam}
            onChange={(e) => setSteamAppId(e.target.value)}
            placeholder={t('leer = automatisch generierte Shortcut-AppID')}
            className="w-full font-mono-code bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] disabled:opacity-60 rounded-[9px] px-3 py-2 text-[#e8ecf3] placeholder-[#8a94a8] outline-none"
          />

          <label className="text-right text-[#e8ecf3]">{t('Argumente')}</label>
          <input
            type="text"
            value={args}
            onChange={(e) => setArgs(e.target.value)}
            placeholder={t('z. B. -windowed -nosplash')}
            className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[#e8ecf3] placeholder-[#8a94a8] outline-none"
          />

          <label className="text-right text-[#e8ecf3]">
            {t('Arbeitsordner')}
          </label>
          <input
            type="text"
            value={workdir}
            onChange={(e) => setWorkdir(e.target.value)}
            placeholder={t('leer = Ordner der Datei')}
            className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[#e8ecf3] placeholder-[#8a94a8] outline-none"
          />

          {showProton && (
            <>
              <label className="text-right text-[#e8ecf3]">
                {t('Proton-Version')}
              </label>
              <select
                value={proton}
                onChange={(e) => setProton(e.target.value)}
                className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[#e8ecf3] outline-none"
              >
                <option value="" className="bg-[#1b2230]">
                  {t('Standard')}
                </option>
                {protonTools.map((pt) => (
                  <option
                    key={pt.internal}
                    value={pt.internal}
                    className="bg-[#1b2230]"
                  >
                    {pt.name}
                  </option>
                ))}
              </select>
            </>
          )}

          {showPrefix && (
            <>
              <label className="text-right text-[#e8ecf3]">{t('Prefix')}</label>
              <input
                type="text"
                value={prefix}
                onChange={(e) => setPrefix(e.target.value)}
                placeholder={t('leer = automatisch')}
                className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[#e8ecf3] placeholder-[#8a94a8] outline-none"
              />
            </>
          )}

          <label className="text-right text-[#e8ecf3]">{t('Cover')}</label>
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={image}
              onChange={(e) => setImage(e.target.value)}
              placeholder={t('optional: eigenes Coverbild (460×215)')}
              className="flex-1 min-w-0 bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[#e8ecf3] placeholder-[#8a94a8] outline-none"
            />
            <label className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3 py-2 text-[12px] font-semibold text-[#e8ecf3] cursor-pointer shrink-0">
              {t('Datei wählen …')}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={handleImageUpload}
                className="hidden"
              />
            </label>
          </div>

          <label className="text-right text-[#e8ecf3] self-start pt-2">
            {t('Umgebung')}
          </label>
          <textarea
            rows={3}
            value={envText}
            onChange={(e) => setEnvText(e.target.value)}
            placeholder={t(
              'Umgebungsvariablen, eine pro Zeile\nz. B. DXVK_HUD=fps'
            )}
            className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[12px] font-mono-code text-[#e8ecf3] placeholder-[#8a94a8] outline-none resize-none"
          />

          {isSteam && (
            <>
              <div />
              <div className="flex flex-col gap-1">
                <label className="flex items-center gap-2 text-[12px] text-[#e8ecf3] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={steamOptions}
                    onChange={(e) => setSteamOptions(e.target.checked)}
                    className="w-4 h-4 accent-[#ff7a59] rounded cursor-pointer"
                  />
                  <span>{t('Steam-Startoptionen des Spiels übernehmen')}</span>
                </label>
                <div className="text-[11px] text-[#8a94a8] pl-6 font-mono-code">
                  {steamLaunchOptions || t('(keine gesetzt)')}
                </div>
              </div>
            </>
          )}
        </div>

        <p
          className={`text-[12px] leading-relaxed ${
            error ? 'text-[#f87171]' : 'text-[#8a94a8]'
          }`}
        >
          {error || runnerHint}
        </p>

        <div className="flex items-center justify-end gap-2.5 pt-1">
          <button
            type="button"
            onClick={onCancel}
            className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-4 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
          >
            {t('Abbrechen')}
          </button>
          <button
            type="submit"
            className="btn-primary-gradient rounded-[9px] px-4 py-2 text-[13px] font-extrabold transition-colors cursor-pointer"
          >
            {t('Speichern')}
          </button>
        </div>
      </form>
    </div>
  );
};
