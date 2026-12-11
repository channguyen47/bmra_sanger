# ADR 002 — Shared frontend Hub with app-owned modules

**Status:** Supersedes the Phase 0 standalone Sanger frontend decision

The Hub owns one browser shell, Overview, and navigation. Each app owns its frontend fragment and JavaScript under `apps/<id>/frontend/` and its own API service. Repeated styles and browser helpers live in `packages/bmra_ui/frontend/`. The frontend release assembles the enabled modules and is served at one origin by the internal gateway. API services remain independent systemd units and own their data. Source-checkout development can mount the assembled Hub through the Sanger backend; installed services serve APIs only.

The former Phase 0 Sanger frontend was kept outside the backend wheel. This decision retains that separation while moving the shared shell out of Sanger. A frontend release can be republished without rebuilding the backend when only Hub, shared UI, or app frontend files change.
