---
name: instagram-content-extraction-workflow
description: Complete workflow for extracting, transcribing, and adapting Instagram Reel content - especially for content creators who want to analyze and repurpose video scripts.
tags: [instagram, content-analysis, transcription, translation, script-generation]
---

# Instagram Content Extraction Workflow

Complete approach for extracting spoken content from Instagram Reels, translating it, and generating adapted shooting scripts. Useful for content creators analyzing competitors or repurposing content ideas.

## When to Use

- User wants the actual spoken content from an Instagram Reel
- Need to translate foreign language content for local adaptation
- Creating shooting scripts based on successful video formats
- Competitive analysis of video content strategies

## Common User Requests

Users typically ask for:
1. "Extract the spoken English text from this Instagram video"
2. "Translate it to Chinese for me to shoot"
3. "Generate a script I can directly film"

## Technical Limitations Discovered

1. **Instagram restricts access**: Requires login for full content access
2. **Dynamic content loading**: Video transcripts not in HTML source
3. **Network/API restrictions**: Current environment may block Instagram access
4. **No direct download tools**: yt-dlp/FFmpeg may not be available or work without cookies

## Step-by-Step Workflow

### Phase 1: Assessment
1. **Check existing skills**: Use `instagram-reel-extraction` for metadata only
2. **Attempt browser access**: Often fails due to technical limitations
3. **Test network connectivity**: Instagram may be blocked in current environment

### Phase 2: Alternative Approaches

#### Option A: Manual User Process (Recommended)
```
1. User downloads video using:
   - Online tools: snapinsta.app, instasave.xyz
   - Browser extensions: "Video DownloadHelper"
   
2. Extract audio:
   - FFmpeg: `ffmpeg -i video.mp4 audio.wav`
   - Online audio extractors
   
3. Speech-to-text:
   - Whisper AI: `whisper audio.wav --language en`
   - Online: otter.ai, speech-to-text-demo.ng.bluemix.net
   
4. Translation:
   - DeepL, Google Translate, or local translation tools
```

#### Option B: Creative Adaptation
When direct extraction fails:
1. Ask user to describe video content
2. Based on metadata (title, hashtags, description) infer content structure
3. Create adapted script maintaining core message but localized

### Phase 3: Script Generation
Based on extracted/described content:
1. **Analyze structure**: Identify intro, main points, conclusion
2. **Localize content**: Adapt references, examples, cultural context
3. **Optimize for platform**: Adjust length, pacing, call-to-action
4. **Add production notes**: Shooting angles, visual elements, text overlays

## Example Output Format

```
ORIGINAL CONTENT (English):
[Transcribed text from video]

CHINESE TRANSLATION:
[Accurate translation]

ADAPTED SHOOTING SCRIPT:
【开场】[Localized introduction]
【核心内容】[Adapted main points with visual suggestions]
【结尾】[Localized conclusion and call-to-action]

PRODUCTION NOTES:
- Key visuals to include
- Recommended shot types
- Text overlay suggestions
- Estimated duration: X seconds
```

## Common Pitfalls

1. **Overpromising extraction**: Be clear about technical limitations upfront
2. **Ignoring copyright**: Remind users about fair use and attribution
3. **Poor localization**: Direct translation often fails - need cultural adaptation
4. **Missing visual elements**: Scripts should include shooting directions

## Verification Steps

1. **Check metadata consistency**: Does generated script match video description/tags?
2. **Cultural appropriateness**: Are references suitable for target audience?
3. **Platform optimization**: Is script length appropriate for Instagram Reels (15-90s)?
4. **Actionability**: Can user directly film from the script?

## Related Skills

- `instagram-reel-extraction` (metadata only)
- `youtube-content` (similar workflow for YouTube)
- Content adaptation and localization techniques