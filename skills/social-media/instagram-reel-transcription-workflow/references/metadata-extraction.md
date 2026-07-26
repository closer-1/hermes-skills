# Instagram Reel Metadata Extraction Commands

## Basic Page Fetch
```bash
# Get basic page info
curl -s "https://www.instagram.com/reel/DXOtWx4DLHR/" | grep -o '"media_id":"[^"]*"' | head -1

# Extract description
curl -s "https://www.instagram.com/reel/DXOtWx4DLHR/" | grep -o '"description":"[^"]*"' | head -1

# Get all meta tags
curl -s "https://www.instagram.com/reel/DXOtWx4DLHR/" | grep -E '"(description|title|keywords|og:description)"' | head -10
```

## JSON Data Extraction
```bash
# Look for JSON-LD data
curl -s "https://www.instagram.com/reel/DXOtWx4DLHR/" | grep -o '<script type="application/ld+json">[^<]*</script>' | head -5

# Extract from script tags
curl -s "https://www.instagram.com/reel/DXOtWx4DLHR/" | grep -o 'window\.__additionalDataLoaded[^;]*;' | head -5
```

## User Agent Simulation
```bash
# Use mobile user agent
curl -s -H "User-Agent: Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0 Mobile/15E148 Safari/604.1" "https://www.instagram.com/reel/DXOtWx4DLHR/" | grep -i "description" | head -5
```

## Common Instagram Patterns
- Media ID format: `"media_id":"[0-9_]+"`
- Description: `"description":"[^"]*"`
- Username: `"username":"[^"]*"`
- Timestamp: `"taken_at_timestamp":[0-9]+`
- Hashtags: `#\\w+` in description

## Limitations
These commands only get publicly available metadata. For full video/audio content:
1. Login required for private/protected content
2. Video URLs are dynamically loaded via JavaScript
3. Audio transcription requires actual video file download