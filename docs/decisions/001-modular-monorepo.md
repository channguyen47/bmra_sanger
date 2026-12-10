# ADR 001 — Modular monorepo with independent applications

**Status:** Adopted for Phase 0

BMRA will keep related source in one repository. Each implemented application has its own backend package, config, tests and deployment target. Applications own persistent data and do not import each other's private modules. Shared scientific code is distributed as a versioned installable package. This keeps development coordinated without making the application hub or a central database a runtime dependency.
