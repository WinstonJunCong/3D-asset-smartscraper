# 3D Asset Smartscraper

An intelligent web scraping agent that autonomously discovers, filters, and curates 3D assets, textures, materials, and HDRI environments across the internet. Powered by LLM-driven query planning and semantic similarity filtering.

## Overview

The 3D Asset Smartscraper is a multi-stage pipeline designed to help 3D artists, game developers, and creative professionals find quality 3D assets. Instead of manually searching dozens of websites, this agent:

1. **Validates** your request to ensure it's 3D-asset relevant
2. **Plans** diverse search queries using an LLM
3. **Searches** the web using DuckDuckGo
4. **Scrapes** content from discovered pages
5. **Filters** results by relevance using semantic embeddings (CLIP)
6. **Deduplicates** similar asset pages
7. **Summarizes** findings with actionable links

## Features

- **LLM-Powered Planning**: Uses local LLM (Ollama) to generate smart, diverse search queries
- **Multi-Stage Pipeline**: Robust error handling and validation at each stage
- **Semantic Filtering**: CLIP embeddings for image-based relevance, with fallback text similarity
- **Web Scraping**: Extracts content from both static and JavaScript-heavy pages using Playwright
- **Smart Blacklisting**: Auto-blacklists noisy or broken domains; protects key 3D asset hubs
- **Comprehensive Logging**: Tracks every step of the discovery process

## Installation

### Prerequisites

- Python 3.10+
- [Ollama](https://ollama.ai) with a suitable model (e.g., `qwen3:8b`) running locally
- 2GB+ free disk space (for downloaded ML models)

### Setup

```bash
# Clone or download this repository
cd 3D_assetfinder

# Create a virtual environment
python -m venv .venv
.venv\Scripts\activate  # On Windows
# source .venv/bin/activate  # On macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Ensure Ollama is running
# ollama serve  # In a separate terminal
```

## Dependencies

- **ddgs**: DuckDuckGo web search API
- **newspaper3k**: Article extraction and text parsing
- **sentence-transformers**: CLIP and semantic embeddings
- **torch**: PyTorch for GPU acceleration (optional)
- **ollama**: Local LLM inference
- **playwright**: Headless browser automation
- **playwright-stealth**: Anti-detection measures for web scraping

## Configuration

Edit [config.py](config.py) to customize pipeline behavior:

```python
MAX_SEARCH_QUERIES    = 20    # LLM-generated search queries
MAX_RESULTS_PER_QUERY = 5     # URLs per search
MAX_HUBS              = 20    # Max target domains
RESULTS_PER_HUB       = 5     # Results per domain
DUPLICATE_THRESHOLD   = 0.85  # Cosine similarity for dedup
MIN_RELEVANCE_SCORE   = 0.60  # Minimum relevance to keep asset
VISUAL_THRESHOLD      = 0.22  # CLIP score minimum
```

**Whitelisted 3D Hubs** (protected from auto-blacklisting):
- sketchfab.com
- turbosquid.com
- polyhaven.com
- ambientcg.com
- cgtrader.com
- artstation.com
- blendswap.com
- free3d.com

## Usage

### Python API

```python
from main import run_agent

# Find 3D rock/stone textures
results = run_agent("free 4k seamless rock stone textures PBR")

# Explore results
for asset in results:
    print(f"Title: {asset['title']}")
    print(f"URL: {asset['url']}")
    print(f"Summary: {asset['summary']}\n")
```

### Command Line Interface

Run the agent directly from the terminal:

```bash
# Simple query
python main.py "free seamless concrete texture 4k"

# Multi-word query (automatically joined)
python main.py free hdri environments sunset desert

# Skip deduplication for broader results
python main.py "pbr materials" --skip-dedupe
python main.py "pbr materials" -s  # Short form

# Interactive mode (no arguments)
python main.py
# Prompts: "Enter asset query (e.g., 'find me a rusty metal pipe texture seamless cc0'): "
```

**Output Format:**
Results are logged to console and `agent.log` with the format:
```
[01] 📷 (0.85) https://example.com/asset1  # Image-based relevance score
[02] 📝 (0.72) https://example.com/asset2  # Text-based relevance score
[03] 📷 (0.91) https://example.com/asset3
```

- 📷 = Image-based relevance (CLIP model)
- 📝 = Text-based relevance (semantic embeddings)
- Score = Cosine similarity (0.0–1.0, higher is more relevant)

### Pipeline Stages

**Stage 0: Pre-flight Check**
- Validates query is relevant to 3D assets using LLM

**Stage 1: Query Planning**
- Generates up to 20 diverse search queries
- Includes site-specific searches (e.g., `site:polyhaven.com`)
- Prioritizes free/CC0 assets

**Stage 2: Web Search**
- Executes search queries via DuckDuckGo
- Filters out known noisy domains and URLs
- Respects blacklist (persistent across runs)

**Stage 3: Scraping**
- Extracts content from each URL
- Handles JavaScript-heavy pages with Playwright
- Detects and skips paywalled content

**Stage 4: Filtering**
- Computes semantic similarity using CLIP embeddings
- Falls back to text-based embeddings if images unavailable
- Keeps only results above relevance threshold

**Stage 5: Deduplication**
- Removes near-duplicate pages using cosine similarity
- Threshold configurable in config.py

**Stage 6: Summarization**
- Returns clean, structured list of assets with titles, URLs, and summaries

## Error Handling

The agent raises three custom exceptions:

- **`IrrelevantQueryError`**: Query is unrelated to 3D assets
- **`NoResultsError`**: Pipeline ran but produced no usable results
- **`AgentError`**: Unexpected runtime failure (check logs)

```python
from main import run_agent
from exceptions import IrrelevantQueryError, NoResultsError

try:
    results = run_agent("free 3D models")
except IrrelevantQueryError:
    print("Query is not about 3D assets")
except NoResultsError:
    print("No assets found")
```

## Logging

All activity is logged to `agent.log` and console output:

```
2025-03-11 10:23:45,123 - INFO - Starting agent for query: free 3D models
2025-03-11 10:23:46,234 - INFO - Running pre-flight relevance check...
2025-03-11 10:23:47,345 - INFO - Planning search queries...
...
```

## File Structure

```
├── main.py           # Entry point, orchestrates pipeline
├── stages.py         # Six pipeline stages
├── search.py         # DuckDuckGo search wrapper
├── scraper.py        # Web scraping logic
├── models.py         # CLIP/embedding model loader
├── llm.py            # Ollama chat interface
├── config.py         # Configurable parameters
├── blacklist.py      # Domain blacklist management
├── exceptions.py     # Custom exceptions
├── requirements.txt  # Python dependencies
└── README.md         # This file
```

## Performance Tips

1. **GPU Acceleration**: Install CUDA-enabled PyTorch for faster embeddings
   ```bash
   pip install torch --index-url https://download.pytorch.org/whl/cu118
   ```

2. **Adjust Thresholds**: Lower `MIN_RELEVANCE_SCORE` for broader results, higher for precision

3. **Reduce Search Scope**: Lower `MAX_SEARCH_QUERIES` to run faster (default 20)

4. **Larger LLM**: Use a bigger model like `qwen3:14b` for better query planning

## Troubleshooting

**"Module not found" errors**
```bash
pip install -r requirements.txt
pip install playwright
playwright install
```

**Ollama connection failed**
- Ensure Ollama is running: `ollama serve`
- Check model availability: `ollama list`
- Default model is `qwen3:8b`

**Slow scraping**
- Increase `SCRAPE_TIMEOUT_MS` if pages take time to load
- Reduce `MAX_RESULTS_PER_QUERY` to scrape fewer URLs

**Too much noise in results**
- Raise `MIN_RELEVANCE_SCORE` (0.60 → 0.70+)
- Lower `MAX_SEARCH_QUERIES` to avoid low-quality sources

## Future Enhancements

- Support for multi-modal (audio/video) assets
- Persistent result caching
- Advanced URL deduplication (finding same asset on different sites)
- Integration with cloud LLM providers (OpenAI, Anthropic)
- Automated asset metadata extraction (format, resolution, licensing)

## License

This project is licensed under the [MIT License](LICENSE) - see LICENSE file for details.

You are free to use, modify, and distribute this software, provided you include the original copyright notice and license.

## Notes

- All searches are performed using DuckDuckGo (privacy-respecting)
- Respects `robots.txt` and standard web scraping etiquette
- Always review asset licenses before use (CC0, CC-BY, commercial, etc.)
- The blacklist is automatically maintained and persisted across runs
