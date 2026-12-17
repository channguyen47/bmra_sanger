# Deploy Primer Design

Primer Design has its own FastAPI service, Hub frontend module, and systemd
installer. It uses the existing local indexed GRCh38 FASTA and stores no
projects or assay results on the server. The browser receives JSON, paired CSV,
and an SVG plot for each run.

From the repository root on the Linux host:

```bash
python3 deploy/linux/configure.py validate
bash apps/primer_design/deploy/linux/setup.sh --dry-run
sudo bash apps/primer_design/deploy/linux/setup.sh
curl --noproxy '*' --fail http://127.0.0.1:18105/api/primer_design/v1/health/ready
sudo bash deploy/linux/publish-frontend.sh
sudo bash deploy/linux/install-gateway.sh
```

The installer creates a versioned API release under
`/opt/bmra/apps/primer_design/`, enables `bmra-primer-design.service`, checks
readiness, and restores the previous release if startup fails. It reads the
source reference from `configs/apps/primer_design.yaml`. Because the SSD's
parent directories are private, systemd binds the reference directory into
the service namespace read-only at
`/srv/bmra/data/primer_design/reference/`. The original FASTA and `.fai`
are not changed or copied. The dedicated service account can access the bind
mount without traversing the SSD's private parent directories.

The shared gateway exposes `/api/primer_design/v1/` and publishes the Hub
module at `/apps/primer_design/`. The frontend and API are independent
releases. Update the app API before publishing a changed frontend. Inspect
failures with `journalctl -u bmra-primer-design.service -n 100 --no-pager`.
