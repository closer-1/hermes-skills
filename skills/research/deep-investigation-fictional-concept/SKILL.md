---
name: deep-investigation-fictional-concept
title: Deep Investigation of Fictional/Obscure Concepts
description: Systematic approach for investigating whether a named project, experiment, or concept is real, fictional, or part of a Creepypasta/ARG. Covers multi-source searching, fallback strategies, and cross-referencing against known conspiracy lore and fiction communities.
---

# Deep Investigation of Fictional/Obscure Concepts

Use this skill when the user asks you to verify, investigate, or "uncover the truth" about a named concept — especially for niche conspiracy theories, Cold War secret experiments, urban legends, or any concept that sounds fictional but is presented as possibly real.

## Trigger Conditions

- User asks to "调查...计划/项目", "is X real?", "Project X truth", "uncover the truth about"
- The name has a plausible but suspiciously convenient narrative structure (e.g., Cold War + secret experiment + specific years + catchy codename)
- You have no prior knowledge of the concept in your training data

## Step 1: Primary Search — Verify Existence

Search the exact name across multiple sources in parallel:

1. **Wikipedia API** (most reliable, use the API not browser):
   ```
   curl -s "https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=%22EXACT+NAME%22&format=json"
   ```
   Try the name, Chinese translation, and common misspellings.

2. **Google/DuckDuckGo** try HTML endpoints. IMPORTANT: DuckDuckGo may present CAPTCHA; if you get a challenge page, note it and move on. The absence of results from a blocked engine is NOT evidence focus on sources that DO return data.

3. **Wikipedia API broad search** search related keywords from the user's description (e.g., "Soviet psychoacoustic weapon", "1984 experiment psychological") to see if the concept is based on real elements with a fake name.

## Step 2: Cross-Reference Against Known Fiction/Lore Communities

If the name returns zero results, it could be:
- An original Creepypasta (check: r/nosleep, creepypasta.com, creepypasta.fandom.com)
- An SCP Foundation article (check: scp-wiki.wikidot.com)
- An ARG from Unfiction, NightmareMaster, or Discord communities
- An unpublished draft or personal worldbuilding

Search for known community indices.

## Step 3: Contextual Similarity Analysis

Compare the user's description against known real-world projects:

- **MKUltra** (CIA mind control, 1953-1973)
- **Stargate Project** (US remote viewing)
- **Duga radar / Russian Woodpecker** (Soviet OTH radar, 1976-1989)
- **UVB-76 / The Buzzer** (Russian military channel)
- **Moscow Signal** (CIA microwave irradiation of US embassy)
- **The Conet Project** (numbers stations recordings)
- **Acoustic Kitty** (CIA cat spy program)
- **Igor Smirnov** (Soviet/Russian psychotronics researcher)

Identify which real elements the fictional concept borrows from. Users often mix 2-3 real projects into a fictional premise.

## Step 4: Language-Specific Searches

Try the concept name in:
- English (original)
- Chinese translation (provided by user or phonetic)
- Russian / Cyrillic transliteration
- Common misspellings (Glenkoff, Glenkow, Glynkov, etc.)

Use URL-encoded UTF-8 for non-Latin scripts.

## Step 5: Analyze the Name's Linguistic DNA

Fictional names often betray their artificial origin:
- **Mixed-language roots**: e.g., English "Glen" + Russian "-kov" = AI or amateur construction
- **Too-perfect narrative framing**: specific years (1984-1987), precise terminology ("nonverbal information interference"), and a catchy single-name codename
- **Missing peer context**: if the name appears nowhere in conjunction with the related real events, it is almost certainly fabricated

## Step 6: Deliver the Conclusion

Structure the final response as:

1. **Bottom line first**: real or fictional? (The most important takeaway)
2. **Evidence table**: what was searched, what was found, what was empty
3. **If fictional**: trace the likely origin (AI-generated? amateur worldbuilding? mixed-language coinage?)
4. **If partially real**: identify which real projects the description maps onto
5. **The "why no documents" answer**: if fictional, it's not hidden — it was never created. If claiming real-world suppression, note that true suppression still leaves traces (declassification, whistleblowers, FOIA requests, academic citations)

## Pitfalls to Avoid

- **Don't assume DuckDuckGo empty results mean "nothing exists"** DuckDuckGo often serves CAPTCHA or blank results from automated queries. Always confirm via Wikipedia API or other sources.
- **Don't ask the user for the source of the name until after you've done your search** you want to establish independent findings first.
- **Don't over-interpret search engine blocking** some sites block server IPs but the content exists. Focus on what you CAN access.
- **Don't confuse "no online presence" with "classified real project"** real classified projects that later become public always leave SOME paper trail (declassified documents, memoirs, academic speculation). A true zero-trace concept is almost certainly fictional.
