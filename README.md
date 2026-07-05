Spool Media — Video Pipeline
=============================

A modular, stage-based pipeline for producing faceless YouTube videos at scale.

## Setup

```bash
# Activate the Python virtual environment
source /home/team/shared/pipeline/venv/bin/activate

# Install PyYAML (for template loading)
pip install pyyaml

# Set your API key (required for AI-powered generation)
export OPENAI_API_KEY="sk-your-key-here"
```

## Quick Start

```bash
# List configured channels
python pipeline.py channels

# Generate a script using the offline template engine (no API key needed)
python pipeline.py generate --channel channel-factfrenzy --topic "How octopuses have three hearts"

# Generate a script directly with the script engine
python stages/script_engine.py --channel channel-factfrenzy --topic "Ancient Rome facts" --output output/test_script.json
```

## Pipeline Stages (planned)

| Stage | Status | Description |
|-------|--------|-------------|
| 1. Topic Research | 🔜 Planned | AI trend discovery + topic selection |
| 2. Script Writing | ✅ Prototype | AI + offline template engine |
| 3. Fact-Checking | 🔜 Planned | Automated claim verification |
| 4. Narration | 🔜 Planned | TTS voice generation |
| 5. Visuals | 🔜 Planned | AI image/video generation |
| 6. Video Assembly | 🔜 Planned | FFmpeg compositing |
| 7. Thumbnails | 🔜 Planned | Image + title overlay |
| 8. Title & Description | 🔜 Planned | SEO metadata |
| 9. Upload | 🔜 Planned | YouTube API upload |
| 10. Repurpose | 🔜 Planned | Shorts/TikTok/IG clips |
| 11. Analytics | 🔜 Planned | Performance tracking |

## Architecture

See `ARCHITECTURE.md` for full details.

## Required API Keys (for AI features)

- `OPENAI_API_KEY` — Script writing + narration (or use offline template engine)
- `ELEVENLABS_API_KEY` — Premium voice narration (optional)
- `YOUTUBE_API_CREDENTIALS` — Upload + analytics (optional)
- `PERPLEXITY_API_KEY` — Topic research + fact-checking (optional)