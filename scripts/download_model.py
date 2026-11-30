#!/usr/bin/env python3
"""Download and verify the pinned MediaPipe Face Landmarker task asset.

The model is downloaded at developer/build time from Google's published model
bucket; inference itself is fully offline and local. The SHA-256 is pinned so a
changed or corrupted asset is never silently bundled.
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "models" / "face_landmarker.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)
EXPECTED_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    if DESTINATION.is_file() and sha256(DESTINATION) == EXPECTED_SHA256:
        print(f"Verified model already present: {DESTINATION}")
        return 0

    temporary = DESTINATION.with_suffix(".task.download")
    request = urllib.request.Request(
        MODEL_URL,
        headers={"User-Agent": "GazePilot-model-setup/0.1"},
    )
    try:
        with (
            urllib.request.urlopen(request, timeout=90) as response,
            temporary.open("wb") as target,
        ):
            while chunk := response.read(1024 * 1024):
                target.write(chunk)
    except Exception as exc:
        temporary.unlink(missing_ok=True)
        print(f"Model download failed: {exc}", file=sys.stderr)
        return 1

    actual = sha256(temporary)
    if actual != EXPECTED_SHA256:
        temporary.unlink(missing_ok=True)
        print(
            "Downloaded model checksum did not match the pinned asset. "
            f"Expected {EXPECTED_SHA256}, received {actual}.",
            file=sys.stderr,
        )
        return 2
    temporary.replace(DESTINATION)
    print(f"Downloaded and verified {DESTINATION} ({DESTINATION.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
