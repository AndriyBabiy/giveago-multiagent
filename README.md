# Multi-Agent Website Cloner

Clone websites locally with AI-powered scraping, quality evaluation, and automatic optimization.

> **[Detailed Documentation](README_DETAILED.md)** - Architecture diagrams, deep dives, and advanced configuration.

## Tech Stack

| Technology | Purpose |
|------------|---------|
| **[browser-use](https://github.com/browser-use/browser-use)** | AI-powered browser automation for navigating and extracting content |
| **[LangGraph](https://langchain-ai.github.io/langgraph/)** | Multi-agent workflow orchestration with state management |
| **[Pydantic AI](https://ai.pydantic.dev/)** | Structured, validated AI outputs |
| **[Playwright](https://playwright.dev/)** | Headless Chromium browser for rendering JavaScript |
| **[uv](https://github.com/astral-sh/uv)** | Fast Python package management |

## How It Works

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Scraper   │────▶│  Evaluator  │────▶│  Optimizer  │
│   Agent     │     │   Agent     │     │   Agent     │
└─────────────┘     └─────────────┘     └──────┬──────┘
       ▲                                       │
       └───────────────────────────────────────┘
                    (if quality < 90%)
```

1. **Scraper Agent**: Opens browser, navigates to URL, extracts HTML and assets
2. **Evaluator Agent**: Scores content quality (structure, completeness, styling)
3. **Optimizer Agent**: Suggests improvements if quality is below threshold
4. Loop continues until quality >= 90% or max iterations reached

## Quick Start

```bash
# Setup (installs dependencies + Chromium browser)
make setup

# Add your API key
echo "OPENAI_API_KEY=sk-your-key" >> .env

# Clone a website
make run URL=https://example.com OUTPUT_DIR=./output
```

## Requirements

- Python 3.11+
- API key from: OpenAI, Anthropic, Groq (free), or Ollama (local)

## Commands

| Command | Description |
|---------|-------------|
| `make setup` | Install dependencies and browser |
| `make run URL=<url>` | Scrape only (no download) |
| `make run URL=<url> OUTPUT_DIR=./output` | Clone with all assets |
| `make run URL=<url> SERVE=true` | Clone and start local server |
| `make test` | Run tests |

## Serving Cloned Sites

After cloning, serve locally:

```bash
# Option 1: Use the serve script
./serve.sh example.com 3000

# Option 2: Manual
cd output/example.com && python3 -m http.server 3000
```

Then open http://localhost:3000

## Output Structure

```
output/example.com/
├── index.html      # HTML with rewritten local URLs
├── css/            # Downloaded stylesheets
├── js/             # Downloaded scripts
├── images/         # Downloaded images
├── fonts/          # Downloaded fonts
└── manifest.json   # Clone metadata
```

## Configuration

Edit `.env` to configure:

```bash
# LLM Provider (pick one)
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
GROQ_API_KEY=gsk_...          # Free!

# Settings
DEFAULT_PROVIDER=openai       # openai, anthropic, groq, ollama
DEFAULT_MODEL=gpt-4o
MIN_QUALITY_SCORE=0.9
BROWSER_HEADLESS=false
```

## Key Features

- **Smart URL Rewriting**: Automatically rewrites asset URLs to local paths, handles www/non-www variations
- **Tracking Removal**: Strips analytics, Webflow scripts, and tracking code that could override edits
- **Quality Loop**: Iteratively improves scraping until quality threshold is met
- **Asset Download**: Downloads CSS, JS, images, and fonts for fully offline clones
- **Local Server**: Built-in option to serve cloned sites immediately

## Project Structure

```
src/
├── main.py                 # CLI entry point
├── config.py               # Settings and LLM configuration
├── agents/
│   ├── scraper.py          # Browser automation
│   ├── evaluator.py        # Quality scoring
│   └── optimizer.py        # Improvement suggestions
├── assets/
│   ├── downloader.py       # Asset fetching
│   ├── rewriter.py         # URL path rewriting
│   └── output.py           # File organization
├── graphs/
│   └── cloning_workflow.py # LangGraph state machine
└── utils/
    └── sanitizer.py        # Tracking script removal
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Python 3.11+ required" | Install Python 3.11: `brew install python@3.11` |
| "No API key found" | Check `.env` file has correct key format |
| "Browser not found" | Run `uv run playwright install chromium` |
| Styles broken on localhost | Re-clone with `OUTPUT_DIR` to download assets |
| Changes not showing | Clear browser cache or use incognito mode |

## License

MIT
