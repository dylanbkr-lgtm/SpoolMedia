"""
Spool Media Pipeline — Orchestrator
Coordinates all pipeline stages for video production.
"""

import argparse
import json
import sys
import uuid
from pathlib import Path
from datetime import datetime

# Add parent to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from stages import StageContext, PipelineStage
from stages.script_engine import generate_ai_script, load_channels, SCRIPT_STRUCTURES


class ScriptStage(PipelineStage):
    """Stage 2: Script generation (prototype)."""

    def __init__(self):
        super().__init__("script")

    def process(self, ctx: StageContext) -> StageContext:
        print(f"[pipeline] Stage: Script Generation — topic='{ctx.topic}' channel='{ctx.channel_id}'")
        channels = load_channels()
        channel = channels.get(ctx.channel_id)
        if not channel:
            raise ValueError(f"Unknown channel: {ctx.channel_id}")

        format_type = channel.get("format", "listicle")
        items_count = SCRIPT_STRUCTURES.get(format_type, SCRIPT_STRUCTURES["listicle"]).get("typical_items", 5)

        script = generate_ai_script(channel, ctx.topic, format_type, items_count)

        # Save script
        output_dir = self._get_output_dir(ctx)
        output_dir.mkdir(parents=True, exist_ok=True)
        script_path = output_dir / "script.json"
        with open(script_path, "w") as f:
            json.dump(script, f, indent=2)

        ctx.script_path = str(script_path)
        ctx.metadata["script"] = script
        print(f"[pipeline] Script saved to {script_path}")
        print(f"[pipeline] Estimated duration: {script['metadata']['estimated_duration_sec']}s, words: {script['metadata']['estimated_word_count']}")
        return ctx


def main():
    parser = argparse.ArgumentParser(description="Spool Media Pipeline Orchestrator")
    subparsers = parser.add_subparsers(dest="command", help="Pipeline command")

    # Generate a single video
    gen_parser = subparsers.add_parser("generate", help="Generate a video script")
    gen_parser.add_argument("--channel", required=True, help="Channel ID")
    gen_parser.add_argument("--topic", required=True, help="Video topic")

    # Run full pipeline (future)
    run_parser = subparsers.add_parser("run", help="Run the full pipeline for a video")
    run_parser.add_argument("--channel", required=True, help="Channel ID")
    run_parser.add_argument("--topic", required=True, help="Video topic")

    # List channels
    subparsers.add_parser("channels", help="List configured channels")

    args = parser.parse_args()

    if args.command == "channels":
        channels = load_channels()
        print(f"{'Channel ID':<25} {'Name':<20} {'Niche':<25} {'Format':<15}")
        print("-" * 85)
        for cid, ch in channels.items():
            print(f"{cid:<25} {ch['name']:<20} {ch['niche']:<25} {ch['format']:<15}")
        return

    if args.command in ("generate", "run"):
        # Generate just the script for now
        ctx = StageContext(
            video_id=str(uuid.uuid4())[:8],
            channel_id=args.channel,
            topic=args.topic
        )
        stage = ScriptStage()
        ctx = stage.process(ctx)

        print(f"\n[pipeline] ✓ Script generated. Video ID: {ctx.video_id}")
        print(f"[pipeline] Next stages: fact-check → narration → visuals → assembly → thumbnail → upload")
        return

    parser.print_help()


if __name__ == "__main__":
    main()