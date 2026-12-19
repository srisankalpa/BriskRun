# BriskRun Roadmap

Status legend: `✅` Completed and tested | `⬜` Not started (planned)

## Phase 1 — Project Foundation
- ✅ Project structure (`src/models`, `src/services`, `src/runner`, `src/ui`, `src/utils`, `tests`)
- ✅ Main window shell (PySide6)
- ✅ Centralized logging with secret masking (Loguru)
- ✅ Typed application settings (single-threaded v1)

## Phase 2 — Collection, CSV & Variable Handling
- ⬜ Collection parser (Postman Collection v2.1)
- ⬜ CSV loader and column validation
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
