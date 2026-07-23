# AGENTS.md

# BriskRun

## Project Overview

BriskRun is an open-source Windows desktop application that executes Postman Collection requests against CSV data.

The goal is to replace the most commonly used portion of the Postman Collection Runner with a lightweight, offline-first application.

This project prioritizes:

- Simplicity
- Reliability
- Speed
- Clean architecture
- Readable code

This is NOT intended to be another Postman clone.

Only implement features that support running Postman requests against CSV files efficiently.

---

# Core Principles

Always prefer:

- Simpler code over clever code
- Readability over compactness
- Explicit behavior over magic
- Composition over inheritance
- Small modules
- Low coupling
- High cohesion

Avoid unnecessary abstractions.

Do not over-engineer.

---

# Technology Stack

Python 3.12+

GUI
- PySide6

HTTP
- httpx

CSV
- pandas

JSON
- orjson

Logging
- loguru

Excel Export
- openpyxl

Packaging
- PyInstaller

Testing
- pytest

---

# Architecture

Follow this structure exactly.

BriskRun/

    src/

        ui/

        runner/

        models/

        services/

        utils/

    assets/

    docs/

    tests/

Business logic MUST NOT exist inside UI files.

The UI should only interact with service classes.

---

# UI Rules

The GUI must remain responsive.

Never block the UI thread.

Long-running work must execute in background worker threads.

Use Qt Signals and Slots for communication.

Never update widgets directly from worker threads.

---

# Code Style

Follow PEP8.

Use type hints everywhere.

Use dataclasses whenever appropriate.

Avoid global variables.

Prefer pathlib over os.path.

Prefer enums over string constants.

Avoid nested code where early returns improve readability.

Maximum function length:
Approximately 50 lines.

Maximum file length:
Approximately 500 lines.

Split large modules.

---

# Error Handling

Never silently ignore exceptions.

Catch only expected exceptions.

Unexpected exceptions must:

- be logged
- be surfaced to the user with meaningful messages
- never crash the application if recovery is possible

Do not use bare except blocks.

---

# Logging

Use loguru.

Log:

Application startup

Collection loading

CSV loading

Execution start

Execution finish

Retries

Failures

Exceptions

Export completion

Logs should be human readable.

---

# Configuration

Avoid hardcoded values.

Timeouts

Retry counts

Delay

Output folder

Thread count

must all be configurable.

---

# HTTP Client

Use httpx.

Reuse a client session whenever possible.

Support:

GET

POST

PUT

PATCH

DELETE

Respect configured timeout.

Support retries.

Support cancellation.

Never disable SSL verification by default.

---

# CSV Handling

Use pandas.

Preserve original column order.

Never modify the original CSV.

Treat every row independently.

Missing columns should generate validation errors before execution starts.

---

# Variable Replacement

Support Postman variables everywhere:

{{Variable}}

Replacement locations:

URL

Headers

Query Parameters

JSON Body

Form Data

x-www-form-urlencoded

Replacement should occur immediately before request execution.

---

# Postman Collections

Support:

Collection v2.1

Folders

Nested folders

Single request execution

Collection Variables

Request Variables

Ignore unsupported Postman features gracefully.

Never crash because of unsupported objects.

---

# Authentication

Support:

Bearer

Basic

API Key

Custom Headers

Design authentication so additional methods can be added later.

---

# Execution Engine

One CSV row equals one request.

Rows execute independently.

Failures must never stop the entire run unless the user presses Stop.

Support:

Timeout

Retries

Delay

Cancellation

Future support for multithreading should not require major redesign.

---

# Export

Export CSV.

Include:

Original columns

Status Code

Success

Response Time

Error Message

Optional Response Body

Do not overwrite existing files without confirmation.

---

# Performance

Avoid unnecessary copies.

Avoid repeatedly parsing JSON.

Reuse objects whenever practical.

Optimize for large CSV files.

Target:

100,000+ rows

without excessive memory growth.

---

# Threading

Current version:

Single worker thread.

Future versions may support configurable parallel execution.

Design accordingly.

---

# Testing

Every service should be independently testable.

Avoid coupling business logic to the UI.

Unit tests should exist for:

Variable replacement

Collection parser

CSV loader

HTTP executor

Exporter

---

# Documentation

Every public class and function should have docstrings.

Complex logic should include comments explaining WHY, not WHAT.

Avoid redundant comments.

---

# Dependencies

Minimize dependencies.

Do not introduce additional packages unless they provide significant value.

Prefer the Python standard library whenever reasonable.

---

# Naming

Use descriptive names.

Good:

CollectionParser

VariableResolver

CsvExporter

RequestExecutor

ExecutionWorker

Bad:

Helper

Manager

Utils

Common

Stuff

Temp

---

# Security

Never log secrets.

Never log Bearer Tokens.

Never log passwords.

Mask sensitive headers.

Do not store credentials unless explicitly requested.

---

# User Experience

The application should:

Remain responsive.

Show progress.

Allow cancellation.

Provide useful error messages.

Never appear frozen.

Always indicate current activity.

---

# Future Features

Design code so these can be added later:

Environment Variables

Folder Runner

CLI

HTML Reports

Execution History

Scheduling

Proxy Support

Cookie Support

Workspace Import

Pre-request Scripts

Test Scripts

---

# Out of Scope

Do NOT implement:

Cloud sync

User accounts

AI features

Team collaboration

API documentation

Mock servers

GraphQL Playground

WebSockets

Performance testing

Monitoring dashboards

These belong to Postman and are intentionally excluded.

---

# Pull Request Guidelines

Changes should:

Remain modular

Keep UI and business logic separate

Avoid breaking public interfaces

Include tests where appropriate

Avoid unnecessary dependencies

---

# Development Philosophy

BriskRun should feel like a professional desktop application.

Every feature should answer this question:

"Does this help someone execute API requests from CSV faster, easier, or more reliably?"

If not, it probably does not belong in this project.