"""Download the offline speech recognition model.

Run explicitly, never automatically:

    python scripts/fetch_voice_model.py           # the model STC is configured for
    python scripts/fetch_voice_model.py --check   # report what's installed
    python scripts/fetch_voice_model.py --force   # re-download over an existing copy

Companion to `fetch_model.py`, and the same bargain: this and that script are
the only code in the project that touches the network, and both exist so a
download is a decision the user makes rather than something the application
does behind their back on first launch.

The application never calls this. Without the model STC runs normally, hides
the microphone, and says on the Settings page exactly what is missing.

The model is Apache-2.0 and comes from the Vosk project's own distribution
point. Which model is fetched follows `VoiceConfig.model_id`, so the two cannot
drift apart.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from stc.core.config import load_config  # noqa: E402

BASE_URL = "https://alphacephei.com/vosk/models"
CHUNK = 1024 * 256

# Sizes are approximate and used only for the progress line.
KNOWN_MODELS = {
    "vosk-model-small-en-us-0.15": 40,
    "vosk-model-en-us-0.22": 1800,
    "vosk-model-small-en-gb-0.15": 40,
}

# A Vosk model directory is recognisable by these. Checking for them is what
# distinguishes "the model is installed" from "an empty folder with the right
# name", which is otherwise an unpleasant way to discover a bad extraction.
REQUIRED_ENTRIES = ("am", "conf", "graph")


def human(mb: float) -> str:
    return f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb:.0f} MB"


def is_valid_model(directory: Path) -> bool:
    return directory.is_dir() and all(
        (directory / entry).exists() for entry in REQUIRED_ENTRIES
    )


def report(models_dir: Path, model_id: str) -> int:
    target = models_dir / model_id
    print(f"Model:     {model_id}")
    print(f"Location:  {target}")
    if is_valid_model(target):
        size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
        print(f"Installed: yes ({human(size / 1024 / 1024)})")
        return 0
    if target.exists():
        print("Installed: no — the directory exists but is not a Vosk model")
        print(f"           (expected {', '.join(REQUIRED_ENTRIES)} inside it)")
        return 1
    print("Installed: no")
    print(f"\nRun: python {Path(__file__).name}")
    return 1


def download(url: str, destination: Path, expected_mb: int) -> None:
    print(f"Downloading {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "smart-titan-controls"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            with destination.open("wb") as handle:
                while chunk := response.read(CHUNK):
                    handle.write(chunk)
                    done += len(chunk)
                    if total:
                        percent = done * 100 // total
                        print(f"\r  {percent:3d}%  {done / 1048576:.0f} / "
                              f"{total / 1048576:.0f} MB", end="", flush=True)
                    else:
                        print(f"\r  {done / 1048576:.0f} MB of ~{expected_mb} MB",
                              end="", flush=True)
            print()
    except urllib.error.URLError as exc:
        raise SystemExit(f"\nDownload failed: {exc}") from exc


def extract(archive: Path, models_dir: Path, model_id: str) -> Path:
    print("Extracting…")
    with tempfile.TemporaryDirectory(dir=models_dir) as staging_name:
        staging = Path(staging_name)
        with zipfile.ZipFile(archive) as bundle:
            # Refuse path traversal rather than trusting the archive.
            for entry in bundle.namelist():
                resolved = (staging / entry).resolve()
                if not str(resolved).startswith(str(staging.resolve())):
                    raise SystemExit(f"Refusing unsafe archive entry: {entry}")
            bundle.extractall(staging)

        extracted = next((p for p in staging.iterdir() if p.is_dir()), None)
        if extracted is None:
            raise SystemExit("The archive did not contain a model directory.")

        target = models_dir / model_id
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(extracted), str(target))
        return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report what is installed")
    parser.add_argument("--force", action="store_true", help="re-download over an existing copy")
    parser.add_argument("--model", default=None, help="override the configured model id")
    args = parser.parse_args()

    config = load_config()
    models_dir = config.paths.models_dir
    models_dir.mkdir(parents=True, exist_ok=True)
    model_id = args.model or config.voice.model_id

    if args.check:
        return report(models_dir, model_id)

    target = models_dir / model_id
    if is_valid_model(target) and not args.force:
        print(f"{model_id} is already installed at {target}")
        print("Use --force to download it again.")
        return 0

    expected_mb = KNOWN_MODELS.get(model_id, 0)
    print(f"Model:    {model_id}")
    print(f"Target:   {target}")
    if expected_mb:
        print(f"Size:     about {human(expected_mb)}")
    print()

    with tempfile.TemporaryDirectory() as work:
        archive = Path(work) / f"{model_id}.zip"
        download(f"{BASE_URL}/{model_id}.zip", archive, expected_mb)
        installed = extract(archive, models_dir, model_id)

    if not is_valid_model(installed):
        raise SystemExit(
            f"Extraction finished but {installed} does not look like a Vosk model."
        )

    size = sum(f.stat().st_size for f in installed.rglob("*") if f.is_file())
    print(f"\nInstalled {model_id} ({human(size / 1024 / 1024)})")
    print(f"  {installed}")
    print("\nTurn Voice control on in Settings to use it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
