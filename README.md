# BriskRun

> **Run Postman Collections against CSV data — fast, offline, and free.**

BriskRun is a lightweight, open-source desktop application designed for TechOps, QA, Support Engineers, and API Testers who need to execute API requests in bulk without the limitations of cloud-based tools or subscription models.

Rather than trying to replace every feature of Postman, BriskRun focuses on one workflow and does it exceptionally well:

> **One CSV row → One API request**

Import an existing Postman Collection, select a request, provide a CSV file, and execute requests against every row with configurable retries, delays, authentication, and detailed execution reports.

---
## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

> **Current Status:** Phase 1 (Project Foundation), Phase 1.1 (UI Refinement & Local Collection Persistence), Phase 2.1 (Collection Parsing, Variable Editing & Export), and Phase 2.2.1 (Authentication Model, Inheritance & Two-Copy Collection Baseline) are implemented. Imported Postman Collection v2.1 files are persisted locally under `%LOCALAPPDATA%\BriskRun\collections` as an immutable original baseline plus an editable working copy. Authentication/request editing UI, CSV-driven HTTP execution, variable substitution, and result exports remain planned; see [ROADMAP.md](ROADMAP.md).

# Why BriskRun?

Many teams use Postman Collection Runner primarily for executing bulk API requests using CSV data. As licensing restrictions and cloud dependencies have increased, a lightweight offline alternative has become increasingly valuable.

BriskRun is built around the following principles:

* 🚀 Offline-first
* ⚡ Fast execution
* 🔒 No cloud dependencies
* 💰 Completely free and open source
* 📦 Lightweight desktop application
* 🛠️ Built specifically for real-world TechOps and QA workflows

---

# Key Features

## Postman Collection Support

* Import Postman Collection v2.1 JSON
* Execute individual requests
* Support nested folders
* Reuse existing collections without modification

---

## CSV Runner

* One request per CSV row
* Unlimited rows
* Unlimited executions
* Large dataset support

---

## Variable Replacement

Supports placeholders throughout the request:

* URL
* Query Parameters
* Headers
* JSON Body
* Form Data
* x-www-form-urlencoded

Example:

```text
{{MemberId}}
{{Mobile}}
{{Points}}
```

---

## Authentication

Supported authentication methods:

* Bearer Token
* Basic Authentication
* API Keys
* Custom Headers

---

## Execution Controls

Configurable:

* Timeout
* Retries
* Delay between requests

Execution controls:

* Run
* Stop

Future versions will include:

* Pause / Resume
* Parallel execution

---

## Results & Reporting

Export execution results including:

* Original CSV columns
* HTTP Status Code
* Success / Failure
* Response Time
* Error Message
* Response Body (optional)

---

## Logging

* Live execution console
* Log files
* Execution summary
* Success / Failure statistics

---

# Technology Stack

| Component      | Technology   |
| -------------- | ------------ |
| Language       | Python 3.12+ |
| GUI            | PySide6      |
| HTTP Client    | httpx        |
| CSV Processing | pandas       |
| JSON           | orjson       |
| Logging        | loguru       |
| Excel Export   | openpyxl     |
| Packaging      | PyInstaller  |
| Testing        | pytest       |

---

# Project Structure

```text
BriskRun/
│
├── AGENTS.md              # Coding guidelines for AI agents
├── DECISIONS.md           # Architectural decisions
├── ROADMAP.md             # Planned milestones
├── README.md
├── LICENSE
├── requirements.txt
│
├── src/
│   ├── main.py
│   ├── ui/
│   ├── runner/
│   ├── services/
│   ├── models/
│   └── utils/
│
├── tests/
├── docs/
├── assets/
├── examples/
└── logs/
```

---

# Getting Started

## Clone the repository

```bash
git clone https://github.com/<your-username>/BriskRun.git
cd BriskRun
```

---

## Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

---

## Install dependencies

```powershell
pip install -r requirements.txt
```

---

## Run the application

```powershell
python -m src.main
```

Logs are written automatically to `logs/briskrun.log` at startup.

## Run tests

```powershell
pytest
```

---

# Development Roadmap

## Phase 1

* Project foundation
* Desktop UI
* Logging
* Configuration

## Phase 2

* Postman Collection parser
* CSV loader
* Variable replacement engine

## Phase 3

* HTTP execution engine
* Progress tracking
* Cancellation support

## Phase 4

* CSV export
* Excel export
* Improved error handling

## Phase 5

* Executable packaging
* Documentation
* Installer

---

# Future Enhancements

Planned features include:

* Multi-threaded execution
* Folder Runner
* Environment Variables
* Cookie support
* Proxy support
* SSL verification toggle
* HTML execution reports
* Execution history
* CLI mode
* Scheduling
* Import entire Postman workspaces
* Limited support for Postman pre-request and test scripts

---

# Contributing

Contributions are welcome.

If you have ideas for new features, bug fixes, or improvements, please open an issue or submit a pull request.

Before contributing, please review:

* `AGENTS.md`
* `ROADMAP.md`
* `DECISIONS.md`

to understand the project's architecture and development philosophy.

---

# License

BriskRun is released under the MIT License.

See the `LICENSE` file for details.
