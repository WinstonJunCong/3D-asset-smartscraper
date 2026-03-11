import logging

from ddgs import DDGS

from config import MAX_RESULTS_PER_QUERY

logger = logging.getLogger(__name__)

# ─── Web Search ───────────────────────────────────────────────────────────────


def search_news(query: str, max_results: int = MAX_RESULTS_PER_QUERY) -> list:
    """Run a DuckDuckGo text search and return raw result dicts."""
    try:
        with DDGS(timeout=30) as ddgs:
            logger.info(f"Searching: '{query}'")
            return list(ddgs.text(query, max_results=max_results))
    except Exception as e:
        logger.error(f"Search error for '{query}': {e}")
        if "edge_127" in str(e):
            logger.warning(
                "Detected DuckDuckGo impersonation error. "
                "Check library version or network."
            )
        return []
