"""Patch existing reports without regenerating the user-edited base layout."""
import argparse
from pathlib import Path

from powerbi_research import install_actual, install_public


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-only", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    from build_public_demo import build_cases, fictional_offerings
    tables = install_public(root / "public_demo", build_cases(fictional_offerings(), include_all=True))
    print("Public research/trial rows:", len(tables["ResearchFit"]), len(tables["ResearchTrials"]))
    if not args.public_only:
        tables = install_actual()
        print("Local research/trial rows:", len(tables["ResearchFit"]), len(tables["ResearchTrials"]))
