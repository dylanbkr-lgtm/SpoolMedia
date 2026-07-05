"""
Spool Media — Script Generation Engine
=======================================
Prototype that generates video scripts for faceless YouTube channels.
Uses OpenAI API when available, with a built-in offline fallback template engine.

Usage:
    python script_engine.py --channel channel-factfrenzy --topic "How octopuses have three hearts"
    python script_engine.py --channel channel-factfrenzy --topic "Ancient Rome" --format listicle --items 5
"""

import argparse
import json
import os
import random
import sys
import yaml
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Add the parent dir so we can import from stages
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Try to load OpenAI
try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

# Try to load the config
def load_config() -> dict:
    config_path = Path(__file__).resolve().parent.parent / "config" / "pipeline.json"
    with open(config_path) as f:
        return json.load(f)

def load_channels() -> dict:
    channels_path = Path(__file__).resolve().parent.parent / "config" / "channels.json"
    with open(channels_path) as f:
        data = json.load(f)
    return {ch["id"]: ch for ch in data["channels"]}

def load_templates() -> dict:
    templates_path = Path(__file__).resolve().parent.parent / "templates" / "script_templates.yaml"
    with open(templates_path) as f:
        return yaml.safe_load(f)


# =============================================================================
# SCRIPT STRUCTURES
# =============================================================================

SCRIPT_STRUCTURES = {
    "listicle": {
        "description": "A numbered list of surprising/educational facts",
        "typical_items": 5,
        "tone_guide": {
            "curious_surprising": "Use wonder and intrigue. Start each item with a hook like 'Did you know...' or 'Here's something crazy...'",
            "analytical_balanced": "Present each fact with context and source attribution. Stay objective.",
            "excited_energetic": "High energy, fast pacing. Use exclamation marks. Build anticipation for each item."
        }
    },
    "storytelling": {
        "description": "A narrative-driven deep dive into a topic",
        "typical_items": 1,
        "tone_guide": {
            "curious_surprising": "Frame as an unfolding mystery or discovery",
            "analytical_balanced": "Present multiple perspectives, cite sources, acknowledge uncertainty",
            "excited_energetic": "Dramatic pacing, vivid descriptions, emotional beats"
        }
    },
    "countdown": {
        "description": "Countdown from N to 1, building to the most impressive item",
        "typical_items": 10,
        "tone_guide": {
            "curious_surprising": "Tease each entry before revealing it",
            "analytical_balanced": "Brief but thorough context for each entry",
            "excited_energetic": "Build hype as the countdown progresses. Save the best for last."
        }
    }
}


# =============================================================================
# OFFLINE TEMPLATE ENGINE (fallback when no API key)
# =============================================================================

OFFLINE_INTROS = {
    "curious_surprising": [
        "You won't believe what we're about to tell you. Buckle up, because these facts will blow your mind.",
        "The world is full of surprises, and today we're uncovering some of the most mind-bending ones.",
        "Think you know everything? Think again. Here are some facts that will make you question reality."
    ],
    "analytical_balanced": [
        "Today we're taking a deep dive into a fascinating topic. Let's separate fact from fiction.",
        "Here's a comprehensive look at a subject that deserves more attention.",
        "Let's explore this topic with the nuance and depth it deserves."
    ],
    "excited_energetic": [
        "Get ready for the most exciting facts you'll hear all day! Let's GO!",
        "Hold onto your seats — these incredible facts are about to blow your mind!",
        "It's time for some absolutely WILD facts that will make your jaw drop!"
    ]
}

OFFLINE_HOOKS = {
    "curious_surprising": [
        "Here's something they don't teach you in school...",
        "What if everything you knew about this was wrong?",
        "This one fact will change how you see the world forever."
    ],
    "analytical_balanced": [
        "There's more to this story than meets the eye.",
        "Let's look at the evidence and find out what's really going on.",
        "This is a topic where the conventional wisdom may be wrong."
    ],
    "excited_energetic": [
        "Wait until you hear THIS!",
        "This is the most AMAZING thing you'll learn today!",
        "You are NOT ready for this fact!"
    ]
}

OFFLINE_OUTROS = [
    "Which of these facts surprised you the most? Let us know in the comments below!",
    "If you enjoyed this video, hit that like button and subscribe for more mind-blowing content!",
    "Thanks for watching! Share this video with a friend who needs to know this.",
    "Don't forget to turn on notifications so you never miss an upload!"
]


def generate_item(format_type: str, position: int, total: int, topic: str, tone: str) -> dict:
    """Generate a single list item / script segment."""
    if format_type == "listicle":
        display_pos = f"#{position}"
    elif format_type == "countdown":
        display_pos = f"Number {total - position + 1}"
    else:
        display_pos = f"Part {position}"

    return {
        "position": display_pos,
        "claim": f"[AI-generated claim about {topic} — item {position}]",
        "explanation": f"[Explanation of why this matters and its context within {topic}]",
        "source": "[Source attribution — requires verification]"
    }


def generate_offline_script(channel: dict, topic: str, format_type: str, items_count: int) -> dict:
    """Generate a script using the offline template engine."""
    tone = channel.get("tone", "curious_surprising")
    structure = SCRIPT_STRUCTURES.get(format_type, SCRIPT_STRUCTURES["listicle"])

    hooks = OFFLINE_HOOKS.get(tone, OFFLINE_HOOKS["curious_surprising"])
    intros = OFFLINE_INTROS.get(tone, OFFLINE_INTROS["curious_surprising"])

    script = {
        "channel_id": channel["id"],
        "channel_name": channel["name"],
        "topic": topic,
        "format": format_type,
        "tone": tone,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "generator": "offline-template-engine",
        "metadata": {
            "target_duration_sec": channel.get("target_duration_sec", 480),
            "estimated_word_count": 0,
            "estimated_duration_sec": 0
        },
        "segments": []
    }

    # Hook
    script["segments"].append({
        "type": "hook",
        "content": random.choice(hooks),
        "duration_sec": 8,
        "visual_style": "bold_text_animation"
    })

    # Intro
    script["segments"].append({
        "type": "intro",
        "content": random.choice(intros),
        "duration_sec": 12,
        "visual_style": "b_roll_with_voiceover"
    })

    # Items
    for i in range(items_count):
        item = generate_item(format_type, i + 1, items_count, topic, tone)
        script["segments"].append({
            "type": "item",
            "position": item["position"],
            "content": f"{item['position']}: {item['claim']}. {item['explanation']}",
            "source": item["source"],
            "duration_sec": 45 if format_type == "listicle" else 35,
            "visual_style": "image_with_voiceover"
        })

    # Outro
    script["segments"].append({
        "type": "outro",
        "content": random.choice(OFFLINE_OUTROS),
        "duration_sec": 10,
        "visual_style": "cta_endcard"
    })

    # Calculate estimates
    total_words = sum(len(s["content"].split()) for s in script["segments"])
    total_duration = sum(s["duration_sec"] for s in script["segments"])
    script["metadata"]["estimated_word_count"] = total_words
    script["metadata"]["estimated_duration_sec"] = total_duration

    return script


# =============================================================================
# AI-POWERED GENERATION (when OpenAI API key is set)
# =============================================================================

SYSTEM_PROMPT = """You are a professional video script writer for faceless YouTube channels.
Generate scripts that are engaging, factual, and optimized for voiceover delivery.
Each script segment must have a clear visual style annotation.
Use natural, conversational language that sounds great when read aloud.
Keep sentences short and punchy — aim for 150-160 words per minute speaking pace."""


def generate_ai_script(channel: dict, topic: str, format_type: str, items_count: int) -> dict:
    """Generate a script using OpenAI API."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("WARNING: No OPENAI_API_KEY set. Falling back to offline template engine.", file=sys.stderr)
        return generate_offline_script(channel, topic, format_type, items_count)

    if not OPENAI_AVAILABLE:
        print("WARNING: openai package not installed. Falling back to offline template engine.", file=sys.stderr)
        return generate_offline_script(channel, topic, format_type, items_count)

    config = load_config()
    llm_config = config.get("llm", {})
    tone = channel.get("tone", "curious_surprising")
    structure = SCRIPT_STRUCTURES.get(format_type, SCRIPT_STRUCTURES["listicle"])
    target_duration = channel.get("target_duration_sec", 480)

    user_prompt = f"""Write a {format_type}-style script for a faceless YouTube video.

Channel: {channel['name']}
Niche: {channel['niche']}
Tone: {tone} — {structure['tone_guide'].get(tone, 'Engaging and informative')}
Topic: {topic}
Target Duration: ~{target_duration} seconds ({target_duration * 150 // 60} words at speaking pace)
Number of items: {items_count}

Return ONLY valid JSON with this structure:
{{
  "segments": [
    {{
      "type": "hook|intro|item|outro",
      "content": "spoken text here",
      "duration_sec": 8,
      "visual_style": "bold_text_animation|b_roll_with_voiceover|image_with_voiceover|cta_endcard"
    }}
  ]
}}

Each segment's "content" should be the exact spoken script. For "item" segments, include the position marker (e.g. "#1:", "Number 3:") within the content."""

    try:
        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model=llm_config.get("model", "gpt-4o"),
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            temperature=llm_config.get("temperature", 0.7),
            max_tokens=llm_config.get("max_tokens", 4000),
            response_format={"type": "json_object"}
        )

        result = json.loads(response.choices[0].message.content)

        script = {
            "channel_id": channel["id"],
            "channel_name": channel["name"],
            "topic": topic,
            "format": format_type,
            "tone": tone,
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "generator": f"ai-{llm_config.get('model', 'gpt-4o')}",
            "metadata": {
                "target_duration_sec": target_duration,
                "estimated_word_count": sum(len(s["content"].split()) for s in result["segments"]),
                "estimated_duration_sec": sum(s.get("duration_sec", 30) for s in result["segments"]),
                "model": llm_config.get("model", "gpt-4o"),
                "temperature": llm_config.get("temperature", 0.7)
            },
            "segments": result["segments"]
        }

        return script

    except Exception as e:
        print(f"WARNING: AI generation failed ({e}). Falling back to offline template engine.", file=sys.stderr)
        return generate_offline_script(channel, topic, format_type, items_count)


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Generate a video script for a faceless YouTube channel")
    parser.add_argument("--channel", required=True, help="Channel ID from config/channels.json")
    parser.add_argument("--topic", required=True, help="Topic for the video")
    parser.add_argument("--format", choices=["listicle", "storytelling", "countdown"], help="Video format (overrides channel default)")
    parser.add_argument("--items", type=int, help="Number of items (overrides format default)")
    parser.add_argument("--output", "-o", help="Output file path (default: print to stdout)")
    parser.add_argument("--ai", action="store_true", help="Force AI generation even without API key check")
    args = parser.parse_args()

    channels = load_channels()
    if args.channel not in channels:
        print(f"ERROR: Unknown channel '{args.channel}'. Available: {', '.join(channels.keys())}", file=sys.stderr)
        sys.exit(1)

    channel = channels[args.channel]
    format_type = args.format or channel.get("format", "listicle")
    items_count = args.items or SCRIPT_STRUCTURES.get(format_type, SCRIPT_STRUCTURES["listicle"]).get("typical_items", 5)

    # Generate the script
    script = generate_ai_script(channel, args.topic, format_type, items_count)

    # Save or print
    output = json.dumps(script, indent=2)

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            f.write(output)
        print(f"Script saved to {output_path}", file=sys.stderr)
        
        # Also log
        log_dir = Path(__file__).resolve().parent.parent / "logs"
        log_dir.mkdir(exist_ok=True)
        log_file = log_dir / f"script_{channel['id']}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"
        with open(log_file, "w") as f:
            f.write(output)
        print(f"Logged to {log_file}", file=sys.stderr)
    else:
        print(output)


if __name__ == "__main__":
    main()