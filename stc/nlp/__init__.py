"""Lightweight local natural-language processing.

The layer that exists so the language model does not have to run. Everything
here is deterministic, runs in microseconds, and is exactly reproducible —
which on a two-core machine where one inference costs fifteen seconds and
1.7 GB is the difference between an assistant that feels instant and one that
feels broken.

    text.py       normalization that protects what it normalizes
    fuzzy.py      typo tolerance over a *closed* vocabulary, with scores
    temporal.py   dates and times, resolved locally and exactly
    entities.py   slot extraction; the title is what is left over
    pipeline.py   five layers, escalating only when the cheap ones abstain

This package sits below the services and above nothing: it may read the command
vocabulary and the normalizer, and it may not reach a repository, a service or
Qt. Candidate lists for fuzzy matching arrive through `VocabularySource`,
which the composition root fills in.
"""

from stc.nlp.entities import Extraction, extract
from stc.nlp.fuzzy import Match, backend, suggest
from stc.nlp.pipeline import (
    Decision,
    Layer,
    NlpPipeline,
    Resolution,
    VocabularySource,
)
from stc.nlp.temporal import TemporalMatch
from stc.nlp.temporal import parse as parse_temporal
from stc.nlp.text import NormalizedText, normalize

__all__ = [
    "Decision",
    "Extraction",
    "Layer",
    "Match",
    "NlpPipeline",
    "NormalizedText",
    "Resolution",
    "TemporalMatch",
    "VocabularySource",
    "backend",
    "extract",
    "normalize",
    "parse_temporal",
    "suggest",
]
