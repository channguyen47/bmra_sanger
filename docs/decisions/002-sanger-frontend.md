# ADR 002 — Independent native Sanger frontend

**Status:** Adopted for Phase 0

The existing HTML/CSS/JavaScript frontend is retained outside the backend wheel. It calls a configurable API base URL. The backend starts without frontend files; a source-checkout-only optional mount aids development. Independently hosted frontends require an explicitly allowed CORS origin. This avoids introducing a frontend framework or forcing one deployment shape.
