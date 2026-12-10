# ADR 003 — Preserve legacy Sanger storage during refactoring

**Status:** Adopted for Phase 0; SQLite migration deferred

The existing source files and `records.json` directories remain the authoritative Sanger store in this phase. A repository interface isolates their format from the API and service. A later migration will copy data, assign stable IDs, verify checksums, preserve unknown provenance and provide a dry run and rollback. No current JSON file or original is rewritten merely to establish the monorepo.
