# Deploy Inventory

Run these commands on the Linux host from the repository root. The API is an
independent systemd service under `/opt/bmra/apps/inventory/`; the Hub publishes
its frontend separately. Configure its listener and non-secret database identity
in `configs/apps/inventory.yaml`. The service binds only to `127.0.0.1:8103`.

## 1. Prepare PostgreSQL

Create the shared role and database if they do not already exist. Give the role
a password and use a PostgreSQL authentication rule that requires it on
`127.0.0.1`. The app owns only the `inventory` schema.

```bash
sudo -u postgres createuser --no-superuser --no-createdb --no-createrole bmra_ws
sudo -u postgres createdb --owner=bmra_ws bmra_ws
```

Set the role password interactively with `sudo -u postgres psql -c '\password bmra_ws'`.
If the role or database already exists, skip those creation commands. Do not
put the password in Git, a YAML file, or a shell command argument.

Create a service-owned password file. The line format is
`host:port:database:user:password`, matching `configs/apps/inventory.yaml`.
For the default configuration, its entry is
`127.0.0.1:5432:bmra_ws:bmra_ws:<the role's actual password>`; replace the
bracketed text with the password and do not include the brackets. A file that
exists but has no matching, nonempty entry causes `fe_sendauth: no password supplied`.
Use a secure editor so the password does not enter shell history:

```bash
sudo install -d -m 0750 /etc/bmra/inventory
sudoedit /etc/bmra/inventory/pgpass
sudo chmod 0600 /etc/bmra/inventory/pgpass
```

The installer assigns the file to `bmra-inventory`. It does not print or copy
the password into the release. If a password contains `:` or `\`, escape it
according to PostgreSQL's password file format.

Apply the schema using the same login. For an initial import, review the seed
summary before applying. These commands prompt for a password unless you set
`PGPASSFILE` to a private password file readable by your current account.

```bash
psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -U bmra_ws -d bmra_ws \
  -f apps/inventory/backend/migrations/001_editor_rows.sql
PYTHONPATH=apps/inventory/backend/src:packages/bmra_core/src \
  python3 -m bmra_inventory.seed --sql-output /tmp/bmra-inventory-seed.sql
PGHOST=127.0.0.1 PGPORT=5432 PGUSER=bmra_ws PGDATABASE=bmra_ws \
  PYTHONPATH=apps/inventory/backend/src:packages/bmra_core/src \
  python3 -m bmra_inventory.seed --apply
```

The importer keeps existing API edits on repeated imports of unchanged seed
workbooks. Review changes before importing modified workbooks.

## 2. Install the API

```bash
bash apps/inventory/deploy/linux/setup.sh --dry-run
sudo bash apps/inventory/deploy/linux/setup.sh
curl --noproxy '*' --fail http://127.0.0.1:8103/api/inventory/v1/health/ready
```

The installer builds a versioned release, creates the service account, installs
and enables `bmra-inventory.service`, and checks database readiness. A failed
service activation restores the previous unit and release link. Database
migrations and seed import are deliberate steps before service installation;
the installer does not modify existing rows.

If an earlier install logged `status=203/EXEC` for `uvicorn`, rerun the updated
installer. It repairs virtual environment traversal permissions in the existing
release and checks that the service account can execute `uvicorn` before
restarting systemd.

The installer also tests the database connection and `inventory.editor_rows`
as `bmra-inventory` before changing the unit. If it reports authentication
failure, check the password file against the host, port, database, and user in
`configs/apps/inventory.yaml`. If it reports a missing relation, apply the
schema migration in step 1.

## 3. Publish the frontend and gateway

Once all apps listed in `configs/framework.yaml` pass their readiness checks:

```bash
sudo bash deploy/linux/publish-frontend.sh
sudo bash deploy/linux/install-gateway.sh
```

The Hub serves Inventory's app-owned frontend at `/apps/inventory/`; Nginx
proxies `/api/inventory/v1/` to the loopback API. Check failures with
`journalctl -u bmra-inventory.service -n 100 --no-pager`. Keep PostgreSQL and
port 8103 local. The current Hub does not provide per-user authorization, so
limit access to the trusted internal network before editing records.
