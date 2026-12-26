"""The page that opens the Team 9 map on the Hugging Face Space."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_loader_is_not_taken_for_a_missing_map():
    """`TeamMap.jsx` measures this page, not the map, so it must pass the size check."""
    tab = (ROOT / "web/src/components/TeamMap.jsx").read_text(encoding="utf-8")
    minimum = int(re.search(r"MIN_MAP_BYTES = (\d+);", tab)[1])
    loader = (ROOT / "scripts/hf_team9_map_loader.html").read_text(encoding="utf-8")
    assert len(loader.rstrip().encode("utf-8")) >= minimum
    assert 'fetch("flood_map_full.html")' in loader
    assert f"html.length < {minimum}" in loader


def test_the_map_runs_isolated_from_the_demo():
    """With `allow-same-origin`, or written into the page, the map could act on the app."""
    loader = (ROOT / "scripts/hf_team9_map_loader.html").read_text(encoding="utf-8")
    permissions = re.search(r'frame\.sandbox = "([^"]+)"', loader)[1].split()
    assert "allow-scripts" in permissions
    assert "allow-same-origin" not in permissions
    assert "document.write" not in loader
