"""Reusable widgets: mod table, mod picker dialog, editable mod list."""
from __future__ import annotations

import re
from typing import Callable

from PySide6.QtCore import QItemSelectionModel, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QMenu, QToolTip, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QToolButton,
    QVBoxLayout, QWidget,
)

from ..launcher_data import ModCatalog, local_mod_id

DLC_NAMES = {
    1021790: "Contact",
    1042220: "Global Mobilization",
    1175380: "Spearhead 1944",
    1227700: "S.O.G. Prairie Fire",
    1294440: "CSLA Iron Curtain",
    1681170: "Western Sahara",
    2647760: "Reaction Forces",
    2647830: "Expeditionary Forces",
}

WARN_COLOR = QColor("#d9822b")
ID_ROLE = Qt.UserRole
UNTAGGED = "(untagged)"  # pseudo-tag for the type filter: mods without Workshop tags


def parse_mod_ids(text: str) -> list[str]:
    """Accept workshop URLs, bare numbers, ``steam:N``, ``local:PATH`` or local @mod paths."""
    out = []
    for raw in text.splitlines():
        line = raw.strip().strip('"')
        if not line:
            continue
        if m := re.search(r"[?&]id=(\d+)", line):
            out.append(f"steam:{m.group(1)}")
        elif m := re.fullmatch(r"(?:steam:)?(\d+)", line):
            out.append(f"steam:{m.group(1)}")
        elif line.lower().startswith("local:") or re.match(r"^[A-Za-z]:[\\/]", line):
            path = line.split(":", 1)[1] if line.lower().startswith("local:") else line
            out.append(local_mod_id(path))
    return out


SIZE_ROLE = Qt.UserRole + 1


def format_size(size: int | None) -> str:
    """Bytes as e.g. "512 KB", "1.6 GB"; "" if unknown."""
    if size is None:
        return ""
    value = float(size)
    for unit in ("B", "KB", "MB"):
        if value < 1024:
            return f"{value:.0f} {unit}" if unit != "MB" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.2f} GB"


class _SizeItem(QTableWidgetItem):
    """Sorts by the byte count in SIZE_ROLE, not by the displayed text."""

    def __lt__(self, other) -> bool:
        return (self.data(SIZE_ROLE) or 0) < (other.data(SIZE_ROLE) or 0)


class ModTable(QTableWidget):
    """Read-only table of mods: [#] | Name | Status | [Size] | [extra columns] | [Tags] | ID.

    Emits ``activated`` (double-click / Enter), ``delete_pressed`` (Delete key) and
    ``dropped`` (ids dragged in from another ModTable). By default activating a row
    opens its Workshop page (``open_on_activate``).

    ``numbered`` adds a "#" column with each mod's position in the list. ``reorderable``
    (implies numbered) lets the user drag rows within the table, press Ctrl+Up/Down,
    or sort by name from the context menu; the new order is emitted via ``reordered``.
    Reordering needs the view sorted by "#" with no filter, so what you see is the
    real order.

    ``show_tags`` adds a column with the mod's Workshop type tags; ``set_tag_filter``
    shows only mods having any of the given tags (see ``TagFilterButton``).

    ``show_size`` adds a "Size" column (sorted by bytes; unknown sizes sort first).
    """

    activated = Signal(list)
    delete_pressed = Signal(list)
    dropped = Signal(list)
    reordered = Signal(list)

    def __init__(self, extra_header: str | list[str] | None = None, parent=None, open_on_activate: bool = True,
                 drag: bool = False, accept_drops: bool = False, numbered: bool = False,
                 reorderable: bool = False, show_tags: bool = False, show_size: bool = False):
        # One extra column (str) or several (list); ``set_mods(extra=...)`` values match.
        self.extra_headers = [extra_header] if isinstance(extra_header, str) else list(extra_header or [])
        self.show_tags = show_tags
        self.show_size = show_size
        self.reorderable = reorderable
        self.numbered = numbered or reorderable
        headers = (["#"] if self.numbered else []) + ["Name", "Status"] + (["Size"] if show_size else []) + \
            self.extra_headers + \
            (["Tags"] if show_tags else []) + ["ID"]
        self.col = {h: i for i, h in enumerate(headers)}
        super().__init__(0, len(headers), parent)
        self.setHorizontalHeaderLabels(headers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.ElideRight)
        self.setStyleSheet("QTableWidget::item { padding: 0px 8px; }")
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(self.fontMetrics().height() + 10)
        h = self.horizontalHeader()
        h.setStretchLastSection(False)
        h.setMinimumSectionSize(36)
        # Name takes the remaining width; long free-text columns (extra, ID) get a
        # fixed, user-resizable width so they can't squeeze the name column.
        h.setSectionResizeMode(self.col["Name"], QHeaderView.Stretch)
        h.setSectionResizeMode(self.col["Status"], QHeaderView.ResizeToContents)
        if show_size:
            h.setSectionResizeMode(self.col["Size"], QHeaderView.ResizeToContents)
        if self.numbered:
            h.setSectionResizeMode(self.col["#"], QHeaderView.Fixed)
            self.setColumnWidth(self.col["#"], self.fontMetrics().horizontalAdvance("9999") + 26)
        widths = {"ID": 150} | {h: 130 for h in self.extra_headers} | ({"Tags": 160} if show_tags else {})
        for name, width in widths.items():
            h.setSectionResizeMode(self.col[name], QHeaderView.Interactive)
            self.setColumnWidth(self.col[name], width)
        self.setSortingEnabled(True)
        self.sortByColumn(self.col["#"] if self.numbered else self.col["Name"], Qt.AscendingOrder)
        self.setDragEnabled(drag or reorderable)
        self.setAcceptDrops(accept_drops or reorderable)
        if drag or accept_drops or reorderable:
            self.setDragDropMode(QAbstractItemView.DragDrop)
            self.setDefaultDropAction(Qt.CopyAction)
            self.setDropIndicatorShown(True)
        self._ids: list[str] = []
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        if open_on_activate:
            self.setToolTip("Double-click to open the Workshop page")
            self.activated.connect(lambda ids: self._open_url(ids[0]) if ids else None)
        self.cellDoubleClicked.connect(lambda r, _c: self.activated.emit([self.item(r, 0).data(ID_ROLE)]))
        self._catalog: ModCatalog | None = None
        self._filter = ""
        self._tags: set[str] = set()

    def set_mods(self, ids: list[str], catalog: ModCatalog, extra: dict[str, str | tuple[str, ...]] | None = None,
                 warn: dict[str, str] | None = None) -> None:
        """``extra`` maps mod id -> extra column text (a tuple when there are several extra columns).
        ``warn`` maps mod id -> extra warning text appended to the status column."""
        self._catalog = catalog
        self._ids = list(ids)
        selected = set(self.selected_ids())
        self.clearSelection()
        self.setSortingEnabled(False)
        self.setRowCount(len(ids))
        for row, mid in enumerate(ids):
            info = catalog.info(mid)
            status = "OK" if info.installed else "Not installed"
            if warn and mid in warn:
                status = warn[mid] if info.installed else f"{status}; {warn[mid]}"
            extra_vals = (extra or {}).get(mid, ())
            extra_vals = [extra_vals] if isinstance(extra_vals, str) else list(extra_vals)
            extra_vals = (extra_vals + [""] * len(self.extra_headers))[:len(self.extra_headers)]
            tags_text = ", ".join(info.tags)
            size = catalog.size(mid) if self.show_size else None
            cells = ([row + 1] if self.numbered else []) + [info.name, status] + \
                ([format_size(size)] if self.show_size else []) + extra_vals + ([tags_text] if self.show_tags else []) + [mid]
            bad = not info.installed or bool(warn and mid in warn)
            tip = f"{info.name}\n{mid}\n{status}" + (f"\nSize: {format_size(size)}" if size is not None else "") \
                + "".join(
                f"\n{h}: {v}" for h, v in zip(self.extra_headers, extra_vals) if v) \
                + (f"\nTags: {tags_text}" if tags_text else "")
            if self.reorderable:
                tip += "\n\nDrag to reorder (Ctrl+Up/Down)"
            for col, value in enumerate(cells):
                if self.show_size and col == self.col["Size"]:
                    item = _SizeItem()
                    item.setData(SIZE_ROLE, -1 if size is None else size)
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                else:
                    item = QTableWidgetItem()
                item.setData(Qt.DisplayRole, value)  # ints sort numerically
                item.setData(ID_ROLE, mid)
                item.setToolTip(tip)
                if bad:
                    item.setForeground(QBrush(WARN_COLOR))
                self.setItem(row, col, item)
        self.setSortingEnabled(True)
        self.apply_filter(self._filter)
        sel = self.selectionModel()
        for r in range(self.rowCount()):
            if self.item(r, 0).data(ID_ROLE) in selected:
                sel.select(self.model().index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)

    def apply_filter(self, text: str) -> None:
        """Text filter: matches any column (hidden ones too) or a tag. Combined with the tag filter."""
        self._filter = text
        t = text.lower()
        for r in range(self.rowCount()):
            tags = self._catalog.tags(self.item(r, 0).data(ID_ROLE)) if self._catalog else []
            text_ok = not t or any(t in self.item(r, c).text().lower() for c in range(self.columnCount())
                                   if c not in (self.col.get("#"), self.col.get("Size"))) or any(t in g.lower() for g in tags)
            tag_ok = not self._tags or bool(self._tags & set(tags)) or (UNTAGGED in self._tags and not tags)
            self.setRowHidden(r, not (text_ok and tag_ok))

    def set_tag_filter(self, tags: set[str]) -> None:
        self._tags = set(tags)
        self.apply_filter(self._filter)

    def visible_ids(self) -> list[str]:
        return [self.item(r, 0).data(ID_ROLE) for r in range(self.rowCount()) if not self.isRowHidden(r)]

    def selected_ids(self) -> list[str]:
        rows = sorted({i.row() for i in self.selectedIndexes() if not self.isRowHidden(i.row())})
        return [self.item(r, 0).data(ID_ROLE) for r in rows]

    def keyPressEvent(self, event) -> None:
        key, ctrl = event.key(), bool(event.modifiers() & Qt.ControlModifier)
        if key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_pressed.emit(self.selected_ids())
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            self.activated.emit(self.selected_ids())
        elif ctrl and key in (Qt.Key_Up, Qt.Key_Down) and self.reorderable:
            self.move_selected(-1 if key == Qt.Key_Up else 1)
        else:
            super().keyPressEvent(event)

    # --- reordering ---------------------------------------------------------
    def in_order_view(self) -> bool:
        h = self.horizontalHeader()
        return (self.reorderable and not self._filter and not self._tags and h.sortIndicatorSection() == self.col["#"]
                and h.sortIndicatorOrder() == Qt.AscendingOrder)

    def _order_hint(self) -> None:
        QToolTip.showText(QCursor.pos(), "To reorder, sort by the # column (ascending) and clear the filters.", self)

    def move_selected(self, step: int) -> None:
        if not self.in_order_view():
            self._order_hint()
            return
        moving = set(self.selected_ids())
        order = list(self._ids)
        idxs = [i for i, m in enumerate(order) if m in moving]
        if not idxs or (step < 0 and idxs[0] == 0) or (step > 0 and idxs[-1] == len(order) - 1):
            return
        for i in (idxs if step < 0 else reversed(idxs)):
            order[i], order[i + step] = order[i + step], order[i]
        self.reordered.emit(order)

    def _move_to(self, moving: list[str], target: str | None, after: bool) -> None:
        if target in moving:
            return
        rest = [m for m in self._ids if m not in set(moving)]
        pos = len(rest) if target is None else rest.index(target) + (1 if after else 0)
        moving = [m for m in self._ids if m in set(moving)]  # keep their relative order
        new = rest[:pos] + moving + rest[pos:]
        if new != self._ids:
            self.reordered.emit(new)

    # Drag & drop. From another ModTable: payload is that table's selection (emits
    # ``dropped``). Within this table: reorder (emits ``reordered``).
    def dragEnterEvent(self, event) -> None:
        src = event.source()
        if src is self and self.reorderable:
            if self.in_order_view():
                event.accept()
            else:
                self._order_hint()
                event.ignore()
        elif self.acceptDrops() and isinstance(src, ModTable) and src is not self:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.source() is self and self.reorderable and self.in_order_view():
            super().dragMoveEvent(event)  # draws the drop indicator line
            event.setDropAction(Qt.MoveAction)
            event.accept()
        else:
            self.dragEnterEvent(event)

    def dropEvent(self, event) -> None:
        src = event.source()
        if src is self and self.reorderable:
            event.setDropAction(Qt.IgnoreAction)  # we reorder the data ourselves
            event.accept()
            self.setState(QAbstractItemView.NoState)
            self.viewport().update()
            if self.in_order_view():
                pos = event.position().toPoint()
                index = self.indexAt(pos)
                if index.isValid():
                    target = self.item(index.row(), 0).data(ID_ROLE)
                    after = pos.y() > self.visualRect(index).center().y()
                else:
                    target, after = None, True
                self._move_to(self.selected_ids(), target, after)
        elif isinstance(src, ModTable) and src is not self:
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.dropped.emit(src.selected_ids())

    def _context_menu(self, pos) -> None:
        item = self.itemAt(pos)
        if not item or not self._catalog:
            return
        mid = item.data(ID_ROLE)
        menu = QMenu(self)
        menu.addAction("Open Workshop page", lambda: self._open_url(mid)).setEnabled(bool(self._catalog.info(mid).url))
        menu.addAction("Copy id(s)", lambda: QApplication.clipboard().setText("\n".join(self.selected_ids() or [mid])))
        if self.reorderable:
            menu.addSeparator()
            menu.addAction("Move up\tCtrl+Up", lambda: self.move_selected(-1))
            menu.addAction("Move down\tCtrl+Down", lambda: self.move_selected(1))
            menu.addAction("Move to top", lambda: self._move_to(self.selected_ids(), self._ids[0], False)
                           if self.in_order_view() else self._order_hint())
            menu.addAction("Move to bottom", lambda: self._move_to(self.selected_ids(), None, True)
                           if self.in_order_view() else self._order_hint())
            menu.addAction("Set order by name (A→Z)", lambda: self.reordered.emit(
                sorted(self._ids, key=lambda m: self._catalog.name(m).lower())))
            menu.addAction("Show in load order (sort by #)", lambda: self.sortByColumn(self.col["#"], Qt.AscendingOrder))
        menu.exec(self.viewport().mapToGlobal(pos))

    def _open_url(self, mid: str) -> None:
        if self._catalog and (url := self._catalog.info(mid).url):
            QDesktopServices.openUrl(QUrl(url))


class _StickyMenu(QMenu):
    """Menu that stays open while checkable entries are toggled."""

    def mouseReleaseEvent(self, event) -> None:
        action = self.activeAction()
        if action and action.isCheckable() and action.isEnabled():
            action.trigger()
            return
        super().mouseReleaseEvent(event)


class TagFilterButton(QToolButton):
    """"Type ▾" drop-down of Workshop tags with counts; emits ``changed`` with the ticked tags.

    Pair with ``ModTable.set_tag_filter``. A mod matches if it has any ticked tag.
    """

    changed = Signal(object)  # set[str]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setToolTip("Filter by Steam Workshop type tags (shows mods with any ticked tag)")
        self._menu = _StickyMenu(self)
        self.setMenu(self._menu)
        self._selected: set[str] = set()
        self._clear = None
        self.set_mods([], None)

    def selected(self) -> set[str]:
        return set(self._selected)

    def set_mods(self, ids: list[str], catalog: ModCatalog | None) -> None:
        """Rebuild the menu from the tags of ``ids``, keeping ticked tags."""
        counts = catalog.tag_counts(ids) if catalog else {}
        untagged = sum(1 for m in ids if not catalog.tags(m)) if catalog else 0
        if untagged:
            counts[UNTAGGED] = untagged
        for tag in self._selected - counts.keys():
            counts[tag] = 0
        self._menu.clear()
        self._clear = self._menu.addAction("Clear", self.clear)
        self._clear.setEnabled(bool(self._selected))
        self._menu.addSeparator()
        if not counts:
            self._menu.addAction("No tags (fetched from the Workshop)").setEnabled(False)
        for tag, n in counts.items():
            a = self._menu.addAction(f"{tag} ({n})".replace("&", "&&"))
            a.setCheckable(True)
            a.setChecked(tag in self._selected)
            a.setData(tag)
            a.toggled.connect(lambda on, t=tag: self._toggle(t, on))
        self._update_text()

    def set_selected(self, tags: set[str]) -> None:
        for a in self._menu.actions():
            if a.isCheckable():
                a.setChecked(a.data() in tags)  # emits changed via _toggle

    def clear(self) -> None:
        if not self._selected:
            return
        self._selected.clear()
        for a in self._menu.actions():
            a.blockSignals(True)
            a.setChecked(False)
            a.blockSignals(False)
        self._changed()

    def _toggle(self, tag: str, on: bool) -> None:
        if on:
            self._selected.add(tag)
        else:
            self._selected.discard(tag)
        self._changed()

    def _changed(self) -> None:
        self._clear.setEnabled(bool(self._selected))
        self._update_text()
        self.changed.emit(self.selected())

    def _update_text(self) -> None:
        tags = sorted(self._selected, key=str.lower)
        label = "Type" if not tags else f"Type: {', '.join(tags[:2])}" + (f" +{len(tags) - 2}" if len(tags) > 2 else "")
        self.setText(label.replace("&", "&&") + "  ▾")


class AvailableModsPanel(QWidget):
    """Always-visible list of mods to pick from, next to a list being edited.

    ``target`` names that list in labels ("set", "config", …); ``title``, ``add_text`` and
    ``hide_text`` override the defaults. ``show_unassigned`` toggles the "Not in any set" filter.
    """

    add_requested = Signal(list)
    remove_requested = Signal(list)  # mods dragged back here from the edited list

    def __init__(self, parent=None, target: str = "set", title: str = "Available mods",
                 add_text: str | None = None, hide_text: str | None = None, show_unassigned: bool = True):
        super().__init__(parent)
        self.filter = QLineEdit(placeholderText="Filter… (name, id, set, tag)   Enter = add if one match")
        self.filter.setClearButtonEnabled(True)
        self.hide_in_set = QCheckBox(hide_text or f"Hide mods already in {target}")
        self.hide_in_set.setChecked(True)
        self.installed_only = QCheckBox("Installed only")
        self.unassigned_only = QCheckBox("Not in any set")
        self.unassigned_only.setVisible(show_unassigned)
        self.tag_filter = TagFilterButton()
        self.table = ModTable(extra_header="In sets", open_on_activate=False, drag=True, accept_drops=True,
                              show_tags=True)
        self.table.setToolTip(f"Double-click, Enter or drag onto the {target} to add")
        # Status is shown by colour and ID in the tooltip; hidden columns are still filterable.
        self.table.setColumnHidden(self.table.col["Status"], True)
        self.table.setColumnHidden(self.table.col["ID"], True)
        self.count = QLabel()
        add = QPushButton(add_text or f"◀  Add to {target}")
        add.clicked.connect(lambda: self._emit_add(self.table.selected_ids()))
        self.table.activated.connect(self._emit_add)
        self.table.dropped.connect(self.remove_requested)
        self.filter.textChanged.connect(self._filter_changed)
        self.tag_filter.changed.connect(self._tags_changed)
        self.filter.returnPressed.connect(self._enter_in_filter)
        for cb in (self.hide_in_set, self.installed_only, self.unassigned_only):
            cb.toggled.connect(self.refresh)

        opts = QHBoxLayout()
        opts.addWidget(self.tag_filter)
        for cb in (self.hide_in_set, self.installed_only, self.unassigned_only):
            opts.addWidget(cb)
        opts.addStretch(1)
        bottom = QHBoxLayout()
        bottom.addWidget(add)
        bottom.addWidget(self.count, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(f"<b>{title}</b>")
        lay.addWidget(self.title)
        lay.addWidget(self.filter)
        lay.addLayout(opts)
        lay.addWidget(self.table, 1)
        lay.addLayout(bottom)
        self._all: list[str] = []
        self._in_set: set[str] = set()
        self._usage: dict[str, list[str]] = {}
        self._catalog: ModCatalog | None = None
        self._active = False

    def set_context(self, all_ids: list[str], in_set: list[str] | None, usage: dict[str, list[str]],
                    catalog: ModCatalog) -> None:
        """``usage``: mod id -> names of sets containing it. ``in_set`` None means no set is selected."""
        self._all, self._usage, self._catalog = all_ids, usage, catalog
        self._active = in_set is not None
        self._in_set = set(in_set or [])
        self.refresh()

    def refresh(self) -> None:
        if self._catalog is None:
            return
        ids = [m for m in self._all
               if not (self.hide_in_set.isChecked() and m in self._in_set)
               and not (self.installed_only.isChecked() and not self._catalog.installed(m))
               and not (self.unassigned_only.isChecked() and self._usage.get(m))]
        self.table.set_mods(ids, self._catalog, extra={m: ", ".join(self._usage.get(m, [])) for m in ids})
        self.tag_filter.set_mods(ids, self._catalog)
        self._update_count()
        self.setEnabled(self._active)

    def _filter_changed(self, text: str) -> None:
        self.table.apply_filter(text)
        self._update_count()

    def _tags_changed(self, tags: set[str]) -> None:
        self.table.set_tag_filter(tags)
        self._update_count()

    def _update_count(self) -> None:
        self.count.setText(f"{len(self.table.visible_ids())} shown")

    def _emit_add(self, ids: list[str]) -> None:
        ids = [m for m in ids if m not in self._in_set]
        if ids and self._active:
            self.add_requested.emit(ids)

    def _enter_in_filter(self) -> None:
        visible = self.table.visible_ids()
        if len(visible) == 1:
            self._emit_add(visible)
            self.filter.selectAll()
        elif visible:
            self.table.setFocus()
            self.table.selectRow(next(r for r in range(self.table.rowCount()) if not self.table.isRowHidden(r)))


def ask_mod_ids(parent, title: str = "Add mods") -> list[str]:
    """Dialog to paste Workshop URLs / ids / local @mod paths, one per line."""
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.resize(560, 300)
    text = QPlainTextEdit()
    text.setPlaceholderText("One per line: Workshop URL, workshop id, steam:ID, or local @mod folder path")
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    lay = QVBoxLayout(dlg)
    lay.addWidget(text)
    lay.addWidget(buttons)
    return parse_mod_ids(text.toPlainText()) if dlg.exec() else []


class ModListEditor(QWidget):
    """A titled ModTable bound to a mutable list of ids; pairs with an AvailableModsPanel.

    Mods arrive via ``add_ids`` (panel / drops from another ModTable / paste) and leave via
    ``remove_ids`` (Remove button, Delete key, dragging back to the panel).
    ``before_add`` lets the owner react to additions (e.g. un-exclude a mod).
    """

    changed = Signal()

    def __init__(self, title: str, parent=None, reorderable: bool = False, allow_paste: bool = False,
                 before_add: Callable[[list[str]], None] | None = None):
        super().__init__(parent)
        self._ids: list[str] | None = None
        self._catalog: ModCatalog | None = None
        self._before_add = before_add
        self.title = QLabel(f"<b>{title}</b>")
        self.table = ModTable(reorderable=reorderable, drag=True, accept_drops=True)
        self.table.setColumnHidden(self.table.col["Status"], True)
        self.table.setColumnHidden(self.table.col["ID"], True)
        self.table.reordered.connect(self._reordered)
        self.table.dropped.connect(self.add_ids)
        self.table.delete_pressed.connect(self.remove_ids)
        self.filter = QLineEdit(placeholderText="Filter…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.table.apply_filter)
        self.tag_filter = TagFilterButton()
        self.tag_filter.changed.connect(self.table.set_tag_filter)
        self.paste_btn = QPushButton("Paste ids / URLs…")
        self.paste_btn.setToolTip("Add mods that aren't in the list (Workshop URLs, ids, local @mod paths)")
        self.paste_btn.clicked.connect(lambda: self.add_ids(ask_mod_ids(self, "Add mods")))
        self.paste_btn.setVisible(allow_paste)
        self.remove_btn = QPushButton("Remove  ▶")
        self.remove_btn.clicked.connect(lambda: self.remove_ids(self.table.selected_ids()))
        bottom = QHBoxLayout()
        bottom.addWidget(self.paste_btn)
        bottom.addStretch(1)
        bottom.addWidget(self.remove_btn)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        filters = QHBoxLayout()
        filters.addWidget(self.filter, 1)
        filters.addWidget(self.tag_filter)
        lay.addWidget(self.title)
        lay.addLayout(filters)
        lay.addWidget(self.table, 1)
        lay.addLayout(bottom)

    def bind(self, ids: list[str] | None, catalog: ModCatalog) -> None:
        self._ids, self._catalog = ids, catalog
        self.setEnabled(ids is not None)
        self.refresh()

    def ids(self) -> list[str]:
        return list(self._ids or [])

    def refresh(self) -> None:
        if self._catalog is not None:
            self.table.set_mods(self._ids or [], self._catalog)
            self.tag_filter.set_mods(self._ids or [], self._catalog)

    def add_ids(self, ids: list[str]) -> None:
        if self._ids is None:
            return
        new = [m for m in dict.fromkeys(ids) if m not in self._ids]
        if new:
            if self._before_add:
                self._before_add(new)
            self._ids.extend(new)
            self.refresh()
            self.changed.emit()

    def remove_ids(self, ids: list[str]) -> None:
        drop = set(ids)
        if self._ids is not None and drop & set(self._ids):
            self._ids[:] = [m for m in self._ids if m not in drop]
            self.refresh()
            self.changed.emit()

    def _reordered(self, order: list[str]) -> None:
        if self._ids is not None and sorted(order) == sorted(self._ids):
            self._ids[:] = order
            self.refresh()
            self.changed.emit()
