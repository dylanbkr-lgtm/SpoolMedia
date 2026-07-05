# Spool Media — Video Pipeline Architecture

## Overview
A modular, stage-based pipeline that produces faceless YouTube videos at scale.
Each stage is an independent module with a standard input/output interface, so
stages can be developed, tested, and replaced independently.

## Pipeline Stages

```
┌─────────────┐
│ Topic       │ ← AI research + trend analysis (needs web access / API key)
├─────────────┤
│ Script      │ ← AI script writing + formatting (needs LLM API)
├─────────────┤
│ Fact-Check  │ ← Automated claim verification (needs web search API)
├─────────────┤
│ Narration   │ ← TTS voice generation (needs ElevenLabs / OpenAI TTS)
├─────────────┤
│ Visuals     │ ← AI image/video generation (needs image gen API)
├─────────────┤
│ Assembly    │ ← FFmpeg video compositing (100% local)
├─────────────┤
│ Thumbnails  │ ← Thumbnail generation (needs image gen API)
├─────────────┤
│ Title/Desc  │ ← SEO metadata generation (needs LLM API)
├─────────────┤
│ Upload      │ ← YouTube API upload (needs YouTube OAuth)
├─────────────┤
│ Repurpose   │ ← Clip into Shorts/TikTok/IG (FFmpeg local)
├─────────────┤
│ Analytics   │ ← Performance dashboard (needs YouTube Data API)
└─────────────┘
```

## What Runs Locally (no API key required)
| Stage | Tool | Notes |
|-------|------|-------|
| Assembly | FFmpeg + Python | Video compositing, transitions, captions overlay |
| Repurpose | FFmpeg | Vertical clip extraction, aspect ratio conversion |
| Thumbnail composition | Pillow | Text overlay, layout, branding |

## What Needs External Services (API keys)
| Stage | Service | Why |
|-------|---------|-----|
| Topic Research | OpenAI / Perplexity / Google Trends API | Trend discovery |
| Script Writing | OpenAI / Claude / Gemini | LLM-powered script generation |
| Fact-Check | Perplexity / Google Custom Search | Verify claims |
| Narration | ElevenLabs / OpenAI TTS | Voice generation |
| Visuals | OpenAI DALL·E / Midjourney / Stable Diffusion | Scene generation |
| Thumbnails | DALL·E / Midjourney | Eye-catching images |
| Upload | YouTube Data API v3 | Publish to YouTube |
| Analytics | YouTube Data API v3 | Channel analytics |

## API Key Requirements (for the owner to provide)
1. `OPENAI_API_KEY` — for script writing + narration (GPT-4o + TTS)
2. `ELEVENLABS_API_KEY` — premium voice narration (or fallback to OpenAI TTS)
3. `YOUTUBE_API_CREDENTIALS` — OAuth2 JSON for upload + analytics
4. `PERPLEXITY_API_KEY` — topic research + fact-checking (optional, can use search)

## Conventions
- Every stage reads JSON from stdin and writes JSON to stdout
- Pipeline config is in `config/pipeline.json`
- Channel configs in `config/channels.json`
- Outputs go to `output/<video_id>/`
- Logs go to `logs/` with timestamps
- The orchestrator (`pipeline.py`) coordinates all stages