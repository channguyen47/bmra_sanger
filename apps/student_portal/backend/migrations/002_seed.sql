-- Synthetic demonstration content. Safe to re-run.
INSERT INTO student_portal.projects (title,slug,abstract,research_status,publication_status,start_date,end_date)
VALUES ('Campus water quality survey','campus-water-quality-survey',
        'A demonstration student project comparing routine water-quality measurements from synthetic campus sampling sites.',
        'completed','published','2026-01-15','2026-06-15')
ON CONFLICT (slug) DO NOTHING;
INSERT INTO student_portal.people (name,affiliation,academic_title)
SELECT 'Example Student','BMRA','' WHERE NOT EXISTS
  (SELECT 1 FROM student_portal.people WHERE name='Example Student' AND affiliation='BMRA');
INSERT INTO student_portal.people (name,affiliation,academic_title)
SELECT 'Example Supervisor','BMRA','Dr.' WHERE NOT EXISTS
  (SELECT 1 FROM student_portal.people WHERE name='Example Supervisor' AND affiliation='BMRA');
INSERT INTO student_portal.project_members (project_id,person_id,role,display_order)
SELECT p.id,pe.id,'student',0 FROM student_portal.projects p,student_portal.people pe
WHERE p.slug='campus-water-quality-survey' AND pe.name='Example Student' AND pe.affiliation='BMRA'
ON CONFLICT DO NOTHING;
INSERT INTO student_portal.project_members (project_id,person_id,role,display_order)
SELECT p.id,pe.id,'supervisor',1 FROM student_portal.projects p,student_portal.people pe
WHERE p.slug='campus-water-quality-survey' AND pe.name='Example Supervisor' AND pe.affiliation='BMRA'
ON CONFLICT DO NOTHING;
INSERT INTO student_portal.project_sections (project_id,heading,body_markdown,display_order)
SELECT id,'Objectives','Demonstrate how a student project can be presented without publishing confidential data.',0
FROM student_portal.projects WHERE slug='campus-water-quality-survey'
AND NOT EXISTS (SELECT 1 FROM student_portal.project_sections s WHERE s.project_id=projects.id AND s.heading='Objectives');
