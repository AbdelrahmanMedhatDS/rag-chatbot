import json
import re

CITATION = re.compile(r"\[([0-9٠-٩۰-۹]{1,5})\]")
JUDGE_FIELDS = {"correct", "grounded", "cites_evidence", "abstained"}


def evidence_id(source):
    identifier = (source.get("metadata") or {}).get("evidence_id")
    return identifier if isinstance(identifier, str) else None


def score_evidence(answer, sources, expected):
    relevant = set(expected)
    retrieved = [evidence_id(source) for source in sources[:5]]
    hits = [rank for rank, identifier in enumerate(retrieved, 1) if identifier in relevant]
    by_number = {source["citation_number"]: evidence_id(source) for source in sources}
    citations = {int(match[1]) for match in CITATION.finditer(answer)}
    invalid = citations - by_number.keys()
    cited = {identifier for number in citations if (identifier := by_number.get(number)) is not None}
    correct = cited & relevant
    return {
        "recall_at_5": len(relevant & set(retrieved)) / len(relevant) if relevant else None,
        "reciprocal_rank": (1 / hits[0] if hits else 0) if relevant else None,
        "all_evidence_retrieved": relevant <= set(retrieved) if relevant else None,
        "cited_evidence_ids": sorted(cited),
        "invalid_citation_numbers": sorted(invalid),
        "citation_precision": sum(by_number.get(number) in relevant for number in citations) / len(citations)
        if relevant and citations else (0.0 if relevant else None),
        "citation_recall": len(correct) / len(relevant) if relevant else None,
    }


def read_judge_result(content):
    value = json.loads(content)
    if not isinstance(value, dict) or value.keys() != JUDGE_FIELDS or any(type(flag) is not bool for flag in value.values()):
        raise ValueError("Judge result does not match the boolean rubric")
    return value
