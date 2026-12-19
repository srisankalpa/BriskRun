# BriskRun Product Document

Version: 1.0
Status: Active
Owner: Gaurav Sharma

---

# Vision

BriskRun exists to make running API collections against CSV data effortless.

Support engineers, QA teams, and TechOps professionals should be able to execute thousands of API requests quickly without depending on cloud services, subscriptions, or heavyweight API tools.

The application should be simple enough that a new engineer can become productive within minutes.

---

# Mission

Build the fastest and most reliable desktop application for executing Postman Collections using CSV-driven input.

---

# Problem Statement

Current solutions suffer from one or more of the following:

- Subscription limitations
- Heavy resource usage
- Internet dependency
- Feature bloat
- Poor CSV execution workflows
- Complex interfaces

Many engineers only need one workflow:

CSV Row
↓

Variable Replacement
↓

API Request
↓

Response Logging

Existing tools make this workflow unnecessarily complicated.

BriskRun focuses exclusively on doing this exceptionally well.

---

# Target Users

Primary

- Technical Support Engineers
- TechOps Engineers
- QA Engineers
- API Testers

Secondary

- Developers
- DevOps Engineers
- Customer Success Engineers

---

# Product Goals

The application should be:

- Fast
- Offline-first
- Lightweight
- Predictable
- Easy to learn
- Stable
- Open Source

---

# Non Goals

BriskRun is NOT intended to become:

- A Postman replacement
- An API design platform
- API documentation software
- Mock server
- API monitoring platform
- Cloud collaboration tool
- CI/CD platform

If a feature does not improve CSV-driven API execution, it should probably not be added.

---

# Design Principles

## Simplicity

Everything should be understandable within minutes.

No unnecessary dialogs.

No hidden settings.

No complex workflows.

---

## Reliability

The same input should always produce the same output.

---

## Performance

The application should comfortably process large CSV files while keeping the UI responsive.

---

## Transparency

Users should always know:

- What request is running
- Which row is executing
- Why something failed
- Where logs are stored

---

## Offline First

BriskRun has no cloud dependency and supports local workflows offline (such as managing collections, inspecting CSV files, and reviewing logs or exported results).

Executing API requests still requires network connectivity to the target API.

No cloud dependency.

No mandatory accounts.

No telemetry.

---

# MVP Scope (v1.0)

Included

✓ Postman Collection v2.1

✓ CSV Input

✓ Variable Replacement

✓ GET

✓ POST

✓ PUT

✓ PATCH

✓ DELETE

✓ Custom Headers

✓ JSON Body

✓ Form Data

✓ Query Parameters

✓ Authentication Support

✓ Execution Logs

✓ CSV Export

✓ Excel Export

✓ Retry Failed Requests (optional)

✓ Request Timeout

✓ Progress Tracking

---

Excluded

✗ GraphQL

✗ SOAP

✗ WebSockets

✗ Scheduling

✗ Team Collaboration

✗ Cloud Sync

✗ Test Assertions

✗ API Documentation

✗ Environment Designer

---

# Success Criteria

Version 1.0 will be considered successful if a TechOps engineer can:

1. Load a Postman Collection.

2. Load a CSV.

3. Execute thousands of requests.

4. Export results.

5. Understand failures without additional tools.

---

# Product Values

BriskRun values:

- Reliability over features.

- Speed over complexity.

- Usability over customization.

- Stability over rapid expansion.

---

# Open Source Philosophy

The project welcomes contributions that improve:

- Stability
- Performance
- Maintainability
- Documentation
- Accessibility

Features that increase complexity without significant user value may be rejected.

---

# Future Ideas

Possible future versions may include:

- Parallel execution

- Resume interrupted runs

- SQLite execution history

- Collection diff viewer

- Request templating

- Plugin architecture

- Dark mode

- HTML reporting

- YAML configuration

- CLI mode

These are intentionally out of scope for v1.0.

---

# Definition of Done

A feature is complete only when:

✓ It works.

✓ It has been tested.

✓ It is documented where necessary.

✓ It does not introduce regressions.

✓ It follows the project architecture.

✓ It is committed to Git.

---

# Motto

Run Fast.

Run Offline.

Run Anywhere.