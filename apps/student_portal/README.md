# Student Project Portal

Independent FastAPI service, Hub curator module, and separately publishable demo in `demo/`. The service uses the existing `bmra_ws` PostgreSQL database, but owns the `student_portal` schema and filesystem asset directory. No patient-level or confidential content belongs here.

## API contract

Base path: `/api/student_portal/v1`. JSON uses ISO dates and timestamps. Errors use FastAPI's `detail` field. `GET /docs` under the base path serves OpenAPI. Public routes accept no credentials; administrative routes require `Authorization: Bearer <admin token>`.

| Method | Path after base | Purpose |
| --- | --- | --- |
| GET | `/projects?q=&research_status=&limit=20&offset=0` | Published gallery, `items` and `total` |
| GET | `/projects/{slug}` | Published details with `members`, `sections`, `assets`, `links` |
| GET | `/assets/{id}/file?download=true` | Approved file; inline PDF/image by default, DOCX download |
| GET | `/admin/projects` | All projects |
| POST, GET, PATCH, DELETE | `/admin/projects`, `/admin/projects/{id}` | Create, inspect, edit, delete project |
| PUT | `/admin/projects/{id}/publication` | `{ "published": true|false }` |
| GET, POST, PUT, DELETE | `/admin/people`, `/admin/people/{id}` | Person directory |
| POST, DELETE | `/admin/projects/{id}/members`, `/admin/projects/{id}/members/{person_id}/{role}` | Membership |
| POST, PUT, DELETE | `/admin/projects/{id}/sections`, `/admin/projects/{id}/sections/{section_id}` | Markdown sections |
| POST, PUT, DELETE | `/admin/projects/{id}/links`, `/admin/projects/{id}/links/{link_id}` | HTTPS links |
| POST | `/admin/projects/{id}/assets` | Multipart `file`, `label`, `kind`; maximum 10 MiB |
| PUT, DELETE | `/admin/assets/{id}/publication`, `/admin/assets/{id}` | Approve or remove file |
| GET | `/admin/assets/{id}/file` | Preview a draft file with admin token |

Public gallery items include `thumbnail_asset_id` for the first published image. Project and asset publication are separate. The asset endpoint checks both at request time. Public SQL credentials see only publication-filtered views and cannot select base tables. File storage is behind a small `FileStorage` adapter; metadata keeps opaque generated keys for future object storage. Sections contain Markdown source; the demo shows it as text to avoid unsafe HTML rendering.

## Deployment

1. On the PostgreSQL host, run the role migration as the **operating-system** user `postgres` (local peer authentication checks that user). Use shell input redirection because the `postgres` account may not be able to traverse this checkout's parent directories:

   ```bash
   sudo -u postgres psql -X -v ON_ERROR_STOP=1 -d bmra_ws < apps/student_portal/backend/migrations/000_roles.sql
   sudo -u postgres psql -X -d bmra_ws
   ```

   In the interactive `psql` prompt, run `\password bmra_student_portal_admin`, then `\password bmra_student_portal_public`, then `\q`. These roles are distinct from `bmra_ws` and must not receive other schema grants. `sudo psql -U postgres` still runs as operating-system user `root` and can fail peer authentication.
2. `000_roles.sql` creates `student_portal` and makes `bmra_student_portal_admin` its owner. Run the table and view migration over TCP as that restricted role, entering the password when prompted:

   ```bash
   psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -U bmra_student_portal_admin -d bmra_ws < apps/student_portal/backend/migrations/001_portal.sql
   ```

   The migrations are additive; back up the database before applying them. The service never applies migrations automatically.
3. Create `/etc/bmra/student_portal/pgpass` with two `host:port:database:user:password` entries for the admin and public roles, and `/etc/bmra/student_portal/admin_token` with a random token of at least 32 characters. Keep both outside Git. The installer makes them service-owned and mode `0600`.
4. Set the non-secret listener, database identity, asset directory, and optional CORS origins in `configs/apps/student_portal.yaml`. Run `bash apps/student_portal/deploy/linux/setup.sh --dry-run`, then `sudo bash apps/student_portal/deploy/linux/setup.sh`. Check `/api/student_portal/v1/health/ready` on loopback.
5. Publish the internal Hub using the existing `deploy/linux/publish-frontend.sh` and `deploy/linux/install-gateway.sh`. It serves the admin module through the intranet gateway. For a public demonstration, copy `demo/` to a separate static host, edit `demo/config.js` to point to the public API origin, and adapt `deploy/public-nginx.example.conf`. The public ingress exposes only GET project and asset routes; it must not proxy `/admin`, `/docs`, or internal BMRA APIs. Use HTTPS.

The Hub currently has no user identity layer. Its portal editor therefore asks a curator for the service token, which stays in page memory. Restrict Hub access to trusted staff and issue a separate token per deployment. This is an MVP control, not an individual-user audit system. Rotate the token by changing the file and restarting the service. Back up the `student_portal` schema **and** the asset directory together and test restore before publishing real projects.

## Synthetic seed projects

Six project folders are in [`seed_data/projects/`](seed_data/projects/). They contain
fictional people, four Markdown sections per project, a PNG chart and PDF
summary per project, and one DOCX example. Validate the bundle without a
database:

```bash
PYTHONPATH=apps/student_portal/backend/src:packages/bmra_core/src \
  .venv/bin/python -m bmra_student_portal.seed
```

After the service is installed, copy the sample folders to a location its
service account can read, then import with that account. The checkout may be
inside a private home or drive directory that the service account cannot
traverse. Run from the repository root:

```bash
sudo install -d -m 0750 -o bmra-student-portal -g bmra-student-portal /srv/bmra/data/student_portal/seed_projects
sudo cp -R apps/student_portal/seed_data/projects/. /srv/bmra/data/student_portal/seed_projects/
sudo chown -R bmra-student-portal:bmra-student-portal /srv/bmra/data/student_portal/seed_projects
sudo -u bmra-student-portal env \
  BMRA_STUDENT_PORTAL_CONFIG=/opt/bmra/apps/student_portal/current/backend/config/student_portal.yaml \
  PGPASSFILE=/etc/bmra/student_portal/pgpass \
  /opt/bmra/apps/student_portal/current/backend/.venv/bin/python \
  -m bmra_student_portal.seed --root /srv/bmra/data/student_portal/seed_projects --apply
```

A repeat run skips existing slugs and does not overwrite curator edits or duplicate files.
All six examples are published so they appear in the gallery immediately after
import. Do not use these examples as scientific findings.

## Tests

`PYTHONPATH=apps/student_portal/backend/src:packages/bmra_core/src .venv/bin/python -m pytest apps/student_portal/backend/tests`

The database test runs when `BMRA_PORTAL_TEST_ADMIN_DSN` and `BMRA_PORTAL_TEST_PUBLIC_DSN` point to a dedicated migrated test database. It creates and removes a synthetic project. Do not point it at production.
