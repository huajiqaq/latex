#!/usr/bin/env python3
# Copyright (c) 2026 huarangmeng. SPDX-License-Identifier: MIT
"""Validate and package the isolated, pinned PR 77 Maven repository."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

VERSION = "0.0.0-pr77-bf1dbfd-SNAPSHOT"
SOURCE = "bf1dbfd9fe28bcb29b44a00713da43cf457fc75c"
MODULES = ("latex-base", "latex-parser", "latex-renderer", "latex-fonts-katex", "latex-fonts-opentype")


def package(repository, output):
    group = repository / "io/github/huarangmeng"
    metadata = list(group.glob(f"*/{VERSION}/*.module"))
    if not metadata:
        raise ValueError("No Gradle module metadata was published")
    published = {}
    for path in metadata:
        data = json.loads(path.read_text(encoding="utf-8"))
        component = data["component"]
        if component["version"] != VERSION or component["group"] != "io.github.huarangmeng":
            raise ValueError(f"Unexpected publication identity: {path}")
        artifact = path.parent.parent.name
        owner = component["module"]
        if owner not in MODULES or not (artifact == owner or artifact.startswith(owner + "-")):
            raise ValueError(f"Publication path does not match its component owner: {path}")
        if artifact in published:
            raise ValueError(f"Duplicate publication: {artifact}")
        # Platform metadata may point back to the root component; its Maven path owns the coordinates.
        published[artifact] = path.parent
        if not list(path.parent.glob("*.pom")):
            raise ValueError(f"Missing POM: {path}")
        for variant in data["variants"]:
            for dependency in variant.get("dependencies", []):
                if dependency["group"] == "io.github.huarangmeng" and dependency["module"].startswith("latex-"):
                    if dependency["version"].get("requires") != VERSION:
                        raise ValueError(f"Mixed LaTeX dependency versions: {path}")
            for asset in variant.get("files", []):
                matches = [file for file in path.parent.iterdir()
                           if file.is_file() and file.stat().st_size == asset["size"]
                           and hashlib.sha256(file.read_bytes()).hexdigest() == asset["sha256"]]
                if not matches:
                    raise ValueError(f"Missing published variant asset: {path}: {asset['name']}")
    for module in MODULES:
        if module not in published:
            raise ValueError(f"Missing root publication: {module}")
        root = json.loads(next(published[module].glob("*.module")).read_text(encoding="utf-8"))
        variants = {variant["name"] for variant in root["variants"]}
        for platform in ("android", "jvm", "js", "wasmJs", "iosArm64", "iosSimulatorArm64", "macosArm64"):
            if not any(name.startswith(platform) for name in variants):
                raise ValueError(f"Missing target {platform}: {module}")
        for variant in root["variants"]:
            target = variant.get("available-at")
            if target and target["module"] not in published:
                raise ValueError(f"Missing platform publication: {target['module']}")
    forbidden = ("opentype-test-fonts", "NewCMMath-Regular.otf", "STIXTwoMath-Regular.otf", "upstream-patches.json")
    for artifact in group.rglob("*"):
        if artifact.is_file() and artifact.suffix in (".jar", ".aar", ".klib"):
            with zipfile.ZipFile(artifact) as archive:
                if any(token in name for name in archive.namelist() for token in forbidden):
                    raise ValueError(f"Test/build-only resources leaked into {artifact}")
    output.mkdir(parents=True, exist_ok=True)
    archive_path = output / "latex-pr77-bf1dbfd-maven.zip"
    if archive_path.exists():
        raise ValueError("Refusing to overwrite snapshot archive")
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(repository.rglob("*")):
            if file.is_file():
                archive.write(file, "maven/" + file.relative_to(repository).as_posix())
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    (output / "SHA256SUMS").write_text(f"{digest}  {archive_path.name}\n", encoding="utf-8")
    (output / "snapshot.json").write_text(json.dumps({
        "sourceRepository": "https://github.com/huajiqaq/latex",
        "sourceCommit": SOURCE,
        "version": VERSION,
        "unsignedTestSnapshot": True,
        "modules": sorted(published),
        "archiveSha256": digest,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Validated {len(published)} publications and packaged {archive_path.name}: {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    package(args.repository, args.output)
