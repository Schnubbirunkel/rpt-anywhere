"""Library, setup and settings pages + the right-hand session panel."""
from __future__ import annotations

import html
import os
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QMenu, QMessageBox, QPlainTextEdit, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from .. import __version__
from .. import config as cfgmod
from ..log import log
from ..steam_lib import Steam, libsteam_api_score
from . import style as S
from .widgets import Dot, FlowLayout, FriendRow, GameCard, divider, label
from ..i18n import N_, _


def launcher_path() -> str:
    p = os.environ.get("RPTA_LAUNCHER")
    if p and os.path.exists(p):
        return p
    w = shutil.which("rpt-anywhere")
    if w:
        return w
    return str(Path(__file__).resolve().parents[2] / "bin" / "rpt-anywhere")


def donor_launch_options() -> str:
    return f'"{launcher_path()}" --donor -- %command%'


def card(obj="Card") -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName(obj)
    v = QVBoxLayout(f)
    v.setContentsMargins(18, 16, 18, 16)
    v.setSpacing(10)
    return f, v


def scroll(widget: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setWidget(widget)
    sa.setFrameShape(QFrame.NoFrame)
    return sa


# =========================================================================== #
class LibraryPage(QWidget):
    play = Signal(str)
    menu = Signal(str, QPoint)
    add = Signal()
    import_shortcuts = Signal()
    import_from = Signal(str)          # key of importers.IMPORTERS or "all"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cards: dict[str, GameCard] = {}
        self.meta: dict[str, dict] = {}
        v = QVBoxLayout(self)
        v.setContentsMargins(34, 28, 34, 0)
        v.setSpacing(16)

        top = QHBoxLayout()
        tcol = QVBoxLayout()
        tcol.setSpacing(2)
        tcol.addWidget(label(_('Bibliothek'), "H1"))
        self.count = label(_('Lade Spiele …'), "Muted")
        tcol.addWidget(self.count)
        top.addLayout(tcol, 1)
        imp = QPushButton(_('Spiele importieren'))
        imp.setToolTip(_('Übernimmt installierte Spiele aus Heroic, Lutris oder deine Nicht-Steam-Spiele aus Steam'))
        menu = QMenu(imp)
        menu.addAction(_('Aus allen gefundenen Launchern'), lambda: self.import_from.emit("all"))
        menu.addSeparator()
        menu.addAction(_('Aus Heroic (GOG, Epic, Amazon)'), lambda: self.import_from.emit("heroic"))
        menu.addAction(_('Aus Lutris'), lambda: self.import_from.emit("lutris"))
        menu.addAction(_('Aus Faugus Launcher'), lambda: self.import_from.emit("faugus"))
        menu.addAction(_('Aus Kisel'), lambda: self.import_from.emit("kisel"))
        menu.addAction(_('Aus Xodus Nexus (Xbox/Game Pass)'), lambda: self.import_from.emit("nexus"))
        menu.addAction(_('Aus Recomp Launcher'), lambda: self.import_from.emit("recomp"))
        menu.addSeparator()
        menu.addAction(_('Aus einem Ordner … (z. B. eigener Recomp- oder Kisel-Ordner)'), lambda: self.import_from.emit("folder"))
        menu.addAction(_('Nicht-Steam-Spiele aus Steam'), lambda: self.import_shortcuts.emit())
        imp.setMenu(menu)
        addb = QPushButton(_('＋  Spiel hinzufügen'))
        addb.setObjectName("Primary")
        addb.clicked.connect(self.add)
        top.addWidget(imp)
        top.addWidget(addb)
        v.addLayout(top)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText(_('Suchen …'))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        mag = QLabel("⌕", self.search)
        mag.setStyleSheet(f"color:{S.MUTED}; font-size:18px; background:transparent;")
        mag.move(12, 6)
        bar.addWidget(self.search, 1)
        self.group = QButtonGroup(self)
        for i, (key, text) in enumerate((("all", N_("Alle")), ("fav", N_("★ Favoriten")),
                                         ("own", N_("Eigene")), ("steam", N_("Steam")))):
            b = QPushButton(_(text))
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setProperty("key", key)
            b.setCursor(Qt.PointingHandCursor)
            if i == 0:
                b.setChecked(True)
            self.group.addButton(b)
            bar.addWidget(b)
        self.group.buttonClicked.connect(lambda _btn: self.apply_filter())
        v.addLayout(bar)

        self.grid_host = QWidget()
        self.flow = FlowLayout(self.grid_host, spacing=18, item_w=240)
        self.flow.setContentsMargins(0, 4, 4, 30)
        self.empty = label("", "Muted", wrap=True)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.hide()
        v.addWidget(self.empty)
        v.addWidget(scroll(self.grid_host), 1)

    # -------------------------------------------------------------- content
    def set_games(self, entries: list[dict]):
        """entries: dicts with id, name, runner, subtitle, rpt, favorite, source, last_played."""
        for c in self.cards.values():
            self.flow.removeWidget(c)
            c.deleteLater()
        self.cards.clear()
        self.meta = {e["id"]: e for e in entries}
        entries = sorted(entries, key=lambda e: (not e["favorite"], -e["last_played"],
                                                 e["name"].lower()))
        for e in entries:
            c = GameCard(e["id"], e["name"], e["runner"], e.get("subtitle", ""),
                         e.get("rpt"), e["favorite"])
            c.play.connect(self.play)
            c.menu.connect(self.menu)
            self.flow.addWidget(c)
            self.cards[e["id"]] = c
        n_steam = sum(1 for e in entries if e["source"] == "steam")
        self.count.setText(_('{v0} Spiele · {v1} eigene · {n_steam} aus Steam').format(v0=len(entries), v1=len(entries) - n_steam, n_steam=n_steam))
        self.apply_filter()

    def apply_filter(self):
        q = self.search.text().strip().lower()
        b = self.group.checkedButton()
        key = b.property("key") if b else "all"
        shown = 0
        for gid, c in self.cards.items():
            m = self.meta[gid]
            ok = (not q or q in m["name"].lower()) and (
                key == "all" or (key == "fav" and m["favorite"]) or
                (key == "own" and m["source"] == "own") or
                (key == "steam" and m["source"] == "steam"))
            c.setVisible(ok)
            shown += ok
        self.empty.setVisible(shown == 0)
        if not self.cards:
            self.empty.setText(_('Noch keine Spiele. Füge eins mit »＋ Spiel hinzufügen« hinzu oder zieh eine Datei ins Fenster.'))
        else:
            self.empty.setText(_('Nichts gefunden.'))
        self.flow.invalidate()
        self.grid_host.updateGeometry()

    def set_cover(self, gid, pm):
        c = self.cards.get(gid)
        if c:
            c.set_cover(pm)

    def set_running(self, gid: str | None):
        for k, c in self.cards.items():
            c.set_running(k == gid)


# =========================================================================== #
class SessionPanel(QWidget):
    start_donor = Signal()
    stop_game = Signal()
    invite = Signal(object)
    guest_link = Signal()
    open_overlay = Signal()
    guest_input = Signal(str, bool, bool, bool)   # key, keyboard, mouse, controller
    guest_remove = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(340)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(f"#Sidebar {{ border-right: none; border-left: 1px solid {S.BORDER}; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 24, 18, 18)
        v.setSpacing(14)

        # ---- host status
        self.status_card, sv = card()
        row = QHBoxLayout()
        self.dot = Dot(S.MUTED, 10)
        row.addWidget(self.dot)
        self.status_title = label(_('Nicht über Steam gestartet'), "H2")
        self.status_title.setStyleSheet("font-size:15px; font-weight:800;")
        row.addWidget(self.status_title, 1)
        sv.addLayout(row)
        self.status_text = label("", "Small", wrap=True)
        sv.addWidget(self.status_text)
        self.donor_btn = QPushButton(_('Über Steam starten'))
        self.donor_btn.setObjectName("Primary")
        self.donor_btn.clicked.connect(self.start_donor)
        sv.addWidget(self.donor_btn)
        v.addWidget(self.status_card)

        # ---- now playing
        self.now_card, nv = card()
        nv.addWidget(label(_('JETZT AKTIV'), "SectionTitle"))
        self.now_name = label("—", "H2")
        self.now_name.setWordWrap(True)
        nv.addWidget(self.now_name)
        self.now_info = label("", "Small", wrap=True)
        nv.addWidget(self.now_info)
        nb = QHBoxLayout()
        self.overlay_btn = QPushButton(_('Steam-Overlay'))
        self.overlay_btn.setToolTip(_('Öffnet das Remote-Play-Together-Fenster im Overlay'))
        self.overlay_btn.clicked.connect(self.open_overlay)
        self.stop_btn = QPushButton(_('Beenden'))
        self.stop_btn.setObjectName("Danger")
        self.stop_btn.clicked.connect(self.stop_game)
        nb.addWidget(self.overlay_btn)
        nb.addWidget(self.stop_btn)
        nv.addLayout(nb)
        self.now_card.hide()
        v.addWidget(self.now_card)

        # ---- connected players
        v.addWidget(label(_('MITSPIELER'), "SectionTitle"))
        self.players = QVBoxLayout()
        self.players.setSpacing(6)
        self.no_players = label(_('Noch niemand verbunden.'), "Small")
        self.players.addWidget(self.no_players)
        v.addLayout(self.players)

        # ---- invite
        v.addWidget(divider())
        v.addWidget(label(_('EINLADEN'), "SectionTitle"))
        self.guest_btn = QPushButton(_('🔗  Gast-Link erstellen'))
        self.guest_btn.setObjectName("Primary")
        self.guest_btn.setToolTip(_('Link für Leute ohne Steam-Account (Steam Link App / Browser)'))
        self.guest_btn.clicked.connect(self.guest_link)
        v.addWidget(self.guest_btn)
        self.link_row = QWidget()
        lr = QHBoxLayout(self.link_row)
        lr.setContentsMargins(0, 0, 0, 0)
        self.link_edit = QLineEdit()
        self.link_edit.setReadOnly(True)
        copy = QPushButton(_('Kopieren'))
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.link_edit.text()))
        lr.addWidget(self.link_edit, 1)
        lr.addWidget(copy)
        self.link_row.hide()
        v.addWidget(self.link_row)

        self.friend_search = QLineEdit()
        self.friend_search.setPlaceholderText(_('Freunde filtern …'))
        self.friend_search.setClearButtonEnabled(True)
        self.friend_search.textChanged.connect(self._filter_friends)
        v.addWidget(self.friend_search)
        self.friend_list = QListWidget()
        self.friend_list.setSelectionMode(QListWidget.NoSelection)
        self.friend_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        v.addWidget(self.friend_list, 1)
        self.friend_hint = label("", "Small", wrap=True)
        v.addWidget(self.friend_hint)
        self.filler = QWidget()
        v.addWidget(self.filler, 1)
        self.rows: dict[int, FriendRow] = {}
        self.set_invites_enabled(False, _('Einladen geht, sobald die App über dein Donor-Spiel in Steam gestartet wurde. Alternativ: Shift+Tab im Spiel → Freund rechtsklicken → Remote Play Together.'))

    # -------------------------------------------------------------- state
    def set_status(self, title: str, text: str, color: str, show_btn: bool, btn_text: str = ""):
        self.status_title.setText(title)
        self.status_text.setText(text)
        self.dot.set_color(color)
        self.donor_btn.setVisible(show_btn)
        if btn_text:
            self.donor_btn.setText(btn_text)

    def set_now(self, name: str | None, info: str = ""):
        self.now_card.setVisible(bool(name))
        if name:
            self.now_name.setText(name)
            self.now_info.setText(info)

    def set_invites_enabled(self, on: bool, hint: str = ""):
        self.guest_btn.setEnabled(on)
        self.overlay_btn.setEnabled(on)
        self.friend_search.setVisible(on)
        self.friend_list.setVisible(on)
        self.friend_hint.setText(hint)
        self.friend_hint.setVisible(bool(hint))
        self.filler.setVisible(not on)

    def set_friends(self, friends):
        sig = [(f.steamid, f.name, f.state_text) for f in friends]
        if sig == getattr(self, "_sig", None):
            return False
        self._sig = sig
        scroll_pos = self.friend_list.verticalScrollBar().value()
        self.friend_list.clear()
        self.rows.clear()
        for f in friends:
            it = QListWidgetItem()
            row = FriendRow(f.steamid, f.name, f.state_text, f.online, bool(f.playing_appid))
            row.invite.connect(self.invite)
            it.setSizeHint(row.sizeHint())
            it.setData(Qt.UserRole, f.name.lower())
            self.friend_list.addItem(it)
            self.friend_list.setItemWidget(it, row)
            self.rows[f.steamid] = row
        self._filter_friends()
        self.friend_list.verticalScrollBar().setValue(scroll_pos)
        return True

    def _filter_friends(self):
        q = self.friend_search.text().strip().lower()
        for i in range(self.friend_list.count()):
            it = self.friend_list.item(i)
            it.setHidden(bool(q) and q not in it.data(Qt.UserRole))

    def set_players(self, sessions):
        while self.players.count():
            w = self.players.takeAt(0).widget()
            if w and w is not self.no_players:
                w.deleteLater()
        if not sessions:
            self.players.addWidget(self.no_players)
            self.no_players.show()
            return
        self.no_players.hide()
        for s in sessions:
            f, fv = card("CardFlat")
            fv.setContentsMargins(12, 8, 12, 8)
            r = QHBoxLayout()
            r.addWidget(Dot(S.OK, 8))
            r.addWidget(label(s["name"]), 1)
            r.addWidget(label(s.get("device", ""), "Small"))
            fv.addLayout(r)
            if s.get("key"):
                key = s["key"]
                kick = QPushButton(_('Entfernen'))
                kick.setObjectName("Danger")
                kick.setToolTip(_('Gast trennen'))
                kick.clicked.connect(lambda _c=False, key=key: self.guest_remove.emit(key))
                r.addWidget(kick)
                c = QHBoxLayout()
                c.setSpacing(10)
                toggles = {}
                for attr, text in (("keyboard", _('Tastatur')), ("mouse", _('Maus')),
                                   ("controller", _('Controller'))):
                    b = QCheckBox(text)
                    b.setChecked(bool(s.get(attr, True)))
                    b.setToolTip(_('{what} für diesen Gast erlauben').format(what=text))
                    toggles[attr] = b
                    c.addWidget(b)

                def emit(_checked=False, key=key, t=toggles):
                    self.guest_input.emit(key, t["keyboard"].isChecked(), t["mouse"].isChecked(),
                                          t["controller"].isChecked())
                for b in toggles.values():
                    b.toggled.connect(emit)
                c.addStretch(1)
                fv.addLayout(c)
            self.players.addWidget(f)

    def show_link(self, url: str):
        self.link_edit.setText(url)
        self.link_edit.setCursorPosition(0)
        self.link_row.show()


# =========================================================================== #
class SetupPage(QWidget):
    changed = Signal()
    toast = Signal(str, str)
    test_donor = Signal()
    rpw_changed = Signal()          # reconnect Steam IPC
    restart_pipewire = Signal()     # restart Steam with -pipewire under Wayland

    def __init__(self, cfg: cfgmod.Config, steam: Steam, parent=None):
        super().__init__(parent)
        self.cfg, self.steam = cfg, steam
        self.apps = []
        self.more_apps = []      # owned, not installed (Steam IPC)
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(34, 28, 34, 34)
        v.setSpacing(16)
        v.addWidget(label(_('Einrichtung'), "H1"))
        v.addWidget(label(
            _('RPT Anywhere spricht <b>direkt mit dem laufenden Steam-Client</b> (Steam IPC): Es lädt Steams eigene <code>steamclient.so</code> und ruft dieselben internen Funktionen auf, die Steam für Remote Play Together benutzt – für jedes Spiel. <b>Steam-Spiele</b> startet Steam ganz normal. <b>Spiele außerhalb von Steam</b> startet Steam über eine <b>temporäre</b> Nicht-Steam-Verknüpfung, die nach dem Spielen wieder verschwindet. Nichts muss heruntergeladen oder in Steam angelegt werden.'), "Muted", wrap=True))

        # ---- Steam IPC
        ca, va = card()
        va.addWidget(label(_('Steam IPC'), "H2"))
        va.addWidget(label(_('Steam muss laufen und angemeldet sein. Nach einem Steam-Update sucht RPT Anywhere die Funktionen automatisch neu – über ihre Namen, nicht über feste Positionen.'), "Small", wrap=True))
        self.ipc_state = label("", "Small", wrap=True)
        self.ipc_state.setTextInteractionFlags(Qt.TextSelectableByMouse)
        va.addWidget(self.ipc_state)
        ra = QHBoxLayout()
        self.ipc_btn = QPushButton(_('Neu verbinden'))
        self.ipc_btn.setObjectName("Primary")
        self.ipc_btn.clicked.connect(self.rpw_changed)
        self.pw_btn = QPushButton(_('Steam mit -pipewire neu starten'))
        self.pw_btn.setToolTip(_('Startet Steam unter Wayland mit -pipewire neu, falls Steam die PipeWire-Meldung anzeigt'))
        self.pw_btn.clicked.connect(self.restart_pipewire)
        self.pw_btn.hide()
        ra.addWidget(self.ipc_btn)
        ra.addWidget(self.pw_btn)
        ra.addStretch(1)
        va.addLayout(ra)
        va.addWidget(label(_('IPC-Log'), "Small"))
        self.ipc_log = QPlainTextEdit()
        self.ipc_log.setObjectName("Mono")
        self.ipc_log.setReadOnly(True)
        self.ipc_log.setFixedHeight(170)
        self.ipc_log.setLineWrapMode(QPlainTextEdit.NoWrap)
        va.addWidget(self.ipc_log)
        v.addWidget(ca)

        # ---- old way: donor game (only with Steam IPC switched off)
        self.legacy = QWidget()
        v_outer = v
        v = QVBoxLayout(self.legacy)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(16)
        v_outer.addWidget(self.legacy)
        self.legacy_title = label(_('Donor-Spiel (alter Weg)'), "H2")
        v.addWidget(self.legacy_title)
        self.legacy_text = label("", "Small", wrap=True)
        v.addWidget(self.legacy_text)

        # ---- step 1
        c1, v1 = card()
        v1.addWidget(label(_('B1 · Donor-Spiel wählen'), "H2"))
        v1.addWidget(label(_('Spiele mit dem Abzeichen »RPT ✓« unterstützen Remote Play Together laut Steam-Store. Am besten ein kleines Spiel, das du sonst nicht spielst – solange es als Donor eingerichtet ist, startet es nicht mehr selbst.'), "Small", wrap=True))
        self.donor_search = QLineEdit()
        self.donor_search.setPlaceholderText(_('Spiele durchsuchen …'))
        self.donor_search.textChanged.connect(self._fill_donors)
        v1.addWidget(self.donor_search)
        self.only_rpt = QCheckBox(_('Nur Spiele mit Remote Play Together zeigen'))
        self.only_rpt.setChecked(True)
        self.only_rpt.toggled.connect(self._fill_donors)
        v1.addWidget(self.only_rpt)
        self.only_native = QCheckBox(_('Nur Proton-Spiele zeigen (empfohlen – damit laufen Windows- und Linux-Spiele)'))
        self.only_native.setToolTip(_('Mit einem Spiel, das Steam über Proton startet, als Donor startet RPT Anywhere Windows-Spiele über Steams eigene Proton-Kette – nur so kommt ihr Bild bei Gästen an. Linux-Spiele laufen damit ebenfalls. Ein natives Linux-Spiel als Donor reicht nur für Linux-Spiele.'))
        self.only_native.setChecked(True)
        self.only_native.toggled.connect(self._fill_donors)
        v1.addWidget(self.only_native)
        self.only_installed = QCheckBox(_('Nur installierte Spiele zeigen'))
        self.only_installed.setChecked(False)
        self.only_installed.toggled.connect(self._fill_donors)
        v1.addWidget(self.only_installed)
        self.donor_list = QListWidget()
        self.donor_list.setFixedHeight(220)
        self.donor_list.itemClicked.connect(self._pick_donor)
        v1.addWidget(self.donor_list)
        self.donor_sel = label("", "Small")
        v1.addWidget(self.donor_sel)
        v.addWidget(c1)

        # ---- step 2
        c2, v2 = card()
        v2.addWidget(label(_('B2 · Startoptionen des Donors setzen'), "H2"))
        v2.addWidget(label(_('In Steam: Rechtsklick aufs Donor-Spiel → Eigenschaften → Startoptionen, und diese Zeile einfügen:'), "Small", wrap=True))
        self.opts = QLineEdit()
        self.opts.setObjectName("Mono")
        self.opts.setReadOnly(True)
        v2.addWidget(self.opts)
        r2 = QHBoxLayout()
        cp = QPushButton(_('Kopieren'))
        cp.clicked.connect(self._copy)
        self.auto_btn = QPushButton(_('Automatisch eintragen'))
        self.auto_btn.setToolTip(_('Schreibt die Startoption in Steams localconfig.vdf (Steam muss dafür beendet sein; es wird ein Backup angelegt)'))
        self.auto_btn.clicked.connect(self._auto)
        self.close_steam = QPushButton(_('Steam beenden'))
        self.close_steam.clicked.connect(self._shutdown_steam)
        r2.addWidget(cp)
        r2.addWidget(self.auto_btn)
        r2.addWidget(self.close_steam)
        r2.addStretch(1)
        v2.addLayout(r2)
        self.opts_state = label("", "Small", wrap=True)
        v2.addWidget(self.opts_state)
        v.addWidget(c2)

        # ---- step 3
        c3, v3 = card()
        v3.addWidget(label(_('B3 · Einladen aus der App (optional)'), "H2"))
        v3.addWidget(label(_('Für Freundesliste und Gast-Links braucht die App eine libsteam_api.so (64-bit). Viele installierte Spiele bringen sie mit – sie wird automatisch gesucht. Ohne sie lädst du wie gewohnt über das Steam-Overlay (Shift+Tab) ein.'), "Small", wrap=True))
        self.lib_state = label("", "Small", wrap=True)
        v3.addWidget(self.lib_state)
        r3 = QHBoxLayout()
        find = QPushButton(_('Automatisch suchen'))
        find.clicked.connect(self._find_lib)
        pick = QPushButton(_('Datei wählen …'))
        pick.clicked.connect(self._pick_lib)
        r3.addWidget(find)
        r3.addWidget(pick)
        r3.addStretch(1)
        v3.addLayout(r3)
        v.addWidget(c3)

        # ---- step 4
        c4, v4 = card()
        v4.addWidget(label(_('B4 · Loslegen'), "H2"))
        v4.addWidget(label(_('Starte ein Spiel aus der Bibliothek – die App lässt Steam das Donor-Spiel starten, verbindet sich damit und startet dein Spiel. Hast du die Startoption gerade erst gesetzt, starte Steam einmal neu. Klappt etwas nicht, sieh im Reiter »Logs« unter »Donor-Platzhalter« nach.'), "Small", wrap=True))
        t = QPushButton(_('Donor jetzt über Steam starten'))
        t.setObjectName("Primary")
        t.clicked.connect(self.test_donor)
        r4 = QHBoxLayout()
        r4.addWidget(t)
        r4.addStretch(1)
        v4.addLayout(r4)
        v.addWidget(c4)
        v = v_outer
        v.addStretch(1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll(inner))
        self.opts.setText(donor_launch_options())
        self._timer = QTimer(self, interval=2500, timeout=self.refresh_state)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_state()
        self._timer.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._timer.stop()

    # -------------------------------------------------------------- data
    def set_apps(self, apps):
        self.apps = apps
        if not any(a.rpt for a in apps):
            self.only_rpt.setChecked(False)
        self._fill_donors()
        self.refresh_state()

    def set_more_apps(self, apps):
        self.more_apps = apps
        self._fill_donors()

    def _fill_donors(self):
        q = self.donor_search.text().strip().lower()
        self.donor_list.clear()
        pool = list(self.apps) + ([] if self.only_installed.isChecked() else list(self.more_apps))
        forced = self.steam.forced_tools() if self.steam.ok else {}
        native = {a.appid: self.steam.is_native(a, forced) for a in pool} if self.steam.ok else {}
        apps = sorted(pool, key=lambda a: (not a.rpt, native.get(a.appid) is not False, not a.installed,
                                           a.rpt is None, a.name.lower()))
        for a in apps:
            if self.only_rpt.isChecked() and not a.rpt:
                continue
            if self.only_native.isChecked() and native.get(a.appid) is not False:
                continue
            if q and q not in a.name.lower():
                continue
            mark = _('   RPT ✓') if a.rpt else ("" if a.rpt is None else _('   (kein RPT)'))
            n = native.get(a.appid)
            mark += _('   · Linux') if n else (_('   · Proton') if n is False else "")
            if not a.installed:
                mark += _('   · nicht installiert')
            it = QListWidgetItem(f"{a.name}{mark}")
            it.setData(Qt.UserRole, (a.appid, a.name, a.installed))
            if a.appid == self.cfg.donor_appid:
                it.setText("● " + it.text())
            self.donor_list.addItem(it)
        if not self.donor_list.count():
            it = QListWidgetItem(_('Keine passenden Spiele gefunden.') if self.steam.ok
                                 else _('Keine Steam-Installation gefunden.'))
            it.setFlags(Qt.NoItemFlags)
            self.donor_list.addItem(it)

    def _pick_donor(self, it: QListWidgetItem):
        d = it.data(Qt.UserRole)
        if not d:
            return
        appid, name, installed = d
        if not installed:
            r = QMessageBox.question(self, _('Nicht installiert'),
                                     _('»{name}« ist nicht installiert. In Steam installieren und als Donor auswählen?').format(name=name))
            if r != QMessageBox.Yes:
                return
            self.steam.open_url(f"steam://install/{appid}")
        self.cfg.donor_appid, self.cfg.donor_name = appid, name
        self.cfg.save()
        self._fill_donors()
        self.refresh_state()
        self.changed.emit()

    def set_rpw(self, rpw):
        self.rpw = rpw

    def refresh_state(self):
        cfg = self.cfg
        self._refresh_rpw()
        hybrid = cfg.use_rpw and cfg.nonsteam_capture == "donor"
        self.legacy.setVisible(not cfg.use_rpw or hybrid)
        if hybrid:
            self.legacy_title.setText(_('Donor-Spiel für Spiele außerhalb von Steam'))
            self.legacy_text.setText(_('Spiele außerhalb von Steam laufen über ein installiertes Steam-Spiel mit Remote-Play-Together-Unterstützung als <b>Donor</b>: Steam startet das Donor-Spiel, RPT Anywhere startet darin dein Spiel, und Steam überträgt es als dieses Steam-Spiel – so wie Steam-Spiele, deren Bild bei deinen Gästen ankommt. Steam-Spiele laufen weiter direkt. Am Donor-Spiel selbst wird nichts verändert, nur seine Startoptionen.'))
        else:
            self.legacy_title.setText(_('Donor-Spiel (alter Weg)'))
            self.legacy_text.setText(_('Steam IPC ist in den Einstellungen ausgeschaltet. Dann laufen alle Spiele über ein installiertes Steam-Spiel mit Remote-Play-Together-Unterstützung als <b>Donor</b>: Steam startet statt des Spiels diese App, und alles, was du von hier startest, streamt Steam als dieses Spiel. Am Donor-Spiel selbst wird nichts verändert, nur seine Startoptionen.'))
        self.opts.setText(donor_launch_options())
        if cfg.donor_appid:
            text = _('Gewählt: <b>{donor_name}</b> (AppID {donor_appid})').format(donor_name=cfg.donor_name, donor_appid=cfg.donor_appid)
            app = next((a for a in list(self.apps) + list(self.more_apps) if a.appid == cfg.donor_appid), None)
            if app is not None and self.steam.ok and self.steam.is_native(app) is True:
                text += "<br><span style='color:{w}'>".format(w=S.WARN) + _('Natives Linux-Spiel: Windows-Spiele außerhalb von Steam kommen damit nicht bei Gästen an – nimm für sie ein Proton-Spiel.') + "</span>"
            self.donor_sel.setText(text)
        else:
            self.donor_sel.setText(_('Noch kein Donor gewählt.'))
        running = self.steam.is_running() if self.steam.ok else False
        self.auto_btn.setEnabled(bool(cfg.donor_appid) and not running and self.steam.ok)
        self.close_steam.setVisible(running)
        cur = self.steam.get_launch_options(cfg.donor_appid) if cfg.donor_appid else None
        if not cfg.donor_appid:
            st = ""
        elif cur and launcher_path() in cur:
            st = _("<span style='color:{OK}'>✓ Startoption ist eingetragen.</span>").format(OK=S.OK)
        elif cur:
            st = (_("<span style='color:{WARN}'>Aktuelle Startoption ist eine andere:</span> <code>{cur}</code>").format(WARN=S.WARN, cur=cur))
        else:
            st = _('Noch nicht eingetragen.')
        if running and cfg.donor_appid and not (cur and launcher_path() in cur):
            st += _('<br>Zum automatischen Eintragen muss Steam beendet sein – oder trag es manuell ein (Steam muss dafür laufen).')
        self.opts_state.setText(st)
        lib = cfg.libsteam_api
        if lib and Path(lib).exists():
            self.lib_state.setText(_("<span style='color:{OK}'>✓</span> {lib}").format(OK=S.OK, lib=lib))
        else:
            self.lib_state.setText(_('Noch keine libsteam_api.so gewählt.'))

    def _refresh_rpw(self):
        rpw = getattr(self, "rpw", None)
        wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
        pw = self.steam.pipewire_capture() if wayland and self.steam.ok else None
        self.pw_btn.setVisible(bool(wayland and pw is False))
        pw_line = ""
        if wayland and pw is True:
            pw_line = "<br>" + _("<span style='color:{OK}'>✓ Wayland PipeWire-Aufnahme aktiv (-pipewire)</span>").format(OK=S.OK)
        elif wayland and pw is False:
            pw_line = "<br>" + _("<span style='color:{WARN}'>Wayland erkannt: Steam läuft ohne -pipewire (für Donor-Spiele normalerweise nicht nötig; falls Steam es verlangt, Button unten klicken).</span>").format(WARN=S.WARN)
        if not self.cfg.use_rpw:
            self.ipc_state.setText(_("<span style='color:{WARN}'>In den Einstellungen ausgeschaltet – es gilt der alte Donor-Weg.</span>").format(WARN=S.WARN))
        elif rpw and rpw.is_ready:
            i = rpw.info
            tmp = (_('ja') if i.get("temporary") else
                   _("<span style='color:{WARN}'>nein – Spiele außerhalb von Steam gehen nicht</span>").format(WARN=S.WARN))
            self.ipc_state.setText(
                _("<span style='color:{OK}'>✓ Verbunden</span> als <b>{me}</b>").format(OK=S.OK, me=html.escape(rpw.me))
                + "<br>" + _('steamclient.so: {path}').format(path=html.escape(_short(i.get("lib", "")) or "?"))
                + "<br>" + _('Remote-Play-Funktionen gefunden: {n}').format(n=i.get("methods", "?"))
                + "<br>" + _('Temporäre Verknüpfungen: {v}').format(v=tmp)
                + pw_line)
        elif rpw and rpw.last_error:
            self.ipc_state.setText(_("<span style='color:{ERR}'>Fehler:</span> {err}").format(ERR=S.ERR, err=html.escape(rpw.last_error)))
        else:
            self.ipc_state.setText(_('Verbinde mit Steam …'))
        if rpw:
            text = "\n".join(rpw.history)
            if text != self.ipc_log.toPlainText():
                bar = self.ipc_log.verticalScrollBar()
                at_end = bar.value() >= bar.maximum() - 4
                self.ipc_log.setPlainText(text)
                if at_end:
                    bar.setValue(bar.maximum())

    # -------------------------------------------------------------- actions
    def _copy(self):
        QGuiApplication.clipboard().setText(self.opts.text())
        self.toast.emit(_("Startoption kopiert."), "ok")

    def _auto(self):
        try:
            backup = self.steam.set_launch_options(self.cfg.donor_appid, self.opts.text())
        except Exception as e:
            self.toast.emit(_("Konnte nicht eintragen: {e}").format(e=e), "err")
            return
        self.toast.emit(_("Eingetragen ✓ (Backup: {name}). Du kannst Steam jetzt starten.").format(name=backup.name),
                        "ok")
        self.refresh_state()

    def _shutdown_steam(self):
        try:
            subprocess.Popen(["steam", "-shutdown"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            self.toast.emit(_("Steam wird beendet …"), "info")
        except OSError:
            self.toast.emit(_("Konnte Steam nicht beenden – bitte manuell schließen."), "err")

    def _find_lib(self):
        libs = self.steam.find_libsteam_api() if self.steam.ok else []
        if libs:
            self.cfg.libsteam_api = str(libs[0])
            self.cfg.save()
            self.toast.emit(_("Gefunden: {path}").format(path=f"{libs[0].parent.name}/{libs[0].name}"), "ok")
        else:
            self.toast.emit(_("Keine passende libsteam_api.so in deinen Spielen gefunden."), "warn")
        self.refresh_state()

    def _pick_lib(self):
        p, _unused = QFileDialog.getOpenFileName(self, _('libsteam_api.so wählen'), str(Path.home()),
                                           _('libsteam_api.so (libsteam_api.so)'))
        if not p:
            return
        if not libsteam_api_score(Path(p)):
            self.toast.emit(_("Diese Datei ist zu alt oder nicht 64-bit (Remote-Play-API fehlt)."),
                            "err")
            return
        self.cfg.libsteam_api = p
        self.cfg.save()
        self.refresh_state()


# =========================================================================== #
class SettingsPage(QWidget):
    changed = Signal()
    reset = Signal()
    restart = Signal()
    update_found = Signal(dict)
    nonsteam_changed = Signal(str)

    def __init__(self, cfg: cfgmod.Config, steam: Steam, parent=None):
        super().__init__(parent)
        self.cfg, self.steam = cfg, steam
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(34, 28, 34, 34)
        v.setSpacing(16)
        v.addWidget(label(_('Einstellungen'), "H1"))

        c, cv = card()
        cv.addWidget(label("Language / Sprache", "H2"))
        from ..i18n import LANGUAGES
        self.lang = QComboBox()
        for code, native in LANGUAGES.items():
            self.lang.addItem(native, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(cfg.language or "en")))
        self.lang.currentIndexChanged.connect(self._lang_changed)
        cv.addWidget(self.lang)
        v.addWidget(c)

        # ---- updates
        from .. import updater
        self._upd = updater
        self._rel: dict = {}
        self._uthread = None
        self.upd_card, cv = card()
        cv.addWidget(label(_('Updates'), "H2"))
        self.upd_state = label(_('Installiert: Version {v}').format(v=__version__), "Small", wrap=True)
        self.upd_state.setOpenExternalLinks(True)
        cv.addWidget(self.upd_state)
        r = QHBoxLayout()
        self.upd_check = QPushButton(_('Nach Updates suchen'))
        self.upd_check.clicked.connect(lambda: self.check_updates(silent=False))
        self.upd_install = QPushButton(_('Jetzt installieren'))
        self.upd_install.setObjectName("Primary")
        self.upd_install.clicked.connect(self._install_update)
        self.upd_install.hide()
        r.addWidget(self.upd_install)
        r.addWidget(self.upd_check)
        r.addStretch(1)
        cv.addLayout(r)
        self.upd_auto = QCheckBox(_('Beim Start automatisch nach Updates suchen'))
        self.upd_auto.setChecked(cfg.check_updates)
        self.upd_auto.toggled.connect(self._save)
        cv.addWidget(self.upd_auto)
        v.addWidget(self.upd_card)

        c, cv = card()
        cv.addWidget(label(_('Bibliothek'), "H2"))
        self.show_steam = QCheckBox(_('Installierte Steam-Spiele in der Bibliothek anzeigen'))
        self.show_steam.setChecked(cfg.show_steam_games)
        self.show_steam.toggled.connect(self._save)
        cv.addWidget(self.show_steam)
        self.use_rpw = QCheckBox(_('Direkt mit Steam verbinden (Steam IPC, empfohlen)'))
        self.use_rpw.setToolTip(_('Aus: alle Spiele laufen über ein Donor-Spiel (alter Weg).'))
        self.use_rpw.setChecked(cfg.use_rpw)
        self.use_rpw.toggled.connect(self._save)
        cv.addWidget(self.use_rpw)
        cv.addWidget(label(_('Spiele außerhalb von Steam übertragen als'), "Small"))
        self.nonsteam = QComboBox()
        self.nonsteam.addItem(_('Spielfenster über eine temporäre Verknüpfung'), "window")
        self.nonsteam.addItem(_('Über ein Donor-Spiel (Einrichtung nötig)'), "donor")
        self.nonsteam.addItem(_('Ganzer Desktop (wie Remote Play Whatever, braucht -pipewire unter Wayland)'), "desktop")
        self.nonsteam.setCurrentIndex(max(0, self.nonsteam.findData(cfg.nonsteam_capture)))
        self.nonsteam.currentIndexChanged.connect(self._save)
        cv.addWidget(self.nonsteam)
        cv.addWidget(label(_('Ton für Gäste von'), "Small"))
        ra = QHBoxLayout()
        self.audio = QComboBox()
        self.audio.setToolTip(_('Steam nimmt den Ton deines PCs auf und schickt ihn an die Gäste. Hören sie nichts, wähl hier die Soundkarte bzw. Ausgabe, auf der deine Spiele laufen – RPT Anywhere hängt Steams Aufnahme dann an genau diese Ausgabe.'))
        self._fill_audio()
        self.audio.currentIndexChanged.connect(self._save)
        ra.addWidget(self.audio, 1)
        ra_btn = QPushButton(_('Neu einlesen'))
        ra_btn.clicked.connect(self._fill_audio)
        ra.addWidget(ra_btn)
        cv.addLayout(ra)
        self.auto_overlay = QCheckBox(_('Nach Spielstart automatisch das Remote-Play-Together-Fenster im Overlay öffnen'))
        self.auto_overlay.setChecked(cfg.auto_open_rpt_overlay)
        self.auto_overlay.toggled.connect(self._save)
        cv.addWidget(self.auto_overlay)
        v.addWidget(c)

        c, cv = card()
        cv.addWidget(label(_('Proton'), "H2"))
        cv.addWidget(label(_('Standard für Windows-Spiele, die nicht aus Steam stammen.'), "Small"))
        self.proton = QComboBox()
        self.proton.addItem(_('Neueste installierte Version'), "")
        for t in steam.proton_tools() if steam.ok else []:
            self.proton.addItem(t.name, t.internal)
        self.proton.setCurrentIndex(max(0, self.proton.findData(cfg.default_proton)))
        self.proton.currentIndexChanged.connect(self._save)
        cv.addWidget(self.proton)
        self.proton_rt = QCheckBox(_('Proton im Steam-Laufzeitcontainer starten (Steam Linux Runtime)'))
        self.proton_rt.setToolTip(_('Aus (empfohlen): Steam kann das Bild von Windows-Spielen außerhalb von Steam für Remote Play übertragen. An: wie Steam selbst startet – nur nötig, wenn ein Spiel ohne Container nicht läuft; Gäste sehen dann oft nur „Bitte warten“.'))
        self.proton_rt.setChecked(cfg.proton_runtime)
        self.proton_rt.toggled.connect(self._save)
        cv.addWidget(self.proton_rt)
        v.addWidget(c)

        c, cv = card()
        cv.addWidget(label(_('Steam'), "H2"))
        cv.addWidget(label(_('Steam-Ordner (leer = automatisch)'), "Small"))
        self.root = QLineEdit(cfg.steam_root)
        self.root.setPlaceholderText(_short(str(steam.root)) if steam.root else _('nicht gefunden'))
        self.root.editingFinished.connect(self._save)
        cv.addWidget(self.root)
        info = _("Erkannt: {root}").format(root=_short(str(steam.root))) if steam.ok else _('Keine Steam-Installation gefunden.')
        if steam.is_flatpak:
            info += (_('\n⚠ Flatpak-Steam: Die App läuft dann in Steams Sandbox. Am zuverlässigsten ist das Steam-Paket deiner Distribution.'))
        cv.addWidget(label(info, "Small", wrap=True))
        v.addWidget(c)

        c, cv = card()
        cv.addWidget(label(_('Dateien'), "H2"))
        r = QHBoxLayout()
        for text, path in ((N_("Konfiguration"), cfgmod.CONFIG_DIR), (N_("Prefixe"), cfgmod.PREFIX_DIR),
                           (N_("Logs"), cfgmod.CACHE_DIR / "logs")):
            b = QPushButton(_('{text} öffnen').format(text=_(text)))
            b.clicked.connect(lambda _checked=False, p=path: _open_dir(p))
            r.addWidget(b)
        r.addStretch(1)
        cv.addLayout(r)
        v.addWidget(c)

        c, cv = card()
        cv.addWidget(label(_('Fehlerbehebung'), "H2"))
        cv.addWidget(label(_('Hängt eine Session, oder zeigt Steam ein Spiel weiter als laufend an? Der Notaus beendet die Remote-Play-Session, den Agent im Steam-Prozess und das zuletzt gestartete Spiel. Im Terminal: rpt-anywhere --reset'),
                           "Small", wrap=True))
        rb = QHBoxLayout()
        nb = QPushButton(_('Notaus: Session und Hintergrundprozesse beenden'))
        nb.setObjectName("Danger")
        nb.clicked.connect(self.reset)
        rb.addWidget(nb)
        rb.addStretch(1)
        cv.addLayout(rb)
        v.addWidget(c)

        c, cv = card()
        cv.addWidget(label(f"{cfgmod.APP_NAME}", "H2"))
        cv.addWidget(label(
            _('Inspiriert von RemotePlayDetached, cooplauncher und RemotePlayWhatever. Die Steam-IPC-Anbindung ist eine Python-Portierung von RemotePlayWhatever (MIT-Lizenz): Sie ruft Steams interne Remote-Play-Funktionen im laufenden Client auf – an Steam selbst und an Spielen wird nichts verändert.'), "Small", wrap=True))
        v.addWidget(c)
        v.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll(inner))

    def _fill_audio(self):
        from .. import audio
        self.audio.blockSignals(True)
        self.audio.clear()
        self.audio.addItem(_('Automatisch (wie Steam)'), "")
        if not audio.available():
            self.audio.addItem(_('pactl fehlt – Auswahl nicht möglich'), "")
            self.audio.setEnabled(False)
        else:
            dflt = audio.default_sink()
            for name, desc in audio.sinks():
                self.audio.addItem(desc + (_('  (Standard)') if name == dflt else ""), name)
            if self.cfg.audio_sink and self.audio.findData(self.cfg.audio_sink) < 0:
                self.audio.addItem(_('{name} (nicht gefunden)').format(name=self.cfg.audio_sink), self.cfg.audio_sink)
        self.audio.setCurrentIndex(max(0, self.audio.findData(self.cfg.audio_sink)))
        self.audio.blockSignals(False)

    # -------------------------------------------------------------- updates
    def focus_update(self):
        self.upd_card.setFocus()
        self.upd_install.setFocus()

    def check_updates(self, silent: bool = False):
        if self._uthread and self._uthread.isRunning():
            return
        self.upd_check.setEnabled(False)
        if not silent:
            self.upd_state.setText(_('Suche nach Updates …'))
        t = self._upd.CheckThread(self)

        def found(rel):
            self._rel = rel
            self.upd_check.setEnabled(True)
            notes = html.escape(rel.get("notes", "").strip())[:1200].replace("\n", "<br>")
            if self._upd.can_self_update():
                self.upd_state.setText(_('<b>Version {v} ist verfügbar</b> (installiert: {cur}).').format(v=rel["version"], cur=__version__)
                                       + (f"<br><br><span style='color:{S.MUTED}'>{notes}</span>" if notes else ""))
                self.upd_install.show()
            else:
                self.upd_state.setText(_('<b>Version {v} ist verfügbar</b> (installiert: {cur}). Diese Kopie wurde nicht über install.sh installiert – bitte selbst aktualisieren: <a href="{url}">Release-Seite</a>').format(v=rel["version"], cur=__version__, url=rel["url"]))
            self.update_found.emit(rel)

        def current(v):
            self.upd_check.setEnabled(True)
            self.upd_install.hide()
            self.upd_state.setText(_('✓ Du hast die neueste Version ({v}).').format(v=__version__))

        def failed(err):
            self.upd_check.setEnabled(True)
            log.info(_('Update-Suche fehlgeschlagen: %s'), err)
            self.upd_state.setText(_('Installiert: Version {v}').format(v=__version__) if silent
                                   else _('Update-Suche fehlgeschlagen: {err}').format(err=html.escape(err)))
        t.found.connect(found)
        t.current.connect(current)
        t.failed.connect(failed)
        self._uthread = t
        t.start()

    def _install_update(self):
        rel = self._rel
        if not rel:
            return
        if QMessageBox.question(self, _('Update installieren'),
                                _('RPT Anywhere {v} herunterladen und installieren? Die App startet danach neu; eine laufende Remote-Play-Session bleibt bestehen.').format(v=rel["version"])) != QMessageBox.Yes:
            return
        self.upd_install.setEnabled(False)
        self.upd_check.setEnabled(False)
        self.upd_state.setText(_('Lade herunter …'))
        t = self._upd.InstallThread(rel, self)

        def prog(done, total):
            self.upd_state.setText(_('Lade herunter … {mb:.1f} MB').format(mb=done / 1e6)
                                   + (f" / {total / 1e6:.1f} MB" if total else ""))

        def done():
            log.info(_('Update auf %s installiert'), rel["version"])
            self.upd_state.setText(_('✓ Version {v} installiert – starte neu …').format(v=rel["version"]))
            QTimer.singleShot(800, self.restart.emit)

        def failed(err):
            log.error(_('Update fehlgeschlagen: %s'), err)
            self.upd_install.setEnabled(True)
            self.upd_check.setEnabled(True)
            self.upd_state.setText(_("<span style='color:{ERR}'>Update fehlgeschlagen:</span> {err}").format(ERR=S.ERR, err=html.escape(err)))
        t.progress.connect(prog)
        t.done.connect(done)
        t.failed.connect(failed)
        self._uthread = t
        t.start()

    def _lang_changed(self, *_args):
        code = self.lang.currentData()
        if code == self.cfg.language:
            return
        self.cfg.language = code
        self.cfg.save()
        from ..i18n import set_language
        set_language(code)   # so the question below already appears in the new language
        if QMessageBox.question(self, "Language / Sprache",
                                _("Die Sprache wird nach einem Neustart der App übernommen. "
                                  "Jetzt neu starten?")) == QMessageBox.Yes:
            self.restart.emit()

    def _save(self, *_args):
        old_root, old_steam = self.cfg.steam_root, self.cfg.show_steam_games
        old_rpw = self.cfg.use_rpw
        self.cfg.show_steam_games = self.show_steam.isChecked()
        self.cfg.use_rpw = self.use_rpw.isChecked()
        self.cfg.check_updates = self.upd_auto.isChecked()
        if self.audio.count():
            self.cfg.audio_sink = self.audio.currentData() or ""
        old_ns = self.cfg.nonsteam_capture
        self.cfg.nonsteam_capture = self.nonsteam.currentData() or "window"
        if old_ns != self.cfg.nonsteam_capture:
            self.nonsteam_changed.emit(self.cfg.nonsteam_capture)
        self.cfg.auto_open_rpt_overlay = self.auto_overlay.isChecked()
        self.cfg.default_proton = self.proton.currentData() or ""
        self.cfg.proton_runtime = self.proton_rt.isChecked()
        self.cfg.steam_root = self.root.text().strip()
        self.cfg.save()
        if (old_root, old_steam, old_rpw) != (self.cfg.steam_root, self.cfg.show_steam_games,
                                               self.cfg.use_rpw):
            self.changed.emit()


def _open_dir(p: Path):
    p.mkdir(parents=True, exist_ok=True)
    from ..steam_lib import clean_env
    subprocess.Popen(["xdg-open", str(p)], env=clean_env(), start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# =========================================================================== #
def _short(path) -> str:
    home = os.path.expanduser("~")
    p = str(path)
    return "~" + p[len(home):] if home and p.startswith(home + "/") else p


class LogsPage(QWidget):
    """Live view of all log files (tail -f style)."""
    reset = Signal()

    MAX_BYTES = 400_000

    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtGui import QFont, QTextCursor  # noqa: F401
        from PySide6.QtWidgets import QPlainTextEdit
        v = QVBoxLayout(self)
        v.setContentsMargins(34, 28, 34, 24)
        v.setSpacing(12)
        top = QHBoxLayout()
        tcol = QVBoxLayout()
        tcol.setSpacing(2)
        tcol.addWidget(label(_('Logs'), "H1"))
        tcol.addWidget(label(_('Wird live aktualisiert. Hilfreich, wenn etwas nicht startet.'),
                             "Muted", wrap=True))
        top.addLayout(tcol, 1)
        cp = QPushButton(_('Kopieren'))
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.view.toPlainText()))
        clr = QPushButton(_('Leeren'))
        clr.setToolTip(_('Leert die Logdatei'))
        clr.clicked.connect(self._clear)
        op = QPushButton(_('Ordner öffnen'))
        op.clicked.connect(lambda: _open_dir(cfgmod.CACHE_DIR))
        nb = QPushButton(_('Notaus'))
        nb.setObjectName("Danger")
        nb.setToolTip(_('Session, Agent im Steam-Prozess und letztes Spiel beenden'))
        nb.clicked.connect(self.reset)
        for b in (cp, clr, op, nb):
            top.addWidget(b, 0, Qt.AlignBottom)
        v.addLayout(top)

        self.source = QComboBox()
        self.source.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.source.setMinimumContentsLength(18)
        self.source.currentIndexChanged.connect(self._switch)
        v.addWidget(self.source)

        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setObjectName("Mono")
        self.view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.view.setMaximumBlockCount(5000)
        v.addWidget(self.view, 1)
        foot = QHBoxLayout()
        self.info = label("", "Small")
        self.info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        foot.addWidget(self.info, 1)
        self.follow = QCheckBox(_('Automatisch mitscrollen'))
        self.follow.setChecked(True)
        foot.addWidget(self.follow)
        v.addLayout(foot)

        self.path: Path | None = None
        self.pos = 0
        self._timer = QTimer(self, interval=1000, timeout=self._poll)

    # -------------------------------------------------------------- sources
    def sources(self) -> list[tuple[str, Path]]:
        c = cfgmod.CACHE_DIR
        out = [(_('App (Ereignisse)'), c / "app.log"),
               (_('App (Ausgabe / Abstürze)'), c / "rpt-anywhere.log"),
               (_('Agent (von Steam gestartet)'), c / "donor" / "stub.log")]
        logs = c / "logs"
        if logs.is_dir():
            for p in sorted(logs.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True):
                out.append((_("Spiel: {name}").format(name=p.stem), p))
        return out

    def _fill(self):
        cur = self.source.currentData()
        self.source.blockSignals(True)
        self.source.clear()
        for name, p in self.sources():
            self.source.addItem(name, str(p))
        idx = self.source.findData(cur) if cur else 0
        self.source.setCurrentIndex(max(0, idx))
        self.source.blockSignals(False)
        if self.source.currentData() != (str(self.path) if self.path else None):
            self._switch()

    def show_file(self, path: Path):
        self._fill()
        i = self.source.findData(str(path))
        if i >= 0:
            self.source.setCurrentIndex(i)

    def _switch(self, *_args):
        d = self.source.currentData()
        self.path = Path(d) if d else None
        self.pos = 0
        self.view.clear()
        self._poll()

    def _poll(self):
        if not self.path:
            return
        try:
            size = self.path.stat().st_size
        except OSError:
            self.info.setText(_('{path}  –  (noch) nicht vorhanden').format(path=_short(self.path)))
            return
        if size < self.pos:  # truncated / rewritten
            self.pos = 0
            self.view.clear()
        if size > self.pos:
            start = max(self.pos, size - self.MAX_BYTES) if self.pos == 0 else self.pos
            with open(self.path, "rb") as fh:
                fh.seek(start)
                data = fh.read(size - start).decode("utf-8", "replace")
            self.pos = size
            sb = self.view.verticalScrollBar()
            at_end = sb.value() >= sb.maximum() - 4
            from PySide6.QtGui import QTextCursor
            cur = self.view.textCursor()
            cur.movePosition(QTextCursor.End)
            cur.insertText(data)
            if self.follow.isChecked() or at_end:
                sb.setValue(sb.maximum())
        import time as _t
        self.info.setText(_('{path}  ·  {v1:.1f} KB  ·  aktualisiert {v2}').format(path=_short(self.path), v1=size / 1024, v2=_t.strftime('%H:%M:%S')))

    def _clear(self):
        if self.path and self.path.exists():
            self.path.write_text("")
            self._switch()

    def showEvent(self, e):
        super().showEvent(e)
        self._fill()
        self._timer.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._timer.stop()
