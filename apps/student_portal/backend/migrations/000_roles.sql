-- Run once as PostgreSQL administrator. Set passwords interactively afterwards.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bmra_student_portal_admin') THEN
    CREATE ROLE bmra_student_portal_admin LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bmra_student_portal_public') THEN
    CREATE ROLE bmra_student_portal_public LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
  END IF;
END $$;
GRANT CONNECT ON DATABASE bmra_ws TO bmra_student_portal_admin, bmra_student_portal_public;
CREATE SCHEMA IF NOT EXISTS student_portal AUTHORIZATION bmra_student_portal_admin;
REVOKE ALL ON SCHEMA public FROM bmra_student_portal_admin, bmra_student_portal_public;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name='inventory') THEN
    REVOKE ALL ON SCHEMA inventory FROM bmra_student_portal_admin, bmra_student_portal_public;
  END IF;
END $$;
