"""Local keyword clustering with TF-IDF, LSA and K-means."""

from __future__ import annotations

import re
from collections.abc import Callable

import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import Normalizer


def _numeric_volume(value) -> int:
    if value is None:
        return 0
    if isinstance(value, (int, float)):
        return max(0, int(value))
    match = re.search(r"\d[\d\s,]*", str(value))
    if not match:
        return 0
    digits = re.sub(r"\D", "", match.group(0))
    return int(digits) if digits else 0


def cluster_keywords(
    frame: pd.DataFrame,
    n_clusters: int,
    phrase_column: str = "Ключове слово",
    volume_column: str = "Середній пошук/міс.",
    text_transform: Callable[[str], str] | None = None,
) -> pd.DataFrame:
    """Return phrases assigned to K-means clusters, sorted by volume descending.

    Each cluster is named after its highest-volume phrase. The input frame is
    copied and never modified.
    """
    if phrase_column not in frame.columns:
        raise ValueError(f"Не знайдено колонку «{phrase_column}».")
    if volume_column not in frame.columns:
        raise ValueError(f"Не знайдено колонку «{volume_column}».")

    data = frame[[phrase_column, volume_column]].copy()
    data[phrase_column] = data[phrase_column].fillna("").astype(str).str.strip()
    data = data[data[phrase_column] != ""].drop_duplicates(
        subset=[phrase_column], keep="first"
    ).reset_index(drop=True)

    count = len(data)
    if count < 3:
        raise ValueError("Для кластеризації потрібно щонайменше 3 різні фрази.")
    if not 2 <= int(n_clusters) < count:
        raise ValueError("Кількість груп має бути від 2 до кількості фраз мінус 1.")

    # Sort by search volume before vectorization and clustering.
    # Stable sorting preserves the original order for phrases with equal volume.
    data["_volume"] = data[volume_column].map(_numeric_volume)
    data = data.sort_values("_volume", ascending=False, kind="stable").reset_index(drop=True)

    original_texts = data[phrase_column].tolist()
    texts = (
        [text_transform(text) for text in original_texts]
        if text_transform is not None
        else original_texts
    )
    # A defensive fallback prevents an empty vocabulary if a lemmatizer
    # returns an empty string for an unusual input.
    texts = [normalized or original for normalized, original in zip(texts, original_texts)]
    vectorizer = TfidfVectorizer(
        analyzer="word",
        ngram_range=(1, 2),
        strip_accents=None,
        sublinear_tf=True,
        token_pattern=r"(?u)\b\w+\b",
    )
    matrix = vectorizer.fit_transform(texts)

    # LSA is useful when there are enough distinct terms; for tiny or
    # degenerate vocabularies, use the TF-IDF matrix directly.
    if matrix.shape[0] > 3 and matrix.shape[1] > 2:
        components = min(100, matrix.shape[0] - 1, matrix.shape[1] - 1)
        if components >= 2:
            reduced = TruncatedSVD(
                n_components=components, n_iter=7, random_state=42
            ).fit_transform(matrix)
            features = Normalizer(copy=False).fit_transform(reduced)
        else:
            features = matrix
    else:
        features = matrix

    labels = KMeans(
        n_clusters=int(n_clusters),
        random_state=42,
        n_init=10,
        max_iter=300,
    ).fit_predict(features)

    data["_cluster"] = labels
    data["_order"] = range(len(data))

    # Determine each cluster's name from its most frequent phrase.
    leaders = (
        data.sort_values(
            ["_cluster", "_volume", "_order"],
            ascending=[True, False, True],
            kind="stable",
        )
        .drop_duplicates("_cluster")
        .set_index("_cluster")[phrase_column]
        .to_dict()
    )
    leader_volumes = (
        data.groupby("_cluster")["_volume"].max().to_dict()
    )
    data["_group_name"] = data["_cluster"].map(leaders)
    data["_group_volume"] = data["_cluster"].map(leader_volumes)

    data = data.sort_values(
        ["_group_volume", "_group_name", "_volume", "_order"],
        ascending=[False, True, False, True],
        kind="stable",
    )

    return pd.DataFrame(
        {
            "Група": data["_group_name"].values,
            "Ключова фраза": data[phrase_column].values,
            "Частотність": data["_volume"].values,
        }
    ).reset_index(drop=True)
