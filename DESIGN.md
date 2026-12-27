# Design System Specification — AlphaNumeric Pattern Series Generator

> **Aesthetic Direction:** *Windows 11 Precision Studio* — a high-craft dark-first desktop engineering workstation built on Windows 11 Fluent geometry, subtle `1px` structural borders, crisp `Segoe UI Variable` typography, tabular monospace formulas (`Cascadia Mono`), and a strict `8px` spatial rhythm.

---

## 1. Color Palette & Theme Architecture

**Dark Mode is the primary theme** on launch, paired with an instant one-click **Light Mode toggle** (plus optional **Windows System** sync). Semantic contrast ratios target WCAG AA (`>= 4.5:1` for body text, `>= 7:1` for primary headings and interactive labels).

### Dark Mode (Primary)

| Token | Hex | Role |
| :--- | :--- | :--- |
| `--bg-canvas` | `#111318` | Application shell backdrop / Mica-slate base |
| `--bg-chrome` | `#171A21` | Collapsible Navigation Rail & Top Header Bar surface |
| `--bg-surface` | `#1E222B` | Modular content cards (`CardFrame`) |
| `--bg-surface-elevated` | `#252A36` | Interactive inputs, preview strips, table headers |
| `--bg-surface-hover` | `#2E3443` | Hover fill for rail items & neutral buttons |
| `--bg-surface-pressed` | `#1A1E26` | Active/pressed feedback surface |
| `--border-subtle` | `#2C3240` | `1px` structural card & divider border |
| `--border-control` | `#3B4354` | Input & button resting `1px` border |
| `--border-focus` | `#4CC2FF` | `2px` keyboard/input focus ring |
| `--text-primary` | `#F3F5F8` | Primary titles, labels, values |
| `--text-secondary` | `#9CA6B8` | Supporting captions, hints, telemetry labels |
| `--text-muted` | `#697386` | Disabled states & placeholders |
| `--accent-primary` | `#4CC2FF` | Active navigation pill, formula highlight, links |
| `--accent-solid` | `#0078D4` | Primary CTA button (`Generate Series`) |
| `--accent-solid-hover` | `#1886DF` | Primary CTA hover |
| `--status-success` | `#34D399` | Save confirmation text / active saved pill |
| `--status-success-bg` | `#107C41` | Save CTA (`Save Generated Entries to Database`) |
| `--status-warning` | `#FBBF24` | Telemetry warning / active loop badge |
| `--status-danger` | `#EF4444` | Stop Auto / destructive confirmation (`#DC2626` solid) |

### Light Mode (Toggle)

| Token | Hex | Role |
| :--- | :--- | :--- |
| `--bg-canvas` | `#F4F6F9` | Application shell backdrop |
| `--bg-chrome` | `#ECEFF4` | Collapsible Navigation Rail & Top Header Bar surface |
| `--bg-surface` | `#FFFFFF` | Modular content cards (`CardFrame`) |
| `--bg-surface-elevated` | `#F8FAFC` | Interactive inputs, preview strips, table headers |
| `--bg-surface-hover` | `#E8EDF5` | Hover fill for rail items & neutral buttons |
| `--bg-surface-pressed` | `#DCE3EE` | Active/pressed feedback surface |
| `--border-subtle` | `#DDE3EC` | `1px` structural card & divider border |
| `--border-control` | `#CBD5E1` | Input & button resting `1px` border |
| `--border-focus` | `#0078D4` | `2px` keyboard/input focus ring |
| `--text-primary` | `#0F172A` | Primary titles, labels, values |
| `--text-secondary` | `#475569` | Supporting captions, hints, telemetry labels |
| `--text-muted` | `#94A3B8` | Disabled states & placeholders |
| `--accent-primary` | `#0078D4` | Active navigation pill, formula highlight, primary CTA |
| `--accent-solid-hover` | `#106EBE` | Primary CTA hover |
| `--status-success` | `#0E7A3D` | Save confirmation text / active saved pill |
| `--status-success-bg` | `#107C41` | Save CTA background |
| `--status-warning` | `#D97706` | Telemetry warning |
| `--status-danger` | `#DC2626` | Stop Auto / destructive confirmation |

---

## 2. Typography Scale (`Segoe UI Variable`)

- **UI Display & Body Stack:** `'Segoe UI Variable', 'Segoe UI Variable Text', 'Segoe UI Variable Display', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif`
- **Monospace Formula & Code Stack:** `'Cascadia Mono', 'Cascadia Code', 'Consolas', monospace`

| Role | Font Family | Size | Weight | Line Height | Usage |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Window / Page Title** | Segoe UI Variable Display | `20px` | `600` (SemiBold) | `28px` | Header bar active view title |
| **Card Title** | Segoe UI Variable Text | `14px` | `600` (SemiBold) | `20px` | Modular card section titles |
| **Section Label / Field Title** | Segoe UI Variable Text | `13px` | `600` (SemiBold) | `18px` | Form field headers & rail labels |
| **Body / Control Text** | Segoe UI Variable Text | `13px` | `400` / `500` | `18px` | Inputs, buttons, table cells |
| **Caption / Micro Hint** | Segoe UI Variable Text | `12px` | `400` | `16px` | Subtitles, field examples, status bar |
| **Telemetry Pill / Badge** | Segoe UI Variable Text | `11px` | `600` | `16px` | Status badges, live counter chips |
| **Code & Formula Preview** | Cascadia Mono | `13px` | `500` | `20px` | Knuth-arrow live preview & sequence cells |

---

## 3. 8px Spacing Grid & Geometry Tokens

All margins, padding, gaps, control heights, and shell dimensions snap to multiples of **`8px`** (with `4px` permitted only for micro label-to-input gaps):

| Token | Value | Grid Multiple | Applied Where |
| :--- | :--- | :--- | :--- |
| `--space-xs` | `4px` | `0.5u` | Label-to-input vertical gap, pill padding vertical |
| `--space-sm` | `8px` | `1u` | Control spacing inside action bars, inline icon-to-text gap |
| `--space-md` | `16px` | `2u` | Card internal padding (`16px`), gap between modular cards (`16px`) |
| `--space-lg` | `24px` | `3u` | Page outer padding horizontal/vertical, section rhythm |
| `--rail-expanded` | `224px` | `28u` | Left navigation rail expanded width |
| `--rail-collapsed` | `64px` | `8u` | Left navigation rail collapsed width |
| `--header-height` | `56px` | `7u` | Fixed top header bar height |
| `--control-height` | `36px` | `4.5u` | Primary inputs & action buttons (accessible 36px+ click target) |
| `--radius-sm` | `4px` | `0.5u` | Status pills, scrollbars, progress chunks |
| `--radius-md` | `8px` | `1u` | Inputs, buttons, modular cards (`CardFrame`) |
| `--radius-lg` | `12px` | `1.5u` | Elevated hero / formula preview panel |
| `--border-width` | `1px` | Hairline | Card frames, inputs, buttons, shell dividers (`2px` on focus) |

---

## 4. Spatial Layout Architecture

```text
+-----------------------------------------------------------------------+
|  TOP HEADER BAR (56px)                                                |
|  [≡] AlphaNumeric Pattern Series · View   [● Idle]  [🌙 Dark] [🔊] [ℹ]|
+-----------+-----------------------------------------------------------+
| COLLAPSIBLE|  MAIN WORKSPACE (24px / 16px modular grid)               |
| NAV RAIL  |                                                           |
| (64px <-> |  +------------------------+  +-------------------------+ |
|  224px)   |  | SEQUENCE INPUTS CARD   |  | LIVE FORMULA & TELEMETRY| |
|           |  | (1px border, 8px rad)  |  | (Knuth expression +     | |
| [▌Gen]    |  | Mantra, Start, Count   |  |  batch stats + DB ops)  | |
| [ Database|  | [Generate] [Save] [Auto|  +-------------------------+ |
| [ Notes   |  +------------------------+                               |
| [ Compute |  +------------------------------------------------------+ |
|           |  | GENERATED SERIES SPREADSHEET CARD                    | |
| --------- |  | Header + Badge + [Copy] [Export TXT] [Export CSV]    | |
| [ About   |  | QTableView (Descending O(1) virtual view)            | |
+-----------+--+------------------------------------------------------+ |
|  STATUS BAR: Entries | Start | Last | Save Status | [Progress] | DB   |
+-----------------------------------------------------------------------+
```

---

## 5. Threading & Responsiveness Model

UI rendering stays strictly isolated from compute and disk I/O via `PySide6.QtCore.QThread` workers (`ui/workers.py`):

- **`GenerationWorker`**: Generates single-core or multi-core (`ProcessPoolExecutor`) sequences and unlimited virtual ranges (`VirtualCodesSequence`, supporting Billions, Trillions, Quadrillions, and arbitrary-precision integers) with bounded progress emissions.
- **`DatabaseSaveWorker`**: Streams generated sequences into SQLite batches cleanly off the main thread.
- **`DatabaseLoadWorker` & `DatabaseStatsWorker`**: Fetches paginated batch slices and database/chunk storage telemetry asynchronously.
- **`SeriesExportWorker` & `BatchExportWorker`**: Streams full TXT/CSV/JSONL exports with 1 MB buffered I/O off the GUI thread with real-time progress and cancellation support.
- **`DatabaseSplitWorker`**: Splits oversized active SQLite files into archived chunks asynchronously.
- **`StartupHydrationWorker`**: Hydrates latest database state and workspace notes off the main thread on launch.

---

## 6. v3.0 Next-Gen Fluent Extensions

- **Windows 11 Backdrop**: Applies `DWMWA_USE_IMMERSIVE_DARK_MODE` plus `DWMWA_SYSTEMBACKDROP_TYPE` (Tabbed Mica / Mica fallback) on supported Windows 11 builds.
- **User-Selectable Accent Swatches** (`accent_color` persisted in `app_settings`):
  - **Azure Blue (Default)**: `#4CC2FF` / `#0078D4`
  - **Emerald**: `#34D399` / `#059669`
  - **Violet**: `#A78BFA` / `#7C3AED`
  - **Amber**: `#FBBF24` / `#D97706`
- **Non-Blocking Fluent Toasts (`ToastCard`)**: Bottom-right transient cards (`3.8s` auto-dismiss, up to 3 stacked) for routine confirmations (Save, Copy, Export, Mantra, Backup) with inline quick actions (`View DB`, `Open Folder`). Modal confirmations remain strictly for destructive deletes, duplicate overwrites, and critical errors.
- **Command Palette (`Ctrl+K`, `CommandPalette`)**: Frameless modal quick-action switcher filtering views, accents, generation, exports, cloud sync, and tray actions.
- **Sequence Monospace Badges & Throughput Sparkline**: `SequenceCellDelegate` highlights Sequence codes in rounded Cascadia Mono badges; `ThroughputSparkline` charts recent worker rates (`entries/sec`) on the Compute view.
- **Dedicated System Tray Control**: Top Header **Tray** button minimizes to `QSystemTrayIcon` without hijacking standard window close behavior.

---

## 7. v4.0 Precision Telemetry & Quick Actions

- **Anti-Aliased Fluent App Icon (`assets/app_icon.png`, `assets/app_icon.ico`)**: High-DPI vector-rendered rounded squircle in cobalt-to-royal blue with a deep navy inner plate, `A1` typography, cyan horizon highlight, and crisp geometric `∑ →` symbol, embedded across the window icon, installers, and `TopHeaderBar`.
- **Live Hardware Telemetry Pill (`HardwareTelemetryPill`)**: Compact glassmorphic capsule (`CPU % °C • RAM % °C • GPU % °C • HDD % °C`) embedded cleanly in the Top Header strip, driven asynchronously every 2 seconds by `HardwareMonitorWorker` with graceful `--%`/`--°C` fallbacks and toggleable via Settings.
- **In-App Updater (`ReleaseUpdateWidget`)**: Embedded inside both `AboutDialog` and the `About & Docs` page, checking GitHub Releases, selecting the matching platform installer (`.exe` / `.deb` / `.dmg`), streaming downloads with progress & PE/header verification, and launching the installer upon confirmation.
- **Power Utilities**: Non-blocking `RangeExportDialog` (`From #`–`To #` CSV slice streaming), $O(1)$ `OffsetCalculatorDialog` (`Peek #N...`), persistent SQLite **Mantra Quick-Pick** combobox, and right-click table row context menus.

---

## 8. v5.0 Multi-Architecture Engine, Checkpoints & Telemetry Hub

- **Native Windows ARM64 & x64 Packaging**: `build_release.py`, `installer.iss`, and `installer_payload.iss` target both `x64` (`x64compatible`) and `arm64` (`ArchitecturesAllowed=arm64`, `PySide6>=6.9.0`), with dedicated GitHub Actions `windows-11-arm` CI and architecture-aware updater selection.
- **Multi-Mode & Stride Progression**: Supports bijective A–Z, zero-padded numeric `0–9`, and positional base-36 `0–9A–Z` with arbitrary stride `k`, `$O(L)$` reverse distance calculation (`ReverseLookupDialog`), and named custom template libraries (`{CODE}`, `{INDEX}`, `{STEP}`, `{MANTRA}`).
- **Multi-Tab Workspace, Checkpointing & Chain Audit**: Concurrent independent tabs sharing unified SQLite persistence, crash-safe `session_checkpoints` recovery banners, gzip/split multi-part `.sha256` streaming exports, regex display filtering, and full Active+Chunk continuity auditing (`ChainAuditWorker`).
- **Compute Analytics**: Rolling CPU%/RAM% dual-series area chart (`TelemetryHistoryChart`) and on-demand multi-core speedup benchmark (`BenchmarkWorker`).
