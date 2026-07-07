"""
Spool Media Pipeline — Repurpose Engine
=========================================
Stage 9 of the pipeline (cross-platform repurposing): takes a finished video
and produces Shorts, TikTok, and Instagram Reel versions.

All processing is done via FFmpeg — no API keys needed.

Usage:
    python repurpose_engine.py --video samples/unseen/demo_clip.mp4 \\
        --script samples/unseen/wifi_signal.json \\
        --output output/shorts/
"""

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional, List, Tuple

# Add parent to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stages import StageContext, PipelineStage


# =============================================================================
# Platform Configs
# =============================================================================

PLATFORM_CONFIGS = {
    "youtube_shorts": {
        "label": "YouTube Shorts",
        "resolution": (1080, 1920),        # 9:16 vertical
        "max_duration_sec": 60,
        "crop_mode": "center_crop",         # center crop from 16:9 to 9:16
        "file_suffix": "_shorts.mp4",
        "bitrate_video": "4M",
        "bitrate_audio": "128k",
    },
    "tiktok": {
        "label": "TikTok",
        "resolution": (1080, 1920),         # 9:16 vertical
        "max_duration_sec": 60,
        "crop_mode": "center_crop",
        "file_suffix": "_tiktok.mp4",
        "bitrate_video": "4M",
        "bitrate_audio": "128k",
    },
    "instagram_reel": {
        "label": "Instagram Reel",
        "resolution": (1080, 1920),         # 9:16 vertical
        "max_duration_sec": 90,
        "crop_mode": "center_crop",
        "file_suffix": "_ig_reel.mp4",
        "bitrate_video": "3.5M",
        "bitrate_audio": "128k",
    },
}


# =============================================================================
# Repurpose Engine
# =============================================================================

class RepurposeEngine:
    """Converts a finished video into Shorts/TikTok/Reel formats."""

    def __init__(self, output_dir: Path, font_path: str = ""):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.font_path = font_path or self._find_font()

    def _find_font(self) -> str:
        """Find an available font for captions."""
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        for path in candidates:
            if Path(path).exists():
                return path
        return ""

    def process(self, video_path: str, script_path: Optional[str] = None,
                platforms: Optional[List[str]] = None) -> dict:
        """Generate repurposed clips for each platform."""
        if platforms is None:
            platforms = list(PLATFORM_CONFIGS.keys())

        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Video not found: {video_path}")

        # Load script for metadata if available
        script = None
        if script_path:
            sp = Path(script_path)
            if sp.exists():
                with open(sp) as f:
                    script = json.load(f)

        # Determine clip segment: prefer hook (first 15s), or extract from metadata
        total_duration = self._get_duration(video_path)
        clip_start, clip_duration = self._find_best_segment(script, total_duration)

        results = {}
        for platform in platforms:
            if platform not in PLATFORM_CONFIGS:
                print(f"  [repurpose] Unknown platform: {platform}", file=sys.stderr)
                continue

            config = PLATFORM_CONFIGS[platform]
            print(f"  [repurpose] Processing {config['label']}...")

            output_path = self.output_dir / f"{video_path.stem}{config['file_suffix']}"
            duration = min(clip_duration, config["max_duration_sec"])

            try:
                self._render_clip(
                    video_path=video_path,
                    output_path=output_path,
                    start_time=clip_start,
                    duration=duration,
                    target_w=config["resolution"][0],
                    target_h=config["resolution"][1],
                    config=config,
                    platform=platform,
                )
                results[platform] = {
                    "output": str(output_path),
                    "duration": duration,
                    "resolution": f"{config['resolution'][0]}x{config['resolution'][1]}",
                    "size_bytes": output_path.stat().st_size,
                }
                print(f"    ✓ Saved: {output_path} ({output_path.stat().st_size // 1024} KB)")
            except Exception as e:
                print(f"    ✗ Failed: {e}", file=sys.stderr)
                results[platform] = {"error": str(e)}

        return results

    def _find_best_segment(self, script: Optional[dict],
                           total_duration: float) -> Tuple[float, float]:
        """Find the best segment to extract (hook/intro)."""
        # Default: first 20 seconds
        default_start = 0.0
        default_duration = min(20.0, total_duration)

        if not script:
            return default_start, default_duration

        segments = script.get("segments", [])
        if not segments:
            return default_start, default_duration

        # Accumulate time to find hook segment
        accumulated = 0.0
        for segment in segments:
            seg_duration = segment.get("duration_sec", 5)
            if segment.get("type") in ("hook", "intro"):
                return accumulated, min(seg_duration + 5, 60.0, total_duration)
            accumulated += seg_duration

        # Fallback: first segment
        return 0.0, min(segments[0].get("duration_sec", 15), 60.0, total_duration)

    def _render_clip(self, video_path: Path, output_path: Path,
                     start_time: float, duration: float,
                     target_w: int, target_h: int,
                     config: dict, platform: str):
        """Render a single platform clip using FFmpeg."""

        # Step 1: Extract and crop the segment to vertical
        # Input is 1920x1080 (16:9), output is 1080x1920 (9:16)
        # Crop center: take the middle 1080x1080 square, then scale to 1080x1920
        # OR crop the center 9:16 portion from the 16:9 source
        # 1920 * 9/16 = 1080 (width of 9:16 portion)
        # 1080 * 16/9 = 1920 (height of 9:16 portion)
        # Since 1920 > 1080, we crop width: take center 608px from 1920
        # Actually: for 16:9 → 9:16, we need to crop the width
        # Source: 1920x1080
        # Target: 1080x1920
        # Crop width: we want 1080/1920 * 1080 = 607.5 → crop 608 wide from center
        # Then pad top/bottom to reach 1920 height

        crop_w = int(target_w)  # 1080
        crop_h = int(target_w * 9 / 16)  # 1080 * 9/16 = 607.5
        # Center crop
        x_offset = (1920 - crop_w) // 2  # (1920 - 1080) / 2 = 420
        y_offset = (1080 - crop_h) // 2  # (1080 - 607) / 2 = 236

        # FFmpeg filter: crop → scale to target → pad to fill if needed → add captions
        # For vertical format, we crop a centered 1080x607 section, scale to 1080x1080,
        # then pad to 1080x1920

        filter_parts = [
            f"crop={crop_w}:{crop_h}:{x_offset}:{y_offset}",  # Crop center 1080x607
            f"scale={target_w}:-1",                            # Scale to 1080 wide
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=black@0",  # Letterbox
        ]

        # Add caption overlay if font is available
        if self.font_path and platform != "instagram_reel":
            # For Shorts/TikTok: bold caption in upper third
            filter_parts.append(
                f"drawtext=text='':fontfile={self.font_path}:fontsize=0:enable=0"
            )

        filter_chain = ",".join(filter_parts)

        # Simple vertical crop + scale
        subprocess.run([
            "ffmpeg", "-y",
            "-ss", str(start_time),
            "-i", str(video_path),
            "-t", str(duration),
            "-vf", f"crop={crop_w}:{crop_h}:{x_offset}:{y_offset},"
                   f"scale={target_w}:-2,"
                   f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=#0a0a0f",
            "-c:v", "libx264", "-preset", "medium",
            "-b:v", config["bitrate_video"],
            "-c:a", "aac", "-b:a", config["bitrate_audio"],
            "-pix_fmt", "yuv420p",
            str(output_path)
        ], capture_output=True, text=True, check=True)

    def _get_duration(self, video_path: Path) -> float:
        """Get video duration in seconds."""
        result = subprocess.run([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(video_path)
        ], capture_output=True, text=True, check=True)
        return float(result.stdout.strip())


class RepurposeStage(PipelineStage):
    """Stage 9: Generate Shorts/TikTok/Instagram versions."""

    def __init__(self):
        super().__init__("repurpose")

    def process(self, ctx: StageContext) -> StageContext:
        """Generate repurposed clips from the finished video."""
        if not ctx.assembly_path:
            raise ValueError("No assembly path. Run video assembly first.")

        output_dir = self._get_output_dir(ctx) / "shorts"
        output_dir.mkdir(parents=True, exist_ok=True)

        script_path = ctx.script_path
        engine = RepurposeEngine(output_dir)

        results = engine.process(
            video_path=ctx.assembly_path,
            script_path=script_path,
        )

        ctx.metadata["repurpose"] = results
        print(f"\n[repurpose] ✓ Generated {len(results)} platform clips:")
        for platform, info in results.items():
            label = PLATFORM_CONFIGS.get(platform, {}).get("label", platform)
            if "error" in info:
                print(f"  ✗ {label}: {info['error']}")
            else:
                print(f"  ✓ {label}: {info['output']} ({info['size_bytes'] // 1024} KB)")

        return ctx


# =============================================================================
# Standalone Usage
# =============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Repurpose a video for Shorts/TikTok/Instagram"
    )
    parser.add_argument("--video", "-v", required=True, help="Input video file")
    parser.add_argument("--script", "-s", help="Script JSON (for segment detection)")
    parser.add_argument("--output", "-o", default="output", help="Output directory")
    parser.add_argument("--platforms", "-p", nargs="+",
                        default=["youtube_shorts", "tiktok", "instagram_reel"],
                        help="Platforms to generate (default: all)")
    args = parser.parse_args()

    output_dir = Path(args.output)
    engine = RepurposeEngine(output_dir)

    print(f"[repurpose] Repurposing: {args.video}")
    results = engine.process(
        video_path=args.video,
        script_path=args.script,
        platforms=args.platforms,
    )

    print(f"\n✓ {len(results)} clips generated in {output_dir}:")
    for platform, info in results.items():
        label = PLATFORM_CONFIGS.get(platform, {}).get("label", platform)
        if "error" in info:
            print(f"  ✗ {label}: {info['error']}")
        else:
            print(f"  ✓ {label}: {info['output']}")


if __name__ == "__main__":
    main()