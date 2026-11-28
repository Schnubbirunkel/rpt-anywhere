import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Search, Play, X } from 'lucide-react';
import { RUNNER_BADGE_STYLE } from '../i18n';
import type { CoverTheme, Game, LibraryFilter } from '../types';
import { CoverArt } from './CoverArt';

export interface LibraryEntry {
  game: Game;
  subtitle: string;
  rpt: boolean | null;
  source: 'steam' | 'own';
  coverTheme?: CoverTheme;
}

interface LibraryPageProps {
  entries: LibraryEntry[];
  runningGameId: string | null;
  onPlay: (gameId: string) => void;
  onAttachGroupOnly: (gameId: string) => void;
  onAdd: () => void;
  onImportShortcuts: () => void;
  onEdit: (gameId: string) => void;
  onToggleFavorite: (gameId: string) => void;
  onToggleHidden: (gameId: string) => void;
  onRemove: (gameId: string) => void;
  onShowLog: (game: Game) => void;
  hasLog: (game: Game) => boolean;
  t: (key: string, params?: Record<string, string | number>) => string;
}

interface ContextMenuState {
  gameId: string;
  x: number;
  y: number;
}

export const LibraryPage: React.FC<LibraryPageProps> = ({
  entries,
  runningGameId,
  onPlay,
  onAttachGroupOnly,
  onAdd,
  onImportShortcuts,
  onEdit,
  onToggleFavorite,
  onToggleHidden,
  onRemove,
  onShowLog,
  hasLog,
  t,
}) => {
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<LibraryFilter>('all');
  const [menu, setMenu] = useState<ContextMenuState | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenu(null);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMenu(null);
    };
    window.addEventListener('mousedown', close);
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('mousedown', close);
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  const sortedEntries = useMemo(() => {
    return [...entries].sort((a, b) => {
      if (a.game.favorite !== b.game.favorite) return a.game.favorite ? -1 : 1;
      if (a.game.last_played !== b.game.last_played) {
        return b.game.last_played - a.game.last_played;
      }
      return a.game.name.toLowerCase().localeCompare(b.game.name.toLowerCase());
    });
  }, [entries]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return sortedEntries.filter((entry) => {
      if (
        q &&
        !entry.game.name.toLowerCase().includes(q) &&
        !String(entry.game.steam_appid).includes(q)
      ) {
        return false;
      }
      if (filter === 'fav') return entry.game.favorite;
      if (filter === 'own') return entry.source === 'own';
      if (filter === 'steam') return entry.source === 'steam';
      return true;
    });
  }, [sortedEntries, search, filter]);

  const steamCount = entries.filter((e) => e.source === 'steam').length;
  const ownCount = entries.length - steamCount;

  const menuEntry = menu
    ? entries.find((e) => e.game.id === menu.gameId) ?? null
    : null;

  const chips: { key: LibraryFilter; label: string }[] = [
    { key: 'all', label: t('Alle') },
    { key: 'fav', label: t('★ Favoriten') },
    { key: 'own', label: t('Eigene') },
    { key: 'steam', label: t('Steam') },
  ];

  return (
    <div className="flex flex-col h-full px-8 pt-7 pb-0 overflow-hidden">
      {/* Header row */}
      <div className="flex items-start justify-between gap-4 mb-4 shrink-0">
        <div>
          <h1 className="text-[26px] font-extrabold text-[#e8ecf3] leading-tight">
            {t('Bibliothek')}
          </h1>
          <p className="text-[13px] text-[#8a94a8] mt-0.5">
            {t('{total} Spiele · {own} eigene · {steam} aus Steam', {
              total: entries.length,
              own: ownCount,
              steam: steamCount,
            })}
          </p>
        </div>
        <div className="flex items-center gap-2.5 shrink-0">
          <button
            type="button"
            title={t('Übernimmt deine in Steam hinzugefügten Nicht-Steam-Spiele')}
            onClick={onImportShortcuts}
            className="bg-[#232c3d] hover:bg-[#2c3850] active:bg-[#1b2230] border border-[#263045] rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
          >
            {t('Steam-Verknüpfungen importieren')}
          </button>
          <button
            type="button"
            onClick={onAdd}
            className="btn-primary-gradient rounded-[9px] px-4 py-2 text-[13px] font-extrabold transition-colors cursor-pointer"
          >
            {t('＋  Spiel hinzufügen')}
          </button>
        </div>
      </div>

      {/* Search & filter bar */}
      <div className="flex items-center gap-2 mb-4 shrink-0">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-[#8a94a8] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t('Suchen …')}
            className="w-full bg-[#141922] border border-[#263045] focus:border-[#ff7a59] rounded-[11px] pl-9 pr-8 py-2 text-[14px] text-[#e8ecf3] placeholder-[#8a94a8] outline-none transition-colors"
          />
          {search && (
            <button
              type="button"
              onClick={() => setSearch('')}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a94a8] hover:text-[#e8ecf3] cursor-pointer"
              aria-label="Clear search"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {chips.map((c) => {
            const checked = filter === c.key;
            return (
              <button
                key={c.key}
                type="button"
                onClick={() => setFilter(c.key)}
                className={`rounded-[15px] px-3.5 py-1.5 text-[13px] font-semibold border transition-colors cursor-pointer ${
                  checked
                    ? 'bg-[#e8ecf3] text-[#0d1016] border-[#e8ecf3]'
                    : 'bg-transparent text-[#8a94a8] border-[#263045] hover:text-[#e8ecf3]'
                }`}
              >
                {c.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Game grid */}
      <div className="flex-1 overflow-y-auto pr-1 pb-8">
        {filtered.length === 0 ? (
          <div className="flex items-center justify-center py-16 text-center text-[#8a94a8] text-[14px]">
            {entries.length === 0
              ? t(
                  'Noch keine Spiele. Füge eins mit »＋ Spiel hinzufügen« hinzu oder zieh eine Datei ins Fenster.'
                )
              : t('Nichts gefunden.')}
          </div>
        ) : (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(235px,1fr))] gap-[18px] pt-1">
            {filtered.map((entry) => {
              const { game, subtitle, rpt, coverTheme } = entry;
              const isRunning = runningGameId === game.id;
              const badge = RUNNER_BADGE_STYLE[game.runner];
              const subText =
                game.runner === 'steam'
                  ? rpt
                    ? `${t('Steam · RPT nativ ✓')} · ${game.steam_appid}`
                    : `${t('Steam · IPC RPT ✓')} · ${game.steam_appid}`
                  : subtitle;

              return (
                <div
                  key={game.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => onPlay(game.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onPlay(game.id);
                    }
                  }}
                  onContextMenu={(e) => {
                    e.preventDefault();
                    const menuW = 245;
                    const menuH = 265;
                    const x = Math.min(e.clientX, window.innerWidth - menuW - 8);
                    const y = Math.min(e.clientY, window.innerHeight - menuH - 8);
                    setMenu({ gameId: game.id, x, y });
                  }}
                  title={`${game.name}${subText ? `\n${subText}` : ''}`}
                  className={`group relative rounded-[14px] bg-[#141922] overflow-hidden cursor-pointer transition-all duration-150 hover:-translate-y-[3px] select-none ${
                    isRunning
                      ? 'border-[1.5px] border-[#ff7a59] shadow-[0_0_0_1px_rgba(255,122,89,0.2)]'
                      : 'border border-[#263045] hover:border-[#3c4d6e]'
                  }`}
                >
                  {/* 460:215 cover area */}
                  <div className="relative aspect-[460/215] w-full overflow-hidden bg-[#1b2230]">
                    <CoverArt
                      name={game.name}
                      image={game.image}
                      theme={coverTheme ?? game.coverTheme}
                    />

                    {/* Hover play veil */}
                    <div className="absolute inset-0 bg-black/0 group-hover:bg-black/45 transition-colors flex items-center justify-center">
                      <div className="w-12 h-12 rounded-full bg-[#ff7a59] flex items-center justify-center opacity-0 scale-90 group-hover:opacity-100 group-hover:scale-100 transition-all shadow-lg">
                        <Play className="w-5 h-5 fill-[#1a0f08] text-[#1a0f08] ml-0.5" />
                      </div>
                    </div>

                    {/* Top-left badges */}
                    <div className="absolute top-2.5 left-2.5 flex items-center gap-1.5">
                      {isRunning && (
                        <span className="rounded-[6px] px-[7px] py-[2px] text-[10px] font-extrabold tracking-[0.5px] bg-[#ff7a59] text-[#1a0f08]">
                          {t('LÄUFT')}
                        </span>
                      )}
                      <span
                        className="rounded-[6px] px-[7px] py-[2px] text-[10px] font-extrabold tracking-[0.5px]"
                        style={{
                          color: badge.fg,
                          backgroundColor: `${badge.bg}eb`,
                        }}
                      >
                        {t(badge.key)}
                      </span>
                    </div>

                    {/* Favorite star */}
                    {game.favorite && (
                      <span className="absolute top-1.5 right-2.5 text-[#ffb86b] text-[16px] leading-none drop-shadow">
                        ★
                      </span>
                    )}
                  </div>

                  {/* Card footer */}
                  <div className="px-3.5 py-2.5">
                    <div className="text-[14px] font-bold text-[#e8ecf3] truncate leading-snug">
                      {game.name}
                    </div>
                    <div className="text-[11px] font-medium text-[#8a94a8] truncate mt-0.5">
                      {subText || '\u00A0'}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Right-click context menu */}
      {menu && menuEntry && (
        <div
          ref={menuRef}
          style={{ left: menu.x, top: menu.y }}
          className="fixed z-50 min-w-[235px] bg-[#1b2230] border border-[#263045] rounded-[10px] p-1.5 shadow-2xl text-[13px]"
        >
          <button
            type="button"
            onClick={() => {
              onPlay(menuEntry.game.id);
              setMenu(null);
            }}
            className="w-full text-left px-3 py-1.5 rounded-[6px] hover:bg-[#232c3d] text-[#e8ecf3] cursor-pointer"
          >
            {t('▶  Spielen + RPT-Gruppe')}
          </button>
          <button
            type="button"
            onClick={() => {
              onAttachGroupOnly(menuEntry.game.id);
              setMenu(null);
            }}
            className="w-full text-left px-3 py-1.5 rounded-[6px] hover:bg-[#232c3d] text-[#ffb86b] cursor-pointer"
          >
            {t('⚡  Nur RPT-Gruppe für AppID erstellen')}
          </button>
          <button
            type="button"
            onClick={() => {
              onEdit(menuEntry.game.id);
              setMenu(null);
            }}
            className="w-full text-left px-3 py-1.5 rounded-[6px] hover:bg-[#232c3d] text-[#e8ecf3] cursor-pointer"
          >
            {t('✎  Bearbeiten …')}
          </button>
          <button
            type="button"
            onClick={() => {
              onToggleFavorite(menuEntry.game.id);
              setMenu(null);
            }}
            className="w-full text-left px-3 py-1.5 rounded-[6px] hover:bg-[#232c3d] text-[#e8ecf3] cursor-pointer"
          >
            {menuEntry.game.favorite
              ? t('★  Favorit entfernen')
              : t('☆  Als Favorit')}
          </button>
          {hasLog(menuEntry.game) && (
            <>
              <div className="h-[1px] bg-[#263045] my-1 mx-2" />
              <button
                type="button"
                onClick={() => {
                  onShowLog(menuEntry.game);
                  setMenu(null);
                }}
                className="w-full text-left px-3 py-1.5 rounded-[6px] hover:bg-[#232c3d] text-[#e8ecf3] cursor-pointer"
              >
                {t('Log anzeigen')}
              </button>
            </>
          )}
          <div className="h-[1px] bg-[#263045] my-1 mx-2" />
          <button
            type="button"
            onClick={() => {
              onToggleHidden(menuEntry.game.id);
              setMenu(null);
            }}
            className="w-full text-left px-3 py-1.5 rounded-[6px] hover:bg-[#232c3d] text-[#e8ecf3] cursor-pointer"
          >
            {t('Ausblenden')}
          </button>
          {!menuEntry.game.id.startsWith('steam:') && (
            <button
              type="button"
              onClick={() => {
                onRemove(menuEntry.game.id);
                setMenu(null);
              }}
              className="w-full text-left px-3 py-1.5 rounded-[6px] hover:bg-[#3a1d22] text-[#ffc9c9] cursor-pointer"
            >
              {t('Entfernen')}
            </button>
          )}
        </div>
      )}
    </div>
  );
};
