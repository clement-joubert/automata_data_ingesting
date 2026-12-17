"""Reconstruct the objects of a project with automata_photogrammetry.

Calls `photogrammetry run` of the external package (third_party submodule or
sibling checkout) on every object of the SoftMetadata XML, in order. Image
preparation (HDR merge, color calibration) is its first stage. The settings
come from <project>/photogrammetry.yaml, or --config.
"""

import argparse
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

STAGES = ["prepare", "sparse", "box", "dense", "mesh", "texture", "export"]


def default_repo() -> Path:
    root = Path(__file__).resolve().parents[3]
    sibling = root.parent / "automata_photogrammetry"
    return sibling if sibling.is_dir() else root / "third_party/automata_photogrammetry"


def project_objects(project: Path) -> list[Path]:
    """Read the same XML object list used by the reconstruction pipeline."""
    xml = project / f"{project.name}.xml"
    root = ET.parse(xml).getroot()
    names = [element.text.strip() for element in
             root.findall(".//{https://altag3d.huma-num.fr/data}po_name")
             if element.text and element.text.strip()]
    if not names:
        raise ValueError(f"No nonempty po_name objects in {xml}")
    objects = []
    for name in names:
        if name in {".", ".."} or "/" in name or "\\" in name:
            raise ValueError(f"Object name must be a directory name: {name!r}")
        path = (project / name).resolve()
        if not path.is_relative_to(project):
            raise ValueError(f"Object directory is outside the project: {path}")
        if path in objects:
            raise ValueError(f"Duplicate object name: {name}")
        objects.append(path)
    return objects


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path_project", "--path-project", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=default_repo(),
                        help="External automata_photogrammetry repo (default: sibling, then submodule).")
    parser.add_argument("--python", default=sys.executable,
                        help="Python executable with the photogrammetry dependencies installed.")
    parser.add_argument("--config", type=Path, help="Default: <project>/photogrammetry.yaml if present.")
    parser.add_argument("--object", help="Process one XML-listed object (default: all).")
    parser.add_argument("--until", choices=STAGES, help="Last stage to run (default: export).")
    parser.add_argument("--from", dest="from_stage", choices=STAGES[1:], help="Run this stage again, and the next ones.")
    parser.add_argument("--overwrite", action="store_true", help="Delete previous results and start again.")
    args = parser.parse_args(argv)

    try:
        project = args.path_project.expanduser().resolve(strict=True)
        repo = args.repo.expanduser().resolve(strict=True)
        if not (repo / "automata_photogrammetry/cli.py").is_file():
            raise ValueError(f"Not an automata_photogrammetry checkout: {repo}")
        objects = project_objects(project)
        if args.object:
            objects = [obj for obj in objects if obj.name == args.object]
            if not objects:
                raise ValueError(f"Object {args.object!r} is not listed in the project XML.")
        for obj in objects:
            raw = obj / "photogrammetry/raw_data"
            if not raw.is_dir() or not any(raw.glob("*.json")):
                raise ValueError(f"Expected RAW files with JSON sidecars in {raw}")

        # Keep a venv's executable path; resolve() could follow its symlink
        # to the system interpreter and lose the virtual environment.
        python = args.python
        if Path(python).expanduser().is_file():
            python = str(Path(python).expanduser().absolute())
        command = [python, "-m", "automata_photogrammetry"]
        if args.config:
            command += ["--config", str(args.config.expanduser().resolve(strict=True))]
        options = []
        if args.until:
            options += ["--until", args.until]
        if args.from_stage:
            options += ["--from", args.from_stage]
        if args.overwrite:
            options.append("--restart")
        for obj in objects:
            print(f"Reconstructing {obj.name}", flush=True)
            subprocess.run([*command, "run", str(obj), *options], cwd=repo, check=True)
    except (OSError, ValueError, ET.ParseError) as error:
        parser.exit(1, f"ERROR: {error}\n")
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"ERROR: Photogrammetry command failed (exit {error.returncode}). See output above.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
