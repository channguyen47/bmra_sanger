# Local test scripts

`setup-dev.sh` creates an editable repository virtual environment. `run-intranet.sh` starts the local Sanger API; set `SANGER_SERVE_FRONTEND=true` to test the same-origin UI. `run-sanger-frontend.sh` serves the frontend alone for cross-origin tests. These scripts run from the checkout and do not install a host service.

For an isolated, boot-enabled Linux service, use [`deploy/linux/setup.sh`](../deploy/linux/setup.sh).
