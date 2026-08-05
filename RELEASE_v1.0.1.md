# ⚡ Command Hub - Release v1.0.1
**Release Date:** 2026-08-05  
**Previous Version:** v1.0.0 (original script with no scroller)  
**Type:** Patch + Feature Update (All changes consolidated)

> This v1.0.1 release includes ALL fixes and enhancements done in this session — scroll fix, logging, UI fixes, global search, and enriched database.

---

## 📦 What’s Included in v1.0.1

| File | Purpose |
|------|---------|
| `main.py` | **Main app - v1.0.1 final build (rename to `command_hub.py` if you want)** |
| `commands.json` | Enriched database (310 commands, now active) |
| `command_hub.log` | Auto-created rotating log (2MB x 5) |

---

## ✅ All Changes in v1.0.1

### 1. CRITICAL BUG FIX - Scroll (Original Issue)
**Problem:** Adding more commands made them overflow, no way to see them.
```python
# BEFORE v1.0 (broken):
self.commands_container = QVBoxLayout()
right_layout.addLayout(self.commands_container) # grows off screen
```
**Fix in v1.0.1:**
```python
self.scroll = QScrollArea()
self.scroll.setWidgetResizable(True)
self.scroll_content = QWidget()
self.commands_container = QVBoxLayout(self.scroll_content)
self.scroll.setWidget(self.scroll_content)
right_layout.addWidget(self.scroll, 1) # scrollable!
```
- Added custom styled scrollbar (cyan handle)
- Fixed `clear_commands_layout()` using `takeAt()` loop
- Added `addStretch()` to keep commands top-aligned
- Fixed typo `copy*command` → `copy_command`
- Fixed artifacts `[self.data]` → `self.data`

### 2. UI Fix - Double Rectangle on Category Selection
**Problem:** Clicking a category showed 2 boxes (dotted focus + selected border).
**Fix:**
```css
QListWidget#categoryList { outline: 0px; } /* kills dotted focus */
QListWidget#categoryList::item { border: 1px solid transparent; }
QListWidget#categoryList::item:selected { border: 1px solid #00ffff; } /* single box */
```
Now only ONE cyan box around selected category (e.g., Git).

### 3. FEATURE - Global Search
**Problem:** Search only worked inside current category.
**Fix in v1.0.1:**
- Added combo box: `Current Category | All Categories`
- `Current`: old behavior, only filters selected category
- `All`: searches across ALL 8 categories, grouped with headers:
```
📁 Docker • 2 matches
📁 Linux • 5 matches
📁 Git • 1 match
```
- Works with Favorites filter, Tag filter, Sort (Most Used, Recently Used, etc.)
- All actions refactored to `copy_command(category, idx)` to work in global mode

### 4. FEATURE - Proper Logging
- Added `logging` + `RotatingFileHandler` (2MB x 5 backups)
- Log file: `command_hub.log`
- Format: `2026-08-05 16:10:22 | INFO | file:line func() | message`
- Logs: app start, platform, load/save, category select/rename/delete, copy, run, edit, search scope, tray, errors with traceback
- New 📄 button in top bar + tray menu + `Ctrl+L` → `LogViewerDialog` with Refresh / Clear / Open Folder

### 5. DATA FIX - Enriched JSON (310 commands)
**Before:** `tags: []`, `description: ""`, broken entities `&lt;`, `&gt;`, markdown `[a](b)`
**After:**
- `&lt;PID&gt;` → `<PID>`
- `[google.com](http://google.com)` → `google.com`
- `[https://example.com/file.tar.gz](https://...)` → `https://example.com/file.tar.gz`
- Added **485 unique tags**, avg 5 per command
- Added descriptions for all 310 commands

Example:
```json
{
  "name": "Disk usage (human readable)",
  "command": "df -h",
  "description": "Shows disk usage for all mounted filesystems in human-readable format.",
  "tags": ["linux", "disk", "df", "storage", "monitoring"]
}
```

### 6. BONUS FEATURES INCLUDED IN v1.0.1 (from intermediate builds)

These were built during session and are now part of v1.0.1 final app (`main.py`):

- **Edit/Delete/Duplicate** per command + Rename/Duplicate/Delete categories (right-click)
- **Description + Tags + Favorite ★** per command
- **Variable placeholders** `<ip>`, `<user>`, `{{port}}` → dialog asks for values before copy/run with live preview
- **Usage tracking**: `usage_count`, `last_used` + sorting Most Used / Recently Used / Newest
- **Tag filter + Favorites filter ★**
- **Run button ▶**: runs in terminal with confirmation (gnome-terminal, konsole, xterm, cmd)
- **System Tray**: close → tray, double-click restore
- **Always on Top 📌**
- **QSplitter** resizable panels
- **Import/Export**: Import JSON merge, Export Markdown cheat sheet
- **Shortcuts**: Ctrl+F search, Ctrl+N new command, Esc clear, Ctrl+Q minimize to tray, Ctrl+L logs
- **Card UI** with category badges, usage count

---

## 🔄 How to Upgrade from v1.0.0 to v1.0.1

1. Replace your old script with `main.py` (rename to `command_hub.py` if you want)
2. Replace `commands.json` with the new enriched version (backup old one)
3. Install dependency:
```bash
pip install PyQt6
python main.py
```
4. Log file `command_hub.log` will auto-create.

---

## 📊 Final Stats - v1.0.1

- **Commands:** 310 total (Linux 143, Trace32 43, Bash 47, Docker 19, K8s 15, Git 15, Windows 17, Networking 11)
- **Tags:** 485 unique
- **Features:** 15+ new features
- **Bugs Fixed:** 5 major (scroll, double border, HTML entities, markdown links, copy typo)
- **Code:** ~1420 lines in final app (single file)

---

## 📝 Quick Test Checklist for v1.0.1

- [ ] Add 20 commands to one category → scrollbar appears? ✅
- [ ] Click category → only one cyan box? ✅
- [ ] Search "docker" in "All Categories" → shows results from multiple cats? ✅
- [ ] Search "ls" in "Current Category" → only current cat results? ✅
- [ ] Click ★ on command → Fav filter shows it? ✅
- [ ] Copy command with `<ip>` → dialog asks for value? ✅
- [ ] Check `command_hub.log` → logs present? ✅
- [ ] Close window → goes to tray, double-click restores? ✅

---

**This is the complete v1.0.1 release as requested — all changes consolidated into one version.**
If you want I can zip it as `CommandHub-v1.0.1.zip` for distribution.
