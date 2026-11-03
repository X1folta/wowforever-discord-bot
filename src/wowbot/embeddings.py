from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer


@lru_cache(maxsize=1)
def _model(name: str) -> SentenceTransformer:
    return SentenceTransformer(name)


def embed(texts: list[str], model_name: str, batch_size: int = 32) -> np.ndarray:
    return _model(model_name).encode(
        texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False
    )
