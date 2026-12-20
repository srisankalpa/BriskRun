# BriskRun Roadmap

**Status legend:** `✅` Completed and tested | `⏳` Pending manual verification | `⬜` Not started (planned)

## Phase 1 — Project Foundation

- ✅ Project structure (`src/models`, `src/services`, `src/runner`, `src/ui`, `src/utils`, `tests`)
- ✅ Main window shell (PySide6)
- ✅ Centralized logging with secret masking (Loguru)
- ✅ Typed application settings (single-threaded v1)

## Phase 1.1 — UI Refinement & Local Collection Persistence

- ⏳ Light-theme application shell (header, resizable collection explorer, tabbed request workspace)
- ⏳ Contextual dialogs (CSV preview, execution setup preview, on-demand execution monitor, read-only settings)
- ⏳ Local Postman Collection v2.1 library persistence under `%LOCALAPPDATA%\BriskRun\collections\` (atomic writes, duplicate handling, restore on startup, removal with confirmation, corrupt/missing file isolation)
- ⏳ BriskRun branding integration (`assets/brand/briskrun_logo.png` and `briskrun.ico`)

## Phase 2 — Collection Editing, CSV Configuration & Request Preparation

### 2.1 — Collection Parsing & Editing

- ✅ Complete Postman Collection v2.1 parser (requests, folders, variables, authentication inheritance, headers, query parameters, and request bodies)
- ✅ Allow users to edit imported collections within BriskRun
- ✅ Allow users to introduce, modify, and remove collection variables after import
- ✅ Support Postman-compatible variable syntax: `{{VariableName}}`
- ✅ Preserve collection structure and existing configuration when editing
- ✅ Export modified collections in Postman Collection v2.1 format
- ✅ Ensure editing a collection does not modify the original imported file

### 2.2 — Authentication, Tokens & Request Configuration

#### 2.2.1 — Authentication Model & Inheritance
- ✅ Two-copy local collection baseline (`<id>.original.json` immutable baseline + `<id>.json` editable working copy; no third override layer)
- ✅ Typed lossless authentication models (`AuthType`, `ApiKeyLocation`, `AuthSource`, `AuthParameter`, `AuthConfig`, `ResolvedAuth`)
- ✅ Postman Collection v2.1 authentication inheritance resolver (`request → nearest parent folder → outer folder → collection → none`, explicit `noauth` override)
- ✅ Support for No Auth, Bearer Token, Basic Auth, and API Key (Header / Query Parameter) while preserving unknown/unsupported properties (OAuth excluded)
- ✅ Secret masking in `to_safe_summary()`, `repr()`, and non-sensitive warnings

#### 2.2.2 — Authentication Editing UI
- ✅ Authentication editor UI for collection root, nested folders, and individual requests
- ✅ Support for Inherit from parent, No Auth (explicit `noauth`), Bearer Token, Basic Auth, and API Key (Header / Query Parameter)
- ✅ Live effective-authentication summary showing direct vs. inherited source via `AuthResolver`
- ✅ Masked credential inputs by default with Show/Hide toggles and `{{VariableName}}` placeholder support
- ✅ Unsupported authentication preservation banner requiring intentional replacement
- ✅ Unified unsaved-changes guard across variables, collection auth, folder auth, and request auth

#### 2.2.3+ — Request Editing & Restore Original (Pending)
- ⬜ Allow editing of request headers, query parameters, URL parameters, and request bodies
- ⬜ Restore Original functionality using the immutable baseline copy

### 2.3 — CSV Configuration & Variable Validation

- ⬜ Load CSV files for execution
- ⬜ Read and validate CSV column headers
- ⬜ Identify all `{{VariableName}}` references across request URLs, headers, query parameters, authentication, and request bodies
- ⬜ Match variables directly against CSV columns using exact column names
- ⬜ No manual variable mapping; variable names and CSV column names must match
- ⬜ Identify missing CSV columns for referenced variables
- ⬜ Display clear validation results before execution
- ⬜ Allow unused CSV columns without treating them as errors
- ⬜ Handle empty values, duplicate headers, missing values, and special characters appropriately

### 2.4 — Request Preview & Pre-execution Validation

- ⬜ Generate one or two sample requests using selected CSV rows
- ⬜ Preview resolved URLs, headers, query parameters, authentication, and request bodies
- ⬜ Highlight unresolved variables in sample requests
- ⬜ Validate collection and CSV compatibility before execution
- ⬜ Display actionable validation errors and warnings
- ⬜ Prevent execution when mandatory configuration or variables are missing

### 2.5 — Custom Test Scripts

- ⬜ Provide a Postman-style interface for writing custom request test scripts
- ⬜ Define when scripts execute (after receiving an API response)
- ⬜ Support response status, headers, body, and response-time access
- ⬜ Support assertions and validation of API responses
- ⬜ Capture script execution results and failures
- ⬜ Define a safe and controlled script execution environment
- ⬜ Preserve scripts when importing, editing, and exporting supported Postman collections

### 2.6 — Response Extraction Configuration

- ⬜ Allow users to configure extraction rules for API response data
- ⬜ Support extracting values from JSON responses using JSONPath or an equivalent clearly defined syntax
- ⬜ Allow users to assign extracted values to named output fields
- ⬜ Preview extraction results using sample JSON responses
- ⬜ Support multiple extraction rules per request
- ⬜ Define how extracted values can be reused in subsequent requests
- ⬜ Define how extracted values are stored and exported as additional CSV columns

## Phase 3 — HTTP Execution Engine & Test Runs

### 3.1 — Request Execution

- ⬜ Execute collection requests using `httpx`
- ⬜ Support GET, POST, PUT, PATCH, and DELETE
- ⬜ Resolve CSV variables before sending each request
- ⬜ Support request headers, query parameters, authentication, JSON bodies, and form data
- ⬜ Support request timeout, retry count, and configurable delay
- ⬜ Execute requests sequentially in the initial release
- ⬜ Maintain request and row execution order

### 3.2 — Test Run & Review

- ⬜ Provide a dedicated Test Run option before full execution
- ⬜ Execute a limited number of initial CSV records (default: first 10 rows)
- ⬜ Allow users to configure the test batch size
- ⬜ Display actual API responses for each test request
- ⬜ Show HTTP status codes, response times, response bodies, and request details
- ⬜ Display custom test-script results and extraction results
- ⬜ Highlight failed requests and their failure reasons
- ⬜ Allow users to inspect individual requests and responses
- ⬜ Allow users to edit authentication tokens, headers, parameters, request bodies, and other configurations after reviewing test results
- ⬜ Allow users to rerun the same test batch after making changes
- ⬜ Allow users to proceed with the remaining CSV records after approving the test results
- ⬜ Clearly display which records have already been executed and which remain pending
- ⬜ Prevent accidental duplicate execution when continuing from a completed test batch
- ⬜ Allow users to discard test results and start a fresh execution

### 3.3 — Execution Monitoring & Control

- ⬜ Real-time execution progress
- ⬜ Total, completed, successful, and failed request counts
- ⬜ Current CSV row and request information
- ⬜ Request duration and execution status
- ⬜ Pause and resume execution within the same session
- ⬜ Cancel execution safely
- ⬜ Handle application shutdown during execution
- ⬜ Save execution checkpoints for interrupted runs
- ⬜ Resume interrupted execution after application restart
- ⬜ Allow users to select whether to resume remaining records or restart selected records
- ⬜ Maintain execution state and results when resuming

### 3.4 — Test Execution & Response Extraction

- ⬜ Execute custom test scripts after receiving responses
- ⬜ Capture assertion results and script errors
- ⬜ Execute configured extraction rules against JSON responses
- ⬜ Store extracted values against their corresponding CSV rows
- ⬜ Make extracted values available to subsequent requests where configured
- ⬜ Handle invalid JSON, missing JSON paths, and extraction failures

## Phase 4 — Results, Export & Error Reporting

### 4.1 — Execution Results

- ⬜ Record individual request outcomes
- ⬜ Capture HTTP status codes and response times
- ⬜ Capture request-level success and failure details
- ⬜ Distinguish HTTP errors, connection errors, timeouts, authentication failures, and script failures
- ⬜ Record retry attempts and final outcomes
- ⬜ Capture response extraction and validation results
- ⬜ Maintain the relationship between each result and its original CSV row
- ⬜ Preserve test-run and full-run results separately while maintaining a consolidated execution history

### 4.2 — CSV & Excel Export

- ⬜ Export execution results to CSV
- ⬜ Export execution results to Excel
- ⬜ Preserve original CSV columns and values
- ⬜ Add execution status, HTTP status code, response time, and error details
- ⬜ Export extracted response values as additional CSV/Excel columns
- ⬜ Support multiple extracted fields
- ⬜ Support exporting selected response data where configured
- ⬜ Provide separate successful and failed record exports
- ⬜ Ensure large datasets can be exported without excessive memory consumption

### 4.3 — Error Handling & Reporting

- ⬜ Categorize errors (HTTP errors, network failures, timeouts, authentication failures, invalid requests, script failures, extraction failures, and internal application errors)
- ⬜ Provide clear error messages with relevant request and CSV row references
- ⬜ Capture response error messages and relevant response details
- ⬜ Distinguish retryable and non-retryable failures
- ⬜ Provide a detailed execution summary
- ⬜ Provide a failed-record report with reasons for failure
- ⬜ Provide request-level execution logs
- ⬜ Provide summary metrics (success rate, failure rate, average response time, and total duration)
- ⬜ Allow users to filter and inspect failed requests
- ⬜ Allow users to re-run failed records without rerunning the entire dataset
- ⬜ Generate a consolidated execution report
- ⬜ Provide a clear breakdown of test-run and full-run outcomes
- ⬜ Ensure logs and exported reports do not expose sensitive credentials or authentication data

## Phase 5 — Packaging & Release

- ⬜ Executable packaging (PyInstaller)
- ⬜ Windows installer
- ⬜ Application versioning and release process
- ⬜ User documentation and usage guide
- ⬜ Sample Postman collections and CSV files
- ⬜ Error troubleshooting guide
- ⬜ Final security, performance, and reliability testing
- ⬜ GitHub release

## Future Enhancements

- ⬜ Parallel execution with configurable concurrency
- ⬜ SQLite-based execution history
- ⬜ Collection comparison and change detection
- ⬜ Advanced request templating
- ⬜ Plugin architecture
- ⬜ Dark mode
- ⬜ HTML execution reports
- ⬜ YAML configuration
- ⬜ Command-line interface (CLI)
- ⬜ Additional response extraction formats
- ⬜ Advanced filtering and reporting
- ⬜ Configurable execution workflows and request dependencies

---

**Product principle:** BriskRun should remain lightweight, offline-first, predictable, and reliable. Every feature should solve a practical problem for someone running API requests against large datasets.