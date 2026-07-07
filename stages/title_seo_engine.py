"""
Spool Media Pipeline — Title & SEO Engine
===========================================
Stage 8 of the pipeline: generates YouTube-optimized titles, descriptions, tags,
and metadata from script/channel info.

Dual-mode: offline template engine + OpenAI API when key is available.

Usage:
    python title_seo_engine.py --script samples/unseen/wifi_signal.json
    python title_seo_engine.py --script samples/unseen/wifi_signal.json --api
"""

import argparse
import json
import os
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Add parent to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stages import StageContext, PipelineStage

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


# =============================================================================
# Title Patterns (Offline Template Mode)
# =============================================================================

TITLE_PATTERNS = {
    "curious_surprising": [
        "How {topic} Actually Works",
        "The Hidden Truth About {topic}",
        "What Nobody Tells You About {topic}",
        "The Real Story Behind {topic}",
        "You Won't Believe How {topic} Works",
        "Why {topic} Is Nothing Like You Thought",
        "The Surprising Science of {topic}",
        "How {topic} Changes Everything",
    ],
    "analytical_balanced": [
        "{topic}: The Complete Guide",
        "Understanding {topic} — A Deep Dive",
        "The Science of {topic} Explained",
        "Everything You Need to Know About {topic}",
        "{topic} — What the Evidence Shows",
        "How {topic} Really Works",
        "The Facts About {topic}",
    ],
    "excited_energetic": [
        "MIND-BLOWN: The Truth About {topic}!",
        "This Is How {topic} Actually Works! 🤯",
        "Wait Until You See How {topic} Works!",
        "INSANE: The Hidden World of {topic}!",
        "The Most Amazing Facts About {topic}!",
        "SHOCKING: What {topic} Does to Your Brain!",
    ],
    "default": [
        "How {topic} Actually Works",
        "{topic} Explained",
        "The Truth About {topic}",
    ],
}


# Hook-based patterns (when the script has a strong hook)
HOOK_TITLE_PATTERNS = [
    '"{hook}" — The Story of {topic}',
    "{hook} | {topic} Explained",
    "{hook} 🧠 {topic}",
    "{topic}: {hook}",
]


# =============================================================================
# Description Templates
# =============================================================================

DESCRIPTION_TEMPLATES = {
    "curious_surprising": """{topic} — it's not what you think. In this video, we uncover the hidden side of something you experience every day.

🔍 What you'll discover:
• The science you never knew
• Why things work the way they do
• What experts don't tell you

🎬 About The Unseen:
We reveal the hidden systems and invisible forces behind everyday life. From the WiFi in your home to the bacteria on your skin — nothing is as simple as it seems.

📌 Key moments:
{timestamps}

💬 Which fact surprised you the most? Let us know in the comments!

🔔 Subscribe for more: https://www.youtube.com/@TheUnseen

#TheUnseen #HiddenScience #{hashtag1} #{hashtag2} #{hashtag3}
""",
    "analytical_balanced": """A deep dive into {topic}.

In this video, we examine the evidence, explore the mechanics, and separate fact from fiction. Whether you're a curious beginner or an experienced enthusiast, there's something here for you.

📋 What we cover:
• The fundamentals
• The latest research
• Common misconceptions

🔬 About this channel:
The Unseen explores the hidden systems and invisible forces that shape our world — with depth, accuracy, and curiosity.

⏱️ Timestamps:
{timestamps}

📚 Sources & further reading available in the comments.

#TheUnseen #DeepDive #{hashtag1} #{hashtag2} #{hashtag3}
""",
    "excited_energetic": """Get ready to have your mind BLOWN by {topic}! 🚀

The things they DON'T teach you in school... the secrets hiding in plain sight... we're revealing ALL of it in this video.

⚡ Here's what's coming:
• Facts that will SHOCK you
• Science that sounds like fiction
• Revelations you'll want to share

👇 Drop a 🔥 in the comments if you learned something new!

Don't forget to SUBSCRIBE and hit the bell 🔔 — we post mind-blowing content every week!

#TheUnseen #MindBlown #{hashtag1} #{hashtag2} #{hashtag3}
""",
    "default": """A fascinating look at {topic}.

In this episode of The Unseen, we explore the hidden systems and invisible forces that shape our everyday lives.

#TheUnseen #{hashtag1} #{hashtag2}
""",
}


# =============================================================================
# Tag Suggestions
# =============================================================================

TAG_SUGGESTIONS = {
    "base_tags": [
        "the unseen", "hidden systems", "invisible forces",
        "engineering explained", "how things work", "educational",
        "science explained", "documentary", "faceless youtube channel",
    ],
    "niche_tags": {
        "hidden-systems-engineering": [
            "engineering", "how it works", "everyday engineering",
            "hidden technology", "systems thinking",
        ],
        "educational-facts": [
            "facts", "interesting facts", "mind blowing facts",
            "did you know", "trivia",
        ],
        "commentary-analysis": [
            "analysis", "deep dive", "commentary",
            "explained", "essay",
        ],
        "science-mindblown": [
            "science", "physics", "chemistry", "space",
            "biology", "mind blown",
        ],
    },
    # Topic keyword → additional tags
    "topic_tags": {
        "wifi": ["wifi", "wireless", "radio waves", "internet", "technology"],
        "bacteria": ["bacteria", "microbiology", "skin microbiome", "germs", "health"],
        "engineering": ["engineering", "infrastructure", "design", "architecture"],
        "sky": ["atmosphere", "sky", "light", "optics", "physics"],
        "mall": ["architecture", "construction", "shopping", "building systems"],
        "electricity": ["electricity", "power grid", "energy", "electrical"],
        "water": ["water", "plumbing", "infrastructure", "city systems"],
        "bridge": ["bridge", "structural engineering", "construction"],
        "coding": ["coding", "programming", "software", "computer science"],
        "plane": ["aviation", "airplane", "flight", "aerospace"],
    }
}


# =============================================================================
# SEO Generator (Offline Template Mode)
# =============================================================================

class SEOGenerator:
    """Generates YouTube SEO metadata from script/channel info."""

    def __init__(self):
        self.config = self._load_config()

    def _load_config(self) -> dict:
        config_path = Path(__file__).resolve().parent.parent / "config" / "pipeline.json"
        with open(config_path) as f:
            return json.load(f)

    def generate(self, script: dict, channel: Optional[dict] = None) -> dict:
        """Generate title, description, tags from script."""
        topic = script.get("topic", "")
        tone = script.get("tone", "default")
        channel_name = script.get("channel_name", "The Unseen")
        niche = (channel or {}).get("niche", "hidden-systems-engineering")
        format_type = script.get("format", "storytelling")

        # 1. Generate titles
        titles = self._generate_titles(topic, tone, script)

        # 2. Generate description
        description = self._generate_description(topic, tone, script, channel_name)

        # 3. Generate tags
        tags = self._generate_tags(topic, niche)

        # 4. Generate timestamps from segments
        timestamps = self._generate_timestamps(script, channel_name)

        result = {
            "channel_name": channel_name,
            "topic": topic,
            "format": format_type,
            "tone": tone,
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "title_suggestions": titles,
            "selected_title": titles[0] if titles else topic,
            "description": description,
            "tags": tags,
            "hashtags": [t.replace(" ", "") for t in tags[:5]],
            "timestamps": timestamps,
            "generator": "offline-seo-template",
        }

        return result

    def _generate_titles(self, topic: str, tone: str, script: dict) -> list:
        """Generate YouTube title suggestions."""
        patterns = TITLE_PATTERNS.get(tone, TITLE_PATTERNS["default"])

        # Get hook text if available
        hook = ""
        for segment in script.get("segments", []):
            if segment.get("type") == "hook":
                hook = segment.get("content", "")
                # Trim long hooks
                if len(hook) > 60:
                    hook = hook[:57] + "..."
                break

        titles = []
        for pattern in patterns:
            # Avoid "How How X Actually Works" pattern
            full_title = pattern.format(topic=topic)
            words = full_title.split()
            if len(words) >= 2 and words[0].lower() == words[1].lower():
                continue
            if len(full_title) <= 100:  # YouTube title limit
                titles.append(full_title)

        # Add hook-based titles
        if hook:
            for pattern in HOOK_TITLE_PATTERNS:
                title = pattern.format(hook=hook, topic=topic)
                if len(title) <= 100:
                    titles.append(title)

        # Deduplicate and limit
        seen = set()
        unique = []
        for t in titles:
            if t not in seen:
                seen.add(t)
                unique.append(t)
                if len(unique) >= 5:
                    break

        return unique or [f"How {topic} Actually Works"]

    def _generate_description(self, topic: str, tone: str, script: dict,
                               channel_name: str) -> str:
        """Generate YouTube description."""
        template = DESCRIPTION_TEMPLATES.get(tone, DESCRIPTION_TEMPLATES["default"])

        # Generate timestamps
        timestamps = self._generate_timestamps(script, channel_name)

        # Hashtags from topic
        topic_lower = topic.lower()
        hashtags = ["HiddenScience"]
        for word in topic_lower.split()[:3]:
            word_clean = word.strip("—,.'\"!?")
            if word_clean and len(word_clean) > 2:
                hashtags.append(word_clean.capitalize())

        # Pick the first niche tag as additional hashtag
        niche = script.get("format", "educational")
        hashtag3_map = {
            "storytelling": "HowItWorks",
            "listicle": "AmazingFacts",
            "countdown": "MindBlown",
        }
        hashtag3 = hashtag3_map.get(script.get("format", ""), "Educational")

        description = template.format(
            topic=topic,
            timestamps=timestamps,
            hashtag1=hashtags[0] if len(hashtags) > 0 else "Science",
            hashtag2=hashtags[1] if len(hashtags) > 1 else "Explained",
            hashtag3=hashtag3,
        )

        return description

    def _generate_tags(self, topic: str, niche: str) -> list:
        """Generate YouTube tags."""
        tags = list(TAG_SUGGESTIONS["base_tags"])

        # Add niche-specific tags
        niche_tags = TAG_SUGGESTIONS["niche_tags"].get(niche, [])
        tags.extend(niche_tags)

        # Add topic-specific tags
        topic_lower = topic.lower()
        for keyword, keyword_tags in TAG_SUGGESTIONS["topic_tags"].items():
            if keyword in topic_lower:
                tags.extend(keyword_tags)

        # Add topic words as tags
        for word in topic_lower.split()[:5]:
            word_clean = word.strip("—,.'\"!?")
            if word_clean and len(word_clean) > 2 and word_clean not in tags:
                tags.append(word_clean)

        # Deduplicate and limit
        seen = set()
        unique = []
        for t in tags:
            t_lower = t.lower()
            if t_lower not in seen:
                seen.add(t_lower)
                unique.append(t)
                if len(unique) >= 20:
                    break

        return unique

    def _generate_timestamps(self, script: dict, channel_name: str) -> str:
        """Generate timestamp markers from script segments."""
        timestamps = []
        current_time = 0

        for segment in script.get("segments", []):
            seg_type = segment.get("type", "")
            duration = segment.get("duration_sec", 5)
            content = segment.get("content", "")
            position = segment.get("position", "")

            if seg_type in ("hook", "intro", "item") and content:
                minutes = int(current_time // 60)
                seconds = int(current_time % 60)
                label = position if position else seg_type.capitalize()
                # Truncate label
                short_content = content[:60].replace("\n", " ").strip()
                timestamps.append(f"  {minutes}:{seconds:02d} - {label}: {short_content}")

            current_time += duration

        return "\n".join(timestamps[:10]) if timestamps else "No timestamps available"


# =============================================================================
# AI-Powered Generation (OpenAI)
# =============================================================================

def generate_ai_seo(script: dict, channel: Optional[dict] = None) -> dict:
    """Generate SEO metadata using OpenAI."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key or not OPENAI_AVAILABLE:
        print("WARNING: No OPENAI_API_KEY or openai package. Using offline mode.", file=sys.stderr)
        gen = SEOGenerator()
        return gen.generate(script, channel)

    config_path = Path(__file__).resolve().parent.parent / "config" / "pipeline.json"
    with open(config_path) as f:
        config = json.load(f)
    llm_config = config.get("llm", {})

    topic = script.get("topic", "")
    tone = script.get("tone", "curious_surprising")

    # Build script summary for the prompt
    segments_text = "\n".join(
        f"  [{s.get('type', 'segment')}] {s.get('content', '')[:100]}"
        for s in script.get("segments", [])[:5]
    )

    prompt = f"""Generate YouTube SEO metadata for a faceless video.

Channel: {script.get('channel_name', 'The Unseen')}
Topic: {topic}
Tone: {tone}
Format: {script.get('format', 'educational')}

Script highlights:
{segments_text}

Return ONLY JSON:
{{
  "title_suggestions": ["title 1", "title 2", "title 3"],
  "description": "full description with timestamps and CTAs",
  "tags": ["tag1", "tag2", ...]
}}"""

    try:
        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model=llm_config.get("model", "gpt-4o"),
            messages=[
                {"role": "system", "content": "You are a YouTube SEO specialist. Generate optimized titles, descriptions, and tags."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            response_format={"type": "json_object"}
        )

        result = json.loads(response.choices[0].message.content)

        gen = SEOGenerator()
        tags = gen._generate_tags(topic, (channel or {}).get("niche", ""))
        timestamps = gen._generate_timestamps(script, script.get("channel_name", ""))

        return {
            "channel_name": script.get("channel_name", "The Unseen"),
            "topic": topic,
            "format": script.get("format", ""),
            "tone": tone,
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "title_suggestions": result.get("title_suggestions", [f"How {topic} Actually Works"]),
            "selected_title": result.get("title_suggestions", [topic])[0] if result.get("title_suggestions") else topic,
            "description": result.get("description", ""),
            "tags": tags + result.get("tags", []),
            "hashtags": [t.replace(" ", "") for t in tags[:5]],
            "timestamps": timestamps,
            "generator": f"ai-{llm_config.get('model', 'gpt-4o')}",
        }

    except Exception as e:
        print(f"WARNING: AI SEO generation failed ({e}). Using offline mode.", file=sys.stderr)
        gen = SEOGenerator()
        return gen.generate(script, channel)


# =============================================================================
# SEO Stage
# =============================================================================

class SEOStage(PipelineStage):
    """Stage 8: Generate SEO metadata."""

    def __init__(self):
        super().__init__("seo")

    def process(self, ctx: StageContext) -> StageContext:
        """Generate SEO metadata from the script."""
        if not ctx.script_path:
            raise ValueError("No script path in context.")

        with open(ctx.script_path) as f:
            script = json.load(f)

        channels_path = Path(__file__).resolve().parent.parent / "config" / "channels.json"
        channels = {}
        if channels_path.exists():
            with open(channels_path) as f:
                data = json.load(f)
                channels = {ch["id"]: ch for ch in data.get("channels", [])}

        channel = channels.get(ctx.channel_id)
        seo_data = generate_ai_seo(script, channel)

        output_dir = self._get_output_dir(ctx)
        output_dir.mkdir(parents=True, exist_ok=True)

        seo_path = output_dir / "seo_metadata.json"
        with open(seo_path, "w") as f:
            json.dump(seo_data, f, indent=2)

        ctx.metadata["seo"] = seo_data
        print(f"\n[seo] ✓ SEO metadata saved to {seo_path}")
        print(f"[seo] Selected title: {seo_data['selected_title']}")
        print(f"[seo] Title suggestions: {len(seo_data['title_suggestions'])}")
        print(f"[seo] Tags: {len(seo_data['tags'])}")
        print(f"[seo] Generator: {seo_data['generator']}")

        return ctx


# =============================================================================
# Standalone Usage
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Generate YouTube SEO metadata")
    parser.add_argument("--script", "-s", required=True, help="Path to script JSON")
    parser.add_argument("--output", "-o", help="Output path for SEO JSON")
    parser.add_argument("--api", action="store_true", help="Force OpenAI generation")
    args = parser.parse_args()

    script_path = Path(args.script)
    if not script_path.exists():
        print(f"ERROR: Script not found: {script_path}", file=sys.stderr)
        sys.exit(1)

    with open(script_path) as f:
        script = json.load(f)

    if args.api:
        seo = generate_ai_seo(script)
    else:
        gen = SEOGenerator()
        seo = gen.generate(script)

    output = json.dumps(seo, indent=2)

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            f.write(output)
        print(f"SEO metadata saved to {output_path}", file=sys.stderr)
    else:
        print(output)


if __name__ == "__main__":
    main()