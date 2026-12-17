# Linux deployment and gateway cutover

`configs/framework.yaml` defines only the Hub, gateway, and enabled app IDs.
`configs/apps/<id>.yaml` defines each app's metadata, loopback listener, release paths, and app settings. Inventory and Student Portal keep non-secret PostgreSQL connection identities in their app files and passwords in private service-owned files outside Git. See the
[Sanger](../../apps/sanger/deploy/README.md) and
[Inventory](../../apps/inventory/deploy/README.md) deployment guides and the
[Student Portal](../../apps/student_portal/README.md) setup and the
[Primer Design](../../apps/primer_design/deploy/README.md) deployment guide.

The Sanger installer requires Python 3.11+, pip, systemd, and its package
dependencies. It builds an isolated release, copies its app config into
that release, generates a systemd unit, restarts Sanger on the configured
loopback listener, and checks readiness. Existing project data are preserved.
On a first install, `data/projects/` is copied only when the target is empty;
checksums are verified. `--skip-legacy-data` starts with empty storage. A
failed Sanger deployment restores the previous release and unit.

## Cutover order

From the repository root on the Linux host, first complete the PostgreSQL,
migration, and credential steps in the Inventory and Student Portal guides:

```bash
python3 deploy/linux/configure.py validate
bash apps/sanger/deploy/linux/setup.sh --dry-run
bash deploy/linux/publish-frontend.sh --dry-run
bash deploy/linux/install-gateway.sh --dry-run
sudo bash apps/sanger/deploy/linux/setup.sh
sudo bash apps/inventory/deploy/linux/setup.sh
sudo bash apps/student_portal/deploy/linux/setup.sh
sudo bash apps/primer_design/deploy/linux/setup.sh
sudo bash deploy/linux/publish-frontend.sh
sudo bash deploy/linux/install-gateway.sh
```

The Sanger installer moves the existing service off `10.10.20.11:8102`
by restarting it on `127.0.0.1:18102`. No manual service removal is needed.
The browser endpoint will be unavailable between that restart and the Nginx
start. Install Nginx before the final command. The gateway installer checks
the published Hub and every enabled app's readiness, tests the generated Nginx config, and
restores any previous managed config if activation fails.

The initial gateway allows only clients in `gateway_allowed_cidrs`
(`10.10.20.0/24`) and denies every other source address. Apply the same
restriction at the host firewall. The config validator accepts only intranet
IPv4 bind addresses and CIDRs (RFC 1918 or `100.64.0.0/10`); the gateway
address must be inside an allowed CIDR. This subnet gate is an interim control:
every device on that subnet can reach the Hub, and the current listener uses
HTTP. Do not send restricted data or a shared password over this HTTP listener.

Before the cutover, check the server's inbound firewall policy, every Nginx
server block, and router/VPN port forwarding. Allow TCP 8102 only from the
intended LAN/VPN subnet on the intended interface; keep 18102, 8103, 8104, 18105 and
PostgreSQL 5432 local. Do not forward 8102 from the internet. On the deployed
host, inspect listeners with `sudo ss -ltnp`, Nginx configuration with
`sudo nginx -T`, and firewall rules with `sudo ufw status numbered` or
`sudo nft list ruleset`. After installation, verify that a client on the
allowed subnet can connect, a client outside it cannot, and an external
network cannot reach the port. A private bind address and Nginx CIDR rules
alone cannot prove the host is unreachable through NAT or another proxy.

For the later single-password Hub, provision a trusted internal certificate
and key outside Git, and create a password file readable by Nginx, for example
with `htpasswd -cB /etc/bmra/nginx/htpasswd bmra`. Set
`gateway_tls_certificate`, `gateway_tls_key`, and
`gateway_password_file` in `configs/framework.yaml`, then rerun
`sudo bash deploy/linux/install-gateway.sh`. The renderer requires HTTPS
when a password file is configured. It applies both the subnet rule and
password check to the Hub and all API paths. A certificate for the current
numeric browser address must include `10.10.20.11` as an IP subject
alternative name; an internal DNS name with a matching certificate is also
possible. A shared password controls entry but cannot identify individual
users for audit or project permissions.

The generated gateway serves `/opt/bmra/frontend/current` at `/` and
`/apps/<id>/`, preserves `/api/sanger/v1/` and
`/api/inventory/v1/`, `/api/student_portal/v1/`, and `/api/primer_design/v1/` when proxying them, and keeps all API listeners on
loopback. The Inventory installer sets `BMRA_INVENTORY_CONFIG` to its release copy and
`PGPASSFILE` to `/etc/bmra/inventory/pgpass`.

## Installed paths and checks

| Item | Location |
| --- | --- |
| Sanger API releases | `/opt/bmra/apps/sanger/releases/` |
| Current Sanger API | `/opt/bmra/apps/sanger/current` |
| Sanger's copied app config | `/opt/bmra/apps/sanger/current/backend/config/sanger.yaml` |
| Sanger project storage | `/srv/bmra/data/sanger/projects/` |
| Published Hub | `/opt/bmra/frontend/current` |
| Generated Nginx config | `/etc/nginx/conf.d/bmra-gateway.conf` |

```bash
systemctl status bmra-sanger.service nginx
journalctl -u bmra-sanger.service -n 50 --no-pager
curl --noproxy '*' http://127.0.0.1:18102/api/sanger/v1/health/ready
nginx -t
```

The Sanger API has no per-user or per-project authorization yet. The subnet
gate and later shared password do not add project-level authorization. The
Sanger installer does not install or enable Nginx, and the gateway installer
does not install application services.
