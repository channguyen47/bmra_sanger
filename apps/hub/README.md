# BMRA Hub

The Hub owns the single browser shell, Overview, and module navigation. Enabled modules are listed in `configs/framework.yaml`; their app-owned frontend fragments and JavaScript are assembled into one static release by `deploy/linux/configure.py build-frontend <new-directory>`.

Shared assets and UI helpers live in `packages/bmra_ui/frontend/`. A module owns `apps/<id>/frontend/module.html` and `apps/<id>/frontend/src/app.js`, exports `activate()`, and uses its own `/api/<id>/v1` API. The Hub loads a module when selected. It does not own scientific records or another app's backend.

An app may provide `apps/<id>/logo.png` for its Overview card. The frontend builder publishes it at `/apps/<id>/logo.png` and includes the URL in the module manifest.
