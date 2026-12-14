"""Launcher so the pipeline runs the same way on every OS:  python run_pipeline.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from pythag.pipeline import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
