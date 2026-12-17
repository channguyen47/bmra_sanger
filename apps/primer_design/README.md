# BMRA Primer Design

An offline Primer3-based Python engine with a standalone CLI and a FastAPI
service for the BMRA Hub panel. It does not query online databases, download
references, or require a database.

## Install on Ubuntu

Requires Python 3.11 or newer. From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e apps/primer_design
.venv/bin/python -m pip install pytest
```

The package includes Primer3, Matplotlib, FastAPI, and Uvicorn dependencies.
Package installation may use the Python package index; **running the app is
offline**. Use an approved local wheel
mirror or pre-downloaded wheels if installation must also be offline.

## Hub panel and API

The Hub panel accepts a genomic interval, pasted DNA, or FASTA; design mode,
target/SNP coordinates, primer settings, and an optional local variant TSV.
It calls `POST /api/primer_design/v1/design` and displays ranked forward/reverse
pairs side by side, an amplicon detail, and a vector sequence map. The panel
exports one row per pair as CSV and the graphic as SVG. There is no server-side
run storage. `GET /api/primer_design/v1/health/ready` checks the configured
reference and index.

For local API development, after installing the package:

```bash
.venv/bin/uvicorn bmra_primer.api:app --host 127.0.0.1 --port 18105
```

The deployed API and Hub use the app-owned config and installer described in
[deploy/README.md](deploy/README.md).

## Commands

All user-facing intervals are **one-based, inclusive**. Every output primer is
reported 5′ to 3′. The first primer in `evaluate` is treated as forward and the
second as reverse when reconstructing a pair on a template.

```bash
bmra-primer scan --fasta apps/primer_design/examples/example.fa --out scan.json
bmra-primer flanking --fasta apps/primer_design/examples/example.fa \
  --target 220:240 --variants apps/primer_design/examples/variants.tsv \
  --out flanking.json --pairs-csv flanking_pairs.csv --map flanking.txt
bmra-primer internal --fasta apps/primer_design/examples/example.fa \
  --target 100:400 --out internal.tsv --format tsv
bmra-primer anchored --fasta apps/primer_design/examples/example.fa \
  --anchor ACGTACGTACGTACGTACGT --anchor-orientation forward --out anchored.json
bmra-primer evaluate --primer ACGTACGTACGTACGTACGT \
  --primer TGCAAGCTTGCAAGCTTGCA --out evaluate.json
```

For allele-specific design, get the REF base from the supplied oriented template:

```bash
bmra-primer allele-specific --fasta apps/primer_design/examples/example.fa \
  --snp 230 --ref T --alt C --out allele.json
```

The sample FASTA has T at position 230. REF and ALT primers and compatible
opposing primers are generated in forward and reverse orientations. Each
allele-specific primer can carry no deliberate mismatch, a
penultimate mismatch (-2), or an antepenultimate mismatch (-3). Candidate
sequences and mismatch counts are compared with the original REF and ALT
templates. Reported Tm is the primer's ordinary Tm, **not** a mismatched
primer-template Tm. Mismatch-dependent amplification must be validated
experimentally.

The default reference is
`/media/chnguyen47/BMRA_SSD/ref/hg38/hg38.fa` (GRCh38), with its existing
`hg38.fa.fai` index. To fetch a region, run:

```bash
bmra-primer flanking --chromosome chr1 \
  --range 100001:100600 --strand + \
  --target 280:300 --out result.json
```

Use `--reference /path/to/reference.fa --build BUILD` to select another indexed
FASTA. `BMRA_PRIMER_REFERENCE` and `BMRA_PRIMER_BUILD` can set defaults for a
different machine. The app does not download or alter reference files. A custom
FASTA needs a same-name `.fai` index (for example from `samtools faidx`).

`--range` is genomic one-based inclusive. `--target`, binding windows, SNP
positions, and excluded regions are **local positions in the fetched oriented
template**, not genomic coordinates. For a negative-strand request, the fetched
sequence is reverse complemented before local positions are interpreted. JSON
includes genomic binding coordinates with build and strand labels.

Every successful CLI run also writes a track figure next to the result, such as
`flanking.png`. It shows variant density, all supplied variants, important
variants or the target, and ranked primer arrows with pair amplicons. Use
`--plot figure.svg` or `--plot figure.pdf` for another path or vector format,
`--plot-title` for a custom title, and `--plot-max-lanes` to change the visible
candidate count. The figure is saved automatically, including for Evaluate
without a template (where it shows a primer summary table).

The optional `--variants` file is tab-separated with a required `position`
column and optional `label` and `important` columns. `important` accepts
`1/0`, `true/false`, or `yes/no`. Positions are one-based. They default to
local template coordinates for raw/FASTA input and genomic coordinates for
reference input; set `--variant-coordinates local|genomic` explicitly when needed.
The allele-specific SNP appears on the important track even without a variant
file. No external variant service is queried.

Example generated from the bundled synthetic FASTA and variants:

![Example primer and variant tracks](examples/example_track.png)

Use `--config apps/primer_design/config.example.json` to set design parameters.
The file is JSON; keys match the `DesignConfig` Python fields. Every setting also
has a CLI override, such as `--min-length 19 --max-pair-tm-diff 2.5`.
`--left-window`,
`--right-window`, and repeatable `--exclude` accept `START:END` intervals.
Concentrations use Primer3 units: monovalent ions, magnesium, and dNTPs in mM;
oligonucleotides in nM.

## Output and API

JSON separates `primers` and `pairs`. TSV/CSV has a `kind` column. Results include
rank, sequence, local and available genomic coordinates, Tm, GC content, clamp,
hairpin and dimer Tm, Primer3 penalty, warnings, amplicon span and sequence,
allele metadata, and `specificity_status: not_screened`. The `--map` option
writes an ASCII binding map for up to five pairs. Genome-wide screening is not
implemented yet, so no output implies genome-wide specificity.

```python
from bmra_primer import DesignConfig, Interval, design
from bmra_primer.sequence import from_fasta

template = from_fasta("apps/primer_design/examples/example.fa")
result = design(template, "flanking", DesignConfig(), target=Interval(219, 240))
print(result.to_dict())
```

Internal `Interval` values are zero-based, half-open. `design` supports `scan`,
`flanking`, `internal`, and `anchored`; `evaluate` and `allele_primers` are also
importable. See [ARCHITECTURE.md](ARCHITECTURE.md).

## Tests

```bash
PYTHONPATH=apps/primer_design/src .venv/bin/python -m pytest apps/primer_design/tests -q
```

This is a research design aid. Candidate rankings and in silico thermodynamics
do not establish PCR performance.
