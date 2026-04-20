from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    root_dir: Path
    data_dir: Path
    openai_api_key: str
    openai_model: str
    retrieval_top_k: int
    use_llm_qa: bool


def _load_local_env(root_dir: Path) -> None:
    env_path = root_dir / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


def load_settings() -> Settings:
    root_dir = Path(__file__).resolve().parent
    _load_local_env(root_dir)
    return Settings(
        root_dir=root_dir,
        data_dir=root_dir / "data",
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip(),
        retrieval_top_k=int(os.getenv("RETRIEVAL_TOP_K", "4")),
        use_llm_qa=os.getenv("USE_LLM_QA", "1") != "0",
    )
