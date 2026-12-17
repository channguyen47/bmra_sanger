# ARMSprimer3 assessment

Reviewed the public [ARMSprimer3 repository](https://github.com/PCRPrimerDesign/ARMSprimer3/)
by Huazhang Guo, including `armsprimer3.py`, `bioCommons.py`, `pcr.py`,
`primer3.py`, and its README. A direct Git clone was attempted on this host but
DNS access to GitHub was unavailable; inspection used the public source pages.

## Useful logic

The program builds REF and ALT SNP templates, explores both primer orientations,
forces the SNP at a primer's 3′ end, and considers an additional mismatch at
the penultimate or antepenultimate base. It chooses the extra base with a small
ARMS mismatch decision table, then uses Primer3 to design primers against each
modified template. These concepts are implemented here as explicit SNP-anchored
primer candidates and a mismatch selector, independently of rsIDs or online
databases. No source code is copied.

## Original implementation limits

- The command line requires an rsID. `bioCommons.py` queries UCSC `snp147` via
  shell-launched MySQL and downloads hg38 sequence with `twoBitToFa`. This cannot
  operate offline and ties genome build and SNP annotation to external services.
- `pcr.py` computes the SNP location as `len(template)//2`, so the SNP must be
  centered in the sequence. The new engine accepts an explicit position.
- `primer3.py` serializes Primer3 settings to files, launches `primer3_core`
  through shell commands, and prints a short formatted output excerpt. There is
  no typed result or reusable candidate API.
- The original code changes the **template** to induce the deliberate primer
  mismatch. If thermodynamic calculations are then interpreted as binding to
  the biological REF/ALT templates, that interpretation is wrong. The new
  engine keeps REF/ALT templates unchanged and records the primer mutation.
- The mismatch decision table does not cover every possible allele pair and
  can sometimes choose the original base. The new engine supplies a documented
  deterministic choice for uncovered classes and skips a supposed mismatch if
  it fails to change the primer base.
- The original pipeline does not report a separate genome-wide specificity
  status or structured failure reasons. It creates many intermediate files.

Potential code defects include unguarded parsing of the rsID suffix in
`armsprimer3.py`, dependence on the current working directory, unchecked shell
return codes, and the apparent use of the wild-type left mismatch while building
the mutant template in `bioCommons.py` (`armsPcrTemplate`). These are reasons to
test the behavior directly rather than transfer the original control flow.

## Licensing and attribution

The [ARMSprimer3 README](https://github.com/PCRPrimerDesign/ARMSprimer3/)
states GNU General Public License terms and requests retention of its notice.
This MIT-licensed monorepo does not include copied ARMSprimer3 source. The
workflow and decision-table behavior are attributed here. Any future verbatim
code import must be reviewed for license compatibility and carry the applicable
GPL notices and source obligations.
