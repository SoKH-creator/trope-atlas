"""Analysis of character and trope relationships."""

from trope_atlas.analysis.association import AssociationResult, analyze_association
from trope_atlas.analysis.dashboard import (
    DatasetSummary,
    MediumSummary,
    summarize_dataset,
)
from trope_atlas.analysis.expansion import (
    ExpansionCandidate,
    ExpansionResult,
    ExpansionSort,
    analyze_expansion,
)
from trope_atlas.analysis.filters import AnalysisFilters, available_works
from trope_atlas.analysis.frequent_pairs import (
    FrequentPair,
    FrequentPairSort,
    FrequentPairsResult,
    analyze_frequent_pairs,
)

__all__ = [
    "AnalysisFilters",
    "AssociationResult",
    "DatasetSummary",
    "ExpansionCandidate",
    "ExpansionResult",
    "ExpansionSort",
    "FrequentPair",
    "FrequentPairSort",
    "FrequentPairsResult",
    "MediumSummary",
    "analyze_association",
    "analyze_expansion",
    "analyze_frequent_pairs",
    "available_works",
    "summarize_dataset",
]
