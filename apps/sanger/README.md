# BMRA Sanger

Sanger owns a FastAPI backend in `backend/` and its browser screen in `frontend/module.html` and `frontend/src/app.js`. The shared Hub provides the Overview and navigation. Sanger uses the shared styles and API helpers in `packages/bmra_ui/frontend/` and calls `/api/sanger/v1/`.

For local development, run `bash scripts/setup-dev.sh` and `bash scripts/run-intranet.sh`. With `serve_frontend: true` in `backend/config/framework.yaml`, the source-checkout backend assembles and serves the Hub at `/` on the configured host and port. For the installed service, the frontend is published separately and `serve_frontend: false` is required.

Install only the Sanger API with `bash apps/sanger/deploy/linux/setup.sh --dry-run` followed by `sudo bash apps/sanger/deploy/linux/setup.sh`. Publish the shared Hub separately with `sudo bash deploy/linux/publish-frontend.sh`. See the [deployment guide](../../deploy/linux/README.md) for paths and prerequisites.
