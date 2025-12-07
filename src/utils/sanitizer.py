"""
HTML Sanitizer for Tracking Script Removal.

This module removes tracking scripts, analytics IDs, and third-party
identifiers from cloned HTML to prevent unintended data collection
and remove ties to the original organization.

Removes:
- Google Tag Manager (GTM-*)
- Google Analytics (G-*, UA-*, AW-*)
- Facebook Pixel
- Heap Analytics
- TikTok Pixel
- LinkedIn Insight
- Intercom
- Impact.com tracking
- HubSpot tracking
- Segment analytics
"""

import re
import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)


# Patterns for tracking script detection and removal
TRACKING_PATTERNS: List[Tuple[str, str]] = [
    # Google Tag Manager
    (r'GTM-[A-Z0-9]+', 'GTM-REMOVED'),
    (r"googletagmanager\.com/gtm\.js\?id=[^'\"&]+", 'googletagmanager.com/gtm.js?id=GTM-REMOVED'),

    # Google Analytics 4
    (r'G-[A-Z0-9]+', 'G-REMOVED'),
    (r"googletagmanager\.com/gtag/js\?id=[^'\"&]+", 'googletagmanager.com/gtag/js?id=G-REMOVED'),

    # Universal Analytics
    (r'UA-\d+-\d+', 'UA-REMOVED'),

    # Google Ads
    (r'AW-\d+', 'AW-REMOVED'),

    # Facebook Pixel - numeric IDs
    (r"fbq\s*\(\s*['\"]init['\"]\s*,\s*['\"](\d{10,20})['\"]", "fbq('init', 'FB-REMOVED'"),
    (r'connect\.facebook\.net/[^/]+/fbevents\.js', 'connect.facebook.net/en_US/fbevents.js'),

    # Heap Analytics - numeric app ID
    (r"heap\.load\s*\(\s*['\"](\d+)['\"]", "heap.load('HEAP-REMOVED'"),
    (r'heap-\d+', 'heap-REMOVED'),

    # TikTok Pixel
    (r'[A-Z0-9]{20}', lambda m: 'TIKTOK-REMOVED' if 'tiktok' in m.string[max(0,m.start()-100):m.end()+100].lower() else m.group(0)),

    # LinkedIn Insight Tag - partner ID
    (r"_linkedin_partner_id\s*=\s*['\"]?(\d+)['\"]?", "_linkedin_partner_id = 'LINKEDIN-REMOVED'"),
    (r'snap\.licdn\.com/li\.lms-analytics/insight\.min\.js', 'snap.licdn.com/li.lms-analytics/insight.min.js'),

    # Intercom
    (r"intercomSettings\s*=\s*\{[^}]*app_id\s*:\s*['\"]([^'\"]+)['\"]", "intercomSettings = {app_id: 'INTERCOM-REMOVED'"),
    (r'widget\.intercom\.io/widget/[a-z0-9]+', 'widget.intercom.io/widget/REMOVED'),

    # Impact.com / Impact Radius
    (r'd\.impactradius-event\.com', 'IMPACT-REMOVED'),
    (r'impact\.com/[^\"\'>\s]+', 'impact.com/REMOVED'),

    # HubSpot
    (r'js\.hs-scripts\.com/\d+\.js', 'js.hs-scripts.com/REMOVED.js'),
    (r'js\.hs-analytics\.net/analytics/\d+/\d+\.js', 'js.hs-analytics.net/analytics/REMOVED/REMOVED.js'),
    (r'_hsq\.push', '_hsq_removed.push'),

    # Segment
    (r"analytics\.load\s*\(\s*['\"]([^'\"]+)['\"]", "analytics.load('SEGMENT-REMOVED'"),
    (r'cdn\.segment\.com/analytics\.js/v1/[^/]+', 'cdn.segment.com/analytics.js/v1/REMOVED'),

    # Amplitude
    (r"amplitude\.getInstance\(\)\.init\s*\(\s*['\"]([^'\"]+)['\"]", "amplitude.getInstance().init('AMPLITUDE-REMOVED'"),

    # Mixpanel
    (r"mixpanel\.init\s*\(\s*['\"]([^'\"]+)['\"]", "mixpanel.init('MIXPANEL-REMOVED'"),

    # Hotjar
    (r'hotjar\.com/c/hotjar-(\d+)\.js', 'hotjar.com/c/hotjar-REMOVED.js'),
    (r"hjid\s*:\s*(\d+)", "hjid: 'HOTJAR-REMOVED'"),

    # Clarity
    (r"clarity\.ms/tag/([a-z0-9]+)", "clarity.ms/tag/REMOVED"),

    # FullStory
    (r"fullstory\.com/s/fs\.js\?[^'\"]+", "fullstory.com/s/fs.js?REMOVED"),
    (r"FS\.identify\s*\(\s*['\"]([^'\"]+)['\"]", "FS.identify('FULLSTORY-REMOVED'"),
]

# Complete script blocks to remove (regex patterns for entire script tags)
SCRIPT_BLOCK_PATTERNS = [
    # Google Tag Manager inline scripts
    r"<script[^>]*>\s*\(function\s*\(\s*w\s*,\s*d\s*,\s*s\s*,\s*l\s*,\s*i\s*\)\s*\{[^<]*gtm\.start[^<]*</script>",

    # Google Analytics gtag inline
    r"<script[^>]*>\s*window\.dataLayer\s*=\s*window\.dataLayer\s*\|\|\s*\[\];[^<]*gtag\([^<]*</script>",

    # Facebook Pixel inline
    r"<script[^>]*>\s*!function\s*\(\s*f\s*,\s*b\s*,\s*e\s*,\s*v\s*,\s*n\s*,\s*t\s*,\s*s\s*\)[^<]*fbq[^<]*</script>",

    # Heap Analytics inline - catch script tags containing heap references
    r"<script>\s*window\.heap=window\.heap\|\|\[\].*?</script>",
    r"<script[^>]*>\s*window\.heap\s*=\s*window\.heap[^<]*</script>",
    r"<script[^>]*>[^<]*heap\.load\([^<]*</script>",
    r"<script[^>]*>[^<]*cdn\.heapanalytics\.com[^<]*</script>",

    # TikTok Pixel inline
    r"<script[^>]*>\s*!function\s*\([^)]*\)\s*\{[^<]*ttq[^<]*</script>",

    # LinkedIn Insight inline
    r"<script[^>]*>\s*_linkedin_partner_id[^<]*</script>",

    # Intercom inline - catch all Intercom-related scripts
    r"<script[^>]*>\s*window\.intercomSettings[^<]*</script>",
    r"<script[^>]*>\s*\(function\(\)\{[^<]*intercom[^<]*</script>",
    r"<script[^>]*>[^<]*widget\.intercom\.io[^<]*</script>",
    r"<script[^>]*>[^<]*intercomSettings[^<]*</script>",

    # HubSpot tracking
    r"<script[^>]*src=['\"][^'\"]*hs-scripts\.com[^'\"]*['\"][^>]*>\s*</script>",
    r"<script[^>]*src=['\"][^'\"]*hs-analytics\.net[^'\"]*['\"][^>]*>\s*</script>",

    # Generic tracking noscript fallbacks
    r"<noscript>\s*<iframe[^>]*googletagmanager\.com[^>]*>[^<]*</iframe>\s*</noscript>",
    r"<noscript>\s*<img[^>]*facebook\.com/tr[^>]*/?>\s*</noscript>",
]

# HTML elements to remove entirely (iframes, divs with tracking IDs)
TRACKING_ELEMENTS_PATTERNS = [
    # Intercom iframe and containers
    r'<iframe[^>]*id=["\']intercom-frame["\'][^>]*>.*?</iframe>',
    r'<div[^>]*class=["\'][^"\']*intercom[^"\']*["\'][^>]*>.*?</div>',
    r'<style[^>]*id=["\']intercom-[^"\']*["\'][^>]*>.*?</style>',

    # Intercom lightweight app container
    r'<!-- Intercom[^>]*-->',
]

# External script src patterns to remove entirely
EXTERNAL_SCRIPT_PATTERNS = [
    r'googletagmanager\.com',
    r'google-analytics\.com',
    r'connect\.facebook\.net.*fbevents',
    r'snap\.licdn\.com.*insight',
    r'widget\.intercom\.io',
    r'd\.impactradius-event\.com',
    r'js\.hs-scripts\.com',
    r'js\.hs-analytics\.net',
    r'cdn\.segment\.com.*analytics',
    r'cdn\.amplitude\.com',
    r'cdn\.mxpnl\.com',
    r'static\.hotjar\.com',
    r'clarity\.ms',
    r'fullstory\.com',
    r'cdn\.heapanalytics\.com',
    r'analytics\.tiktok\.com',
]


def sanitize_html(html: str, remove_scripts: bool = True, replace_ids: bool = True) -> str:
    """
    Remove tracking scripts and analytics IDs from HTML.

    Args:
        html: The HTML content to sanitize
        remove_scripts: Whether to remove entire tracking script blocks
        replace_ids: Whether to replace tracking IDs with placeholders

    Returns:
        Sanitized HTML with tracking removed
    """
    if not html:
        return html

    original_length = len(html)
    removals = []

    # Step 1: Remove entire script blocks
    if remove_scripts:
        for pattern in SCRIPT_BLOCK_PATTERNS:
            matches = list(re.finditer(pattern, html, re.IGNORECASE | re.DOTALL))
            for match in matches:
                removals.append(f"Script block: {match.group(0)[:80]}...")
            html = re.sub(pattern, '<!-- tracking script removed -->', html, flags=re.IGNORECASE | re.DOTALL)

        # Remove external tracking script tags
        for pattern in EXTERNAL_SCRIPT_PATTERNS:
            script_pattern = rf'<script[^>]*src=["\'][^"\']*{pattern}[^"\']*["\'][^>]*>\s*</script>'
            matches = list(re.finditer(script_pattern, html, re.IGNORECASE))
            for match in matches:
                removals.append(f"External script: {pattern}")
            html = re.sub(script_pattern, '<!-- external tracking script removed -->', html, flags=re.IGNORECASE)

        # Remove tracking HTML elements (iframes, containers)
        for pattern in TRACKING_ELEMENTS_PATTERNS:
            matches = list(re.finditer(pattern, html, re.IGNORECASE | re.DOTALL))
            for match in matches:
                removals.append(f"Tracking element: {match.group(0)[:60]}...")
            html = re.sub(pattern, '<!-- tracking element removed -->', html, flags=re.IGNORECASE | re.DOTALL)

    # Step 2: Replace tracking IDs with placeholders
    if replace_ids:
        for pattern, replacement in TRACKING_PATTERNS:
            try:
                if callable(replacement):
                    html = re.sub(pattern, replacement, html)
                else:
                    count = len(re.findall(pattern, html))
                    if count > 0:
                        removals.append(f"ID pattern {pattern}: {count} replacements")
                    html = re.sub(pattern, replacement, html)
            except Exception as e:
                logger.warning(f"Error applying pattern {pattern}: {e}")

    # Log summary
    final_length = len(html)
    bytes_removed = original_length - final_length

    if removals:
        logger.info(f"Sanitizer removed {len(removals)} tracking elements, {bytes_removed} bytes")
        for removal in removals[:10]:  # Log first 10
            logger.debug(f"  - {removal}")
        if len(removals) > 10:
            logger.debug(f"  ... and {len(removals) - 10} more")

    return html


def get_tracking_summary(html: str) -> dict:
    """
    Analyze HTML for tracking scripts without modifying it.

    Args:
        html: The HTML content to analyze

    Returns:
        Dictionary with tracking element counts
    """
    summary = {
        'google_tag_manager': len(re.findall(r'GTM-[A-Z0-9]+', html)),
        'google_analytics_4': len(re.findall(r'G-[A-Z0-9]+', html)),
        'universal_analytics': len(re.findall(r'UA-\d+-\d+', html)),
        'google_ads': len(re.findall(r'AW-\d+', html)),
        'facebook_pixel': len(re.findall(r'fbq\s*\(', html)),
        'heap_analytics': len(re.findall(r'heap\.load', html, re.IGNORECASE)),
        'tiktok_pixel': len(re.findall(r'ttq\.', html)),
        'linkedin_insight': len(re.findall(r'_linkedin_partner_id', html)),
        'intercom': len(re.findall(r'intercom', html, re.IGNORECASE)),
        'hubspot': len(re.findall(r'hs-scripts\.com|hs-analytics\.net', html)),
        'segment': len(re.findall(r'cdn\.segment\.com', html)),
        'hotjar': len(re.findall(r'hotjar\.com', html)),
        'clarity': len(re.findall(r'clarity\.ms', html)),
        'fullstory': len(re.findall(r'fullstory\.com', html)),
    }

    summary['total'] = sum(summary.values())
    return summary


def sanitize_file(input_path: str, output_path: str = None) -> dict:
    """
    Sanitize an HTML file and save the result.

    Args:
        input_path: Path to the input HTML file
        output_path: Path for output (defaults to overwriting input)

    Returns:
        Dictionary with sanitization statistics
    """
    from pathlib import Path

    input_file = Path(input_path)
    output_file = Path(output_path) if output_path else input_file

    if not input_file.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    html = input_file.read_text(encoding='utf-8')

    # Get before stats
    before = get_tracking_summary(html)

    # Sanitize
    sanitized = sanitize_html(html)

    # Get after stats
    after = get_tracking_summary(sanitized)

    # Save
    output_file.write_text(sanitized, encoding='utf-8')

    return {
        'input_path': str(input_file),
        'output_path': str(output_file),
        'before': before,
        'after': after,
        'bytes_removed': len(html) - len(sanitized),
        'trackers_removed': before['total'] - after['total'],
    }
