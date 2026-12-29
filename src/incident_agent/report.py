"""Structured investigation results. Citation scope is checked separately by the evaluator."""

import re
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from .contracts import Contract


def prose(value: str) -> str:
    """Keep evidence references in the structured fields that the evaluator checks."""
    if re.search(r"\bev-[0-9]+\b", value, re.IGNORECASE):
        raise ValueError("put evidence references in evidence_ids")
    return value


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200), AfterValidator(prose)]
EvidenceID = Annotated[str, StringConstraints(pattern=r"^ev-[0-9]{3}$")]
Support = Literal["supported", "partial", "unsupported"]


class Cited(Contract):
    """A claim with at least one distinct runtime reference."""

    evidence_ids: list[EvidenceID] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("duplicate evidence citation")
        return self


class Observation(Cited):
    claim: Text


class Finding(Cited):
    """A proposed explanation or impact, with explicit strength of support."""

    description: Text
    support_status: Support


class Report(Contract):
    """One completed investigation. Provider failures belong to the run record."""

    operation_status: Literal["healthy", "failed", "unknown"]
    diagnosis_status: Literal["confirmed", "partial", "insufficient_evidence", "not_applicable"]
    summary: Text
    observations: list[Observation]
    immediate_failure: Observation | None
    causal_factors: list[Finding]
    observed_impacts: list[Finding]
    alternative_hypotheses: list[Text]
    missing_evidence: list[Text]
    recommended_next_steps: list[Text]
    stop_reason: Literal["sufficient_evidence", "no_more_evidence", "budget_exhausted", "no_progress"]

    @model_validator(mode="after")
    def grounded(self) -> Self:
        if self.operation_status != "unknown" and not self.observations:
            raise ValueError("operation outcome needs an observation")
        if self.diagnosis_status == "confirmed" and not any(
            factor.support_status == "supported" for factor in self.causal_factors
        ):
            raise ValueError("confirmation requires a supported causal factor")
        if any(impact.support_status == "unsupported" for impact in self.observed_impacts):
            raise ValueError("observed impacts require support")
        return self

    def citations(self) -> set[str]:
        """Collect every typed runtime reference, including the immediate failure."""
        claims: list[Observation | Finding] = [*self.observations, *self.causal_factors, *self.observed_impacts]
        if self.immediate_failure is not None:
            claims.append(self.immediate_failure)
        return {eid for claim in claims for eid in claim.evidence_ids}
