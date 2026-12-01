# Arma 3 Mod Organizer

A companion to the official Arma 3 Launcher (not a replacement). It manages your mod **presets** by
composing them from reusable **mod sets**, so a change to a shared set reaches every preset that uses it.

## Concepts
- **Mod set**: a named list of mods (e.g. `Core`, `Cold War Maps`).
- **Config**: one launcher preset = included sets + extra mods − excluded mods, plus DLCs to load.
- **Generate** writes each config as `<name>.preset2` into the launcher's `Presets` folder. Presets whose
  content is unchanged are not touched. Order-only changes show as *reordered* and can be skipped. Every write
  first backs up the whole `Presets` folder to `data\backups\<timestamp>\`. Presets that no config manages
  and `arma3.defaultpreset2` are never modified.

## Requirements
Windows with the Arma 3 Launcher (Steam). Python 3.10+ is needed only to run from source.

## Install
- **Release:** download `Arma3ModOrganizer-<version>.zip` from the GitHub Releases page, extract it into a
  folder you can write to (for example `Documents\Arma3ModOrganizer`, not `Program Files`), and run
  `Arma3ModOrganizer.exe`. The app is portable: it keeps its data in a `data` folder next to the exe.
  To update, replace the exe and keep the `data` folder.
- **From source:** clone the repository and run `run.bat`. It creates `.venv` on first run. You can also run
  `.venv\Scripts\python -m a3mo`. Data is kept in `data\` in the repository folder.

The launcher's data is read from `%LOCALAPPDATA%\Arma 3 Launcher`. If yours is somewhere else, set it
with **Launcher folder…** in the toolbar. Workshop and local mod folders are found from the launcher's data.

## Usage

1. On first start, import your existing launcher presets. Each one becomes a config.
2. **Analysis → Suggest sets** proposes a `Core` set plus groups of mods shared by the same configs.
   Rename or uncheck the suggestions, then apply. Every preset keeps exactly the same mods (this is verified); load order may change.
3. Edit sets in **Mod Sets**: the available mods list is always shown on the right. Add with
   double-click, Enter, *◀ Add to set* or by dragging. Typing a filter that matches one mod and pressing
   Enter adds it. Remove with Delete, *Remove ▶* or by dragging back. Click column headers to sort.
   **Order:** a config's load order is its included sets in order, then its extra mods. Drag rows to reorder
   a set's mods or a config's extra mods (or Ctrl+↑/↓, or right-click → move/sort by name). Drag the
   included sets in a config to order them. Reordering works while the list is sorted by **#** with no filter.
   In **Configs**, the *Extra mods* and *Excluded* pages have the same side panel. Extra mods can come from
   all known mods; exclusions can only come from the config's included sets. In **Configs → Resulting preset**, use *Move selected to set…* to promote a
   config's extra mods into a shared set.
   **Type filter:** the *Type ▾* button next to each mod list filters by Steam Workshop tags (Terrain,
   Weapon, Mechanics, …; a mod shows if it has any ticked tag). Typing a tag in the text filter also works.
   Tags are downloaded from the Workshop in the background for mods not seen before and cached in
   `data\workshop_cache.json`, together with each mod's Workshop title, which names mods the launcher
   doesn't know (not subscribed); the toolbar's *Refresh Workshop info* re-downloads all. Without a network
   connection the cached tags are used, and mods without tags are under *(untagged)*.
4. **Generate presets** (Ctrl+G) shows a dry run (new/changed, +/− mods, warnings), then writes the files.
   Restart the launcher if it was open.

Mods come from the launcher's `Steam.json`, plus any mod in the `!Workshop` folder it doesn't list yet (the
launcher updates that file only now and then, so mods subscribed while it runs would otherwise be missing).
A local mod's id is its folder path. If local mod folders were moved, the organizer finds them by folder
name and updates the library automatically; generate presets afterwards.
Warnings (orange) mark mods that are not installed according to that data, local mod
folders that don't exist, and mods missing a Workshop dependency. They never block generating.

Headless (also works with `Arma3ModOrganizer.exe`): `python -m a3mo --import`, `python -m a3mo --generate [--dry-run] [--ignore-order] [--presets-dir DIR]`.

Data lives in `data\library.json` (with `--library PATH`, the workshop cache and backups go next to that file).

## Development
```
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
.venv\Scripts\pyinstaller a3mo.spec      # builds dist\Arma3ModOrganizer.exe
```
The exe is windowed. When started from a terminal with the headless flags, it prints to that terminal.

## License
MIT, see [LICENSE](LICENSE).
