from dataclasses import dataclass
from typing import Protocol


class RankedEvidence(Protocol):
    @property
    def score(self) -> float: ...
    @property
    def conflicts(self) -> tuple[str, ...]: ...
    @property
    def corroborated(self) -> bool: ...


@dataclass(frozen=True, slots=True)
class Policy:
    high: float | None
    margin: float
    low: float | None

    def decide(self, candidates: list[RankedEvidence]) -> tuple[str, str]:
        if not candidates:
            if self.low is None:
                return "review", "no_candidates"
            return "possible_new", "no_candidates"
        best = candidates[0]
        if best.conflicts:
            return "review", "specification_conflict"
        if len(candidates) < 2:
            return "review", "single_candidate"
        if not best.corroborated:
            return "review", "missing_evidence"
        gap = best.score - candidates[1].score
        if gap <= 1e-9:
            return "review", "close_scores"
        if self.low is not None and best.score < self.low:
            return "possible_new", "below_low_threshold"
        if self.high is not None and best.score >= self.high:
            if gap + 1e-9 >= self.margin:
                return "suggested", "strong_evidence"
            return "review", "close_scores"
        return "review", "manual_confirmation"
