# Multi-Agent Website Cloning System - Performance Analysis Report

**Date**: December 7, 2025
**Target URL**: https://useorigin.com
**Execution Time**: ~15 minutes
**Final Quality Score**: 0.00% (FAILED)

---

## Executive Summary

The multi-agent website cloning workflow **failed critically** with a 0.00% quality score. The intended evaluator-optimizer feedback loop never executed due to cascading failures. The multi-agent architecture provided **negative value** in this run - sequential failures compounded rather than agents compensating for each other.

### Key Metrics

| Metric | Value | Status |
|--------|-------|--------|
| Quality Score | 0.00% | CRITICAL |
| Target Threshold | 90.00% | - |
| Iterations Completed | 0 | FAILED |
| Steps Taken | 20 | EXCESSIVE |
| HTML Captured | 3,847,495 bytes | SUCCESS |
| Assets Downloaded | 0 / 3 | FAILED |
| Estimated Cost | $0.0000 | BUG (not tracked) |
| LLM Timeouts | 4 | HIGH |
| Context Length Errors | 4 | CRITICAL |

---

## Detailed Failure Analysis

### Critical Failure #1: SSL Certificate Verification Errors

**Symptom**:
```
SSLCertVerificationError: (1, '[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed:
unable to get local issuer certificate (_ssl.c:1002)')
```

**Affected Components**:
- All asset downloads (CSS, JS, images) - 100% failure rate
- Browser extension downloads (uBlock Origin, ClearURLs, etc.)

**Root Cause**:
macOS Python installation lacks properly configured SSL certificates. The `certifi` package certificates are not being used by `aiohttp`.

**Impact**: CRITICAL
- No CSS downloaded → cloned site has no styling
- No images downloaded → broken image placeholders
- No URL rewriting occurred → HTML still references remote CDNs

**Solution**:
```python
# In downloader.py, use certifi certificates
import ssl
import certifi

ssl_context = ssl.create_default_context(cafile=certifi.where())
async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=ssl_context)) as session:
    ...
```

---

### Critical Failure #2: Context Length Exceeded (274,772 > 272,000)

**Symptom**:
```
Error code: 400 - {'error': {'message': 'Input tokens exceed the configured limit of 272000 tokens.
Your messages resulted in 274772 tokens.'}}
```

**Sequence of Events**:
1. Step 3: Agent extracts full HTML (~3.8MB = ~960,000 tokens)
2. Steps 4-15: Each step adds HTML to conversation history
3. Step 16: Context explodes past 272,000 token limit
4. Steps 16-19: All fail with context_length_exceeded

**Root Cause**:
- `ActionResult.extracted_content` stores FULL HTML in conversation history
- Each step keeps all previous extracted content in context
- No truncation or context management implemented

**Impact**: CRITICAL
- Agent could not complete task
- Wasted tokens/money on failed retries

**Solution**:
```python
# Use include_extracted_content_only_once to prevent accumulation
return ActionResult(
    extracted_content=html[:1000] + "... [TRUNCATED]",
    include_extracted_content_only_once=True,
    long_term_memory="Successfully extracted full HTML (3.8MB saved to state)"
)
```

---

### Critical Failure #3: Evaluator Agent API Bug

**Symptom**:
```
ERROR [src.graphs.cloning_workflow] Evaluator error: 'function' object has no attribute 'request_tokens'
```

**Location**: `src/agents/evaluator.py:210`

**Buggy Code**:
```python
if hasattr(result, 'usage') and result.usage:
    tracker.record_usage(
        model=llm_config.model,
        input_tokens=result.usage.request_tokens or 0,  # BUG!
        output_tokens=result.usage.response_tokens or 0,  # BUG!
        agent="EvaluatorAgent",
    )
```

**Root Cause**:
- `result.usage` is a **method**, not a property → `result.usage()`
- Pydantic AI uses `input_tokens` and `output_tokens`, NOT `request_tokens` and `response_tokens`

**Impact**: CRITICAL
- Evaluator crashed before producing quality assessment
- Quality score defaulted to 0.00
- Optimizer loop never triggered
- Cost tracking showed $0.00

**Correct Code**:
```python
if hasattr(result, 'usage'):
    usage = result.usage()  # Call the method!
    if usage:
        tracker.record_usage(
            model=llm_config.model,
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
            agent="EvaluatorAgent",
        )
```

---

### Critical Failure #4: Optimizer Agent Same API Bug

**Location**: `src/agents/optimizer.py:214`

**Same Issue**: Uses `result.usage.request_tokens` instead of `result.usage().input_tokens`

**Impact**: Would have crashed if evaluator had succeeded.

---

### High Severity Issue #5: Agent Looping Behavior (Steps 3-15)

**Symptom**:
Agent repeatedly logs "Eval: Failure" even though extraction tools executed successfully:
```
INFO [Agent] ⚠️ Eval: Previous goal was to run the extraction; it was not executed. Verdict: Failure.
INFO [Agent] 🎯 Next goal: Execute extraction tools...
INFO [Agent] ▶️ get_full_html:
DEBUG: Evaluating JavaScript: '(() => document.documentElement.outerHTML)()'
# ... tool executes successfully ...
# Next step: same "Failure" evaluation, repeats extraction
```

**Root Cause**:
1. Agent's self-evaluation mechanism doesn't recognize successful tool execution
2. Large HTML in `extracted_content` may exceed agent's ability to parse/understand
3. No explicit "DONE" signal in tool response
4. Task prompt says "extract" but doesn't define success criteria

**Impact**: HIGH
- Wasted 12 steps doing the same extraction
- Accumulated context leading to token overflow
- Wasted LLM API costs

**Solution**:
```python
@tools.action(description="Get complete HTML and signal task completion")
async def get_full_html(browser_session: BrowserSession) -> str:
    page = await browser_session.must_get_current_page()
    html = await page.evaluate('() => document.documentElement.outerHTML')
    # Return concise confirmation, not full HTML
    return ActionResult(
        extracted_content=f"SUCCESS: Captured {len(html)} bytes of HTML",
        include_extracted_content_only_once=True,
        long_term_memory=f"Full HTML extracted: {len(html)} bytes. EXTRACTION COMPLETE."
    )
```

---

### High Severity Issue #6: LLM Timeouts (60 seconds)

**Symptom**:
```
WARNING [Agent] ❌ Result failed 1/4 times: LLM call timed out after 60 seconds.
```

**Affected Steps**: 1, 2, 10, 16-19

**Root Cause**:
- Default timeout of 60 seconds insufficient for processing large context
- No timeout configuration exposed in our code

**Impact**: HIGH
- 4 wasted retry attempts
- Delayed overall execution

**Solution**:
```python
# In config.py
llm_timeout: int = Field(default=120, description="LLM call timeout in seconds")

# In scraper.py
agent = Agent(
    ...
    step_timeout=settings.llm_timeout,  # Pass to browser-use
)
```

---

### Medium Severity Issue #7: CDP Frame Errors

**Symptom**:
```
RuntimeError: {'code': -32602, 'message': 'Frame with the given frameId is not found.'}
ERROR [BrowserSession] Failed to build DOM tree without highlights: CDP requests failed
```

**Root Cause**:
Dynamic website (useorigin.com uses Webflow) has frames that appear/disappear during page load.

**Impact**: MEDIUM
- DOM tree building failed temporarily
- Recovered by using "minimal state"
- Did not prevent HTML extraction

**Solution**: This is a known browser-use issue with dynamic sites. Current workaround (minimal state) is acceptable.

---

### Low Severity Issue #8: Browser Extension Download Failures

**Symptom**:
```
WARNING [utils] ⚠️ Failed to setup uBlock Origin extension: Failed to download extension:
<urlopen error [SSL: CERTIFICATE_VERIFY_FAILED]>
```

**Root Cause**: Same SSL certificate issue as asset downloads.

**Impact**: LOW
- Extensions are optional (ad blocking, cookie handling)
- Core functionality unaffected

---

## Multi-Agent Collaboration Assessment

### Intended Architecture

```
┌──────────┐     ┌───────────┐     ┌───────────┐     ┌─────────────────┐
│ Scraper  │────▶│ Evaluator │────▶│ Optimizer │────▶│ Asset Processor │
│  Agent   │     │   Agent   │     │   Agent   │     │                 │
└──────────┘     └───────────┘     └───────────┘     └─────────────────┘
     ▲                                   │
     │                                   │
     └───────────────────────────────────┘
              (quality < threshold)
```

### Actual Execution Flow

```
┌──────────┐     ┌───────────┐     ┌─────────────────┐
│ Scraper  │────▶│ Evaluator │────▶│ Asset Processor │
│ (20 steps│     │  (CRASH)  │     │  (ALL FAILED)   │
│  looping)│     └───────────┘     └─────────────────┘
└──────────┘           │
                       ▼
                  Quality: 0.00%
                  (never evaluated)
```

### Value Assessment

| Aspect | Intended Value | Actual Value |
|--------|---------------|--------------|
| Quality Feedback Loop | Iterative improvement | Never executed |
| Agent Specialization | Each agent has focused role | Only scraper ran |
| Error Recovery | Optimizer corrects scraper issues | N/A - evaluator crashed |
| Cost Efficiency | Stop when quality sufficient | Wasted 20 steps looping |

**Verdict**: The multi-agent architecture provided **NEGATIVE VALUE** in this run:
1. Cascading failures rather than graceful degradation
2. No error boundaries between agents
3. Single point of failure (evaluator) broke entire pipeline

---

## Tool Usage Analysis

### Browser-Use Custom Tools

| Tool | Executions | Success Rate | Notes |
|------|------------|--------------|-------|
| `get_full_html` | 10+ | 100% | JavaScript executed correctly |
| `extract_stylesheets` | 8+ | 100% | URLs extracted properly |
| `extract_scripts` | 8+ | 100% | URLs extracted properly |
| `extract_images` | 8+ | 100% | URLs extracted properly |
| `wait_for_load` | 10+ | 100% | 2-second delay worked |
| `scroll` | 2 | 100% | Page scrolled to bottom |

**Tool Implementation**: CORRECT
- `page.evaluate('() => ...')` format is correct for browser-use v0.10.1
- `ActionResult` return type is correct
- JavaScript extraction code works properly

**Tool Design Issues**:
1. `get_full_html` returns full HTML → context explosion
2. No success signaling → agent doesn't know when to stop
3. Repeated extraction → wasted effort

### Pydantic AI Agents

| Agent | Invocations | Success Rate | Issue |
|-------|-------------|--------------|-------|
| EvaluatorAgent | 1 | 0% | API bug crashed it |
| OptimizerAgent | 0 | N/A | Never reached |

---

## Cost Analysis

### Expected vs Actual

| Model | Expected Tokens | Actual Tokens | Expected Cost | Actual Cost |
|-------|-----------------|---------------|---------------|-------------|
| gpt-5 (scraper) | ~50,000 | ~275,000+ | ~$0.50 | Unknown (not tracked) |
| claude-sonnet-4-5 (evaluator) | ~15,000 | 0 | ~$0.07 | $0.00 (crashed) |
| gpt-5-mini (optimizer) | ~10,000 | 0 | ~$0.003 | $0.00 (never ran) |

**Note**: Cost tracking failed because:
1. Evaluator crashed before recording usage
2. Scraper's `history.total_tokens()` may not include all API calls
3. Pydantic AI usage API was called incorrectly

---

## Recommendations

### Immediate Fixes (Critical)

1. **Fix SSL Certificates**
   - Use `certifi` package with explicit context
   - Add `SSL_CERT_FILE` environment variable to Makefile setup

2. **Fix Pydantic AI Usage API**
   - Change `result.usage.request_tokens` → `result.usage().input_tokens`
   - Apply to both evaluator.py and optimizer.py

3. **Implement Context Management**
   - Truncate extracted content for LLM context
   - Use `include_extracted_content_only_once=True`
   - Store full content in state, not conversation history

### Short-Term Improvements (High Priority)

4. **Improve Task Prompt**
   - Add explicit completion criteria
   - Tell agent to stop after successful extraction
   - Reduce prompt verbosity

5. **Add Error Boundaries**
   - Wrap each agent in try/except with fallback
   - If evaluator fails, use heuristic quality score
   - If optimizer fails, proceed with current result

6. **Increase Timeouts**
   - Set `step_timeout=120` for browser-use agent
   - Add configurable `llm_timeout` setting

### Long-Term Architecture (Nice to Have)

7. **Add Context Compression**
   - Summarize conversation history periodically
   - Use browser-use's `history_processors` equivalent

8. **Implement Retry Logic**
   - Retry with exponential backoff on transient failures
   - Circuit breaker for repeated failures

9. **Add Observability**
   - Real-time cost tracking dashboard
   - Step-by-step quality metrics
   - Alert on anomalous behavior (e.g., >10 steps)

---

## Success Metrics for Next Run

After implementing fixes, the next run should achieve:

| Metric | Target | Current |
|--------|--------|---------|
| Quality Score | ≥ 90% | 0% |
| Steps to Complete | ≤ 5 | 20 |
| Asset Download Rate | ≥ 90% | 0% |
| Cost Tracking Accuracy | 100% | 0% |
| LLM Timeout Rate | 0% | 20% |
| Context Length Errors | 0 | 4 |

---

## Appendix: Full Error Log

```
# LLM Timeouts (4 occurrences)
WARNING [Agent] ❌ Result failed 1/4 times: LLM call timed out after 60 seconds.

# Context Length Errors (4 occurrences)
Error code: 400 - {'error': {'message': 'Input tokens exceed the configured limit of 272000 tokens.
Your messages resulted in 274772 tokens.'}}

# SSL Errors (6 occurrences)
SSLCertVerificationError: (1, '[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed')

# Evaluator Crash
ERROR [src.graphs.cloning_workflow] Evaluator error: 'function' object has no attribute 'request_tokens'

# CDP Errors (2 occurrences)
RuntimeError: {'code': -32602, 'message': 'Frame with the given frameId is not found.'}
```
