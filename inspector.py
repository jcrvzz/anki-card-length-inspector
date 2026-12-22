"""
inspector.py -- the Card Length Inspector dialog.
"""

from aqt import dialogs, mw
from aqt.browser import Browser
from aqt.operations.note import remove_notes
from aqt.qt import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    Qt,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)
from aqt.utils import askUser, restoreGeom, saveGeom, showWarning, tooltip

from .scanning import ALL_FIELDS, group_by_note_type, scan_notes

ADDON_PACKAGE = __name__.split(".")[0]
PREVIEW_LEN = 120
GEOM_KEY = "cardLengthInspector"

COL_COUNT, COL_DECK, COL_TYPE, COL_FIELD, COL_PREVIEW = range(5)


class _NumItem(QTableWidgetItem):
    """Table item that sorts numerically."""

    def __lt__(self, other):
        return int(self.text()) < int(other.text())


def _get_config() -> dict:
    return mw.addonManager.getConfig(ADDON_PACKAGE) or {}


# -- Browser tracking ------------------------------------------------------------
# Found via Qt's window list rather than aqt.dialogs, so it also works with
# add-ons that allow several Browser windows (they bypass aqt.dialogs).

_last_browser = None
_open_inspectors: set = set()


def track_focus(_old, new) -> None:
    """QApplication.focusChanged slot: remember the last Browser you used."""
    global _last_browser
    if new is not None:
        win = new.window()
        if isinstance(win, Browser):
            _last_browser = win


def _open_browsers() -> list:
    found = []
    for w in QApplication.topLevelWidgets():
        if isinstance(w, Browser):
            try:
                if w.isVisible():
                    found.append(w)
            except RuntimeError:  # Qt object already deleted
                pass
    return found


def find_browser():
    """The Browser you used most recently, else any open one, else None."""
    browsers = _open_browsers()
    if any(b is _last_browser for b in browsers):
        return _last_browser
    return browsers[-1] if browsers else None


def close_all_inspectors() -> None:
    for dlg in list(_open_inspectors):
        dlg.close()


class InspectorDialog(QDialog):
    def __init__(self, parent=None, query: str | None = None):
        # No parent: a normal top-level window (own taskbar entry, Win 11 snapping,
        # doesn't stay pinned above Anki).
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setWindowTitle("Card Length Inspector")
        _open_inspectors.add(self)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.config = _get_config()
        self._last_query = None
        self._nids_by_mid: dict = {}
        self._build_ui(query)
        self._refresh_note_types()
        restoreGeom(self, GEOM_KEY, default_size=(900, 550))

    # -- UI --------------------------------------------------------------------

    def _build_ui(self, query: str | None) -> None:
        cfg = self.config
        layout = QVBoxLayout(self)

        row = QHBoxLayout()
        row.addWidget(QLabel("Search:"))
        self.search_edit = QLineEdit(query or cfg.get("default_search", "deck:current"))
        self.search_edit.returnPressed.connect(self.scan)
        self.search_edit.editingFinished.connect(self._on_search_edited)
        row.addWidget(self.search_edit, 1)
        layout.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Note type:"))
        self.type_combo = QComboBox()
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        row.addWidget(self.type_combo, 2)

        row.addWidget(QLabel("Field:"))
        self.field_combo = QComboBox()
        row.addWidget(self.field_combo, 2)

        self.metric_combo = QComboBox()
        self.metric_combo.addItem("Words", "words")
        self.metric_combo.addItem("Characters", "chars")
        self.metric_combo.setCurrentIndex(1 if cfg.get("metric") == "chars" else 0)
        row.addWidget(self.metric_combo)

        row.addWidget(QLabel("≥"))
        self.min_spin = QSpinBox()
        self.min_spin.setRange(0, 1_000_000)
        self.min_spin.setValue(int(cfg.get("min_count", 30)))
        row.addWidget(self.min_spin)

        scan_btn = QPushButton("Scan")
        scan_btn.setDefault(True)
        scan_btn.clicked.connect(self.scan)
        row.addWidget(scan_btn)
        layout.addLayout(row)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Count", "Deck", "Note type", "Field", "Preview"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        for col in (COL_COUNT, COL_DECK, COL_TYPE, COL_FIELD):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(COL_PREVIEW, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(lambda _: self.open_in_browser())
        self.table.itemSelectionChanged.connect(self._sync_browser)
        layout.addWidget(self.table)

        bottom = QHBoxLayout()
        self.status = QLabel("Press Scan.")
        bottom.addWidget(self.status, 1)
        self.sync_check = QCheckBox("Sync with Browser")
        self.sync_check.setToolTip("Selecting a row selects that note in the Browser.")
        self.sync_check.setChecked(bool(self.config.get("sync_browser", True)))
        self.sync_check.toggled.connect(self._on_sync_toggled)
        bottom.addWidget(self.sync_check)
        open_btn = QPushButton("Open in Browser")
        open_btn.clicked.connect(self.open_in_browser)
        bottom.addWidget(open_btn)
        del_btn = QPushButton("Delete notes…")
        del_btn.clicked.connect(self.delete_selected)
        bottom.addWidget(del_btn)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

    # -- Note type / field pickers ---------------------------------------------

    def _refresh_note_types(self) -> bool:
        """Re-run the search and list the note types it contains.

        Keeps the current note type/field selection if still present.
        Returns False if the search is invalid.
        """
        query = self.search_edit.text().strip()
        try:
            nids = mw.col.find_notes(query)
        except Exception as e:  # invalid search syntax
            showWarning(f"Search failed:\n{e}", parent=self)
            return False
        self._last_query = query
        self._nids_by_mid = group_by_note_type(mw.col, nids)

        # Remember what was selected (or what's in config on first load).
        if self.type_combo.count():
            want_mid = self.type_combo.currentData()
            want_field = self.field_combo.currentText()
        else:
            model = mw.col.models.by_name(self.config.get("note_type") or "")
            want_mid = model["id"] if model else None
            want_field = self.config.get("field", ALL_FIELDS)

        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        self.type_combo.addItem(f"All note types ({len(nids)} notes)", None)
        for mid, mnids in sorted(
            self._nids_by_mid.items(), key=lambda kv: (-len(kv[1]), self._type_name(kv[0]))
        ):
            noun = "note" if len(mnids) == 1 else "notes"
            self.type_combo.addItem(f"{self._type_name(mid)} ({len(mnids)} {noun})", mid)
        idx = self.type_combo.findData(want_mid) if want_mid is not None else 0
        self.type_combo.setCurrentIndex(max(idx, 0))
        self.type_combo.blockSignals(False)
        self._on_type_changed(want_field=want_field)
        return True

    def _on_search_edited(self) -> None:
        if self.search_edit.text().strip() != self._last_query:
            self._refresh_note_types()

    def _on_type_changed(self, *_args, want_field: str | None = None) -> None:
        if want_field is None:
            want_field = self.field_combo.currentText()
        mid = self.type_combo.currentData()
        self.field_combo.clear()
        self.field_combo.addItem(ALL_FIELDS)
        if mid is not None:
            model = mw.col.models.get(mid)
            self.field_combo.addItems([f["name"] for f in model["flds"]])
        idx = self.field_combo.findText(want_field)
        self.field_combo.setCurrentIndex(max(idx, 0))

    @staticmethod
    def _type_name(mid) -> str:
        model = mw.col.models.get(mid)
        return model["name"] if model else f"(unknown {mid})"

    # -- Scan ------------------------------------------------------------------

    def scan(self) -> None:
        if not self._refresh_note_types():
            return
        mid = self.type_combo.currentData()
        field = self.field_combo.currentText()
        metric = self.metric_combo.currentData()
        threshold = self.min_spin.value()
        self._save_settings(mid, field, metric, threshold)

        if mid is None:
            note_ids = [n for mnids in self._nids_by_mid.values() for n in mnids]
        else:
            note_ids = self._nids_by_mid.get(mid, [])
        total = sum(len(v) for v in self._nids_by_mid.values())

        results = scan_notes(mw.col, note_ids, field, metric, threshold)
        self._fill_table(results)

        unit = "words" if metric == "words" else "chars"
        scope = "notes" if mid is None else f"{self._type_name(mid)} notes"
        msg = f"{len(results)} of {len(note_ids)} {scope} have ≥ {threshold} {unit}"
        if mid is not None and total > len(note_ids):
            msg += f" · {total - len(note_ids)} notes of other types not scanned"
        self.status.setText(msg + ".  Double-click a row to edit it in the Browser.")

    def _fill_table(self, results) -> None:
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(results))
        for row, (n, nid, deck, ntype, field_label, text) in enumerate(results):
            count_item = _NumItem(str(n))
            count_item.setData(Qt.ItemDataRole.UserRole, nid)
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            preview = text if len(text) <= PREVIEW_LEN else text[:PREVIEW_LEN] + "…"
            preview_item = QTableWidgetItem(preview)
            preview_item.setToolTip(text)
            self.table.setItem(row, COL_COUNT, count_item)
            self.table.setItem(row, COL_DECK, QTableWidgetItem(deck))
            self.table.setItem(row, COL_TYPE, QTableWidgetItem(ntype))
            self.table.setItem(row, COL_FIELD, QTableWidgetItem(field_label))
            self.table.setItem(row, COL_PREVIEW, preview_item)
        self.table.setSortingEnabled(True)
        self.table.sortItems(COL_COUNT, Qt.SortOrder.DescendingOrder)

    def _save_settings(self, mid, field: str, metric: str, threshold: int) -> None:
        note_type = self._type_name(mid) if mid is not None else ""
        self.config.update(note_type=note_type, field=field, metric=metric, min_count=threshold)
        mw.addonManager.writeConfig(ADDON_PACKAGE, self.config)

    # -- Actions ---------------------------------------------------------------

    def _selected_note_ids(self) -> list[int]:
        rows = {idx.row() for idx in self.table.selectionModel().selectedRows()}
        return [self.table.item(r, COL_COUNT).data(Qt.ItemDataRole.UserRole) for r in sorted(rows)]

    # -- Browser sync ----------------------------------------------------------

    def _on_sync_toggled(self, checked: bool) -> None:
        self.config["sync_browser"] = checked
        mw.addonManager.writeConfig(ADDON_PACKAGE, self.config)
        if checked:
            self._sync_browser()

    def _all_result_nids(self) -> list[int]:
        return [
            self.table.item(r, COL_COUNT).data(Qt.ItemDataRole.UserRole)
            for r in range(self.table.rowCount())
        ]

    def _sync_browser(self) -> None:
        if not self.sync_check.isChecked():
            return
        nids = self._selected_note_ids()
        if len(nids) != 1:
            return
        nid = nids[0]
        try:
            cids = mw.col.get_note(nid).card_ids()
        except Exception:  # note was deleted elsewhere
            return
        if not cids:
            return
        cid = cids[0]
        results_search = "nid:" + ",".join(str(n) for n in self._all_result_nids())

        browser = find_browser()
        if browser is None:
            # Opening the Browser with the results search; then select the card.
            browser = dialogs.open("Browser", mw, search=(results_search,))
            self._select_in_browser(browser, cid, results_search)
            self.raise_()
            self.activateWindow()
            return
        browser.editor.call_after_note_saved(
            lambda: self._select_in_browser(browser, cid, results_search)
        )

    def _select_in_browser(self, browser, cid: int, results_search: str) -> None:
        try:
            if browser.table._model.get_card_row(cid) is None:
                browser.search_for_terms(results_search)
            browser.table.select_single_card(cid)
        except Exception:
            # Private API changed: fall back to showing just this note.
            browser.search_for_terms(f"cid:{cid}")

    def open_in_browser(self) -> None:
        nids = self._selected_note_ids()
        if not nids:
            tooltip("Select one or more rows first.", parent=self)
            return
        search = "nid:" + ",".join(str(n) for n in nids)
        dialogs.open("Browser", mw, search=(search,))

    def delete_selected(self) -> None:
        nids = self._selected_note_ids()
        if not nids:
            tooltip("Select one or more rows first.", parent=self)
            return
        noun = "note" if len(nids) == 1 else "notes"
        if not askUser(
            f"Delete {len(nids)} {noun} (and all their cards)?\n\n"
            "You can undo this from the main window (Edit → Undo).",
            parent=self,
            defaultno=True,
        ):
            return
        remove_notes(parent=self, note_ids=nids).success(
            lambda _: self._drop_rows(set(nids))
        ).run_in_background()

    def _drop_rows(self, nids: set[int]) -> None:
        for row in reversed(range(self.table.rowCount())):
            if self.table.item(row, COL_COUNT).data(Qt.ItemDataRole.UserRole) in nids:
                self.table.removeRow(row)
        self.status.setText(f"Deleted {len(nids)} note(s). {self.table.rowCount()} rows left.")

    # -- Lifecycle -------------------------------------------------------------

    def closeEvent(self, evt) -> None:
        saveGeom(self, GEOM_KEY)
        _open_inspectors.discard(self)
        super().closeEvent(evt)
