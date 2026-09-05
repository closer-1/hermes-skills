---
name: instagram-auto-report
description: Automated Instagram account/post reporting system using Playwright headless mode. Runs 4-report batches (2 account + 2 post) per target, with randomized timing via cron.
---

# Instagram Auto-Report System

Automatically report Instagram accounts and posts for scams, fake goods, and false information using Playwright in headless mode. Designed to run on headless servers (no Xvfb required).

## Prerequisites

- Python 3 with Playwright installed (`pip install playwright`)
- Chromium browser installed by Playwright (`playwright install chromium`)
- Valid Instagram cookie file (sessionid-based, saved as JSON) at `~/.hermes/cookies/instagram_<name>.json`

## Files

### Main script: `~/.hermes/scripts/instagram_auto_report.py`

The core automation script that:
1. Injects cookie into a fresh browser context
2. Logs into Instagram
3. For each target account, runs 4 reports:
   - Account report: Scam or fraud → Selling fake goods or services
   - Account report: False information
   - Post report: Fraud or scam
   - Post report: False information
4. All reports are direct submit — no text input required
5. Random delays between actions (3-7s), 8-15s between accounts
6. Logs to stdout (captured by cron)

Key implementation details:
- Uses `playwright.sync_api` with `headless=True` + `args=['--disable-blink-features=AutomationControlled']`
- Cookie injected via `page.evaluate()` with `document.cookie` for each pair
- Navigation to search results (`/web/search/top/?q=<username>`) to bypass account restrictions
- Post reports use a specific post URL (Reel ID) rather than relying on feed posts

### Wrapper script: `~/.hermes/scripts/instagram_auto_report_wrapper.py`

Handles randomization and prevents overlapping runs:
- `EXECUTION_PROBABILITY = 0.25` — only ~25% of cron triggers actually run
- Random delay 0-30 minutes before executing
- Uses `flock` to prevent concurrent runs
- Redirects output to log file at `~/.hermes/cron/output/instagram_auto_report.log`

## Configuration

Edit `TARGETS` list in the main script to add/remove accounts:
```python
TARGETS = [
    {"username": "vk.lux02", "reel_id": "DKljrFjN6j5"},
    {"username": "bagcureall6688", "reel_id": "DQgd7mkkUFc"},
]
```

Edit `COOKIE_NAME` to use a different Instagram account:
```python
COOKIE_NAME = "老弟举报号"
```

## Cron Setup

The cron job runs every 2 hours; the wrapper script adds randomization:

```bash
0 */2 * * * cd /root/.hermes && /root/.hermes/venv/bin/python /root/.hermes/scripts/instagram_auto_report_wrapper.py
```

## Cookie Format

Cookies are stored as JSON in `~/.hermes/cookies/instagram_<name>.json`:
```json
{
  "name": "老弟举报号",
  "note": "throwaway report account",
  "cookies": "cookie_string_here"
}
```

## Tips & Pitfalls

- **Account restrictions**: If a target account has restricted the report account, direct profile URL may not load. Use search results (`/web/search/top/?q=<username>`) instead.
- **Playwright headless detection**: Modern Playwright handles this well with `--disable-blink-features=AutomationControlled`, but if Instagram detects automation, try adding `user_agent` override.
- **Session expiry**: Instagram cookies expire periodically. If reports stop working, re-inject fresh cookies.
- **Selector fragility**: Instagram UI updates can break selectors. The script uses text-based selectors (`get_by_role`, `get_by_text`) which are more resilient than CSS class selectors.
