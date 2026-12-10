# BMRA Sanger

The first functional BMRA application. `backend/` is an independent FastAPI package; `frontend/` is the preserved native HTML/CSS/JavaScript browser app. The backend defaults to API-only mode and keeps the existing project filesystem format.

Import a sequence file and its same-stem `.ab1` into the same project in either order. The editor shows the verified chromatogram, and Alignment compares one selected read to a reference with an optional AB1 track. If the base calls cannot be mapped uniquely, the UI explains why the trace overlay is unavailable.

The editor chromatogram fills the available work panel and adjusts its visible base window when the panel is resized. The menu and project tree each have a collapse button to give the sequence and alignment views more room.

From the repository root, run `bash scripts/setup-dev.sh`, then `bash scripts/run-intranet.sh` for the API at `127.0.0.1:8102`. Set `SANGER_SERVE_FRONTEND=true` for a same-origin development UI at `/apps/sanger/`, or run `bash scripts/run-sanger-frontend.sh` after setting a full API URL in `frontend/config/api.js` and an explicit `SANGER_CORS_ORIGINS` value.

See the root [README](../../README.md) for API, storage, security and testing details.

For a boot-enabled Linux backend service, see the [deployment guide](../../deploy/linux/README.md).
