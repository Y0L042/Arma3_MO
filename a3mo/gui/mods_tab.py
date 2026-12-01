"""Mods tab: every known mod with where it is used, searchable and filterable."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from .widgets import ModTable, TagFilterButton, format_size

STATUS_ALL, STATUS_INSTALLED, STATUS_MISSING = "All statuses", "Installed", "Not installed"
SOURCE_ALL, SOURCE_WORKSHOP, SOURCE_LOCAL = "All sources", "Workshop", "Local"


class ModsTab(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main

        self.search = QLineEdit(placeholderText="Search… (name, id, set, preset, tag)")
        self.search.setClearButtonEnabled(True)
        self.tag_filter = TagFilterButton()
        self.status = QComboBox()
        self.status.addItems([STATUS_ALL, STATUS_INSTALLED, STATUS_MISSING])
        self.source = QComboBox()
        self.source.addItems([SOURCE_ALL, SOURCE_WORKSHOP, SOURCE_LOCAL])
        self.no_set = QCheckBox("Not in any set")
        self.no_preset = QCheckBox("Not in any preset")
        self.no_preset.setToolTip("Not in the final mod list of any config (mods a config excludes count as not in it)")

        self.table = ModTable(extra_header=["In sets", "In presets"], show_tags=True, show_size=True)
        self.count = QLabel()

        self.search.textChanged.connect(self._search_changed)
        self.tag_filter.changed.connect(self._tags_changed)
        self.status.currentIndexChanged.connect(self.reload)
        self.source.currentIndexChanged.connect(self.reload)
        self.no_set.toggled.connect(self.reload)
        self.no_preset.toggled.connect(self.reload)

        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.tag_filter)
        filters.addWidget(self.status)
        filters.addWidget(self.source)
        filters.addWidget(self.no_set)
        filters.addWidget(self.no_preset)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("<b>All mods</b>"))
        lay.addLayout(filters)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.count)
        self._total = 0

    def reload(self) -> None:
        lib, cat = self.main.lib, self.main.catalog
        in_sets: dict[str, list[str]] = {}
        for name, s in lib.sets.items():
            for m in s.mods:
                in_sets.setdefault(m, []).append(name)
        in_presets: dict[str, list[str]] = {}
        for name, mods in lib.resolve_all().items():
            for m in mods:
                in_presets.setdefault(m, []).append(name)

        all_ids = self.main.all_known_mods()
        self._total = len(all_ids)
        status, source = self.status.currentText(), self.source.currentText()
        ids = [m for m in all_ids
               if not (status == STATUS_INSTALLED and not cat.installed(m))
               and not (status == STATUS_MISSING and cat.installed(m))
               and not (source == SOURCE_WORKSHOP and not m.startswith("steam:"))
               and not (source == SOURCE_LOCAL and not m.startswith("local:"))
               and not (self.no_set.isChecked() and in_sets.get(m))
               and not (self.no_preset.isChecked() and in_presets.get(m))]
        ids.sort(key=lambda m: cat.name(m).lower())
        extra = {m: (", ".join(in_sets.get(m, [])), ", ".join(in_presets.get(m, []))) for m in ids}
        self.table.set_mods(ids, cat, extra=extra)
        self.tag_filter.set_mods(ids, cat)
        self._update_count()

    def _search_changed(self, text: str) -> None:
        self.table.apply_filter(text)
        self._update_count()

    def _tags_changed(self, tags: set[str]) -> None:
        self.table.set_tag_filter(tags)
        self._update_count()

    def _update_count(self) -> None:
        visible = self.table.visible_ids()
        total = sum(self.main.catalog.size(m) or 0 for m in visible)
        self.count.setText(f"{len(visible)} of {self._total} mods shown · {format_size(total)}")
