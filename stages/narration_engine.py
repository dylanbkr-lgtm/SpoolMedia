"""
Spool Media Pipeline — Narration Engine
========================================
Stage 4 of the pipeline: generates TTS audio from script segments.

Supports:
  - OpenAI TTS (tts-1 / tts-1-hd) when OPENAI_API_KEY is set
  - Offline placeholder tones for testing without API keys
  - ElevenLabs (structured for easy swap-in later)
  - Per-segment audio files + concatenated full narration

Usage:
    python narration_engine.py --script path/to/script.json --output output/video_id/narration/
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Add parent to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stages import StageContext, PipelineStage

# Try to load OpenAI
try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


# =============================================================================
# TTS Providers
# =============================================================================

class TTSProvider:
    """Base class for TTS providers."""
    
    def __init__(self, config: dict):
        self.config = config
    
    def generate(self, text: str, output_path: Path, voice: str = "alloy") -> str:
        """Generate audio file for text. Returns path to audio file."""
        raise NotImplementedError


class OpenAITTSProvider(TTSProvider):
    """OpenAI TTS provider (tts-1 / tts-1-hd)."""
    
    def __init__(self, config: dict):
        super().__init__(config)
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY not set")
        self.client = OpenAI(api_key=api_key)
        self.model = config.get("tts", {}).get("model", "tts-1-hd")
    
    def generate(self, text: str, output_path: Path, voice: str = "alloy") -> str:
        """Generate TTS audio using OpenAI."""
        print(f"  [openai-tts] Generating audio ({len(text)} chars, voice={voice})...")
        response = self.client.audio.speech.create(
            model=self.model,
            voice=voice,
            input=text,
        )
        response.stream_to_file(str(output_path))
        duration_sec = self._get_audio_duration(output_path)
        print(f"  [openai-tts] Saved to {output_path} ({duration_sec:.1f}s)")
        return str(output_path)
    
    def _get_audio_duration(self, path: Path) -> float:
        """Get audio duration using ffprobe."""
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                capture_output=True, text=True, timeout=10
            )
            return float(result.stdout.strip())
        except (ValueError, subprocess.TimeoutExpired):
            return 0.0


class PlaceholderTTSProvider(TTSProvider):
    """Offline placeholder — generates silent audio or simple sine tone for testing."""
    
    def __init__(self, config: dict):
        super().__init__(config)
        self.sample_rate = "24000"
    
    def generate(self, text: str, output_path: Path, voice: str = "alloy") -> str:
        """Generate a placeholder audio file (short silence with tone marker)."""
        word_count = len(text.split())
        # Estimate speaking time: ~150 words/min → ~2.5 words/sec
        estimated_sec = max(2, word_count / 2.5)
        
        print(f"  [placeholder] Generating silence ({estimated_sec:.1f}s, {word_count} words)...")
        
        # Generate a subtle sine tone at 220Hz so it's not pure silence
        import numpy as np
        sample_rate = 24000
        t = np.linspace(0, estimated_sec, int(sample_rate * estimated_sec), endpoint=False)
        # Very quiet 220Hz tone with fade in/out — recognizable but not jarring
        audio = 0.02 * np.sin(2 * np.pi * 220 * t)
        # Fade in/out (50ms each)
        fade_len = int(0.05 * sample_rate)
        audio[:fade_len] *= np.linspace(0, 1, fade_len)
        audio[-fade_len:] *= np.linspace(1, 0, fade_len)
        
        # Save as WAV using scipy if available, otherwise raw PCM
        try:
            from scipy.io.wavfile import write
            write(str(output_path), sample_rate, (audio * 32767).astype(np.int16))
        except ImportError:
            # Fall back to ffmpeg with raw PCM
            raw_path = output_path.with_suffix(".raw")
            with open(raw_path, "wb") as f:
                f.write((audio * 32767).astype(np.int16).tobytes())
            subprocess.run([
                "ffmpeg", "-y", "-f", "s16le", "-ar", str(sample_rate),
                "-ac", "1", "-i", str(raw_path),
                str(output_path)
            ], capture_output=True)
            raw_path.unlink()
        
        print(f"  [placeholder] Saved to {output_path} ({estimated_sec:.1f}s)")
        return str(output_path)


# =============================================================================
# Narration Stage
# =============================================================================

class NarrationStage(PipelineStage):
    """Stage 4: Generate TTS narration from script."""
    
    def __init__(self):
        super().__init__("narration")
        self.tts_config = self.config.get("tts", {})
        self.default_voice = self.tts_config.get("voice", "alloy")
        self._provider = None
    
    @property
    def provider(self) -> TTSProvider:
        """Get or initialize the TTS provider based on available credentials."""
        if self._provider is None:
            api_key = os.environ.get("OPENAI_API_KEY")
            if api_key and OPENAI_AVAILABLE:
                self._provider = OpenAITTSProvider(self.config)
                print(f"[narration] Using OpenAI TTS ({self.tts_config.get('model', 'tts-1-hd')})")
            else:
                if not api_key:
                    print("[narration] No OPENAI_API_KEY set — using placeholder TTS")
                elif not OPENAI_AVAILABLE:
                    print("[narration] openai package not available — using placeholder TTS")
                self._provider = PlaceholderTTSProvider(self.config)
        return self._provider
    
    def process(self, ctx: StageContext) -> StageContext:
        """Generate narration audio for each script segment + full concatenation."""
        if not ctx.script_path:
            raise ValueError("No script path in context. Run script engine first.")
        
        with open(ctx.script_path) as f:
            script = json.load(f)
        
        output_dir = self._get_output_dir(ctx) / "narration"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        print(f"[narration] Generating narration for '{script.get('topic', 'unknown')}'")
        print(f"[narration] {len(script['segments'])} segments to process")
        
        segment_files = []
        
        for i, segment in enumerate(script["segments"]):
            text = segment.get("content", "")
            if not text.strip():
                print(f"  [narration] Segment {i} ({segment['type']}) has no text — skipping")
                continue
            
            # Get voice override from segment metadata or use default
            voice = segment.get("voice", self.default_voice)
            
            seg_file = output_dir / f"seg_{i:03d}_{segment['type']}.mp3"
            try:
                self.provider.generate(text, seg_file, voice)
                segment_files.append(str(seg_file))
            except Exception as e:
                print(f"  [narration] ERROR generating segment {i}: {e}", file=sys.stderr)
                continue
        
        # Concatenate all segments into one full narration file
        if segment_files:
            full_path = output_dir / "full_narration.mp3"
            self._concatenate_audio(segment_files, full_path)
            ctx.narration_path = str(full_path)
        
        # Save metadata about the narration
        meta = {
            "provider": type(self.provider).__name__.replace("TTSProvider", ""),
            "voice": self.default_voice,
            "segment_count": len(segment_files),
            "segment_files": segment_files,
            "full_narration": ctx.narration_path,
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        }
        meta_path = output_dir / "narration_meta.json"
        with open(meta_path, "w") as f:
            json.dump(meta, f, indent=2)
        
        ctx.metadata["narration"] = meta
        print(f"[narration] ✓ Narration complete. Full file: {ctx.narration_path}")
        return ctx
    
    def _concatenate_audio(self, files: list, output_path: Path):
        """Concatenate multiple audio files using FFmpeg."""
        if len(files) == 1:
            import shutil
            shutil.copy(files[0], output_path)
            return
        
        # Create FFmpeg concat file
        concat_path = output_path.with_suffix(".txt")
        with open(concat_path, "w") as f:
            for file_path in files:
                f.write(f"file '{file_path}'\n")
        
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(concat_path),
            "-c", "copy", str(output_path)
        ], capture_output=True)
        
        concat_path.unlink()


# =============================================================================
# ElevenLabs Provider (swap-in ready)
# =============================================================================

# class ElevenLabsTTSProvider(TTSProvider):
#     """ElevenLabs TTS provider — ready for swap-in when API key is available.
#     
#     To activate:
#       1. Set ELEVENLABS_API_KEY environment variable
#       2. Change provider initialization in NarrationStage.process()
#       3. Requires: pip install elevenlabs
#     """
#     ...


# =============================================================================
# Standalone Usage
# =============================================================================

def generate_narration(script_path: str, output_dir: str) -> dict:
    """Generate narration for a script file. Returns metadata dict."""
    ctx = StageContext(
        video_id=Path(script_path).parent.name,
        channel_id="standalone",
        topic="standalone",
        script_path=script_path
    )
    stage = NarrationStage()
    ctx = stage.process(ctx)
    return ctx.metadata.get("narration", {})


def main():
    parser = argparse.ArgumentParser(description="Generate TTS narration from a script")
    parser.add_argument("--script", "-s", required=True, help="Path to script JSON file")
    parser.add_argument("--output", "-o", help="Output directory (default: same as script)")
    parser.add_argument("--voice", default="alloy", help="TTS voice (default: alloy)")
    parser.add_argument("--engine", choices=["openai", "placeholder"], help="Force specific TTS engine")
    args = parser.parse_args()
    
    script_path = Path(args.script)
    if not script_path.exists():
        print(f"ERROR: Script not found: {script_path}", file=sys.stderr)
        sys.exit(1)
    
    output_dir = Path(args.output) if args.output else script_path.parent / "narration"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"[narration] Generating from script: {script_path}")
    
    if args.engine:
        os.environ["SPOOL_TTS_ENGINE"] = args.engine
    
    meta = generate_narration(str(script_path), str(output_dir))
    
    print(f"\n[narration] ✓ Done! Files in: {output_dir}")
    print(f"[narration] Full narration: {meta.get('full_narration', 'N/A')}")
    print(f"[narration] Segments generated: {meta.get('segment_count', 0)}")


if __name__ == "__main__":
    main()