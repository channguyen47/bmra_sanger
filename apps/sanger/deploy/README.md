# Deploy Sanger

Sanger owns its API release and data under `/opt/bmra/apps/sanger/` and
`/srv/bmra/data/sanger/`. Edit non-secret service settings in
`configs/apps/sanger.yaml`. The shared Hub and gateway settings are in
`configs/framework.yaml`.

From the repository root on the Linux host:

```bash
python3 deploy/linux/configure.py validate
bash apps/sanger/deploy/linux/setup.sh --dry-run
sudo bash apps/sanger/deploy/linux/setup.sh
curl --noproxy '*' --fail http://127.0.0.1:18102/api/sanger/v1/health/ready
```

The installer builds a versioned backend release, copies its app config into
the release, installs `bmra-sanger.service`, and checks readiness. It preserves
existing project data. On the first install it copies `data/projects/` if the
target is empty; pass `--skip-legacy-data` to start with empty storage. A
failed deployment restores the previous release and unit.

After every enabled app is ready, publish the common frontend and gateway:

```bash
sudo bash deploy/linux/publish-frontend.sh
sudo bash deploy/linux/install-gateway.sh
```

Inspect failures with `journalctl -u bmra-sanger.service -n 100 --no-pager`.
Keep the Sanger listener on loopback. The gateway's access controls are
documented in `deploy/linux/README.md`.
