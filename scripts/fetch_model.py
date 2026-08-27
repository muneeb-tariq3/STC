"""Download the local SLM weights.

Run explicitly, never automatically:

    python scripts/fetch_model.py                    # the default model
    python scripts/fetch_model.py --list
    python scripts/fetch_model.py --model qwen3-1.7b-q4_k_m
    python scripts/fetch_model.py --check            # report what's installed

This is the only script in STC that touches the network, and it exists so that
downloading ~2.5 GB is a decision the user makes rather than something the
application does behind their back on first launch.

The application itself never calls this. If the weights are absent, STC runs
normally on the deterministic command path and says so on the Settings page.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from stc.core.paths import app_paths  # noqa: E402
from stc.intelligence.model_registry import (  # noqa: E402
    DEFAULT_CHAT_MODEL_ID,
    DEFAULT_MODEL_ID,
    MODELS,
    ModelDescriptor,
)

HF_TEMPLATE = "https://huggingface.co/{repo}/resolve/main/{filename}?download=true"
CHUNK = 1024 * 256
MAX_ATTEMPTS = 8
"""A 2.4 GB transfer will hit a dropped connection; resume rather than restart."""


def download_url(model: ModelDescriptor) -> str:
    return HF_TEMPLATE.format(repo=model.repo, filename=model.filename)


def human(num_bytes: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(num_bytes) < 1024:
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} TB"


DEFAULTS = {DEFAULT_MODEL_ID, DEFAULT_CHAT_MODEL_ID}


def list_models() -> None:
    print(f"{'ID':<40} {'ROLE':<10} {'SIZE':>8}  {'CTX':>6}  DESCRIPTION")
    for model in MODELS.values():
        marker = " (default)" if model.id in DEFAULTS else ""
        print(
            f"{model.id:<40} {model.role.value:<10} "
            f"{human(model.file_size_mb * 1024 * 1024):>8}  "
            f"{model.default_context:>6}  {model.display_name}{marker}"
        )


def check(models_dir: Path) -> int:
    print(f"Models directory: {models_dir}\n")
    any_installed = False
    for model in MODELS.values():
        path = model.path_in(models_dir)
        if path.exists():
            any_installed = True
            size = path.stat().st_size
            print(f"  [installed] {model.id}  ({human(size)})")
            print(f"              ~{model.ram_estimate_mb(model.default_context)} MB RAM "
                  f"at {model.default_context} ctx")
        else:
            print(f"  [missing]   {model.id}")
    if not any_installed:
        print("\nNo models installed. STC will run on the deterministic command path only.")
    return 0


def fetch(model: ModelDescriptor, models_dir: Path, force: bool) -> int:
    target = model.path_in(models_dir)
    if target.exists() and not force:
        print(f"Already present: {target}")
        print("Re-download with --force.")
        return 0

    url = download_url(model)
    partial = target.with_suffix(target.suffix + ".part")
    models_dir.mkdir(parents=True, exist_ok=True)

    free = shutil.disk_usage(models_dir).free
    needed = model.file_size_mb * 1024 * 1024 * 1.05
    if free < needed:
        print(f"Not enough disk space: need ~{human(needed)}, have {human(free)}.")
        return 1

    print(f"Model : {model.display_name}")
    print(f"From  : {url}")
    print(f"To    : {target}")
    print(f"Size  : ~{human(model.file_size_mb * 1024 * 1024)}")
    print(f"RAM   : ~{model.ram_estimate_mb(model.default_context)} MB "
          f"at {model.default_context} context\n")

    # A multi-gigabyte transfer will meet a dropped connection sooner or later.
    # Partial output is kept and resumed with a Range request rather than
    # restarting from zero.
    for attempt in range(1, MAX_ATTEMPTS + 1):
        resume_from = partial.stat().st_size if partial.exists() else 0
        headers = {"User-Agent": "smart-titan-controls"}
        if resume_from:
            headers["Range"] = f"bytes={resume_from}-"
            print(f"  resuming at {human(resume_from)} (attempt {attempt}/{MAX_ATTEMPTS})")

        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=60) as response:
                # A server that ignores Range replies 200; start over rather
                # than appending to a prefix we would then corrupt.
                if resume_from and response.status != 206:
                    print("  server ignored resume; restarting")
                    partial.unlink(missing_ok=True)
                    resume_from = 0

                total = int(response.headers.get("Content-Length") or 0) + resume_from
                done = resume_from
                mode = "ab" if resume_from else "wb"

                with partial.open(mode) as out:
                    while chunk := response.read(CHUNK):
                        out.write(chunk)
                        done += len(chunk)
                        if total:
                            print(f"\r  {done * 100 / total:5.1f}%  "
                                  f"{human(done)} / {human(total)}", end="", flush=True)
                print()

            if total and partial.stat().st_size < total:
                raise OSError(f"truncated: {partial.stat().st_size} of {total} bytes")
            break

        except KeyboardInterrupt:
            print(f"\nCancelled. Partial file kept at {partial.name}; rerun to resume.")
            return 130
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            print(f"\n  attempt {attempt} failed: {exc}")
            if attempt == MAX_ATTEMPTS:
                print(f"\nDownload failed after {MAX_ATTEMPTS} attempts.")
                print(f"Partial file kept at {partial}; rerun to resume.")
                return 1
            time.sleep(min(30, 3 * attempt))

    digest = hashlib.sha256()
    with partial.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)

    partial.replace(target)
    print(f"\nSaved   : {target}")
    print(f"Size    : {human(target.stat().st_size)}")
    print(f"SHA-256 : {digest.hexdigest()}")
    print("\nSet intelligence.model_id in your settings.json if this isn't the default.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Download a local SLM for STC.")
    parser.add_argument("--model", default=DEFAULT_MODEL_ID, help="model id (see --list)")
    parser.add_argument(
        "--chat", action="store_true",
        help="fetch the conversational model instead of the assistant's",
    )
    parser.add_argument("--list", action="store_true", help="list known models and exit")
    parser.add_argument("--check", action="store_true", help="report what's installed")
    parser.add_argument("--force", action="store_true", help="re-download if present")
    args = parser.parse_args()

    models_dir = app_paths().models_dir

    if args.list:
        list_models()
        return 0
    if args.check:
        return check(models_dir)

    model = MODELS.get(DEFAULT_CHAT_MODEL_ID if args.chat else args.model)
    if model is None:
        print(f"Unknown model: {args.model}\n")
        list_models()
        return 1

    return fetch(model, models_dir, args.force)


if __name__ == "__main__":
    raise SystemExit(main())
