"""
Spool Media Pipeline — Video Assembly Engine
==============================================
Stage 6 of the pipeline: combines narration, visuals, captions, and music
into a finished video file using FFmpeg + Pillow.

Generates:
  - Scene backgrounds (gradients, shapes from visual plan)
  - Ken Burns effect on still images
  - Animated captions synced to narration timing
  - Background music track (generated sine tones)
  - Final MP4 output

Usage:
    python video_assembly.py --script samples/unseen/wifi_signal.json \\
        --narration output/unseen/narration/full_narration.mp3 \\
        --visual-plan samples/unseen/visual_plan.json \\
        --output output/demo_video.mp4
"""

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional, List, Tuple

# Add parent to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stages import StageContext, PipelineStage

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    PILLOW_AVAILABLE = True
except ImportError:
    PILLOW_AVAILABLE = False


# =============================================================================
# Background Generation
# =============================================================================

class BackgroundGenerator:
    """Generates background images/video for scenes using Pillow + FFmpeg."""

    WIDTH = 1920
    HEIGHT = 1080
    FPS = 30

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_gradient_bg(self, scene_num: int, duration_sec: float,
                             colors: Optional[List[str]] = None) -> str:
        """Generate an animated gradient background video."""
        if colors is None:
            colors = ["#0a1628", "#1a2744", "#0d1f3c"]

        # Create a static gradient image first
        img_path = self.output_dir / f"scene_{scene_num:03d}_bg.png"
        self._create_gradient_image(str(img_path), colors)

        # Create Ken Burns zoom video from the gradient image
        video_path = self.output_dir / f"scene_{scene_num:03d}_bg.mp4"
        self._ken_burns_zoom(str(img_path), str(video_path), duration_sec, zoom=1.05)
        return str(video_path)

    def generate_dark_bg(self, scene_num: int, duration_sec: float) -> str:
        """Generate a solid dark background for endcards."""
        video_path = self.output_dir / f"scene_{scene_num:03d}_dark.mp4"
        subprocess.run([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"color=c=#0a0a0f:s={self.WIDTH}x{self.HEIGHT}:d={duration_sec}:r={self.FPS}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            str(video_path)
        ], capture_output=True)
        return str(video_path)

    def generate_scene_image(self, scene_num: int, duration_sec: float,
                             style: str = "wireless") -> str:
        """Generate a themed background image for a scene."""
        img_path = self.output_dir / f"scene_{scene_num:03d}_content.png"
        img = Image.new("RGB", (self.WIDTH, self.HEIGHT), (10, 22, 50))
        draw = ImageDraw.Draw(img)

        if "wireless" in style.lower() or "signal" in style.lower() or "wave" in style.lower():
            # Draw WiFi-like concentric waves
            cx, cy = self.WIDTH // 2, self.HEIGHT // 2
            for r in range(100, min(self.WIDTH, self.HEIGHT) // 2, 40):
                alpha = max(10, 60 - (r - 100) // 10)
                color = (30, 100 + (r % 60), 180, alpha)
                draw.ellipse([cx - r, cy - r, cx + r, cy + r],
                             outline=color, width=3)
                # Add dots on the waves (WiFi arc)
                for angle in range(-60, 61, 30):
                    rad = math.radians(angle)
                    dx = int((r - 5) * math.cos(rad))
                    dy = int((r - 5) * math.sin(rad))
                    draw.ellipse([cx + dx - 3, cy + dy - 3, cx + dx + 3, cy + dy + 3],
                                 fill=(100, 180, 255))

        elif "abstract" in style.lower() or "tech" in style.lower():
            # Grid pattern
            for x in range(0, self.WIDTH, 60):
                draw.line([(x, 0), (x, self.HEIGHT)], fill=(30, 50, 80), width=1)
            for y in range(0, self.HEIGHT, 60):
                draw.line([(0, y), (self.WIDTH, y)], fill=(30, 50, 80), width=1)
            # Glowing dots at intersections
            for x in range(0, self.WIDTH, 120):
                for y in range(0, self.HEIGHT, 120):
                    draw.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(60, 120, 200))

        else:
            # Soft radial gradient fallback
            for i in range(self.HEIGHT):
                shade = int(15 + 10 * (i / self.HEIGHT))
                draw.line([(0, i), (self.WIDTH, i)], fill=(shade, shade + 10, shade + 20))

        img.save(str(img_path), quality=95)
        # Create video with Ken Burns zoom
        video_path = self.output_dir / f"scene_{scene_num:03d}_content.mp4"
        self._ken_burns_zoom(str(img_path), str(video_path), duration_sec)
        return str(video_path)

    def _create_gradient_image(self, path: str, colors: List[str]):
        """Create a smooth gradient image from hex colors."""
        img = Image.new("RGB", (self.WIDTH, self.HEIGHT))
        for y in range(self.HEIGHT):
            ratio = y / self.HEIGHT
            # Simple vertical gradient between colors
            num_colors = len(colors)
            color_idx = min(int(ratio * (num_colors - 1)), num_colors - 2)
            local_ratio = (ratio * (num_colors - 1)) - color_idx

            c1 = self._hex_to_rgb(colors[color_idx])
            c2 = self._hex_to_rgb(colors[min(color_idx + 1, num_colors - 1)])

            r = int(c1[0] * (1 - local_ratio) + c2[0] * local_ratio)
            g = int(c1[1] * (1 - local_ratio) + c2[1] * local_ratio)
            b = int(c1[2] * (1 - local_ratio) + c2[2] * local_ratio)

            for x in range(self.WIDTH):
                img.putpixel((x, y), (r, g, b))

        # Add subtle noise/texture
        noise = Image.effect_noise((self.WIDTH, self.HEIGHT), 8)
        noise = noise.convert("RGB")
        img = Image.blend(img, noise, 0.03)

        img.save(path, quality=95)

    def _ken_burns_zoom(self, input_img: str, output_video: str,
                        duration: float, zoom: float = 1.08):
        """Create a Ken Burns slow zoom effect from a still image."""
        w, h = self.WIDTH, self.HEIGHT
        # FFmpeg zoompan filter: zoom from 1 to zoom over duration
        zoompan = (
            f"zoompan=z='min(zoom+0.001,{zoom})':"
            f"d={int(duration * self.FPS)}:"
            f"x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':"
            f"s={w}x{h}:fps={self.FPS}"
        )
        subprocess.run([
            "ffmpeg", "-y",
            "-loop", "1", "-i", input_img,
            "-vf", f"{zoompan},format=yuv420p",
            "-c:v", "libx264", "-preset", "ultrafast", "-t", str(duration),
            str(output_video)
        ], capture_output=True)

    @staticmethod
    def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
        hex_color = hex_color.lstrip("#")
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))


# =============================================================================
# Caption / Subtitle Generation
# =============================================================================

class CaptionGenerator:
    """Generates animated subtitle/caption overlays timed to narration."""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_ass_subtitles(self, scenes: list, total_duration: float) -> str:
        """Generate an Advanced SubStation Alpha (ASS) subtitle file with styling."""
        ass_path = self.output_dir / "captions.ass"
        current_time = 0.0

        lines = [
            "[Script Info]",
            "Title: Spool Media Captions",
            "ScriptType: v4.00+",
            "WrapStyle: 0",
            "PlayResX: 1920",
            "PlayResY: 1080",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding",
            "Style: Main,Arial,56,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
            "-1,0,0,0,100,100,0,0,1,2,1,2,200,200,100,1",
            "Style: Hook,Arial,72,&H00FFD700,&H000000FF,&H00000000,&H80000000,"
            "-1,0,0,0,100,100,0,0,1,3,2,5,200,200,200,1",
            "Style: Outro,Arial,48,&H00CCCCCC,&H000000FF,&H00000000,&H80000000,"
            "-1,0,0,0,100,100,0,0,1,2,1,8,200,200,100,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
        ]

        for scene in scenes:
            seg_type = scene.get("segment_type", "item")
            duration = scene.get("duration_sec", 5)
            caption_text = scene.get("caption") or scene.get("narration_text", "")
            start_time = current_time
            end_time = current_time + duration

            # Choose style based on segment type
            if seg_type == "hook":
                style = "Hook"
            elif seg_type == "outro":
                style = "Outro"
            else:
                style = "Main"

            # For items with narration, show the caption for the first few seconds
            # then fade to no text for the rest (subtle approach)
            if seg_type == "item" and duration > 8:
                # Show caption for first 6 seconds
                cap_end = min(start_time + 6, end_time)
                if caption_text:
                    lines.append(
                        f"Dialogue: 0,{self._fmt_time(start_time)},{self._fmt_time(cap_end)},"
                        f"{style},,0,0,0,,{{\\an2\\fad(300,500)}}{caption_text}"
                    )
            elif caption_text:
                lines.append(
                    f"Dialogue: 0,{self._fmt_time(start_time)},{self._fmt_time(end_time)},"
                    f"{style},,0,0,0,,{{\\an2\\fad(300,300)}}{caption_text}"
                )

            current_time = end_time

        with open(ass_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        return str(ass_path)

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        """Format seconds to ASS time format H:MM:SS.cc"""
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        cs = int((seconds % 1) * 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


# =============================================================================
# Background Music Generation
# =============================================================================

class MusicGenerator:
    """Generates a simple background music track using FFmpeg audio synthesis."""

    @staticmethod
    def generate(output_path: Path, duration_sec: float) -> str:
        """Generate a subtle ambient background track."""
        # Use FFmpeg to create a layered ambient pad
        # Layer 1: Low sine wave (bass pad)
        # Layer 2: Soft filtered noise (atmosphere)

        # Simple ambient pad using sine waves at multiple frequencies
        filter_complex = (
            f"aevalsrc=exprs='sin(2*PI*55*t)*0.15 + sin(2*PI*82.5*t)*0.08 + "
            f"sin(2*PI*110*t)*0.05':d={duration_sec}:s=44100 [low];"
            f"aevalsrc=exprs='sin(2*PI*220*t)*0.02*sin(2*PI*0.1*t) + "
            f"sin(2*PI*330*t)*0.01':d={duration_sec}:s=44100 [mid];"
            f"[low][mid]amix=inputs=2:duration=first,"
            f"volume=0.3[a]"
        )

        subprocess.run([
            "ffmpeg", "-y",
            "-filter_complex", filter_complex,
            "-map", "[a]", "-ac", "2",
            "-codec:a", "libmp3lame", "-b:a", "128k",
            str(output_path)
        ], capture_output=True)

        return str(output_path)


# =============================================================================
# Video Assembly Stage
# =============================================================================

class VideoAssemblyStage(PipelineStage):
    """Stage 6: Compose final video from narration, visuals, captions, music."""

    WIDTH = 1920
    HEIGHT = 1080
    FPS = 30

    def __init__(self):
        super().__init__("video_assembly")

    def process(self, ctx: StageContext) -> StageContext:
        """Assemble the final video."""
        if not ctx.script_path:
            raise ValueError("No script path in context")
        if not ctx.narration_path:
            raise ValueError("No narration path in context. Run narration stage first.")

        with open(ctx.script_path) as f:
            script = json.load(f)

        # Load or build visual plan
        visual_plan_path = ctx.metadata.get("visual_plan_path")
        if visual_plan_path:
            with open(visual_plan_path) as f:
                visual_plan = json.load(f)
            scenes = visual_plan.get("scenes", [])
        else:
            # Build simple scenes from script
            scenes = [{
                "scene_number": i + 1,
                "segment_type": s.get("type", "item"),
                "duration_sec": s.get("duration_sec", 10),
                "visual_style": s.get("visual_style", "b_roll_with_voiceover"),
                "caption": s.get("content", ""),
                "narration_text": s.get("content", ""),
                "stock_footage_query": "abstract tech background"
            } for i, s in enumerate(script.get("segments", []))]

        output_dir = self._get_output_dir(ctx)
        output_dir.mkdir(parents=True, exist_ok=True)
        temp_dir = output_dir / "assembly_temp"
        temp_dir.mkdir(exist_ok=True)

        print(f"[video_assembly] Composing video: {script.get('topic', 'unknown')}")
        print(f"[video_assembly] {len(scenes)} scenes, ~{sum(s['duration_sec'] for s in scenes)}s total")

        bg_gen = BackgroundGenerator(temp_dir)
        cap_gen = CaptionGenerator(temp_dir)
        music_gen = MusicGenerator()

        # Phase 1: Generate background videos for each scene
        scene_videos = []
        for i, scene in enumerate(scenes):
            duration = scene.get("duration_sec", 5)
            style = scene.get("visual_style", "")
            stock_query = scene.get("stock_footage_query", "")

            print(f"  Scene {i+1}: Generating background ({style}, {duration}s)...")

            if style == "cta_endcard":
                bg_path = bg_gen.generate_dark_bg(i + 1, duration)
            elif style == "bold_text_animation":
                bg_path = bg_gen.generate_gradient_bg(i + 1, duration,
                                                      ["#0a1628", "#1a2744", "#0d1f3c"])
            elif style in ("image_with_voiceover", "ai_image_or_stock"):
                bg_path = bg_gen.generate_scene_image(i + 1, duration, stock_query or "")
            else:
                bg_path = bg_gen.generate_gradient_bg(i + 1, duration)

            scene_videos.append(bg_path)

        # Phase 2: Generate captions
        ass_path = cap_gen.generate_ass_subtitles(scenes,
                                                  sum(s["duration_sec"] for s in scenes))
        print(f"  Captions: {ass_path}")

        # Phase 3: Generate background music
        total_duration = sum(s["duration_sec"] for s in scenes)
        music_path = temp_dir / "background_music.mp3"
        music_gen.generate(music_path, total_duration)
        print(f"  Music: {music_path}")

        # Phase 4: Concatenate all scene videos
        concat_path = temp_dir / "scenes_concat.txt"
        with open(concat_path, "w") as f:
            for v in scene_videos:
                f.write(f"file '{v}'\n")

        raw_concat = temp_dir / "scenes_combined.mp4"
        print(f"  Concatenating {len(scene_videos)} scenes...")
        result = subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(concat_path),
            "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
            str(raw_concat)
        ], capture_output=True, text=True)
        if result.returncode != 0:
            print(f"  FFmpeg concat error: {result.stderr[:500]}", file=sys.stderr)
            raise RuntimeError(f"FFmpeg concat failed: {result.stderr[:200]}")

        # Phase 5: Overlay narration, captions, and background music
        final_video = output_dir / "final_video.mp4"

        has_narration = (ctx.narration_path and 
                         Path(ctx.narration_path).exists() and 
                         Path(ctx.narration_path).stat().st_size > 1000)

        if has_narration:
            print(f"  Overlaying captions + narration + music...")
            result = subprocess.run([
                "ffmpeg", "-y",
                "-i", str(raw_concat),
                "-i", str(ctx.narration_path),
                "-i", str(music_path),
                "-filter_complex",
                f"[0:v]subtitles={ass_path}[vid];"
                f"[1:a][2:a]amix=inputs=2:duration=first:weights=1 0.15[audio]",
                "-map", "[vid]", "-map", "[audio]",
                "-c:v", "libx264", "-preset", "medium", "-crf", "22",
                "-c:a", "aac", "-b:a", "192k",
                "-pix_fmt", "yuv420p",
                str(final_video)
            ], capture_output=True, text=True)
            if result.returncode != 0:
                print(f"  FFmpeg final error: {result.stderr[:500]}", file=sys.stderr)
                raise RuntimeError(f"FFmpeg final composition failed: {result.stderr[:200]}")
        else:
            print(f"  Overlaying captions + music (no narration)...")
            result = subprocess.run([
                "ffmpeg", "-y",
                "-i", str(raw_concat),
                "-i", str(music_path),
                "-filter_complex",
                f"[0:v]subtitles={ass_path}[vid]",
                "-map", "[vid]", "-map", "1:a",
                "-c:v", "libx264", "-preset", "medium", "-crf", "22",
                "-c:a", "aac", "-b:a", "128k",
                "-pix_fmt", "yuv420p",
                str(final_video)
            ], capture_output=True, text=True)
            if result.returncode != 0:
                print(f"  FFmpeg final error: {result.stderr[:500]}", file=sys.stderr)
                raise RuntimeError(f"FFmpeg final composition failed: {result.stderr[:200]}")

        ctx.assembly_path = str(final_video)

        # Clean up temp files
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)

        # Get final file size
        file_size = final_video.stat().st_size
        print(f"\n[video_assembly] ✓ Video complete: {final_video}")
        print(f"[video_assembly]   Size: {file_size / 1024 / 1024:.1f} MB")
        print(f"[video_assembly]   Duration: ~{total_duration}s")

        ctx.metadata["assembly"] = {
            "output_path": str(final_video),
            "total_scenes": len(scenes),
            "total_duration_sec": total_duration,
            "file_size_bytes": file_size,
            "narration_used": Path(ctx.narration_path).exists() if ctx.narration_path else False
        }

        return ctx


# =============================================================================
# Standalone Usage
# =============================================================================

def assemble_video(script_path: str, narration_path: Optional[str] = None,
                   visual_plan_path: Optional[str] = None,
                   output_path: Optional[str] = None) -> str:
    """Assemble a video from script and narration. Returns path to video."""
    ctx = StageContext(
        video_id=Path(script_path).parent.name,
        channel_id="standalone",
        topic="standalone",
        script_path=script_path,
        narration_path=narration_path
    )
    if visual_plan_path:
        ctx.metadata["visual_plan_path"] = visual_plan_path
    if output_path:
        ctx.metadata["assembly_output"] = output_path

    stage = VideoAssemblyStage()
    ctx = stage.process(ctx)
    return ctx.assembly_path


def main():
    parser = argparse.ArgumentParser(description="Assemble a video from script + narration")
    parser.add_argument("--script", "-s", required=True, help="Path to script JSON")
    parser.add_argument("--narration", "-n", help="Path to narration audio (optional)")
    parser.add_argument("--visual-plan", "-vp", help="Path to visual plan JSON (optional)")
    parser.add_argument("--output", "-o", help="Output video path")
    parser.add_argument("--demo", action="store_true", help="Generate a 30-second demo clip")
    args = parser.parse_args()

    script_path = Path(args.script)
    if not script_path.exists():
        print(f"ERROR: Script not found: {script_path}", file=sys.stderr)
        sys.exit(1)

    print(f"[video_assembly] Assembling from: {script_path}")

    output = assemble_video(
        script_path=str(script_path),
        narration_path=args.narration,
        visual_plan_path=args.visual_plan,
        output_path=args.output
    )

    print(f"\n✓ Video ready: {output}")


if __name__ == "__main__":
    main()