# AlphaNumeric Pattern Series Generator

A modern, high-performance Windows 11 desktop application built with Python 3.12+, **PySide6 (Qt for Python)**, and **SQLite3**.

The application generates alphanumeric sequences using Excel-style column progression on trailing alphabetic characters, constructs exact Knuth-arrow mathematical expressions, displays results in a spreadsheet-style virtual table with zero UI lag, and permanently manages generated batches in an SQLite database.

---

## Key Features

- **Windows 11 Fluent Design**:
  - Segoe UI typography, rounded cards (`border-radius: 8px`), and clean spacing.
  - Light Theme, Dark Theme, and Windows System theme support.
  - High-DPI scaling, smooth modern scrollbars, and responsive layouts.
  - Fully offline and standalone.

- **Persistent Mantra or Doc Text**:
  - Prominent input box situated immediately above the Starting Value with matching sizing.
  - Automatically persists user-entered alphanumeric text across application restarts.
  - Includes manual "Save Mantra" confirmation and associates text with saved database generation batches.

- **Workspace Notepad Window ("Notes")**:
  - Prominent "Notes" button on the main toolbar located immediately to the right of the "Clear" button.
  - Opens a dedicated medium/small notepad window where users can type notes, formulas, instructions, or documentation.
  - **Save to Database**: Explicit button to save notes directly to the SQLite database.
  - **Persistent Auto-Save**: Auto-loads previously saved notes on launch and auto-saves on window close to guarantee zero data loss.
  - **Statistics & Tools**: Live character and word count tracking, last saved timestamp display, and export to TXT file.

- **CPU Cores & Hardware Allocation ("⚡ CPU Cores")**:
  - Prominent button located immediately to the right of the "Notes" button.
  - Automatically detects system hardware cores and threads (`os.cpu_count()`).
  - Interactive configuration dialog with slider, spinbox, and quick presets (Single Core, Half Cores, Max Cores).
  - Multi-process parallel generation distributes chunked generation across dedicated CPU processes, bypassing Python's GIL, alongside $O(1)$ virtual computation for unlimited scale (Billions, Trillions, Quadrillions+).
  - Core preference is persistently saved in SQLite `app_settings` across sessions.

- **Autonomous Continuous Chaining Engine ("Auto")**:
  - Prominent button located immediately to the right of the CPU Cores button.
  - Executes a continuous 3-step autonomous generation loop until stopped:
    1. **Step 1**: Clicks "Use Latest Sequence as Start" (automatically chains starting value from previous cycle).
    2. **Step 2**: Clicks "Generate Series" (generates next batch using multi-core parallel engine).
    3. **Step 3**: Clicks "Save Generated Entries to Database" (stores batch record in SQLite with zero duplicate collisions).
  - Clean state toggle: Switches to `⏹ Stop Auto` with active red indicator; clicking anytime stops cleanly without data loss.
  - Completely non-blocking with live cycle progress in status bar and badges.

- **Main Sequence Generator & Spreadsheet Display (Unlimited Capacity — Billions, Trillions, Quadrillions+)**:
  - Accepts any valid starting value ending in alphabetic characters (e.g., `A1JAVRIP`, `A1A`, `A1Z`, `ABC123XYZ`).
  - Increments trailing letters using bijective base-26 Excel-style progression (`... X, Y, Z, AA, AB ... AZ, BA, BB ...`).
  - Preserves prefixes completely; numeric characters in prefixes are not incremented.
  - Handles rollover across single and multiple alphabetic positions cleanly.
  - **Unlimited Entries Capacity with Zero Memory Overhead**: Employs arbitrary-precision `BigIntSpinBox` input (with `1T`, `100T`, `1Q` presets) and `VirtualCodesSequence` with $O(1)$ dynamic calculation, allowing series in the **Billions, Trillions, Quadrillions, and beyond** using less than 1 KB of RAM.
  - **Auto-Fill Next Starting Value ("Use Latest Sequence as Start")**: Prominent button located directly next to the "Save Generated Entries to Database" button that auto-fills the Starting Value field with the latest sequence entry for continuous batch chaining.
  - **Automatic Startup Database Loading**: Reopening the application automatically detects existing saved batches in the SQLite database and displays the entries in the spreadsheet table (with descending order and status indicators restored).
  - **Displays Only Latest 50 Entries**: Keeps the spreadsheet view focused and uncluttered, showing the final 50 generated entries with their exact sequence numbers (e.g., rows 999,999,951–1,000,000,000 for 1 billion entries), while preserving the full batch for database storage and export.

- **Mathematical Expression Engine**:
  - Automatically formats every sequence value into the exact expression:
    ```
    CODE number [knuth arrow CODE times] CODE number
    ```
  - Replaces all three occurrences of `CODE` with the corresponding sequence value.
  - Dynamic live preview of the expression formula as the user types.

- **Critical Two-Column Spreadsheet Layout**:
  - **Column 1 (`Sequence`)**: Displays the **NEXT** sequence value.
  - **Column 2 (`Formatted Expression`)**: Displays the **COMPLETE** mathematical expression generated using the **PREVIOUS** sequence value.
  - Starting value serves as the expression source for the first row.
  - The left column is strictly one step ahead of the code in the expression.
  - The final row displays the next sequence value, while its expression uses the final generated source value.
  - Zero UI lag using `QAbstractTableModel` virtual scrolling for up to 10,000,000 entries.

- **SQLite Database Persistence & Formula-Based Virtual Storage (Zero Disk Bloat)**:
  - Permanent storage in `%LOCALAPPDATA%\AlphaNumericPatternSeries\series_database.sqlite3`.
  - Directory and database schema automatically created on first launch.
  - **Formulaic Virtual Storage**: Stores concise batch definitions (`generation_batches`) instead of redundant physical text rows, keeping database file size under **1 MB permanently** even when handling 10,000,000 entries.
  - **Dynamic $O(1)$ Computation**: All sequence codes, entries, and Knuth-arrow expressions are calculated dynamically on-the-fly with instant sub-microsecond precision for viewing, paging, and exporting.
  - **Automatic Legacy Compaction on Startup**: Detects bloated physical rows from legacy versions, safely purges them, and runs an automatic SQLite `VACUUM` to immediately reclaim gigabytes of disk space.
  - **Manual "Compact Database (VACUUM)" Button**: Located in the Database Viewer header; enables users to trigger database truncation, checkpointing, and `VACUUM` at any time with live feedback showing exact disk space reclaimed.
  - Relational schema with foreign keys, indexes, atomic transactions, and rollback protection.
  - Accidental duplicate save detection and prevention.

- **Database Backup & Import Tool**:
  - **Backup Database to Custom Location**: Backs up the entire database using SQLite's native backup API (`conn.backup()`) with zero downtime, guaranteed transactional consistency, and clean WAL journal flushing to any user-specified folder or drive.
  - **Import Database from Custom Location**: Validates external SQLite backup files for required tables, integrity, and record counts.
  - **Flexible Import Modes**:
    - **Merge / Append**: Seamlessly merges all batches and entries from the imported database into the active database without overwriting or deleting any existing batches.
    - **Restore / Replace**: Replaces active database with the backup file, automatically creating a safety snapshot of the active database before replacement.
  - Accessible directly from both the **Main Application Window** and the **Saved Database Viewer**.

- **Dedicated Database Viewer & Multi-File DB Chunking**:
  - **Server-Side Pagination**: Views 200 batches per page for sub-second responsiveness even with 200,000+ saved batches.
  - **Automatic DB Splitting & Deduplication ("Split DB / Chunks...")**:
    - Deduplicates repeated Mantra strings into a shared `mantras` table (~60% space reduction).
    - Automatically archives older batches into compact, self-contained SQLite chunk files (`chunks/series_chunk_0001.sqlite3`, etc.) once configurable batch-count (default 25,000) or file-size (default 10 MB) limits are reached.
    - Switch seamlessly between **Active Database** and any **Archived Chunk** inside the Database Viewer, or load batches from any chunk directly back into the main table.
  - **O(1) Virtual Batch Inspector**: Double-click any batch (of any unlimited size — Billions, Trillions, Quadrillions+) to inspect pages of 10,000 entries instantaneously, jump directly to any entry index with `BigIntSpinBox`, search, or stream bounded `From #`–`To #` slices (with optional `.gz` compression, multi-part splitting & `.sha256` manifest) to TXT/CSV/JSONL with progress tracking.
  - **Multi-Architecture, Telemetry & Chain Continuity (v5.0)**: View live CPU, RAM, GPU, and HDD percentages/temperatures (`HardwareTelemetryPill`) plus Compute CPU%/RAM% charts & benchmarks, pick saved Mantras or custom expression templates, switch independent parallel **Workspace Tabs**, choose Bijective A–Z / Zero-Padded Numeric / Base-36 modes with custom stride, compute reverse code distances (`Find Δ`), recover interrupted Autonomous runs via SQLite checkpoints, audit entire DB + chunk linkage (`Audit Chain...`), and auto-update matching Windows x64, Windows ARM64, Ubuntu `.deb`, or macOS `.dmg` releases.
  - Search batches by ID, starting code, mantra text, or sequence; filter by starting code; sort by date, total entries, or starting code; delete batches safely with cascade confirmation.

- **Export and Clipboard**:
  - **Copy Rows**: Tab-separated columns (`\t`), newline-separated rows (`\n`).
  - **Export TXT**: Clean UTF-8 text file preserving the two-column layout.
  - **Export CSV**: UTF-8 encoded with standard header `Sequence, Formatted Expression`.

- **High-Performance Architecture**:
  - Background worker threads (`QThread`) prevent GUI freezing during generation or saving.
  - Virtual memory-efficient representation: large batches up to 10,000,000 entries load and scroll smoothly at 60 FPS.
  - Bulk SQLite transactions process tens of thousands of rows per second.

---

## Mathematical Specification & Spreadsheet Relationship

| Row | Sequence (Column 1) | Formatted Expression (Column 2) |
|---|---|---|
| 1 | `A1JAVRIQ` | `A1JAVRIP number [knuth arrow A1JAVRIP times] A1JAVRIP number` |
| 2 | `A1JAVRIR` | `A1JAVRIQ number [knuth arrow A1JAVRIQ times] A1JAVRIQ number` |
| 3 | `A1JAVRIS` | `A1JAVRIR number [knuth arrow A1JAVRIR times] A1JAVRIR number` |
| 4 | `A1JAVRIT` | `A1JAVRIS number [knuth arrow A1JAVRIS times] A1JAVRIS number` |
| 5 | `A1JAVRIU` | `A1JAVRIT number [knuth arrow A1JAVRIT times] A1JAVRIT number` |

Notice:
- Starting Value = `A1JAVRIP`
- Row 1 displays next code `A1JAVRIQ`, expression uses `A1JAVRIP`.
- Row 2 displays next code `A1JAVRIR`, expression uses `A1JAVRIQ`.
- The left column is strictly one step ahead of the code in the expression.

---

## Database Architecture & Virtual Storage

### Table 1: `generation_batches`
- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `created_at` TEXT NOT NULL (ISO timestamp `YYYY-MM-DD HH:MM:SS`)
- `starting_code` TEXT NOT NULL
- `requested_entries` INTEGER NOT NULL
- `first_sequence` TEXT NOT NULL
- `last_sequence` TEXT NOT NULL
- `mantra_text` TEXT NOT NULL DEFAULT ''

### Table 2: `generated_entries`
- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `batch_id` INTEGER NOT NULL REFERENCES `generation_batches(id)` ON DELETE CASCADE
- `entry_number` INTEGER NOT NULL (1 to N)
- `sequence_code` TEXT NOT NULL
- `formatted_expression` TEXT NOT NULL

> [!NOTE]
> **Formula-Based Virtual Storage**: Under modern version architecture, all sequence entries and Knuth-arrow expressions are generated dynamically at runtime from `generation_batches` using bijective base-26 arithmetic. This ensures queries, sorting, pagination, search, and CSV/TXT exports operate with zero loss in fidelity while keeping the SQLite database size under 100 KB on disk instead of consuming gigabytes.

### Table 3: `app_settings`
- `key` TEXT PRIMARY KEY
- `value` TEXT NOT NULL

### Table 4: `user_notes`
- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `updated_at` TEXT NOT NULL
- `content` TEXT NOT NULL

### Performance Indexes
- `idx_entries_batch_id` on `generated_entries(batch_id)`
- `idx_entries_batch_entry` on `generated_entries(batch_id, entry_number)`
- `idx_batches_created_at` on `generation_batches(created_at)`
- `idx_batches_start_code` on `generation_batches(starting_code)`

---

## Project Structure

```
AlphaNumericPatternSeries/
├── main.py                     # Application entry point
├── requirements.txt            # Python dependencies
├── README.md                   # Complete documentation
├── assets/
│   ├── app_icon.ico            # Multi-resolution Windows application icon
│   ├── app_icon.png            # PNG application badge
│   └── generate_icon.py        # Icon generation script
├── core/
│   ├── __init__.py
│   ├── sequence_generator.py   # Excel-style sequence logic & validation
│   └── expression_formatter.py # Knuth arrow mathematical expression formatter
├── database/
│   ├── __init__.py
│   └── database_manager.py     # SQLite transactions, schema, queries & cascade
├── ui/
│   ├── __init__.py
│   ├── main_window.py          # Windows 11 Fluent main GUI
│   ├── database_window.py      # Dedicated database management window
│   ├── batch_detail_window.py  # Saved batch spreadsheet inspector
│   ├── import_dialog.py        # Database backup import & restore dialog
│   ├── notes_window.py         # Dedicated notepad window with persistent DB save
│   ├── table_models.py         # QAbstractTableModel virtual models
│   ├── styles.py               # Fluent Light/Dark/System QSS stylesheets
│   └── workers.py              # Background QThread workers
├── tests/
│   ├── __init__.py
│   ├── test_sequence_generator.py       # Tests A, B, C, rollover & validation
│   ├── test_expression_formatter.py     # Test D: Knuth arrow expression structure
│   ├── test_spreadsheet_relationship.py # Test E: Critical two-column relationship
│   ├── test_database.py                 # Tests F, G: Persistence & transactions
│   ├── test_performance.py              # Test H: 50,000+ entries & bulk SQLite
│   └── test_ui_integration.py           # GUI flows, theme & clipboard
└── dist/
    ├── AlphaNumericPatternSeries.exe    # Standalone Windows executable
    └── AlphaNumericPatternSeries_Portable.zip # Portable distribution package
```

---

## Installation & Setup

### Prerequisites
- Windows 10 or Windows 11
- Python 3.12 or newer

### 1. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 2. Run Application
```powershell
python main.py
```

### 3. Run Automated Tests
```powershell
pytest -v
```

---

## Distribution & Installation

### 1. Windows Setup Installer (`dist/AlphaNumericPatternSeries_Setup.exe`)
The production-ready Windows installer created with Inno Setup 7:
- **Installation Profiles & Components**:
  - **Standard Installation**: Installs the Standalone App (`AlphaNumericPatternSeries.exe` with embedded Python 3.13 + PySide6 + SQLite) and checks/installs the Microsoft VC++ x64 Runtime if missing — **zero manual downloads required**.
  - **Full Developer Installation**: Installs the Standalone App **plus Complete Source Code & Automated Tests (`{app}\source`)**, and automatically checks/installs **Python 3.13 + `pip` packages (`requirements.txt` into `source\.venv`)**.
  - **Custom Installation**: Pick and choose individual components (Standalone App, VC++ Runtime Check, Source Code, Python 3.13 + Pip Dependencies).
- **Live System & Dependency Check Page**: Automatically scans your PC during setup and shows exact status for VC++ x64 Runtime and Python 3.x before installing.
- **Clean Upgrade**: Automatically detects and cleanly closes any running version and replaces older binaries without leaving orphan files.
- **Database Retention Option**:
  - Automatically detects whether an existing database exists at `%LOCALAPPDATA%\AlphaNumericPatternSeries\series_database.sqlite3`.
  - Prompts the user with a dedicated wizard page:
    - **Retain existing database (Recommended)**: Preserves all previously saved sequences, batches, and notes intact.
    - **Delete existing database**: Allows starting with a 100% clean, fresh database.
- **Shortcuts & Pinning**:
  - Checkbox to create a **Desktop shortcut**.
  - Checkbox to create a **Start Menu shortcut**.
  - Checkbox to **Pin to Taskbar** (creates taskbar shortcut with the application's high-res icon).
- **Windows Integration**:
  - Registers in Windows 11 **Settings $\rightarrow$ Installed apps** and Control Panel **Programs and Features**.
  - Clean uninstaller (`unins000.exe`) with prompt to keep or delete database on uninstall.
  - Option to launch the application immediately upon clicking Finish.

### 2. Standalone Portable Edition (`dist/AlphaNumericPatternSeries_Portable_Win64.zip`)
- Zero-installation portable edition containing `AlphaNumericPatternSeries.exe` and `README.md`.
- Extract and run directly anywhere without requiring administrator rights.

---

## Building Executables & Installer

### Build Standalone Executable
```powershell
pyinstaller --noconfirm --name "AlphaNumericPatternSeries" --windowed --onefile --icon "assets/app_icon.ico" --add-data "assets/app_icon.ico;assets" --add-data "assets/app_icon.png;assets" --add-data "assets/documentation.html;assets" --add-data "assets/save_complete.wav;assets" main.py
```

### Developer & Repository
- **Developer:** Chotu TPP
- **GitHub Repository:** https://github.com/tom123451989/AlphaNumericPatternSeries
- **Automated Cross-Platform Releases (`.github/workflows/release.yml`):** Pushing a version tag (`v*`, e.g., `v5.0.0`) automatically builds and publishes GitHub Release installers for:
  - **Windows (x64):** `AlphaNumericPatternSeries_Setup.exe`, `AlphaNumericPatternSeries.exe`, & `AlphaNumericPatternSeries_Portable_Win64.zip`
  - **Windows (ARM64 / Snapdragon):** `AlphaNumericPatternSeries_Setup_ARM64.exe`, `AlphaNumericPatternSeries_ARM64.exe`, & `AlphaNumericPatternSeries_Portable_WinARM64.zip`
  - **Ubuntu / Debian Linux:** `AlphaNumericPatternSeries_<version>_Ubuntu_amd64.deb` & `AlphaNumericPatternSeries_Portable_Ubuntu_x64.tar.gz`
  - **macOS:** `AlphaNumericPatternSeries_macOS_Installer.dmg` & `AlphaNumericPatternSeries_Portable_macOS.zip`

### Build Windows Setup Installer
```powershell
& "C:\Program Files\Inno Setup 7\ISCC.exe" installer.iss
```

The resulting files will be in `dist/`:
- `dist/AlphaNumericPatternSeries_Setup.exe` (Complete Windows Installer)
- `dist/AlphaNumericPatternSeries.exe` (Standalone Executable)
- `dist/AlphaNumericPatternSeries_Portable_Win64.zip` (Portable ZIP)
