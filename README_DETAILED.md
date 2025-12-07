# Multi-Agent Website Cloner - Detailed Documentation

This document provides in-depth technical documentation for the multi-agent website cloning system.

For quick start instructions, see [README.md](README.md).

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Agent Deep Dive](#agent-deep-dive)
3. [Asset Processing Pipeline](#asset-processing-pipeline)
4. [Step-by-Step Setup Guide](#step-by-step-setup-guide)
5. [Configuration Reference](#configuration-reference)
6. [Extending the System](#extending-the-system)
7. [Troubleshooting Guide](#troubleshooting-guide)

---

## Architecture Overview

### System Architecture

```mermaid
graph TB
    subgraph "User Interface"
        CLI[CLI Entry Point<br/>main.py]
        ENV[.env Configuration]
    end

    subgraph "Orchestration Layer"
        LG[LangGraph Workflow<br/>cloning_workflow.py]
        STATE[Workflow State]
    end

    subgraph "Agent Layer"
        SA[Scraper Agent<br/>browser-use]
        EA[Evaluator Agent<br/>Pydantic AI]
        OA[Optimizer Agent<br/>Pydantic AI]
    end

    subgraph "Asset Layer"
        DL[Asset Downloader]
        RW[URL Rewriter]
        OUT[Output Manager]
    end

    subgraph "External Services"
        LLM[LLM Provider<br/>OpenAI/Anthropic/Groq]
        BROWSER[Chromium Browser<br/>Playwright]
        WEB[Target Website]
    end

    CLI --> LG
    ENV --> CLI
    LG --> STATE
    STATE --> SA
    STATE --> EA
    STATE --> OA
    SA --> BROWSER
    BROWSER --> WEB
    SA --> DL
    DL --> RW
    RW --> OUT
    EA --> LLM
    OA --> LLM
```

### LangGraph Workflow State Machine

```mermaid
stateDiagram-v2
    [*] --> Scraper: Start with URL

    Scraper --> Evaluator: HTML extracted

    Evaluator --> Router: Quality scored

    Router --> Complete: score >= threshold
    Router --> Optimizer: score < threshold AND iterations < max
    Router --> Complete: iterations >= max

    Optimizer --> Scraper: Improved strategy

    Complete --> AssetProcessor: Download assets
    AssetProcessor --> SaveOutput: Rewrite URLs
    SaveOutput --> [*]: Done

    note right of Router
        Default threshold: 90%
        Max iterations: 5
    end note
```

### Agent Interaction Sequence

```mermaid
sequenceDiagram
    participant User
    participant CLI
    participant Workflow
    participant Scraper
    participant Browser
    participant Evaluator
    participant Optimizer
    participant LLM

    User->>CLI: make run URL=example.com
    CLI->>Workflow: Start cloning workflow

    loop Until quality >= threshold
        Workflow->>Scraper: Scrape URL
        Scraper->>Browser: Navigate & extract
        Browser-->>Scraper: HTML + Assets
        Scraper-->>Workflow: Content extracted

        Workflow->>Evaluator: Evaluate quality
        Evaluator->>LLM: Analyze content
        LLM-->>Evaluator: Quality assessment
        Evaluator-->>Workflow: Score + issues

        alt Score < threshold
            Workflow->>Optimizer: Generate improvements
            Optimizer->>LLM: Create strategy
            LLM-->>Optimizer: Optimization plan
            Optimizer-->>Workflow: Updated approach
        end
    end

    Workflow-->>CLI: Final result
    CLI-->>User: Display summary
```

### Component Class Diagram

```mermaid
classDiagram
    class BaseAgent {
        <<abstract>>
        +name: str
        +llm: BaseChatModel
        +process(task, context) dict
    }

    class ScraperAgent {
        +browser: BrowserSession
        +scrape(url) ScrapeResult
        -_setup_browser()
        -_extract_html()
        -_extract_assets()
    }

    class EvaluatorAgent {
        +evaluate(content, url) EvaluationResult
        -_score_structure()
        -_score_completeness()
        -_score_styling()
    }

    class OptimizerAgent {
        +optimize(evaluation, iteration) OptimizationStrategy
        -_analyze_issues()
        -_generate_improvements()
    }

    class URLRewriter {
        +rewrite_html(html, mapping, base_url) str
        +rewrite_css(css, mapping, base_url) str
        -_find_replacement(url, mapping)
        -_get_www_variants(url)
    }

    class AssetDownloader {
        +download_all(urls, output_dir) DownloadResult
        -_download_css()
        -_download_js()
        -_download_images()
    }

    class OutputManager {
        +save_all(html, assets) str
        +save_html(html, mapping)
        +save_manifest()
    }

    BaseAgent <|-- ScraperAgent
    BaseAgent <|-- EvaluatorAgent
    BaseAgent <|-- OptimizerAgent

    ScraperAgent --> AssetDownloader
    AssetDownloader --> URLRewriter
    URLRewriter --> OutputManager
```

---

## Agent Deep Dive

### Scraper Agent

The Scraper Agent uses **browser-use** to control a real Chromium browser:

```mermaid
flowchart LR
    subgraph "Scraper Agent"
        A[Navigate to URL] --> B[Wait for Load]
        B --> C[Scroll Page]
        C --> D[Wait Again]
        D --> E[Extract HTML]
        E --> F[Extract Assets]
    end
```

**Key responsibilities:**
- Opens browser with Playwright
- Navigates to target URL
- Scrolls to trigger lazy-loaded content
- Extracts complete DOM HTML
- Identifies all CSS, JS, image, and font URLs

**Custom Actions:**
```python
# The scraper uses these browser-use actions:
- wait_for_load: Wait for page to fully render
- scroll: Scroll down to trigger lazy content
- get_full_html: Extract complete HTML
- extract_all_assets: Get all asset URLs
```

### Evaluator Agent

The Evaluator Agent scores content quality across multiple dimensions:

```mermaid
pie title Quality Score Components
    "Structure (HTML validity)" : 25
    "Content Completeness" : 30
    "Styling Integrity" : 25
    "Asset Coverage" : 20
```

**Scoring criteria:**
- **Structure**: Valid HTML, proper nesting, semantic elements
- **Completeness**: All visible content captured, no truncation
- **Styling**: CSS references intact, inline styles preserved
- **Assets**: Images, fonts, and scripts identified

### Optimizer Agent

When quality falls below threshold, the Optimizer creates improvement strategies:

```mermaid
flowchart TD
    A[Receive Evaluation] --> B{Identify Issues}
    B --> C[Missing Content]
    B --> D[Broken Styles]
    B --> E[Asset Errors]

    C --> F[Adjust scroll depth]
    D --> G[Wait longer for CSS]
    E --> H[Retry asset extraction]

    F --> I[Generate New Strategy]
    G --> I
    H --> I
    I --> J[Return to Scraper]
```

---

## Asset Processing Pipeline

### URL Rewriting Flow

```mermaid
flowchart LR
    subgraph "Original HTML"
        A["href='/_next/static/css/style.css'"]
    end

    subgraph "URL Rewriter"
        B[Normalize URL]
        C[Check www variants]
        D[Find in mapping]
        E[Replace path]
    end

    subgraph "Rewritten HTML"
        F["href='css/style.abc123.css'"]
    end

    A --> B --> C --> D --> E --> F
```

**The URL Rewriter handles:**
1. Relative paths (`/_next/static/...`)
2. Absolute URLs (`https://example.com/...`)
3. Protocol-relative URLs (`//cdn.example.com/...`)
4. **www/non-www variations** (e.g., `giveago.co` vs `www.giveago.co`)

### Asset Download Process

```mermaid
sequenceDiagram
    participant HTML
    participant Downloader
    participant FileSystem

    HTML->>Downloader: List of asset URLs

    par Download in parallel
        Downloader->>FileSystem: Download CSS files
        Downloader->>FileSystem: Download JS files
        Downloader->>FileSystem: Download images
        Downloader->>FileSystem: Download fonts
    end

    Downloader->>Downloader: Generate URL mapping
    Downloader-->>HTML: URL mapping for rewriter
```

### Output Directory Structure

```
output/example.com/
├── index.html           # Rewritten HTML
├── css/
│   ├── style.abc123.css    # Hashed filenames prevent conflicts
│   └── vendor.def456.css
├── js/
│   ├── app.ghi789.js
│   └── vendor.jkl012.js
├── images/
│   ├── logo.mno345.png
│   └── hero.pqr678.jpg
├── fonts/
│   └── roboto.stu901.woff2
└── manifest.json        # Clone metadata
```

---

## Step-by-Step Setup Guide

### Prerequisites

| Requirement | Minimum Version | Check Command |
|-------------|-----------------|---------------|
| Python | 3.11+ | `python3 --version` |
| Git | Any | `git --version` |

### Step 1: Clone Repository

```bash
git clone <repo-url>
cd website-cloner
```

### Step 2: Run Setup

```bash
make setup
```

This command:
1. Installs `uv` if missing (fast Python package manager)
2. Creates `.venv/` virtual environment
3. Installs all dependencies from `requirements.txt`
4. Downloads Chromium browser via Playwright
5. Creates `.env` from `.env.example`

### Step 3: Configure API Keys

Edit `.env` and add your API key:

```bash
# For OpenAI
OPENAI_API_KEY=sk-your-key-here

# For Anthropic
ANTHROPIC_API_KEY=sk-ant-your-key-here

# For Groq (Free!)
GROQ_API_KEY=gsk_your-key-here
DEFAULT_PROVIDER=groq
DEFAULT_MODEL=llama-3.3-70b-versatile

# For Ollama (Local, Free!)
DEFAULT_PROVIDER=ollama
DEFAULT_MODEL=llama3.2
```

### Step 4: Test Installation

```bash
make run URL=https://example.com
```

---

## Configuration Reference

### Environment Variables

| Variable | Description | Default | Options |
|----------|-------------|---------|---------|
| `OPENAI_API_KEY` | OpenAI API key | - | `sk-...` |
| `ANTHROPIC_API_KEY` | Anthropic API key | - | `sk-ant-...` |
| `GROQ_API_KEY` | Groq API key | - | `gsk_...` |
| `MOONSHOT_API_KEY` | Kimi/Moonshot API key | - | `sk-...` |
| `DEFAULT_PROVIDER` | LLM provider | `openai` | `openai`, `anthropic`, `groq`, `ollama`, `kimi` |
| `DEFAULT_MODEL` | Model name | `gpt-4o` | Provider-specific |
| `BROWSER_HEADLESS` | Hide browser window | `false` | `true`, `false` |
| `MIN_QUALITY_SCORE` | Quality threshold | `0.9` | `0.0` - `1.0` |
| `MAX_ITERATIONS` | Max optimization loops | `5` | `1` - `10` |

### Model Recommendations

| Use Case | Provider | Model | Cost |
|----------|----------|-------|------|
| Best quality | Anthropic | `claude-sonnet-4-0` | $$$ |
| Good balance | OpenAI | `gpt-4o` | $$ |
| Fast & cheap | OpenAI | `gpt-4o-mini` | $ |
| Free cloud | Groq | `llama-3.3-70b-versatile` | Free |
| Free local | Ollama | `llama3.2` | Free |
| Long context | Kimi | `moonshot-v1-128k` | $ |

### CLI Options

```bash
uv run python -m src.main \
    --url https://example.com \    # Required: Target URL
    --output-dir ./output \        # Where to save files
    --serve \                      # Start local server after
    --port 3000 \                  # Server port
    --quality 0.95 \               # Quality threshold
    --debug \                      # Verbose logging
    --no-browser                   # Headless mode
```

---

## Extending the System

### Adding a Custom Tool

Create a new file in `src/tools/`:

```python
# src/tools/my_tools.py
from src.tools.registry import ToolRegistry

@ToolRegistry.register("extract_metadata", category="extraction")
def extract_metadata(html: str) -> dict:
    """Extract meta tags from HTML."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, 'lxml')

    metadata = {}
    for meta in soup.find_all('meta'):
        name = meta.get('name') or meta.get('property')
        content = meta.get('content')
        if name and content:
            metadata[name] = content

    return metadata
```

### Creating a New Agent

Extend the base agent:

```python
# src/agents/my_agent.py
from src.agents.base import BaseAgent

class ContentAnalyzerAgent(BaseAgent):
    """Analyzes content for specific patterns."""

    def __init__(self, llm):
        super().__init__(name="content_analyzer", llm=llm)

    async def analyze(self, html: str, patterns: list) -> dict:
        """Find patterns in HTML content."""
        prompt = f"""
        Analyze this HTML for the following patterns:
        {patterns}

        HTML:
        {html[:5000]}
        """

        response = await self.llm.ainvoke(prompt)
        return {"patterns_found": response.content}
```

### Modifying the Workflow

Edit `src/graphs/cloning_workflow.py` to add new nodes:

```python
# Add a new node to the workflow
from langgraph.graph import StateGraph

def my_custom_node(state: WorkflowState) -> WorkflowState:
    """Custom processing step."""
    # Your logic here
    state.custom_data = process(state.html_content)
    return state

# In build_workflow():
workflow.add_node("custom_step", my_custom_node)
workflow.add_edge("evaluator", "custom_step")
workflow.add_edge("custom_step", "router")
```

---

## Troubleshooting Guide

### Common Errors

#### "Python 3.11+ is required"

```bash
# macOS
brew install python@3.11

# Ubuntu
sudo apt update && sudo apt install python3.11

# Verify
python3.11 --version
```

#### "No API key found"

1. Check `.env` file exists in project root
2. Ensure no extra spaces: `OPENAI_API_KEY=sk-xxx` (not `OPENAI_API_KEY = sk-xxx`)
3. Verify key at provider's dashboard

#### "Playwright browser not found"

```bash
uv run playwright install chromium
```

#### "ModuleNotFoundError"

```bash
make clean
make setup
```

#### "Rate limit exceeded"

- Wait a few minutes
- Switch to different provider
- Use a smaller model

#### SSL Certificate Errors (macOS)

```bash
# Run the SSL fix
make setup-ssl

# Or manually
uv run python -c "from src.utils.ssl_fix import setup_ssl_certificates; setup_ssl_certificates()"
```

### Debug Mode

Run with debug flag for verbose output:

```bash
uv run python -m src.main --url https://example.com --debug
```

This shows:
- Browser navigation steps
- LLM prompts and responses
- Asset download progress
- URL rewriting details

### Styles Broken on Localhost

**Cause**: Assets weren't downloaded or URL paths weren't rewritten.

**Solution**: Clone with `OUTPUT_DIR` to download assets:

```bash
make run URL=https://example.com OUTPUT_DIR=./output
```

**Check the manifest** to verify assets were downloaded:
```bash
cat output/example.com/manifest.json
```

### Changes Not Showing

**Cause**: Browser caching.

**Solutions**:
1. Hard refresh: `Cmd+Shift+R` (Mac) or `Ctrl+Shift+R` (Windows)
2. Open in incognito mode
3. Clear browser cache

### www vs non-www URL Mismatch

The system automatically handles `www.example.com` vs `example.com` variations. If you still see issues:

1. Check which URL the site redirects to
2. Use the canonical URL in your command
3. The URL rewriter tries both variants when matching

---

## Library Versions

| Library | Version | Purpose |
|---------|---------|---------|
| browser-use | 0.10.1 | AI-powered browser automation |
| langgraph | 1.0.4 | Multi-agent workflow orchestration |
| pydantic-ai | 1.27.0 | Structured AI outputs |
| playwright | 1.40+ | Browser control |
| beautifulsoup4 | 4.12+ | HTML parsing |
| aiohttp | 3.9+ | Async HTTP requests |

---

## Further Reading

- [browser-use Documentation](https://docs.browser-use.com/)
- [LangGraph Documentation](https://langchain-ai.github.io/langgraph/)
- [Pydantic AI Documentation](https://ai.pydantic.dev/)
- [Playwright Documentation](https://playwright.dev/python/)
