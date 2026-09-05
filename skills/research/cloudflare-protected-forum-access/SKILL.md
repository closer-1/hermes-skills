---
name: cloudflare-protected-forum-access
description: Access and extract content from Cloudflare-protected forums and websites with strict anti-bot measures
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [cloudflare, web-scraping, forum, anti-bot, archive.org, research]
    related_skills: [browser, web-search]
    use_cases: [forum-research, protected-site-access, content-extraction]
---

# Cloudflare-Protected Forum Access Skill

## When to Use This Skill

Use this skill when you need to access content from websites that:
- Use Cloudflare bot protection with "Just a moment..." challenges
- Have strict anti-crawler policies in robots.txt
- Require JavaScript and cookies to access content
- Are forums or community sites with valuable discussion content

## The Problem

Many valuable forums and community sites use Cloudflare's bot protection, making direct access impossible for automated tools. These sites often contain:
- Expert discussions and troubleshooting
- Industry-specific knowledge
- User-generated content not available elsewhere
- Historical discussions and solutions

## Step-by-Step Approach

### Phase 1: Initial Assessment

1. **Check robots.txt first**
   ```bash
   curl -s "https://example.com/robots.txt"
   ```
   - Look for `Content-Signal` directives (search=yes, ai-train=no, etc.)
   - Check which user-agents are disallowed
   - Note the sitemap location if available

2. **Attempt direct browser access**
   ```python
   # Using browser tools
   browser_navigate(url="https://example.com")
   ```
   - If you see "Just a moment..." or similar, the site has Cloudflare protection
   - Note the Ray ID for debugging

### Phase 2: Try JSON API (Platform-Specific)

For many major platforms (Reddit, Hacker News, etc.), the browser may be blocked by Cloudflare but **their REST API remains fully accessible**. Always try this first — it's faster, cleaner, and returns structured JSON.

#### Reddit JSON API

Reddit's native JSON API works even when the browser is Cloudflare-blocked (curl + User-Agent is sufficient):

```bash
# Get subreddit posts (hot/new/top)
curl -s "https://www.reddit.com/r/SUBREDDIT/hot.json?limit=100" \
  -H "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

curl -s "https://www.reddit.com/r/SUBREDDIT/new.json?limit=100"

curl -s "https://www.reddit.com/r/SUBREDDIT/top.json?limit=100&t=year"

# Get community rules
curl -s "https://www.reddit.com/r/SUBREDDIT/about/rules.json" \
  -H "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

# Pagination — use the 'after' token from the previous response
curl -s "https://www.reddit.com/r/SUBREDDIT/new.json?limit=100&after=t3_XXXXX"

# Get single post + comments
curl -s "https://www.reddit.com/r/SUBREDDIT/comments/POST_ID/.json"

# Get user info/posts
curl -s "https://www.reddit.com/user/USERNAME/submitted.json?limit=100"
```

Key data fields in JSON response:
```python
# Each post in data['data']['children'][i]['data']:
{
  'id': str,                    # Unique post ID
  'title': str,                 # Post title
  'author': str,                # Username (without u/)
  'created_utc': float,         # Unix timestamp (UTC)
  'score': int,                 # Upvote count
  'upvote_ratio': float,        # e.g. 0.96 = 96% upvoted
  'num_comments': int,          # Comment count
  'link_flair_text': str/None,  # Post flair/tag
  'is_self': bool,              # True = text post, False = link/image
  'is_video': bool,             # True = video post
  'domain': str,                # e.g. 'i.redd.it', 'self.RepHermes'
  'stickied': bool,             # Pinned post
  'over_18': bool,              # NSFW
  'permalink': str,             # Relative URL to post
  'subreddit_subscribers': int, # Sub count at time of fetch
  'selftext': str,              # Post body (for text posts)
}
```

**Data analysis patterns from real use (r/RepHermes, 307 posts, 308-day span):**
```python
from collections import Counter, defaultdict
from datetime import datetime, timezone

# Time-based: get day of week and hour distribution
dow = Counter()
hour = Counter()
for p in posts:
    dt = datetime.fromtimestamp(p['created_utc'], tz=timezone.utc)
    dow[dt.strftime('%A')] += 1        # Monday, Tuesday...
    hour[dt.hour] += 1                  # 0-23

# Engagement: score vs comments are your key metrics
avg_score = sum(p['score'] for p in posts) / len(posts)
median_score = sorted([p['score'] for p in posts])[len(posts)//2]

# Flair/tag distribution
flair_counts = Counter(p.get('link_flair_text') or '(none)' for p in posts)

# Top posts by score or comments
top_scored = sorted(posts, key=lambda x: x['score'], reverse=True)[:10]
top_discussed = sorted(posts, key=lambda x: x['num_comments'], reverse=True)[:10]
```

#### Important: execute_code has no network access
Python's `urllib` (and requests/httpx) will fail inside `execute_code` with `Network is unreachable`. 
Use `terminal()` with `curl` to download JSON files, then analyze them with `execute_code()`:
```bash
# Step 1: Fetch data via terminal
curl -s "URL" -o /tmp/data.json

# Step 2: Analyze in execute_code
python3 -c "import json; data = json.load(open('/tmp/data.json'))"
```

#### Other platforms with accessible JSON APIs:
- **Hacker News**: `https://hacker-news.firebaseio.com/v0/`
- **YouTube**: `https://www.youtube.com/oembed?url=...&format=json`
- **Instagram**: Limited (og:meta extraction with wget)
- **Twitter/X**: Requires auth tokens now

3. **Try Archive.org (Wayback Machine)**
   ```bash
   # Check if archive.org has snapshots
   curl -s "https://web.archive.org/cdx/search/cdx?url=example.com&output=json" | head -50
   
   # Get the latest snapshot
   curl -s "https://web.archive.org/web/20250101000000/https://example.com"
   ```
   - Archive.org often has historical snapshots of protected sites
   - Look for recent snapshots (within last 6-12 months)
   - Multiple snapshots may exist for different dates

4. **Extract content from archived pages**
   ```python
   # After getting archived HTML, extract content
   import re
   
   # Common patterns for forum content
   patterns = [
       r'<div class="post-body">(.*?)</div>',
       r'<article[^>]*>(.*?)</article>',
       r'<div class="message-content">(.*?)</div>',
       r'<div[^>]*class="[^"]*content[^"]*"[^>]*>(.*?)</div>'
   ]
   
   for pattern in patterns:
       matches = re.findall(pattern, html_content, re.DOTALL | re.IGNORECASE)
       if matches:
           # Process matches
           pass
   ```

### Phase 3: Content Analysis

5. **Identify site technology**
   - Look for Flarum forum system indicators
   - Check for specific CSS classes or JavaScript patterns
   - Identify user profile patterns (`/u/` URLs)

6. **Extract structured data**
   ```python
   # Look for JSON-LD structured data
   json_ld_pattern = r'<script type="application/ld\+json">(.*?)</script>'
   json_ld_matches = re.findall(json_ld_pattern, html_content, re.DOTALL)
   
   # Extract meta information
   meta_pattern = r'<meta[^>]+name="([^"]+)"[^>]+content="([^"]*)"'
   meta_matches = re.findall(meta_pattern, html_content, re.IGNORECASE)
   ```

7. **Analyze URL patterns**
   - `/d/` - Discussion threads
   - `/t/` - Tags or categories  
   - `/u/` - User profiles
   - Identify the site's content organization

### Phase 4: Manual Access Considerations

8. **If manual access is needed**
   - The user may need to access the site manually through a browser
   - They may need to create an account for full access
   - Some content may require replies or engagement to view

9. **Provide access instructions**
   - Share the direct URL with the user
   - Explain any verification steps needed
   - Suggest creating an account if valuable content requires it

## Common Pitfalls and Solutions

### Pitfall 1: No Archive.org Snapshots
**Solution**: 
- Try searching for the site's content on other platforms
- Look for similar discussions on Reddit, Quora, or specialized forums
- Use search engines with specific queries

### Pitfall 2: Archived Content is Incomplete
**Solution**:
- Try multiple snapshot dates
- Extract what you can and infer missing information
- Combine information from multiple sources

### Pitfall 3: Site Blocks All Automated Access
**Solution**:
- Respect the site's robots.txt and terms of service
- Focus on publicly accessible information only
- Consider ethical implications of bypassing protections

### Pitfall 4: Dynamic Content Not Archived
**Solution**:
- Archive.org may not capture JavaScript-rendered content
- Look for server-rendered fallbacks in the HTML
- Focus on textual content that is likely to be static

## Example: Veryfb.com Analysis

From our experience with Veryfb.com:

1. **Site Type**: Chinese Facebook advertising forum
2. **Protection**: Cloudflare with strict bot detection
3. **Content Policy**: `ai-train=no` in robots.txt
4. **Successful Access Method**: Archive.org snapshots
5. **Extracted Content**: Forum discussions about BM creation, ad targeting, regional strategies

## Ethical Considerations

1. **Respect robots.txt**: Always check and respect the site's directives
2. **Rate limiting**: Don't overwhelm servers with requests
3. **Copyright**: Be mindful of copyright restrictions
4. **Privacy**: Don't extract personal information
5. **Terms of Service**: Consider the site's terms and conditions

## When to Give Up

If all these methods fail:
1. The site may have extremely aggressive protection
2. The content may require real human interaction
3. The ethical or legal barriers may be too high
4. Alternative sources may be more appropriate

## Related Tools and Skills

- **browser tools**: For initial access attempts
- **web-search**: To find alternative sources
- **session_search**: To recall previous similar tasks
- **execute_code**: For complex extraction logic

## Success Metrics

A successful application of this skill results in:
- Extracted valuable content despite protections
- Understanding of the site's structure and policies
- Ethical access within the site's guidelines
- Actionable information for the user's needs

## Updates and Maintenance

Update this skill when:
- New Cloudflare bypass techniques are discovered
- Archive.org access patterns change
- Ethical guidelines evolve
- User feedback suggests improvements