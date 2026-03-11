import logging
import sys

from exceptions import IrrelevantQueryError, NoResultsError, AgentError
from scraper import scraper_instance
from stages import (
    preflight_check,
    stage_plan,
    stage_search,
    stage_scrape,
    stage_filter,
    stage_summarize,
)

# ─── Logging Configuration ────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("agent.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
)

# Silence third-party HTTP libraries that spam HEAD/GET redirect logs
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("sentence_transformers").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# ─── Main Pipeline ────────────────────────────────────────────────────────────


def run_agent(query: str, skip_dedupe: bool = False) -> list[dict]:
    """Run the full asset-scavenging pipeline.

    Returns:
        list[dict]: Filtered, relevant asset articles.

    Raises:
        IrrelevantQueryError: The query has nothing to do with 3D assets.
        NoResultsError: The pipeline ran but produced no usable output.
        AgentError: An unexpected runtime failure occurred.
    """
    logger.info(f"Starting agent for query: {query} (skip_dedupe={skip_dedupe})")

    # Stage 0: Pre-flight check
    validation = preflight_check(query)
    if not validation.get("is_relevant", True):
        reason = validation.get('reason', 'Query is not related to 3D assets.')
        logger.warning(f"Prompt rejected by pre-flight check: {reason}")
        raise IrrelevantQueryError(reason)

    try:
        scraper_instance.start()

        urls = stage_search(query) # Stage 2 (Optimized Hub-First)

        if not urls:
            raise NoResultsError("No search results found. Please try a different query.")

        scraped = stage_scrape(urls)         # Stage 3

        if not scraped:
            raise NoResultsError("Could not retrieve any articles. Sites may be blocking scraping.")

        return stage_filter(scraped, query, skip_dedupe=skip_dedupe)  # Stage 4
        # Uncomment to enable LLM summarisation (Stage 5):
        # return stage_summarize(stage_filter(scraped, query, skip_dedupe=skip_dedupe), query)

    except (IrrelevantQueryError, NoResultsError):
        raise
    except Exception as e:
        logger.exception("An unexpected error occurred during agent execution")
        raise AgentError(str(e)) from e
    finally:
        scraper_instance.stop()


# ─── CLI Entry Point ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="3D Asset Smartscraper Agent")
    parser.add_argument("query", nargs="*", help="The search query for 3D assets")
    parser.add_argument("--skip-dedupe", "-s", action="store_true", help="Skip the deduplication stage")
    
    args = parser.parse_args()
    
    query = " ".join(args.query)
    if not query:
        print("\nEnter asset query (e.g., 'find me a rusty metal pipe texture seamless cc0'): ", end="", flush=True)
        query = sys.stdin.readline().strip()

    if not query:
        logger.error("No query provided. Exiting.")
        sys.exit(1)

    try:
        result = run_agent(query, skip_dedupe=args.skip_dedupe)
        logger.info(f"\n{'='*50}")
        logger.info(f"FINAL RESULTS ({len(result)} assets found):")
        logger.info('='*50)
        for i, article in enumerate(result, 1):
            url    = article.get('url', 'N/A')
            score  = article.get('visual_score', 0.0)
            used_v = article.get('used_visual', False)
            tag    = f"({score:.2f})" if score > 0 else ""
            logger.info(f"[{i:02d}] {'📷' if used_v else '📝'} {tag} {url}")
        logger.info('='*50)
    except IrrelevantQueryError as e:
        logger.error(f"Query rejected: {e}")
    except NoResultsError as e:
        logger.warning(f"No results: {e}")
    except AgentError as e:
        logger.error(f"Agent failed: {e}")
