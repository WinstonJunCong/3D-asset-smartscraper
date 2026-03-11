import logging

import torch
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

# ─── Semantic / Visual Model (lazy-loaded singleton) ──────────────────────────

_SEMANTIC_MODEL = None


def get_semantic_model():
    """Lazy-load the best available embedding model (CLIP first, text fallbacks)."""
    global _SEMANTIC_MODEL
    if _SEMANTIC_MODEL is not None:
        return _SEMANTIC_MODEL

    models_to_try = [
        ('clip-ViT-B-32', "cuda" if torch.cuda.is_available() else "cpu"),
        ('all-MiniLM-L6-v2', "cpu"),
        ('bert-base-uncased',  "cpu"),
    ]

    for model_name, device in models_to_try:
        try:
            logger.info(f"Attempting to load model '{model_name}' on {device}...")
            _SEMANTIC_MODEL = SentenceTransformer(model_name, device=device)
            logger.info(f"Model '{model_name}' loaded successfully on {device}.")
            return _SEMANTIC_MODEL
        except Exception as e:
            logger.warning(f"Failed to load model '{model_name}': {e}")

    logger.error("All semantic models failed to load.")
    return None
