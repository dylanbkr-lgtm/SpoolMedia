"""
Spool Media Pipeline — Stage Base Module
Defines the standard interface for all pipeline stages.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from typing import Any, Optional
import json
import os
from pathlib import Path


@dataclass
class StageContext:
    """Context passed through pipeline stages."""
    video_id: str
    channel_id: str
    topic: str
    script_path: Optional[str] = None
    narration_path: Optional[str] = None
    visuals_dir: Optional[str] = None
    assembly_path: Optional[str] = None
    thumbnail_paths: list = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "StageContext":
        return cls(**data)


class PipelineStage(ABC):
    """Base class for all pipeline stages."""

    def __init__(self, name: str):
        self.name = name
        self.config = self._load_config()

    @abstractmethod
    def process(self, ctx: StageContext) -> StageContext:
        """Process the stage and return updated context."""
        pass

    def _load_config(self) -> dict:
        """Load pipeline configuration."""
        config_path = Path(__file__).resolve().parent.parent / "config" / "pipeline.json"
        with open(config_path) as f:
            return json.load(f)

    def _get_output_dir(self, ctx: StageContext) -> Path:
        """Get the output directory for this video."""
        output_root = Path(self.config.get("paths", {}).get("output_root", "output"))
        return output_root / ctx.video_id

    def _log(self, message: str, ctx: StageContext, level: str = "INFO"):
        """Log a message for this stage."""
        log_dir = Path(self.config.get("paths", {}).get("log_dir", "logs"))
        log_dir.mkdir(exist_ok=True)
        log_file = log_dir / f"{ctx.video_id}.log"
        with open(log_file, "a") as f:
            f.write(f"[{level}] [{self.name}] {message}\n")