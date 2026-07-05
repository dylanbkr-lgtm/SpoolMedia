"""
Spool Media Pipeline — Visual Planner
=======================================
Stage 5 of the pipeline: plans the visual assets needed for each script segment.

Takes a script JSON and outputs a scene-by-scene plan describing:
  - What type of visual (AI image, stock footage, motion graphics, text overlay)
  - AI image generation prompts (for DALL·E / Midjourney / Stable Diffusion)
  - Stock footage search queries (for Pexels / Pixabay / Envato)
  - Motion graphics descriptions (for After Effects / Manim / FFmpeg)
  - Text overlay content and styling

Usage:
    python visual_planner.py --script path/to/script.json --output output/video_id/
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Add parent to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stages import StageContext, PipelineStage


# =============================================================================
# Visual Style Library
# =============================================================================

# Maps visual_style annotations from scripts to concrete visual plans
VISUAL_STYLE_TEMPLATES = {
    "bold_text_animation": {
        "primary_type": "motion_graphics",
        "description": "Bold text on animated background with subtle parallax motion",
        "background_type": "abstract_gradient",
        "text_overlay": True,
        "duration_hint": "Match segment duration",
        "tools": ["ffmpeg", "pillow"],
        "ai_image_prompt": None,
        "stock_footage_query": "abstract colorful background gradient animation",
        "motion_graphics": {
            "type": "ken_burns_text",
            "font_scale": 0.7,
            "animation": "fade_in_hold",
            "background_motion": "slow_zoom_in"
        }
    },
    "b_roll_with_voiceover": {
        "primary_type": "stock_footage",
        "description": "Contextual footage playing behind narration",
        "background_type": "video",
        "text_overlay": False,
        "duration_hint": "Match segment duration",
        "tools": ["ffmpeg"],
        "ai_image_prompt": None,
        "stock_footage_query": None,  # Will be filled per-segment
        "motion_graphics": {
            "type": "subtle_slowmo",
            "color_grading": "warm_and_inviting"
        }
    },
    "image_with_voiceover": {
        "primary_type": "ai_image_or_stock",
        "description": "Still image or generated visual with narration overlay",
        "background_type": "image",
        "text_overlay": False,
        "duration_hint": "10-15 seconds per image, crossfade between",
        "tools": ["pillow", "ffmpeg"],
        "ai_image_prompt": None,  # Will be filled per-segment
        "stock_footage_query": None,  # Will be filled per-segment
        "motion_graphics": {
            "type": "ken_burns_image",
            "zoom": "slow_zoom_in_5percent",
            "crossfade_duration": 0.5
        }
    },
    "cta_endcard": {
        "primary_type": "motion_graphics",
        "description": "End screen with subscribe button, related videos, channel logo",
        "background_type": "solid_dark",
        "text_overlay": True,
        "duration_hint": "10-15 seconds",
        "tools": ["pillow", "ffmpeg"],
        "ai_image_prompt": None,
        "stock_footage_query": None,
        "motion_graphics": {
            "type": "endcard_template",
            "elements": ["subscribe_button", "channel_logo", "related_videos", "like_animation"]
        }
    },
    "fact_card": {
        "primary_type": "motion_graphics",
        "description": "Key statistic or fact displayed as bold text card on branded background",
        "background_type": "gradient_brand",
        "text_overlay": True,
        "duration_hint": "5-8 seconds",
        "tools": ["pillow", "ffmpeg"],
        "ai_image_prompt": None,
        "stock_footage_query": None,
        "motion_graphics": {
            "type": "fact_card_reveal",
            "animation": "scale_in_from_center",
            "icon_style": "minimal_line_art"
        }
    },
    "transition": {
        "primary_type": "motion_graphics",
        "description": "Quick transition between sections",
        "background_type": "brand_solid",
        "text_overlay": False,
        "duration_hint": "1-2 seconds",
        "tools": ["ffmpeg"],
        "ai_image_prompt": None,
        "stock_footage_query": None,
        "motion_graphics": {
            "type": "wipe_or_fade",
            "style": "slide_left",
            "sound_effect": "whoosh"
        }
    }
}


# =============================================================================
# Keyword → Visual Mapping
# =============================================================================

# Maps topic keywords to stock footage and AI image prompts
TOPIC_VISUAL_MAP = {
    # Technology / Hidden Systems
    "wifi": {
        "stock": "wireless signal waves technology abstract",
        "ai": "Visualization of invisible WiFi radio waves filling a room, blue glowing waves on dark background, digital art"
    },
    "internet": {
        "stock": "data center servers fiber optic cables",
        "ai": "Abstract visualization of global internet data flowing through fiber optic cables under ocean, cyberpunk style"
    },
    "bacteria": {
        "stock": "microscope bacteria cells microbiology",
        "ai": "Microscopic view of vibrant bacteria on human skin, macro photography style, highly detailed"
    },
    "engineering": {
        "stock": "blueprint gears mechanical engineering",
        "ai": "Detailed architectural blueprint with glowing engineering schematics overlaid, technical drawing style"
    },
    "sky": {
        "stock": "blue sky clouds atmosphere timelapse",
        "ai": "Atmospheric gradient from blue sky to black space at the edge of atmosphere, photorealistic"
    },
    "mall": {
        "stock": "shopping mall interior architecture people",
        "ai": "Cross-section diagram of a shopping mall revealing hidden ventilation, plumbing, and electrical systems, isometric view"
    },
    "electricity": {
        "stock": "power lines electrical grid lightning",
        "ai": "Energy flowing through power lines and electrical circuits, lightning-like arcs on dark background"
    },
    "water": {
        "stock": "water flowing pipes treatment plant",
        "ai": "Underground water pipes and infrastructure revealed beneath a city street, cutaway view"
    },
    "concrete": {
        "stock": "concrete construction building materials",
        "ai": "Extreme macro view of concrete surface revealing its complex porous structure"
    },
    "bridge": {
        "stock": "bridge architecture suspension cables structure",
        "ai": "Cross-section of a suspension bridge showing internal tension cables and load distribution, technical illustration"
    },
    "coding": {
        "stock": "computer code screen programmer developer",
        "ai": "Glowing computer code cascading down a dark screen, matrix-style visualization"
    },
    "money": {
        "stock": "currency finance economy cash",
        "ai": "Abstract visualization of digital money flowing through the global financial system, wireframe style"
    },
    "plane": {
        "stock": "airplane aviation flight takeoff",
        "ai": "Cross-section of an airplane revealing complex engineering systems inside the wings and fuselage"
    },
    "phone": {
        "stock": "smartphone mobile technology hands",
        "ai": "Internal components of a smartphone exploded view, showing chips, battery, and circuits"
    },
    "building": {
        "stock": "architecture skyscraper construction city",
        "ai": "Detailed architectural cross-section of a skyscraper showing internal structure and systems"
    },
    "default": {
        "stock": "abstract technology concept surface texture",
        "ai": "Abstract visualization of hidden systems and invisible forces, dark background with subtle glowing elements, technical diagram style"
    }
}


def get_visual_for_keywords(text: str, topic: str) -> dict:
    """Find the best visual match for a given text and topic."""
    text_lower = (text + " " + topic).lower()
    
    # Try to match keywords
    for keyword, visual in TOPIC_VISUAL_MAP.items():
        if keyword in text_lower:
            return visual
    
    # Try matching individual words from topic
    for word in topic.lower().split():
        if word in TOPIC_VISUAL_MAP:
            return TOPIC_VISUAL_MAP[word]
    
    return TOPIC_VISUAL_MAP["default"]


# =============================================================================
# Visual Planner Stage
# =============================================================================

class VisualPlannerStage(PipelineStage):
    """Stage 5: Plan visual assets for each script segment."""
    
    def __init__(self):
        super().__init__("visual_planner")
        self.supported_visual_styles = list(VISUAL_STYLE_TEMPLATES.keys())
    
    def process(self, ctx: StageContext) -> StageContext:
        """Generate a scene-by-scene visual plan from the script."""
        if not ctx.script_path:
            raise ValueError("No script path in context. Run script engine first.")
        
        with open(ctx.script_path) as f:
            script = json.load(f)
        
        topic = script.get("topic", ctx.topic)
        channel_id = script.get("channel_id", ctx.channel_id)
        
        output_dir = self._get_output_dir(ctx)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        print(f"[visual_planner] Planning visuals for '{topic}'")
        print(f"[visual_planner] {len(script['segments'])} segments to plan")
        
        scenes = []
        
        for i, segment in enumerate(script["segments"]):
            seg_type = segment.get("type", "item")
            content = segment.get("content", "")
            visual_style = segment.get("visual_style", "b_roll_with_voiceover")
            
            # Get the base template for this visual style
            template = VISUAL_STYLE_TEMPLATES.get(visual_style, VISUAL_STYLE_TEMPLATES["b_roll_with_voiceover"])
            
            # Get keyword-matched visuals
            keyword_visuals = get_visual_for_keywords(content, topic)
            
            # Generate AI prompt
            if template["primary_type"] == "ai_image_or_stock":
                if keyword_visuals["ai"]:
                    ai_prompt = keyword_visuals["ai"]
                else:
                    ai_prompt = f"Visual representation of: {content[:100]}... photographic style, well-lit, detailed"
            else:
                ai_prompt = template.get("ai_image_prompt")
            
            # Generate stock query
            stock_query = keyword_visuals.get("stock") or template.get("stock_footage_query")
            
            # Generate caption text for text overlays
            caption = None
            if template.get("text_overlay"):
                if seg_type == "hook":
                    caption = content[:80] + ("..." if len(content) > 80 else "")
                elif seg_type == "item":
                    # Extract just the position/headline for items
                    caption = segment.get("position", "") + " " + content.split(".")[0][:60] if content else ""
                elif seg_type == "outro":
                    caption = "Subscribe for more"
                else:
                    caption = content[:60] + ("..." if len(content) > 60 else "")
            
            scene = {
                "scene_number": i + 1,
                "segment_type": seg_type,
                "segment_position": segment.get("position", ""),
                "duration_sec": segment.get("duration_sec", 30),
                "visual_style": visual_style,
                "visual_description": template["description"],
                "primary_type": template["primary_type"],
                "background_type": template["background_type"],
                "text_overlay": template.get("text_overlay", False),
                "caption": caption,
                "narration_text": content,
                "ai_image_prompt": ai_prompt,
                "stock_footage_query": stock_query,
                "motion_graphics": template.get("motion_graphics", {}),
                "tools_needed": template["tools"]
            }
            
            scenes.append(scene)
            
            # Print summary for each scene
            print(f"  Scene {i+1:2d}: [{seg_type:<6}] {template['primary_type']:<25} | {stock_query or 'N/A':<40}")
        
        # Build the full visual plan
        visual_plan = {
            "video_id": ctx.video_id,
            "channel_id": channel_id,
            "topic": topic,
            "total_scenes": len(scenes),
            "estimated_total_duration_sec": sum(s["duration_sec"] for s in scenes),
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "generator": "visual_planner_v1",
            "scenes": scenes,
            "summary": self._generate_summary(scenes)
        }
        
        # Save the visual plan
        plan_path = output_dir / "visual_plan.json"
        with open(plan_path, "w") as f:
            json.dump(visual_plan, f, indent=2)
        
        # Also save just the AI image prompts separately for easy batch generation
        prompts_path = output_dir / "ai_prompts.json"
        prompts = [
            {"scene": s["scene_number"], "prompt": s["ai_image_prompt"]}
            for s in scenes if s["ai_image_prompt"]
        ]
        with open(prompts_path, "w") as f:
            json.dump(prompts, f, indent=2)
        
        ctx.metadata["visual_plan"] = visual_plan
        ctx.metadata["ai_prompts"] = str(prompts_path)
        ctx.visuals_dir = str(output_dir)
        
        print(f"\n[visual_planner] ✓ Visual plan saved to {plan_path}")
        print(f"[visual_planner] AI prompts saved to {prompts_path}")
        print(f"[visual_planner] {len(scenes)} scenes, ~{visual_plan['estimated_total_duration_sec']}s total")
        
        # Scene type breakdown
        for seg_type, count in self._count_by_type(scenes).items():
            print(f"[visual_planner]   {count}x {seg_type}")
        
        return ctx
    
    def _generate_summary(self, scenes: list) -> dict:
        """Generate a summary of the visual plan."""
        type_counts = self._count_by_type(scenes)
        primary_counts = {}
        for s in scenes:
            pt = s["primary_type"]
            primary_counts[pt] = primary_counts.get(pt, 0) + 1
        
        return {
            "total_scenes": len(scenes),
            "by_segment_type": type_counts,
            "by_visual_type": primary_counts,
            "estimated_total_duration_sec": sum(s["duration_sec"] for s in scenes)
        }
    
    def _count_by_type(self, scenes: list) -> dict:
        counts = {}
        for s in scenes:
            st = s["segment_type"]
            counts[st] = counts.get(st, 0) + 1
        return counts


# =============================================================================
# Standalone Usage
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Plan visual assets from a script")
    parser.add_argument("--script", "-s", required=True, help="Path to script JSON file")
    parser.add_argument("--output", "-o", help="Output directory (default: same as script)")
    parser.add_argument("--prompts-only", action="store_true", help="Only output AI image prompts")
    args = parser.parse_args()
    
    script_path = Path(args.script)
    if not script_path.exists():
        print(f"ERROR: Script not found: {script_path}", file=sys.stderr)
        sys.exit(1)
    
    output_dir = Path(args.output) if args.output else script_path.parent
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"[visual_planner] Planning from script: {script_path}")
    
    ctx = StageContext(
        video_id=script_path.parent.name,
        channel_id="standalone",
        topic="standalone",
        script_path=str(script_path)
    )
    
    stage = VisualPlannerStage()
    ctx = stage.process(ctx)
    
    if args.prompts_only:
        prompts = ctx.metadata.get("visual_plan", {}).get("scenes", [])
        for p in prompts:
            if p.get("ai_image_prompt"):
                print(f"\nScene {p['scene_number']} ({p['segment_type']}):")
                print(f"  Prompt: {p['ai_image_prompt']}")
                print(f"  Stock:  {p['stock_footage_query']}")
    
    print(f"\n[visual_planner] ✓ Done! Plan in: {output_dir / ctx.video_id / 'visual_plan.json'}")


if __name__ == "__main__":
    main()