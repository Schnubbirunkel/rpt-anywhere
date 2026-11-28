import React, { useEffect, useRef, useState } from 'react';

export interface LogSource {
  id: string;
  label: string;
  path: string;
  lines: string[];
  updatedAt: string;
}

interface LogsPageProps {
  sources: LogSource[];
  selectedSourceId: string;
  onSelectSource: (id: string) => void;
  onCopyLog: (content: string) => void;
  onClearLog: (id: string) => void;
  onEmergencyReset: () => void;
  t: (key: string, params?: Record<string, string | number>) => string;
}

export const LogsPage: React.FC<LogsPageProps> = ({
  sources,
  selectedSourceId,
  onSelectSource,
  onCopyLog,
  onClearLog,
  onEmergencyReset,
  t,
}) => {
  const [autoScroll, setAutoScroll] = useState(true);
  const preRef = useRef<HTMLPreElement | null>(null);

  const active =
    sources.find((s) => s.id === selectedSourceId) ?? sources[0];
  const content = active ? active.lines.join('\n') : '';
  const sizeKb = (new Blob([content]).size / 1024).toFixed(1);

  useEffect(() => {
    if (autoScroll && preRef.current) {
      preRef.current.scrollTop = preRef.current.scrollHeight;
    }
  }, [content, autoScroll, selectedSourceId]);

  return (
    <div className="flex flex-col h-full px-8 pt-7 pb-6 gap-3 overflow-hidden">
      {/* Header */}
      <div className="flex items-end justify-between gap-4 shrink-0">
        <div>
          <h1 className="text-[26px] font-extrabold text-[#e8ecf3] leading-tight">
            {t('Logs')}
          </h1>
          <p className="text-[13px] text-[#8a94a8] mt-0.5">
            {t(
              'Wird live aktualisiert. Zeigt alle IPC-Aufrufe an steamclient.so und Spiel-Ausgaben.'
            )}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => onCopyLog(content)}
            className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
          >
            {t('Kopieren')}
          </button>
          <button
            type="button"
            onClick={() => active && onClearLog(active.id)}
            className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
          >
            {t('Leeren')}
          </button>
          <button
            type="button"
            onClick={onEmergencyReset}
            className="bg-[#3a1d22] hover:bg-[#4a232a] border border-[#5b2a31] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#ffc9c9] transition-colors cursor-pointer"
          >
            {t('Reset')}
          </button>
        </div>
      </div>

      {/* Source selector */}
      <select
        value={active?.id ?? ''}
        onChange={(e) => onSelectSource(e.target.value)}
        className="w-full bg-[#0d1016] border border-[#263045] focus:border-[#ff7a59] rounded-[9px] px-3 py-2 text-[13px] text-[#e8ecf3] outline-none cursor-pointer shrink-0"
      >
        {sources.map((src) => (
          <option key={src.id} value={src.id} className="bg-[#1b2230]">
            {src.label}
          </option>
        ))}
      </select>

      {/* Log output */}
      <pre
        ref={preRef}
        className="flex-1 min-h-0 overflow-auto font-mono-code text-[12px] leading-relaxed bg-[#0d1016] border border-[#263045] rounded-[8px] p-3 text-[#e8ecf3] whitespace-pre select-text"
      >
        {content || '# (empty)'}
      </pre>

      {/* Footer */}
      <div className="flex items-center justify-between gap-4 shrink-0">
        <div className="text-[12px] text-[#8a94a8] truncate">
          {active
            ? `${active.path}  ·  ${sizeKb} KB  ·  ${active.updatedAt}`
            : ''}
        </div>
        <label className="flex items-center gap-2 text-[12px] text-[#e8ecf3] cursor-pointer select-none shrink-0">
          <input
            type="checkbox"
            checked={autoScroll}
            onChange={(e) => setAutoScroll(e.target.checked)}
            className="w-4 h-4 accent-[#ff7a59] rounded cursor-pointer"
          />
          <span>{t('Automatisch mitscrollen')}</span>
        </label>
      </div>
    </div>
  );
};
