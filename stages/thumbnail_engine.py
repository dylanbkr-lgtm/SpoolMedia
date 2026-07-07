"""
Spool Media Pipeline — Thumbnail Engine
=========================================
Stage 7 of the pipeline: generates video thumbnail images with
Pillow. Produces 5 layout variants per video for A/B testing.

Usage:
    python thumbnail_engine.py --title "How WiFi Actually Works" \\
        --output output/thumbnails/ \\
        --channel "The Unseen"
"""

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

# Add parent to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stages import StageContext, PipelineStage

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
    PILLOW_AVAILABLE = True
except ImportError:
    PILLOW_AVAILABLE = False


# =============================================================================
# Constants
# =============================================================================

WIDTH = 1280
HEIGHT = 720
THUMBNAIL_SIZE = (WIDTH, HEIGHT)

# Color palettes for different thumbnail variants
COLOR_PALETTES = {
    "deep_blue": {
        "bg": [(10, 22, 50), (20, 40, 80), (5, 15, 35)],
        "accent": (255, 215, 0),       # Gold
        "text": (255, 255, 255),        # White
        "subtitle": (200, 200, 220),    # Light blue-gray
        "shadow": (0, 0, 0),
    },
    "dark_tech": {
        "bg": [(5, 8, 20), (15, 25, 55), (8, 12, 30)],
        "accent": (0, 200, 255),        # Cyan
        "text": (255, 255, 255),
        "subtitle": (150, 200, 240),
        "shadow": (0, 0, 0),
    },
    "warm_discovery": {
        "bg": [(25, 15, 10), (50, 30, 20), (35, 20, 15)],
        "accent": (255, 160, 50),       # Orange
        "text": (255, 245, 230),
        "subtitle": (220, 200, 180),
        "shadow": (20, 10, 5),
    },
    "clean_white": {
        "bg": [(240, 242, 245), (230, 232, 238), (248, 249, 252)],
        "accent": (30, 80, 180),        # Blue
        "text": (20, 30, 50),
        "subtitle": (80, 90, 120),
        "shadow": (150, 150, 160),
    },
    "mystery_purple": {
        "bg": [(15, 5, 30), (30, 15, 55), (20, 8, 40)],
        "accent": (180, 100, 255),      # Purple
        "text": (255, 255, 255),
        "subtitle": (200, 180, 230),
        "shadow": (0, 0, 0),
    }
}

# Channel-specific branding
CHANNEL_BRANDING = {
    "channel-unseen": {
        "name": "The Unseen",
        "logo_text": "U",
        "tagline": "Hidden Systems Revealed",
        "font_color": (100, 180, 255),
    },
    "channel-factfrenzy": {
        "name": "Fact Frenzy",
        "logo_text": "FF",
        "tagline": "Mind-Blowing Facts",
        "font_color": (255, 215, 0),
    },
    "channel-deepdive": {
        "name": "Deep Dive",
        "logo_text": "DD",
        "tagline": "Stories Behind the Story",
        "font_color": (0, 200, 255),
    },
    "channel-mindblown": {
        "name": "Mind Blown",
        "logo_text": "MB",
        "tagline": "Science Will Shock You",
        "font_color": (255, 100, 100),
    }
}


# =============================================================================
# Thumbnail Generators
# =============================================================================

class ThumbnailEngine:
    """Generates thumbnail image variants for a video."""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Try to find a usable font
        self.font_path = self._find_font()

    def _find_font(self) -> str:
        """Find the best available font for thumbnails."""
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        ]
        for path in candidates:
            if Path(path).exists():
                return path
        return ""

    def generate_all_variants(self, title: str, channel_id: str,
                              subtopic: str = "") -> List[str]:
        """Generate 5 thumbnail variants. Returns list of file paths."""
        branding = CHANNEL_BRANDING.get(channel_id, CHANNEL_BRANDING["channel-unseen"])
        variants = []

        # Variant 1: Centered title with gradient background
        v1 = self._variant_centered_gradient(title, branding, COLOR_PALETTES["deep_blue"])
        variants.append(v1)

        # Variant 2: Left-aligned title with accent bar
        v2 = self._variant_left_accent(title, branding, COLOR_PALETTES["dark_tech"])
        variants.append(v2)

        # Variant 3: Split title with question format
        v3 = self._variant_split_question(title, branding, COLOR_PALETTES["warm_discovery"])
        variants.append(v3)

        # Variant 4: Minimal with bold number/icon
        v4 = self._variant_minimal_icon(title, branding, COLOR_PALETTES["clean_white"],
                                        subtopic)
        variants.append(v4)

        # Variant 5: Dramatic with channel branding
        v5 = self._variant_dramatic(title, branding, COLOR_PALETTES["mystery_purple"])
        variants.append(v5)

        return variants

    def _variant_centered_gradient(self, title: str, branding: dict,
                                    palette: dict) -> str:
        """Variant 1: Big centered title with gradient background."""
        img = self._create_background(palette["bg"], gradient=True)
        draw = ImageDraw.Draw(img)

        # Channel badge
        self._draw_badge(draw, branding)

        # Title (centered, large)
        title_font_size = self._fit_font_size(title, 64, 30, max_width=1000)
        try:
            font = ImageFont.truetype(self.font_path, title_font_size)
        except (OSError, AttributeError):
            font = ImageFont.load_default()

        # Text shadow for depth
        bbox = draw.textbbox((0, 0), title, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = (WIDTH - tw) // 2
        ty = (HEIGHT - th) // 2 - 40

        # Shadow
        self._draw_text_outline(draw, title, (tx + 3, ty + 3), font,
                                palette["shadow"])
        draw.text((tx, ty), title, fill=palette["text"], font=font)

        # Subtitle
        subtitle = branding["tagline"]
        sub_font_size = 24
        try:
            sub_font = ImageFont.truetype(self.font_path, sub_font_size)
        except (OSError, AttributeError):
            sub_font = ImageFont.load_default()

        sub_bbox = draw.textbbox((0, 0), subtitle, font=sub_font)
        stw = sub_bbox[2] - sub_bbox[0]
        draw.text(((WIDTH - stw) // 2, ty + th + 20), subtitle,
                  fill=palette["accent"], font=sub_font)

        # Bottom accent line
        draw.rectangle([(WIDTH // 4, HEIGHT - 80), (3 * WIDTH // 4, HEIGHT - 76)],
                       fill=palette["accent"])

        path = self.output_dir / "thumbnail_01_centered.png"
        img.save(str(path))
        return str(path)

    def _variant_left_accent(self, title: str, branding: dict,
                              palette: dict) -> str:
        """Variant 2: Left-aligned title with colored accent bar."""
        img = self._create_background(palette["bg"], gradient=False)
        draw = ImageDraw.Draw(img)

        # Accent bar on the left
        draw.rectangle([(0, 0), (40, HEIGHT)], fill=palette["accent"])

        # Channel badge
        self._draw_badge(draw, branding, x=60, y=30)

        # Title
        title_font_size = self._fit_font_size(title, 56, 28, max_width=900)
        try:
            font = ImageFont.truetype(self.font_path, title_font_size)
        except (OSError, AttributeError):
            font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), title, font=font)
        th = bbox[3] - bbox[1]

        tx, ty = 70, HEIGHT // 2 - th - 20
        self._draw_text_outline(draw, title, (tx + 3, ty + 3), font, palette["shadow"])
        draw.text((tx, ty), title, fill=palette["text"], font=font)

        # Subtitle below
        subtitle = branding["tagline"]
        sub_font_size = 22
        try:
            sub_font = ImageFont.truetype(self.font_path, sub_font_size)
        except (OSError, AttributeError):
            sub_font = ImageFont.load_default()

        draw.text((tx, ty + th + 15), subtitle, fill=palette["accent"], font=sub_font)

        path = self.output_dir / "thumbnail_02_left_accent.png"
        img.save(str(path))
        return str(path)

    def _variant_split_question(self, title: str, branding: dict,
                                 palette: dict) -> str:
        """Variant 3: Split layout with 'How/Why' emphasis."""
        img = self._create_background(palette["bg"], gradient=True)
        draw = ImageDraw.Draw(img)

        # Channel badge
        self._draw_badge(draw, branding)

        # Split title into question/suffix
        words = title.split()
        if len(words) > 3:
            # First 2-3 words as question lead
            lead = " ".join(words[:2]) + "?"
            rest = " ".join(words[2:])
        else:
            lead = title
            rest = ""

        # Lead (big, accent color)
        lead_font_size = self._fit_font_size(lead, 72, 36, max_width=1000)
        try:
            lead_font = ImageFont.truetype(self.font_path, lead_font_size)
        except (OSError, AttributeError):
            lead_font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), lead, font=lead_font)
        lw = bbox[2] - bbox[0]
        lh = bbox[3] - bbox[1]

        lx = (WIDTH - lw) // 2
        ly = HEIGHT // 2 - lh - 30
        draw.text((lx, ly), lead, fill=palette["accent"], font=lead_font)

        # Rest (smaller, white)
        if rest:
            rest_font_size = self._fit_font_size(rest, 48, 24, max_width=1000)
            try:
                rest_font = ImageFont.truetype(self.font_path, rest_font_size)
            except (OSError, AttributeError):
                rest_font = ImageFont.load_default()

            bbox2 = draw.textbbox((0, 0), rest, font=rest_font)
            rw = bbox2[2] - bbox2[0]
            draw.text(((WIDTH - rw) // 2, ly + lh + 10), rest,
                      fill=palette["text"], font=rest_font)

        path = self.output_dir / "thumbnail_03_split_question.png"
        img.save(str(path))
        return str(path)

    def _variant_minimal_icon(self, title: str, branding: dict,
                               palette: dict, subtopic: str) -> str:
        """Variant 4: Minimal design with a large abstract icon/number."""
        img = self._create_background(palette["bg"], gradient=False,
                                       add_pattern=True)
        draw = ImageDraw.Draw(img)

        # Draw a large abstract icon (WiFi-like arc or question mark)
        cx, cy = WIDTH // 2, HEIGHT // 2 - 80
        for r in [200, 160, 120]:
            draw.arc([cx - r, cy - r, cx + r, cy + r], -60, 60,
                     fill=palette["accent"] + (60,), width=8)

        # Title at bottom
        title_font_size = self._fit_font_size(title, 44, 22, max_width=1000)
        try:
            font = ImageFont.truetype(self.font_path, title_font_size)
        except (OSError, AttributeError):
            font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), title, font=font)
        tw = bbox[2] - bbox[0]
        tx = (WIDTH - tw) // 2
        ty = HEIGHT - 120

        self._draw_text_outline(draw, title, (tx + 2, ty + 2), font, palette["shadow"])
        draw.text((tx, ty), title, fill=palette["text"], font=font)

        # Channel badge at top
        self._draw_badge(draw, branding, x=WIDTH - 180, y=20)

        path = self.output_dir / "thumbnail_04_minimal_icon.png"
        img.save(str(path))
        return str(path)

    def _variant_dramatic(self, title: str, branding: dict,
                           palette: dict) -> str:
        """Variant 5: Dramatic with bold channel branding + question."""
        img = self._create_background(palette["bg"], gradient=True,
                                       add_vignette=True)
        draw = ImageDraw.Draw(img)

        # Large channel letter overlay
        logo = branding.get("logo_text", "U")
        try:
            logo_font = ImageFont.truetype(self.font_path, 280)
        except (OSError, AttributeError):
            logo_font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), logo, font=logo_font)
        lw = bbox[2] - bbox[0]
        lh = bbox[3] - bbox[1]
        # Draw very faintly as watermark
        draw.text(((WIDTH - lw) // 2, HEIGHT // 2 - lh // 2 - 60),
                  logo, fill=(100, 100, 150, 30), font=logo_font)

        # Title
        title_font_size = self._fit_font_size(title, 52, 26, max_width=1000)
        try:
            font = ImageFont.truetype(self.font_path, title_font_size)
        except (OSError, AttributeError):
            font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), title, font=font)
        tw = bbox[2] - bbox[0]
        tx = (WIDTH - tw) // 2
        ty = HEIGHT - 160

        self._draw_text_outline(draw, title, (tx + 3, ty + 3), font, palette["shadow"])
        draw.text((tx, ty), title, fill=palette["text"], font=font)

        # Subtitle bar at bottom
        draw.rectangle([(0, HEIGHT - 60), (WIDTH, HEIGHT)], fill=palette["accent"])
        subtitle = f"{branding['name']}  •  {branding['tagline']}"
        sub_font_size = 20
        try:
            sub_font = ImageFont.truetype(self.font_path, sub_font_size)
        except (OSError, AttributeError):
            sub_font = ImageFont.load_default()
        sub_bbox = draw.textbbox((0, 0), subtitle, font=sub_font)
        stw = sub_bbox[2] - sub_bbox[0]
        draw.text(((WIDTH - stw) // 2, HEIGHT - 48), subtitle,
                  fill=(255, 255, 255), font=sub_font)

        path = self.output_dir / "thumbnail_05_dramatic.png"
        img.save(str(path))
        return str(path)

    # =========================================================================
    # Helper methods
    # =========================================================================

    def _create_background(self, colors: List[Tuple[int, int, int]],
                           gradient: bool = True, add_pattern: bool = False,
                           add_vignette: bool = False) -> Image.Image:
        """Create a background image with optional effects."""
        if gradient and len(colors) >= 2:
            img = Image.new("RGB", THUMBNAIL_SIZE)
            for y in range(HEIGHT):
                ratio = y / HEIGHT
                idx = min(int(ratio * (len(colors) - 1)), len(colors) - 2)
                local = (ratio * (len(colors) - 1)) - idx
                c1, c2 = colors[idx], colors[min(idx + 1, len(colors) - 1)]
                r = int(c1[0] * (1 - local) + c2[0] * local)
                g = int(c1[1] * (1 - local) + c2[1] * local)
                b = int(c1[2] * (1 - local) + c2[2] * local)
                for x in range(WIDTH):
                    img.putpixel((x, y), (r, g, b))
        else:
            img = Image.new("RGB", THUMBNAIL_SIZE, colors[0])

        if add_pattern:
            # Subtle grid pattern
            draw = ImageDraw.Draw(img)
            for x in range(0, WIDTH, 80):
                draw.line([(x, 0), (x, HEIGHT)], fill=(50, 50, 60, 10), width=1)
            for y in range(0, HEIGHT, 80):
                draw.line([(0, y), (WIDTH, y)], fill=(50, 50, 60, 10), width=1)

        if add_vignette:
            # Darken edges
            overlay = Image.new("RGB", THUMBNAIL_SIZE, (0, 0, 0))
            mask = Image.new("L", THUMBNAIL_SIZE, 0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.ellipse([WIDTH // 4, HEIGHT // 4, 3 * WIDTH // 4, 3 * HEIGHT // 4],
                              fill=255)
            mask = mask.filter(ImageFilter.GaussianBlur(300))
            img = Image.composite(img, overlay, mask)

        return img

    def _draw_badge(self, draw: ImageDraw.Draw, branding: dict,
                    x: int = 30, y: int = 25):
        """Draw a channel badge in the corner."""
        logo = branding.get("logo_text", "U")
        try:
            font = ImageFont.truetype(self.font_path, 28)
        except (OSError, AttributeError):
            font = ImageFont.load_default()

        # Background pill
        bbox = draw.textbbox((0, 0), logo, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        padding = 12
        draw.rectangle(
            [(x - padding, y - padding), (x + tw + padding, y + th + padding)],
            fill=(255, 255, 255, 30), outline=branding.get("font_color", (100, 100, 100)),
            width=2
        )
        draw.text((x, y), logo, fill=branding.get("font_color", (200, 200, 200)),
                  font=font)

    def _draw_text_outline(self, draw: ImageDraw.Draw, text: str, pos: Tuple[int, int],
                           font, shadow_color: Tuple[int, int, int]):
        """Draw text with an outline/shadow effect."""
        x, y = pos
        offsets = [(-2, -2), (-2, 2), (2, -2), (2, 2), (0, -3), (0, 3), (-3, 0), (3, 0)]
        for dx, dy in offsets:
            draw.text((x + dx, y + dy), text, fill=shadow_color, font=font)

    def _fit_font_size(self, text: str, max_size: int, min_size: int,
                       max_width: int) -> int:
        """Find the largest font size that fits text within max_width."""
        for size in range(max_size, min_size - 1, -2):
            try:
                font = ImageFont.truetype(self.font_path, size)
            except (OSError, AttributeError):
                return min_size
            bbox = font.getbbox(text)
            if bbox and (bbox[2] - bbox[0]) <= max_width:
                return size
        return min_size


# =============================================================================
# Thumbnail Stage
# =============================================================================

class ThumbnailStage(PipelineStage):
    """Stage 7: Generate thumbnail images."""

    def __init__(self):
        super().__init__("thumbnail")

    def process(self, ctx: StageContext) -> StageContext:
        """Generate 5 thumbnail variants for the video."""
        if not ctx.script_path:
            raise ValueError("No script path in context. Run script engine first.")

        with open(ctx.script_path) as f:
            script = json.load(f)

        topic = script.get("topic", ctx.topic)
        channel_id = script.get("channel_id", ctx.channel_id)

        output_dir = self._get_output_dir(ctx) / "thumbnails"
        output_dir.mkdir(parents=True, exist_ok=True)

        print(f"[thumbnail] Generating thumbnails for: {topic}")
        print(f"[thumbnail] Channel: {channel_id}")

        engine = ThumbnailEngine(output_dir)
        variants = engine.generate_all_variants(
            title=topic,
            channel_id=channel_id,
            subtopic=script.get("format", "")
        )

        ctx.thumbnail_paths = variants

        # Save metadata
        meta = {
            "video_id": ctx.video_id,
            "channel_id": channel_id,
            "topic": topic,
            "variant_count": len(variants),
            "variants": variants,
            "resolutions": f"{engine._find_font()}",
        }
        meta_path = output_dir / "thumbnail_meta.json"
        with open(meta_path, "w") as f:
            json.dump(meta, f, indent=2)

        ctx.metadata["thumbnails"] = meta
        print(f"[thumbnail] ✓ {len(variants)} variants generated:")
        for v in variants:
            size = Path(v).stat().st_size
            print(f"  {Path(v).name} ({size // 1024} KB)")

        return ctx


# =============================================================================
# Standalone Usage
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Generate YouTube thumbnail variants")
    parser.add_argument("--title", "-t", required=True, help="Video title")
    parser.add_argument("--channel", "-c", default="channel-unseen",
                        help="Channel ID (default: channel-unseen)")
    parser.add_argument("--output", "-o", required=True, help="Output directory")
    parser.add_argument("--subtopic", help="Optional subtopic/format hint")
    args = parser.parse_args()

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    engine = ThumbnailEngine(output_dir)
    variants = engine.generate_all_variants(
        title=args.title,
        channel_id=args.channel,
        subtopic=args.subtopic or ""
    )

    print(f"\n✓ {len(variants)} thumbnail variants generated in {output_dir}:")
    for v in variants:
        size = Path(v).stat().st_size
        print(f"  • {Path(v).name} ({size // 1024} KB)")


if __name__ == "__main__":
    main()