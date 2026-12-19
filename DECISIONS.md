# Architectural Decisions

## 1. Single-threaded execution for v1
Decision:
Single-threaded execution for v1.

Reason:
Reduces complexity.
Multi-threading will be introduced in v2.

## 2. Local Collection Persistence Outside Repository (Phase 1.1)
Decision:
Persist imported Postman Collection v2.1 files and their metadata index under
`%LOCALAPPDATA%\BriskRun\collections` using atomic sibling-temp-file writes
(`os.replace`) and SHA-256 content hashing for duplicate detection.

Reason:
- Keeps user collection data separate from the source repository and updates.
- Prevents partial/corrupted writes if the application closes unexpectedly.
- Supports offline restoration on startup without cloud accounts or internet access.
- Isolates missing or corrupted files so valid collections still load.

## 3. Contextual Light-Theme Desktop Layout (Phase 1.1)
Decision:
Use a light-only theme with a resizable collection explorer and request inspector,
opening CSV input, execution setup, execution monitor, and settings in contextual
dialogs rather than permanent dashboards.

Reason:
Keeps the primary workspace focused, familiar, and uncluttered while leaving clear
UI extension points for Phases 2 and 3.
