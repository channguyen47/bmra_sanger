# Start Sanger and the intranet gateway (Ubuntu 22.04)

Run these commands on the Linux host that serves the Hub. The commands below
assume this checkout is at `/media/chnguyen47/BMRA_SSD/bmra_sanger` and the
host owns `10.10.20.11`. Adjust `configs/framework.yaml` if either address or
the permitted subnet differs.

## 1. Check the host

```bash
cd /media/chnguyen47/BMRA_SSD/bmra_sanger
ip -br addr
python3 --version
python3 deploy/linux/configure.py validate
sudo ufw status verbose
```

Confirm that UFW's incoming default is **deny**. The intended gateway rule is
TCP `8102` from `10.10.20.0/24`; the Sanger API uses loopback port `18102`.
Inspect existing rules before changing the firewall, especially any broad
allow rule or router port forward. SSH port 22 is currently allowed from
anywhere, including IPv6; narrow that separately if administrative access
must also be intranet-only, while keeping an active SSH session available.

## 2. Install Nginx without retaining its default site

Ubuntu's Nginx package starts a default site on port 80. With incoming traffic
denied by UFW, install the package, stop that site, and remove its enabled
symlink before starting the BMRA gateway:

```bash
sudo apt update
sudo apt install nginx
sudo systemctl stop nginx
if [ -L /etc/nginx/sites-enabled/default ]; then
    sudo unlink /etc/nginx/sites-enabled/default
fi
```

Check `/etc/nginx/sites-enabled/` for any other public listeners. The BMRA
gateway installer does not remove other Nginx sites.

## 3. Install the Sanger service

The installer uses this checkout's `.venv/bin/python3` by default and needs
Python 3.11+, pip, venv support and systemd. If `.venv` is absent, run
`bash scripts/setup-dev.sh` first or pass an installed Python 3.11+ using
`sudo BMRA_PYTHON=/absolute/path/to/python3 bash apps/sanger/deploy/linux/setup.sh`.

```bash
bash apps/sanger/deploy/linux/setup.sh --dry-run
sudo bash apps/sanger/deploy/linux/setup.sh
systemctl status bmra-sanger.service
systemctl is-enabled bmra-sanger.service
curl --noproxy '*' http://127.0.0.1:18102/api/sanger/v1/health/ready
```

On a first install, the installer copies `data/projects/` to service storage
only when the destination is empty. Use `--skip-legacy-data` on the install
command only when empty storage is intended.

## 4. Install Inventory and Student Portal

Follow the [Inventory deployment guide](../apps/inventory/deploy/README.md) and [Student Portal setup](../apps/student_portal/README.md) to prepare PostgreSQL, apply migrations, create private credentials, and install both APIs. The Hub publisher requires every enabled app to pass readiness.

## 5. Publish the Hub and activate the gateway

```bash
bash deploy/linux/publish-frontend.sh --dry-run
bash deploy/linux/install-gateway.sh --dry-run
sudo bash deploy/linux/publish-frontend.sh
sudo bash deploy/linux/install-gateway.sh
sudo nginx -t
systemctl status nginx
sudo ss -ltnp
```

Open `http://10.10.20.11:8102/` from a device in `10.10.20.0/24`. Test from
outside that subnet and from an external network too; both should fail. Do not
forward port `8102` from the internet. The current gateway has no password or
HTTPS. Every allowed device can use it, so do not put restricted data on it.

If the service fails to start, inspect its logs with
`journalctl -u bmra-sanger.service -n 50 --no-pager`. If the gateway fails,
run `sudo nginx -t` and inspect `systemctl status nginx`.

See the [Linux deployment guide](linux/README.md) for installed paths and cutover
details.
