# BriskRun Roadmap

Status legend: `✅` Completed and tested | `⏳` Pending manual verification | `⬜` Not started (planned)

## Phase 1 — Project Foundation
- ✅ Project structure (`src/models`, `src/services`, `src/runner`, `src/ui`, `src/utils`, `tests`)
- ✅ Main window shell (PySide6)
- ✅ Centralized logging with secret masking (Loguru)
- ✅ Typed application settings (single-threaded v1)

## Phase 1.1 — UI Refinement & Local Collection Persistence
- ⏳ Light-theme application shell (header, resizable collection explorer, tabbed request workspace)
- ⏳ Contextual dialogs (CSV preview, execution setup preview, on-demand execution monitor, read-only settings)
- ⏳ Local Postman Collection v2.1 library persistence under `%LOCALAPPDATA%\BriskRun\collections` (atomic writes, duplicate handling, restore on startup, removal with confirmation, corrupt/missing file isolation)
- ⏳ BriskRun branding integration (`assets/brand/briskrun_logo.png` and `briskrun.ico`)

## Phase 2 — Collection, CSV & Variable Handling
- ⬜ Full collection parser (variables, auth inheritance, request metadata)
- ⬜ CSV loader and column validation for execution
- ⬜ Variable replacement (`{{Variable}}`)

## Phase 3 — HTTP Execution Engine
- ⬜ HTTP execution (`httpx`, retries, delay, timeout)
- ⬜ Progress tracking
- ⬜ Cancellation

## Phase 4 — Export & Error Reporting
- ⬜ CSV export
- ⬜ Excel export
- ⬜ Improved error handling and reporting

## Phase 5 — Packaging & Release
- ⬜ Executable packaging (PyInstaller)
- ⬜ Installer
- ⬜ Documentation
