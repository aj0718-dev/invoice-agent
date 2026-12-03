"""
Deploy to Hugging Face Spaces (Docker) in one command.
Note: Docker Spaces now require a Hugging Face PRO plan; the free option is Render (render.yaml).

    python scripts/deploy_hf.py

Needs in .env (git-ignored):
    HF_TOKEN=hf_...            a Hugging Face access token with WRITE permission
    HF_SPACE=username/invoice-agent
    GEMINI_API_KEY=...         copied into the Space as a SECRET (never into the code)

What it does:
  1. creates the Space (public, Docker) if it doesn't exist yet
  2. uploads exactly the files committed to git (`git archive HEAD`), so .env,
     the private case-study brief and local data can never be uploaded
  3. stores GEMINI_API_KEY as a Space secret
  4. prints the public URL. The Space then builds the Dockerfile (~3-5 minutes).
"""
from __future__ import annotations

import io
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

SPACES_HEADER = """---
title: AP Invoice Agent
emoji: 🧾
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
short_description: Invoice PDF to approve/hold/reject, with every step shown
---

"""


def main():
    token, space = os.environ.get("HF_TOKEN"), os.environ.get("HF_SPACE")
    if not token or not space:
        sys.exit("Set HF_TOKEN and HF_SPACE (e.g. yourname/invoice-agent) in .env first.")
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        print("Note: uncommitted changes are NOT deployed (only what's committed):\n" + dirty)

    api = HfApi(token=token)
    api.create_repo(space, repo_type="space", space_sdk="docker", private=False, exist_ok=True)
    print(f"Space ready: {space}")

    archive = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(tmp, filter="data")
        readme = Path(tmp) / "README.md"  # Spaces needs this header; kept out of the GitHub README
        readme.write_text(SPACES_HEADER + readme.read_text(encoding="utf-8"), encoding="utf-8")
        files = sum(1 for p in Path(tmp).rglob("*") if p.is_file())
        print(f"Uploading {files} committed files…")
        # Keep the Space's own .gitattributes (it tells HF how to store binary files like the sample PDFs).
        api.upload_folder(folder_path=tmp, repo_id=space, repo_type="space",
                          commit_message="Deploy from local repo", ignore_patterns=[".gitattributes"])

    key = os.environ.get("GEMINI_API_KEY")
    if key:
        api.add_space_secret(space, "GEMINI_API_KEY", key)
        print("GEMINI_API_KEY stored as a Space secret.")
    else:
        print("No GEMINI_API_KEY in .env: the app will run with the offline reader only.")

    owner, name = space.split("/")
    print(f"\nBuilding now (3-5 min). Status: https://huggingface.co/spaces/{space}")
    print(f"Public app URL:           https://{owner.lower()}-{name.lower().replace('_', '-').replace('.', '-')}.hf.space")


if __name__ == "__main__":
    main()
