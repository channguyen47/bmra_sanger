# Linux Sanger service installation

The installer targets a Linux host with systemd, Python 3.11 or newer (with `venv` and pip), and access to the declared Python package dependencies. It installs the **Sanger API** as `bmra-sanger.service`, enabled at boot and bound to `127.0.0.1:8102`.

```bash
bash deploy/linux/setup.sh --dry-run
sudo bash deploy/linux/setup.sh
```

Use `sudo bash deploy/linux/setup.sh --skip-legacy-data` to create empty project storage instead of copying `data/projects/`. On first install, a copy occurs only if the target is empty. The installer rejects symlinks in legacy data, verifies source and destination SHA-256 checksums, and leaves the source directory unchanged. A nonempty deployed project directory is never overwritten.

| Item | Location |
| --- | --- |
| Versioned releases | `/opt/bmra/apps/sanger/releases/` |
| Selected release | `/opt/bmra/apps/sanger/current` |
| Frontend static files | `/opt/bmra/apps/sanger/current/frontend/` |
| Service unit | `/etc/systemd/system/bmra-sanger.service` |
| Config | `/etc/bmra/sanger/framework.yaml` |
| Project files | `/srv/bmra/data/sanger/projects/` |
| Service account | `bmra-sanger` |

The installer preserves an existing config's content and sets its permissions to `root:bmra-sanger 0640`. Its `projects_dir`, host, port and frontend mode must match the service unit's storage and loopback settings; the installer stops with an error if they differ. Re-running against unchanged source reuses the same release. On a failed restart or readiness check, the installer restores the previous release link and unit. It does not delete project data or config.

Verify after installation:

```bash
systemctl is-enabled bmra-sanger.service
systemctl status bmra-sanger.service
curl --noproxy '*' -fsS http://127.0.0.1:8102/api/sanger/v1/health/ready
journalctl -u bmra-sanger.service -n 50 --no-pager
```

The frontend is copied into the release for a separately configured Nginx gateway. The installer does not start a separate frontend process or enable Nginx. The [Nginx fragment](../../infrastructure/nginx/sanger.example.conf) needs an authenticated HTTPS gateway before serving restricted research data. The API itself still lacks per-user and per-project authorization.
