"""The Dockerfile replaces the base image's pip before it installs anything.

python:3.12-slim ships an old pip that a security scanner flags, and pip stays
in the published image. The upgrade must be an exact pin (reproducible builds)
and must run before requirements.txt is installed, or the old pip does the install.
"""

import re
from pathlib import Path


DOCKERFILE = Path(__file__).resolve().parent.parent / "Dockerfile"
PIN = re.compile(r'pip install "pip==(\d+)\.(\d+)(?:\.\d+)?"')


def _text() -> str:
    """The Dockerfile without its comment lines.

    The header comment quotes `pip install -r requirements.txt`, so searching
    the raw file would find the prose, not the instruction.
    """
    lines = DOCKERFILE.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def test_pip_is_pinned_to_an_exact_release():
    match = PIN.search(_text())
    assert match, "Dockerfile must upgrade pip with an exact pin: pip install \"pip==X.Y\""
    # 25.3 is the first release with the tarfile-extraction fix (CVE-2025-8869).
    assert (int(match.group(1)), int(match.group(2))) >= (25, 3), match.group(0)


def test_pip_is_upgraded_before_the_requirements_are_installed():
    text = _text()
    assert PIN.search(text).start() < text.index("pip install -r requirements.txt")


def test_the_image_never_copies_the_whole_k8s_folder():
    """`k8s/` is where the filled-in Secret is written (`.gitignore` keeps it out of
    Git, not out of a Docker build), so the image takes the files it needs by name."""
    # Continuation lines joined and the instruction matched in any case, so a
    # COPY split over lines or written in lowercase is still seen.
    joined = _text().replace("\\\n", " ")
    copies = [line.split() for line in joined.splitlines()
              if line.lstrip().upper().startswith("COPY ")]
    sources = [part.rstrip("/") for words in copies for part in words[1:-1]
               if not part.startswith("--")]
    assert "k8s" not in sources
    assert "k8s/flood-to-policy.yaml" in sources
    assert "k8s/README.md" in sources, "tests/test_k8s_security.py reads it"
