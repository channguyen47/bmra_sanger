# Architecture

`bmra_primer` is a standalone package. `cli.py` only parses user input and calls
reusable Python functions. The engine has no filesystem paths, databases, API
clients, or global mutable state.

| Module | Responsibility |
| --- | --- |
| `models.py` | Validated template, interval, primer, pair, config, and result records |
| `sequence.py` | Raw/FASTA normalization, local indexed FASTA retrieval, reverse complement |
| `thermo.py` | Primer3 design and thermodynamic adapter |
| `engine.py` | Scan/pair generation, evaluation, filtering signals, ranking, amplicons |
| `arms.py` | REF/ALT allele-end anchoring and deliberate mismatch choices |
| `output.py` | JSON, TSV/CSV, and optional binding map |
| `cli.py` | Command-line surface and one-based input conversion |
| `api.py` | Stateless FastAPI adapter for the Hub panel |
| `visualization.py` | Local variant TSV conversion and Matplotlib track figure |

## Coordinate contract

All internal intervals are zero-based, half-open `[start, end)`. For a primer3
left primer, `(start, length)` becomes `[start, start + length)`. For a right
primer, Primer3's `(3prime_index, length)` becomes
`[3prime_index - length + 1, 3prime_index + 1)`. Amplicon sequence is the oriented
template slice from the forward primer's left edge to the reverse primer's right
edge. No extra base is added at either end.

The CLI accepts one-based inclusive template ranges. It converts `START:END` to
`[START - 1, END)`. Indexed FASTA input accepts one-based inclusive genomic
ranges, reads the reference plus strand, then reverse complements for a `-`
request. A local negative-strand interval `[a,b)` maps back to forward-reference
`[genomic_start + length - b, genomic_start + length - a)`. Output genomic
coordinates are one-based inclusive and include build, chromosome, and strand.
Primer binding output also identifies the strand on which the primer sequence
aligns (`primer_sequence_strand`); reverse primers align opposite the oriented
template strand.
Raw and unlabelled FASTA sequences have no genomic mapping.

For CLI genomic requests, the default GRCh38 FASTA is
`/media/chnguyen47/BMRA_SSD/ref/hg38/hg38.fa`. `--reference` or
`BMRA_PRIMER_REFERENCE` overrides it; custom builds must be labeled with
`--build` or `BMRA_PRIMER_BUILD`. Raw and FASTA modes never load the default
reference.

## Modes

- **Scan:** Primer3 `pick_primer_list`; independent forward and reverse lists.
- **Flanking:** Primer3 target plus allowed left/right binding windows. The
  entire target must be between binding sites.
- **Internal:** Primer3 included region confines both primers to the target.
- **Anchored:** Primer3 forced existing primer, with opposing primer discovery.
- **Evaluate:** Primer3 oligo thermodynamics, local binding-site enumeration up
  to two mismatches, pair metrics and amplicons where a template is present.
- **Allele-specific:** Enumerates SNP-anchored REF and ALT primers in both
  directions. The ARMS-style decision table chooses optional -2/-3 mismatches.
  Opposing primers come from Primer3 scans of the biological allele templates.
  Pairs include the matching allele's amplicon. Candidates are compared with
  the original REF/ALT templates. Mismatched
  primer-template Tm is currently unsupported and explicitly flagged.

Primer3 is the primary computational backend. Candidate warnings expose limit
violations. Ranking sorts candidates with fewer warnings first, then Primer3
penalty or Tm/length deviation. Ranking is a practical shortlist, not an
empirical performance probability.

## Specificity boundary

Every result currently has `specificity_status = not_screened`. Local binding
enumeration in Evaluate does not constitute genome-wide specificity. A future
`specificity.py` adapter can use local BLAST+ and an indexed reference, updating
the status only when screening has actually run. It must remain optional and
must not change candidate coordinate conventions.

## Visualization

Every successful CLI invocation writes a PNG by default, alongside the data
output. `plot_result` can be called from Python and writes PNG, SVG, or PDF.
The API returns SVG directly for browser display and download. `pairs_csv`
produces one row per primer pair with forward and reverse sequences side by
side; the browser downloads exactly that CSV.
Variant positions are converted to the oriented template's zero-based indices
before plotting. For reference-backed templates, the x-axis uses ascending
genomic one-based coordinates; negative-strand primer arrows reverse direction
on that axis. The figure does not imply that variants were screened for primer
binding unless a local variant file was provided.
