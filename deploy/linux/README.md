# Independent Linux deployments for Sanger and the Hub

`apps/sanger/deploy/linux/setup.sh` installs only the Sanger API. `deploy/linux/publish-frontend.sh` publishes the shared Hub and enabled app frontend files independently. Neither command installs another app API. The Sanger installer requires Python 3.11+, pip, systemd, and its package dependencies. Preview it first:

```bash
bash apps/sanger/deploy/linux/setup.sh --dry-run
sudo bash apps/sanger/deploy/linux/setup.sh
```

The installer creates `/etc/bmra/sanger/framework.yaml` only if absent, preserves existing project data, and copies legacy `data/projects/` only when the target is empty. Use `--skip-legacy-data` to start with empty project storage. It verifies copied file checksums. Existing config is validated and preserved; backend startup and readiness are checked. A failed Sanger deployment restores the previous service release and unit.

| Item | Location |
| --- | --- |
| Sanger API releases | `/opt/bmra/apps/sanger/releases/` |
| Current API release | `/opt/bmra/apps/sanger/current` |
| Shared frontend releases | `/opt/bmra/frontend/releases/` |
| Current frontend | `/opt/bmra/frontend/current` |
| systemd unit | `/etc/systemd/system/bmra-sanger.service` |
| Installed app config | `/etc/bmra/sanger/framework.yaml` |
| Project storage | `/srv/bmra/data/sanger/projects/` |

The installed config controls the Sanger bind address, port, project directory, and app release root. The service name remains `bmra-sanger` for this installer. App paths are validated within `/opt/bmra/apps/sanger/` and `/srv/bmra/data/sanger/`. The root `configs/framework.yaml` controls the shared frontend release path and enabled module list. Each future app needs its own backend installer and unit; the Sanger installer never installs other APIs.

Install or update the Hub independently, after the API service it calls is available:

```bash
bash deploy/linux/publish-frontend.sh --dry-run
sudo bash deploy/linux/publish-frontend.sh
```

Neither script installs or enables Nginx. Configure an authenticated HTTPS gateway using the [Nginx example](../../infrastructure/nginx/sanger.example.conf), which serves `/opt/bmra/frontend/current` and proxies `/api/sanger/v1/` to the configured Sanger listener. Update its proxy address if the installed bind address or port differs from `127.0.0.1:8102`. The API has no per-user or per-project authorization yet.

Verify the service with `systemctl status bmra-sanger.service` and `journalctl -u bmra-sanger.service -n 50 --no-pager`. The readiness endpoint is `/api/sanger/v1/health/ready` on the configured backend listener.
