"""Decode the called bases and processed chromatogram channels of an AB1 file."""

from dataclasses import dataclass
from io import BytesIO

from Bio import SeqIO
from Bio.Seq import reverse_complement


@dataclass(frozen=True)
class Ab1Trace:
    bases: str
    peaks: tuple[int, ...]
    qualities: tuple[int, ...]
    channels: dict[str, tuple[int, ...]]

    @property
    def sample_count(self) -> int:
        return len(self.channels["A"])

    def window(self, start_base: int, end_base: int) -> dict:
        if start_base < 1 or end_base < start_base or end_base > len(self.bases) or end_base - start_base >= 120:
            raise ValueError("Choose a window of 1–120 AB1 bases within the trace")
        left = start_base - 1
        right = end_base - 1
        if left == 0:
            first_spacing = self.peaks[1] - self.peaks[0] if len(self.peaks) > 1 else 20
            sample_start = max(0, self.peaks[0] - max(1, first_spacing // 2))
        else:
            sample_start = (self.peaks[left - 1] + self.peaks[left]) // 2
        if right == len(self.peaks) - 1:
            last_spacing = self.peaks[-1] - self.peaks[-2] if len(self.peaks) > 1 else 20
            sample_end = min(self.sample_count, self.peaks[-1] + max(1, last_spacing // 2) + 1)
        else:
            sample_end = (self.peaks[right] + self.peaks[right + 1]) // 2
        return {
            "base_start": start_base,
            "base_end": end_base,
            "base_count": len(self.bases),
            "sample_start": sample_start,
            "sample_end": sample_end,
            "bases": self.bases[left:end_base],
            "peaks": list(self.peaks[left:end_base]),
            "qualities": list(self.qualities[left:end_base]),
            "channels": {base: list(samples[sample_start:sample_end]) for base, samples in self.channels.items()},
        }


def decode_ab1(contents: bytes) -> Ab1Trace:
    try:
        record = SeqIO.read(BytesIO(contents), "abi")
        raw = record.annotations["abif_raw"]
        order = raw["FWO_1"].decode("ascii")
        bases = raw["PBAS2"].decode("ascii").upper()
        peaks = tuple(int(value) for value in raw["PLOC2"])
        qualities = tuple(int(value) for value in raw["PCON2"])
        channels = {base: tuple(int(value) for value in raw[f"DATA{9 + index}"]) for index, base in enumerate(order)}
    except Exception as error:
        raise ValueError("AB1 file has missing or unreadable base calls or trace channels") from error
    if set(order) != set("ACGT") or len(order) != 4:
        raise ValueError("AB1 dye order must contain A, C, G, and T")
    lengths = {len(values) for values in channels.values()}
    if len(lengths) != 1 or not lengths or not all(len(bases) == len(values) for values in (peaks, qualities)):
        raise ValueError("AB1 base calls, peaks, qualities, or trace channels have inconsistent lengths")
    sample_count = lengths.pop()
    if not bases or any(base not in "ACGTRYSWKMBDHVN" for base in bases):
        raise ValueError("AB1 contains no valid DNA base calls")
    if not sample_count or any(peak < 0 or peak >= sample_count for peak in peaks) or any(a >= b for a, b in zip(peaks, peaks[1:])):
        raise ValueError("AB1 peak positions are outside the trace or out of order")
    if any(value < 0 for samples in channels.values() for value in samples) or any(value < 0 or value > 255 for value in qualities):
        raise ValueError("AB1 trace or quality values are invalid")
    return Ab1Trace(bases, peaks, qualities, channels)


def match_trace(sequence: str, trace_bases: str) -> tuple[int, str] | None:
    """Return a unique contiguous offset and orientation; never guess through mismatches."""
    candidates = []
    for orientation, source in (("forward", trace_bases), ("reverse_complement", str(reverse_complement(trace_bases)))):
        offset = source.find(sequence)
        if offset >= 0 and source.find(sequence, offset + 1) < 0:
            candidates.append((offset, orientation))
    if len(candidates) == 1:
        return candidates[0]
    # A palindromic whole trace has equivalent matches in either orientation.
    if len(candidates) == 2 and sequence == trace_bases:
        return (0, "forward")
    return None
