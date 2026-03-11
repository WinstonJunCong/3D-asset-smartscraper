# ─── Configuration ────────────────────────────────────────────────────────────

MAX_SEARCH_QUERIES    = 20   # how many search queries the planner generates
MAX_RESULTS_PER_QUERY = 5    # URLs per search (asset sites are sparser than news)
MAX_HUBS              = 20    # Max number of domains to target for site: search
RESULTS_PER_HUB       = 5    # How many results to fetch per hub
PAYWALL_CHAR_THRESHOLD = 20
MIN_CONTENT_CHARS      = 20  # Asset pages often have VERY little text
SCRAPE_TIMEOUT_MS      = 30000  # 30 seconds

# Deduplication Threshold (Cosine Similarity)
DUPLICATE_THRESHOLD = 0.85

# Minimum Relevance Threshold (Cosine Similarity) to keep an asset
MIN_RELEVANCE_SCORE = 0.60   # Increased from 0.225 to reduce noise for text fallback
VISUAL_THRESHOLD    = 0.22   # Minimum CLIP score for image-based relevance

# Keywords that indicate a URL is likely noise (not a specific asset page)
NOISE_KEYWORDS = {
    'login', 'signin', 'signup', 'register', 'account', 'cart', 'checkout',
    'legal', 'privacy', 'terms', 'cookie', 'search', 'tag', 'feed',
    'rss', 'atom', 'forum', 'marketplace', 'shop', 'pricing', 'blog', 'blog-post',
    'docs', 'license', 'pricing', 'subscribe', 'newsletter', 'about-us',
    'contact', 'article', 'home', 'sitemap','support',
}

# Domains that are almost always search/generic noise but weren't blacklisted
NOISE_DOMAINS = {
    'search.creativecommons.org', 'stock.adobe.com', 'freepik.com',
    'vecteezy.com', 'shutterstock.com', 'istockphoto.com', 'stockfresh.com',
}

BLACKLIST_FILE           = "blacklist.json"
AUTO_BLACKLIST_THRESHOLD = 5  # failures before domain is auto-blacklisted

# Domains always blocked (social media / generic news)
_STATIC_BLACKLIST = {
    "twitter.com", "facebook.com", "linkedin.com",
    "instagram.com", "youtube.com", "reddit.com",
    "x.com", "tiktok.com", "pinterest.com", "pinterest.co.uk",
    "news.yahoo.com", "finance.yahoo.com", "msn.com",
    "cnn.com", "foxnews.com", "bbc.com", "nytimes.com",
}

# Domains NEVER to be auto-blacklisted (vital 3D hubs)
_STATIC_WHITELIST = {
    "sketchfab.com", "turbosquid.com", "polyhaven.com", "ambientcg.com",
    "cgtrader.com", "artstation.com", "blendswap.com", "free3d.com",
}
