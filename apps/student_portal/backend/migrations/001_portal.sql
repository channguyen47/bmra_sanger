-- Run as bmra_student_portal_admin. 000_roles.sql already created and assigned
-- this schema. Recreating it here would require CREATE on the whole database.
REVOKE ALL ON SCHEMA student_portal FROM PUBLIC;
CREATE TABLE IF NOT EXISTS student_portal.projects (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  title text NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 250),
  slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  abstract text NOT NULL DEFAULT '',
  research_status text NOT NULL DEFAULT 'ongoing' CHECK (research_status IN ('planned','ongoing','completed')),
  publication_status text NOT NULL DEFAULT 'draft' CHECK (publication_status IN ('draft','published')),
  start_date date, end_date date,
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date)
);
CREATE INDEX IF NOT EXISTS projects_public_list ON student_portal.projects (updated_at DESC, id DESC) WHERE publication_status = 'published';
CREATE TABLE IF NOT EXISTS student_portal.people (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 200),
  affiliation text NOT NULL DEFAULT '', academic_title text NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS student_portal.project_members (
  project_id bigint NOT NULL REFERENCES student_portal.projects(id) ON DELETE CASCADE,
  person_id bigint NOT NULL REFERENCES student_portal.people(id) ON DELETE RESTRICT,
  role text NOT NULL CHECK (role IN ('student','supervisor','collaborator')),
  display_order integer NOT NULL DEFAULT 0 CHECK (display_order >= 0),
  PRIMARY KEY (project_id, person_id, role)
);
CREATE INDEX IF NOT EXISTS project_members_person ON student_portal.project_members(person_id);
CREATE TABLE IF NOT EXISTS student_portal.project_sections (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id bigint NOT NULL REFERENCES student_portal.projects(id) ON DELETE CASCADE,
  heading text NOT NULL CHECK (length(trim(heading)) BETWEEN 1 AND 150),
  body_markdown text NOT NULL DEFAULT '',
  display_order integer NOT NULL DEFAULT 0 CHECK (display_order >= 0)
);
CREATE INDEX IF NOT EXISTS sections_project_order ON student_portal.project_sections(project_id,display_order,id);
CREATE TABLE IF NOT EXISTS student_portal.project_assets (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id bigint NOT NULL REFERENCES student_portal.projects(id) ON DELETE CASCADE,
  label text NOT NULL CHECK (length(trim(label)) BETWEEN 1 AND 200),
  kind text NOT NULL CHECK (kind IN ('document','image','graphic','poster','supplement')),
  filename text NOT NULL, storage_key text NOT NULL UNIQUE,
  media_type text NOT NULL, byte_size bigint NOT NULL CHECK (byte_size > 0),
  sha256 char(64) NOT NULL,
  publication_status text NOT NULL DEFAULT 'draft' CHECK (publication_status IN ('draft','published')),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS assets_public_project ON student_portal.project_assets(project_id,id) WHERE publication_status = 'published';
CREATE TABLE IF NOT EXISTS student_portal.project_links (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id bigint NOT NULL REFERENCES student_portal.projects(id) ON DELETE CASCADE,
  label text NOT NULL CHECK (length(trim(label)) BETWEEN 1 AND 200),
  url text NOT NULL CHECK (url ~ '^https://[^[:space:]]+$'),
  display_order integer NOT NULL DEFAULT 0 CHECK (display_order >= 0)
);
CREATE INDEX IF NOT EXISTS links_project_order ON student_portal.project_links(project_id,display_order,id);

-- Public role sees only approved rows, even if its credentials are used directly.
CREATE OR REPLACE VIEW student_portal.published_projects WITH (security_barrier=true) AS
 SELECT p.id,p.title,p.slug,p.abstract,p.research_status,p.start_date,p.end_date,p.updated_at,
   (SELECT a.id FROM student_portal.project_assets a WHERE a.project_id=p.id
      AND a.publication_status='published' AND a.media_type LIKE 'image/%' ORDER BY a.id LIMIT 1) AS thumbnail_asset_id
 FROM student_portal.projects p WHERE p.publication_status='published';
CREATE OR REPLACE VIEW student_portal.published_members WITH (security_barrier=true) AS
 SELECT m.project_id,m.person_id,m.role,m.display_order,p.name,p.affiliation,p.academic_title
 FROM student_portal.project_members m JOIN student_portal.people p ON p.id=m.person_id
 JOIN student_portal.projects pr ON pr.id=m.project_id WHERE pr.publication_status='published';
CREATE OR REPLACE VIEW student_portal.published_sections WITH (security_barrier=true) AS
 SELECT s.id,s.project_id,s.heading,s.body_markdown,s.display_order
 FROM student_portal.project_sections s JOIN student_portal.projects p ON p.id=s.project_id WHERE p.publication_status='published';
CREATE OR REPLACE VIEW student_portal.published_assets WITH (security_barrier=true) AS
 SELECT a.id,a.project_id,a.label,a.kind,a.filename,a.storage_key,a.media_type,a.byte_size,a.sha256,a.created_at
 FROM student_portal.project_assets a JOIN student_portal.projects p ON p.id=a.project_id
 WHERE p.publication_status='published' AND a.publication_status='published';
CREATE OR REPLACE VIEW student_portal.published_links WITH (security_barrier=true) AS
 SELECT l.id,l.project_id,l.label,l.url,l.display_order
 FROM student_portal.project_links l JOIN student_portal.projects p ON p.id=l.project_id WHERE p.publication_status='published';
GRANT USAGE ON SCHEMA student_portal TO bmra_student_portal_public;
REVOKE ALL ON ALL TABLES IN SCHEMA student_portal FROM bmra_student_portal_public;
GRANT SELECT ON student_portal.published_projects,student_portal.published_members,
  student_portal.published_sections,student_portal.published_assets,student_portal.published_links
  TO bmra_student_portal_public;
REVOKE CREATE ON SCHEMA student_portal FROM bmra_student_portal_public;
