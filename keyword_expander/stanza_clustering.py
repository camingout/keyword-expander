"""Stanza-based lemmatization helpers for experimental keyword clustering."""

from __future__ import annotations

import stanza


def load_pipeline(language: str):
    """Load a local Stanza pipeline, downloading only required models if needed."""
    if language not in {"uk", "ru"}:
        raise ValueError("Для експерименту підтримуються українська та російська мови.")

    stanza.download(
        language,
        processors="tokenize,pos,lemma",
        verbose=False,
    )
    return stanza.Pipeline(
        lang=language,
        processors="tokenize,pos,lemma",
        use_gpu=False,
        verbose=False,
    )


def lemmatize_phrase(text: str, pipeline) -> str:
    """Return lowercase lemmas while leaving the displayed source phrase untouched."""
    document = pipeline(text)
    lemmas = [
        word.lemma.lower()
        for sentence in document.sentences
        for word in sentence.words
        if word.lemma and any(char.isalnum() for char in word.lemma)
    ]
    return " ".join(lemmas) or text.lower()
