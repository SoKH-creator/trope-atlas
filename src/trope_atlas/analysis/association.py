from dataclasses import dataclass

from trope_atlas.data import Dataset


@dataclass(frozen=True, slots=True)
class AssociationResult:
    trope_a: str
    trope_b: str
    character_count: int
    count_a: int
    count_b: int
    cooccurrence_count: int
    expected: float | None
    support: float | None
    lift: float | None
    confidence_a_to_b: float | None
    confidence_b_to_a: float | None


def analyze_association(
    dataset: Dataset,
    trope_a: str,
    trope_b: str,
    *,
    scope: frozenset[str] | None = None,
) -> AssociationResult:
    """Calculate pair metrics for exact trope names and a character ID scope.

    None selects all characters. An empty scope selects zero characters.
    Equal or unknown tropes and unknown scope IDs raise ValueError.
    A metric with a zero denominator is None.
    """
    try:
        key_a = dataset.resolve_trope_key(trope_a)
        key_b = dataset.resolve_trope_key(trope_b)
    except KeyError as error:
        raise ValueError(f"Unknown trope: {error.args[0]!r}") from error
    if key_a == key_b:
        raise ValueError("Choose two distinct tropes.")

    if scope is None:
        character_count = len(dataset.characters)
        count_a = len(dataset.trope_postings(key_a))
        count_b = len(dataset.trope_postings(key_b))
    else:
        for char_id in scope:
            if char_id not in dataset.characters:
                raise ValueError(f"Unknown character ID in scope: {char_id!r}")
        character_count = len(scope)
        count_a = len(dataset.matching_characters((trope_a,), scope=scope))
        count_b = len(dataset.matching_characters((trope_b,), scope=scope))

    cooccurrence_count = len(
        dataset.matching_characters((trope_a, trope_b), scope=scope)
    )
    expected = count_a * count_b / character_count if character_count else None
    return AssociationResult(
        trope_a=trope_a,
        trope_b=trope_b,
        character_count=character_count,
        count_a=count_a,
        count_b=count_b,
        cooccurrence_count=cooccurrence_count,
        expected=expected,
        support=cooccurrence_count / character_count if character_count else None,
        lift=cooccurrence_count / expected if expected else None,
        confidence_a_to_b=cooccurrence_count / count_a if count_a else None,
        confidence_b_to_a=cooccurrence_count / count_b if count_b else None,
    )
