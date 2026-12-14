# BMRA Sanger

Sanger owns a FastAPI backend in `backend/` and its browser screen in `frontend/module.html` and `frontend/src/app.js`. The shared Hub provides the Overview and navigation. Sanger uses the shared styles and API helpers in `packages/bmra_ui/frontend/` and calls `/api/sanger/v1/`.

For local development, run `bash scripts/setup-dev.sh` and `bash scripts/run-intranet.sh`. The source-checkout backend and installed service are API-only. Both read settings from `configs/apps/sanger.yaml`; the installer copies it into the API release and uses `deploy_projects_dir` for service storage. The gateway serves the Hub and proxies `/api/sanger/v1/` to Sanger's loopback listener.

Install only the Sanger API with `bash apps/sanger/deploy/linux/setup.sh --dry-run` followed by `sudo bash apps/sanger/deploy/linux/setup.sh`. Publish the shared Hub separately with `sudo bash deploy/linux/publish-frontend.sh`. See [the Sanger deployment guide](deploy/README.md) for paths and prerequisites.
