# Synthetic student projects

`projects/` contains six fictional research exhibition examples. Each folder has
`project.json`, Markdown sections, a generated PNG chart, and a generated PDF
summary. The gene annotation example also has a DOCX. All names, measurements,
and conclusions are invented; no patient or real laboratory records are used.

Regenerate the folder deterministically with `python3 apps/student_portal/seed_data/generate.py`.
The import command and database setup are in the [portal README](../README.md).
The importer skips any slug already in the database so curator changes are
preserved. To refresh an existing example, edit it through the admin API or
remove that example deliberately before rerunning the import.
