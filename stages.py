import time
import logging
from urllib.parse import urlparse

import requests
from PIL import Image
from io import BytesIO
from sentence_transformers import util

from config import (
    MAX_SEARCH_QUERIES, MAX_RESULTS_PER_QUERY,
    MAX_HUBS, RESULTS_PER_HUB,
    PAYWALL_CHAR_THRESHOLD, DUPLICATE_THRESHOLD,
    MIN_RELEVANCE_SCORE, VISUAL_THRESHOLD,
)
from blacklist import BLACKLIST
from llm import call_llm, parse_json
from models import get_semantic_model
from scraper import validate_url, is_noise_url, scrape_article
from search import search_news

logger = logging.getLogger(__name__)

# ─── Pipeline Stages ──────────────────────────────────────────────────────────


def preflight_check(query: str) -> dict:
    """
    Stage 0: Fast LLM check — is the query relevant to 3D asset scavenging?
    Returns a dict with keys: is_relevant (bool), reason (str).
    Falls back to is_relevant=True if the check itself fails.
    """
    logger.info("Running pre-flight relevance check on prompt...")
    try:
        content = call_llm([
            {"role": "system", "content": (
                "You are a strict prompt validator for a 3D Asset Smartscraper.\n"
                "The user wants to find, scrape, and download 3D models, textures, "
                "PBR materials, or HDRI environments.\n"
                "Determine if the user's prompt is relevant to finding these assets.\n"
                "If relevant, return 'is_relevant': true.\n"
                "If they ask general questions, want 2D photos, programming help, or "
                "anything else, return 'is_relevant': false and provide a polite 'reason'.\n"
                'Respond with JSON only: {"is_relevant": true/false, "reason": "..."}'
            )},
            {"role": "user", "content": query},
        ])
        result = parse_json(content)
        if result and "is_relevant" in result:
            return result
    except Exception as e:
        logger.warning(f"Pre-flight check failed: {e}")

    # Default to true so we don't block valid requests when the LLM call fails
    return {"is_relevant": True, "reason": ""}


def stage_plan(query: str) -> list[str]:
    """
    Stage 1: LLM generates a set of search queries upfront.
    """
    print(f"\n--- [STAGE 1: PLANNING QUERIES] ---")
    logger.info(f"Planning search queries for: {query}")

    try:
        content = call_llm([{"role": "user", "content": (
            f"You are a search query planner for a 3D Asset Smartscraper agent.\n\n"
            f"User query: \"{query}\"\n"
            f"Target: find as many relevant 3D assets, materials, or textures online as possible.\n\n"
            f"Generate up to {MAX_SEARCH_QUERIES} diverse search queries to find these assets.\n"
            "Rules:\n"
            "- Use keywords like: \"free download\", \"CC0\", \"PBR\", \"texture\", \"seamless\", \"4k\", \"obj\", \"fbx\", \"blend\".\n"
            "- You may choose to mix broad web searches with targeted site searches (e.g. site:polyhaven.com, site:ambientcg.com, site:sketchfab.com, site:fab.com, site:quixel.com).\n"
            "- Do NOT generate repetitive queries. Explore different synonyms.\n"
            "- Order from most to least specific.\n"
            f"Respond with JSON only: {{\"queries\": [\"query1\", \"query2\", ...]}}"
        )}])

        result = parse_json(content)
        if result and "queries" in result:
            queries = result["queries"][:MAX_SEARCH_QUERIES]
            logger.info(f"[stage_1] Generated {len(queries)} queries.")
            return queries
    except Exception as e:
        logger.error(f"[stage_1] Error: {e}")

    return [query]


def stage_find_hubs(query: str) -> list[str]:
    """
    Step 2.1: Discover the best domains/hubs for the given query.
    """
    print("\n--- [STAGE 2.1: DISCOVERING HUBS] ---")
    logger.info(f"Finding relevant domains for: {query}")

    try:
        content = call_llm([
            {"role": "system", "content": (
                "You are an expert in 3D asset sourcing. Your task is to identify "
                "the best websites (hubs) that would likely host the assets requested.\n"
                "Return a list of domains only (e.g., polyhaven.com, sketchfab.com).\n"
                f"Identify up to {MAX_HUBS} domains.\n"
                'Respond with JSON only: {"hubs": ["domain1.com", "domain2.com", ...]}'
            )},
            {"role": "user", "content": f"Find hubs for: {query}"},
        ])
        result = parse_json(content)
        if result and "hubs" in result:
            hubs = [h.lower().strip() for h in result["hubs"] if h]
            
            # Basic validation and noise filtering
            valid_hubs = []
            for h in hubs:
                if BLACKLIST.is_blocked(h):
                    continue
                # Simple domain validaton (must have a dot)
                if '.' not in h:
                    continue
                valid_hubs.append(h)
                
            logger.info(f"[stage_find_hubs] Discovered {len(valid_hubs)} hubs.")
            return valid_hubs[:MAX_HUBS]
    except Exception as e:
        logger.error(f"[stage_find_hubs] Error: {e}")

    # Fallback to a few high-quality defaults if we fail
    return ["polyhaven.com", "ambientcg.com", "sketchfab.com", "cgtrader.com"]


def stage_targeted_search(hubs: list[str], keyword: str) -> list[str]:
    """
    Step 2.2: Targeted search. Runs ONE query per site: site:hub keyword.
    """
    print(f"\n--- [STAGE 2.2: TARGETED SEARCHING {len(hubs)} HUBS] ---")
    
    seen_urls = set()
    all_urls = []
    
    for hub in hubs:
        site_query = f"site:{hub} {keyword}"
        logger.info(f"Targeted search: {site_query}")
        
        # Results per hub is usually low (e.g. 5) as we only do one query
        results = search_news(site_query, max_results=RESULTS_PER_HUB)
        
        # Sleep slightly to avoid DDG rate limits
        time.sleep(1.0)
        
        for item in results:
            url = item.get('href', '')
            if url and url not in seen_urls and validate_url(url):
                # Extra check to ensure it's actually within the target hub
                if hub in urlparse(url).netloc.lower():
                    seen_urls.add(url)
                    all_urls.append(url)
                    
    logger.info(f"[stage_targeted_search] Collected {len(all_urls)} targeted URLs.")
    return all_urls


def stage_search(query: str) -> list[str]:
    """
    Stage 2: Run all searches and collect unique non-blacklisted URLs.
    """
    # 1. Planning: Generate diverse queries
    queries = stage_plan(query)

    print(f"\n--- [STAGE 2: SEARCHING FOR ASSETS] ---")
    logger.info(f"Searching with {len(queries)} queries...")

    seen_urls = set()
    all_urls = []

    for q in queries:
        logger.info(f"Running search: {q}")
        results = search_news(q, max_results=MAX_RESULTS_PER_QUERY)
        
        # Sleep to avoid DDGS rate limits
        time.sleep(2.0)

        for item in results:
            url = item.get('href', '')
            if url and url not in seen_urls and validate_url(url):
                # Basic domain blacklist check
                domain = urlparse(url).netloc.lower()
                if BLACKLIST.is_blocked(domain):
                    logger.info(f"  [SKIP-BLACKLISTED] {url[:70]}...")
                    continue
                    
                seen_urls.add(url)
                all_urls.append(url)

    logger.info(f"[stage_search] Total unique URLs collected from {len(queries)} queries: {len(all_urls)}")
    return all_urls


def stage_scrape(urls: list[str]) -> list[dict]:
    """Stage 3: Scrape all URLs sequentially using Playwright."""
    print("\n--- [STAGE 3: SCRAPING ARTICLES] ---")
    logger.info(f"Scraping {len(urls)} URLs sequentially...")

    successful = []
    for i, url in enumerate(urls, 1):
        logger.info(f"[{i}/{len(urls)}] Processing: {url[:60]}...")
        result = scrape_article(url)
        if result["content"]:
            char_count = len(result["content"])
            is_paywall = char_count < PAYWALL_CHAR_THRESHOLD
            logger.info(
                f"  [OK] {result['url'][:60]}... "
                f"({char_count} chars"
                f"{'- possible paywall' if is_paywall else ''})"
            )
            successful.append(result)
        else:
            logger.info(f"  [FAIL] {result['url'][:60]}... ({result['error']})")

    logger.info(f"[stage_3] Successfully scraped {len(successful)}/{len(urls)} articles")
    return successful


def deduplicate_articles(final_results: list, threshold: float) -> list:
    """
    Deduplication via cosine similarity between embeddings.
    final_results: list of tuples (score, article, embedding)
    """
    selected_articles   = []
    selected_embeddings = []

    for score, article, article_emb in final_results:
        is_duplicate = any(
            util.cos_sim(article_emb, sel_emb).item() >= threshold
            for sel_emb in selected_embeddings
        )
        if is_duplicate:
            logger.info(f"  [SKIP-DUPLICATE] {article['url'][:70]}...")
            continue
        selected_articles.append(article)
        selected_embeddings.append(article_emb)
    
    return selected_articles


def stage_filter(scraped: list[dict], query: str, skip_dedupe: bool = False) -> list[dict]:
    """
    Stage 4: Filter and rank scraped articles using CLIP visual + text fallback.
    Returns a deduplicated list sorted by relevance score (descending).
    """
    print("\n--- [STAGE 4: RANKING RELEVANCE] ---")
    logger.info(f"Filtering {len(scraped)} articles with multimodal search (CLIP) (skip_dedupe={skip_dedupe})...")

    if not scraped:
        return []

    model = get_semantic_model()
    if model is None:
        logger.error("Skipping semantic filter — no model could be loaded.")
        return scraped

    query_embedding = model.encode(query, convert_to_tensor=True)
    final_results   = []

    for article in scraped:
        url = article.get("url", "")

        # Heuristic noise filter
        if is_noise_url(url):
            logger.info(f"  [SKIP-NOISE] {url[:70]}...")
            continue

        img_url      = article.get("preview_image_url")
        content      = article.get("content", "")
        img_embedding = None
        final_score   = 0.0
        used_visual   = False
        keep_article  = False

        # Primary: visual scoring (CLIP image vs. query)
        if img_url:
            try:
                response = requests.get(img_url, timeout=5)
                if response.status_code == 200:
                    img = Image.open(BytesIO(response.content)).convert("RGB")
                    img.thumbnail((300, 300))
                    img_embedding = model.encode(img, convert_to_tensor=True)
                    visual_score  = util.cos_sim(query_embedding, img_embedding).item()
                    logger.info(f"  [VISUAL-SCORE] {visual_score:.4f} | {url[:70]}...")

                    if visual_score >= VISUAL_THRESHOLD:
                        final_score  = visual_score
                        used_visual  = True
                        keep_article = True
                else:
                    logger.warning(f"  [IMG-FAIL] HTTP {response.status_code} for {img_url}")
            except Exception as e:
                logger.warning(f"  [IMG-FAIL] Could not process image {img_url}: {e}")

        # Fallback: text scoring
        if not keep_article:
            text_snippet  = content[:500] if content else urlparse(url).netloc
            text_embedding = model.encode(text_snippet, convert_to_tensor=True)
            text_score     = util.cos_sim(query_embedding, text_embedding).item()

            if text_score >= MIN_RELEVANCE_SCORE:
                logger.info(f"  [TEXT-FALLBACK-PASS] {text_score:.4f} | {url[:70]}...")
                final_score   = text_score
                img_embedding = text_embedding  # reuse for deduplication
                keep_article  = True
            else:
                logger.info(
                    f"  [SKIP-LOW-SCORE] {url[:70]}... "
                    f"(V={final_score:.2f} T={text_score:.2f})"
                )

        if keep_article:
            article['visual_score'] = final_score
            article['used_visual']  = used_visual
            final_results.append((final_score, article, img_embedding))

    if not final_results:
        return []

    # Sort by score descending
    final_results.sort(key=lambda x: x[0], reverse=True)

    # Deduplication
    if not skip_dedupe:
        selected_articles = deduplicate_articles(final_results, DUPLICATE_THRESHOLD)
    else:
        logger.info("  [DEDUPLICATION-OFF] SKIPPED via CLI flag. Skipping deduplication stage.")
        selected_articles = [item[1] for item in final_results]

    # Flag potential paywalls
    for article in selected_articles:
        if len(article.get("content", "")) < PAYWALL_CHAR_THRESHOLD:
            article["content"] = (
                article.get("content", "") +
                "\n[WARNING: possible paywall — content may be incomplete]"
            )

    logger.info(
        f"[stage_4] {len(selected_articles)} unique relevant articles selected "
        f"(from {len(scraped)} scraped, duplicates removed)"
    )
    return selected_articles


def stage_summarize(articles: list[dict], query: str) -> str:
    """Stage 5: LLM summarizes the filtered articles into a curated Markdown list."""
    print("\n--- [STAGE 5: GENERATING SUMMARY] ---")
    logger.info(f"Summarizing {len(articles)} articles...")

    if not articles:
        return "No relevant assets could be found for your query."

    articles_text = "\n\n".join(
        f"--- ASSET FILE {i+1} ---\nURL: {a['url']}\nCONTENT:\n{a['content'][:2500]}"
        for i, a in enumerate(articles)
    )

    try:
        content = call_llm([{"role": "user", "content": (
            f'You are an expert 3D Asset Curator. The user requested: "{query}"\n\n'
            f"I have provided the scraped content of {len(articles)} highly-relevant "
            f"webpages that likely contain these assets.\n\n"
            f"{articles_text}\n\n"
            "Your task:\n"
            "1. Read EVERY provided article and list ALL assets relevant to the user's prompt.\n"
            "   **DO NOT filter them down** — if 10 articles each have a matching asset, list all 10.\n"
            "   **HOWEVER**: If the user asks for a complex combination and you can't find an exact "
            "match, you MAY extract separate component assets. Clearly label them as component pieces.\n"
            "2. Identify the **License Type** for each asset (e.g., CC0, CC-BY, Royalty-Free, Paid, Unknown).\n"
            "3. Output a curated Markdown list categorising assets by licence type.\n"
            "4. For each asset, provide a brief description and the exact SOURCE URL. "
            "DO NOT invent URLs.\n\n"
            "Format Example:\n"
            "### 🟢 CC0 / Free Commercial Use\n"
            "* **[Exact Asset Name]** - Brief description. [Source Link](URL)\n\n"
            "If NO truly relevant assets exist in the text, reply: 'No relevant assets were found.'\n\n"
            "Do NOT include JSON wrappers. Output raw Markdown text."
        )}])

        result = parse_json(content)
        if result and "final_answer" in result:
            return result["final_answer"]
        return content  # raw Markdown fallback
    except Exception as e:
        logger.error(f"[stage_5] Error: {e}")

    return "Agent could not generate a summary."
