"""Create a project with SoftMetadata, then start its nodes for the orchestrator.

  * photogrammetry node   imaging_3di: waits for the images, reconstructs
  * camera client         writes the images in <object>/photogrammetry/raw_data
  * crosshair node        ai_analysis: XRF/Raman points once the mesh exists

The project is the one exported by the SoftMetadata UI (Export XML + folders),
opened first; --path_project skips the UI to serve an existing project. The
nodes serve every object of the project, so they are started once per
project. Ctrl+C, or the end of any node, stops all of them.
"""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

from ..photogrammetry.pipeline import default_repo, project_objects

SRC = Path(__file__).resolve().parents[2]
METADATA_UI = SRC / "automata_data_ingesting/metadata/launcher.py"
PROJECT_MARK = "AUTOMATA_PROJECT="  # Printed by SoftMetadata after an export


def create_project(python: str) -> Path | None:
    """Open SoftMetadata and return the last project folder exported, if any."""
    ui = subprocess.Popen([python, str(METADATA_UI)], stdout=subprocess.PIPE, text=True)
    project = None
    for line in ui.stdout:
        if line.startswith(PROJECT_MARK):
            project = Path(line[len(PROJECT_MARK):].strip())
        else:
            print(line, end="", flush=True)
    ui.wait()
    return project


def commands(args, project: Path) -> dict[str, list[str]]:
    mqtt = ["--broker", args.broker, "--port", str(args.port)]
    photo = [args.photogrammetry_python, "-m", "automata_data_ingesting.orchestrator.photogrammetry",
             "--path_project", str(project), *mqtt,
             "--repo", str(args.photogrammetry_repo.expanduser().resolve())]
    if args.photogrammetry_config:
        photo += ["--config", str(args.photogrammetry_config.expanduser().resolve())]
    camera = [args.camera_python, "-m", "automata_data_ingesting.orchestrator.camera",
              "--path_project", str(project), *mqtt, "--device", args.camera_device]
    crosshair = [args.crosshair_python, "-m", "automata_data_ingesting.orchestrator.crosshair",
                 "--path_project", str(project), *mqtt, "--python", args.crosshair_python]
    return {
        "photogrammetry": photo,
        "camera": camera,
        "crosshair": crosshair,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path_project", "--path-project", type=Path,
                        help="Existing project: skip the SoftMetadata UI.")
    parser.add_argument("--metadata-python", default=sys.executable, help="Python with Tkinter.")
    parser.add_argument("--broker", default="localhost")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--camera-device", choices=["sim", "real"], default="real")
    parser.add_argument("--photogrammetry-repo", type=Path, default=default_repo())
    parser.add_argument("--photogrammetry-config", type=Path,
                        help="Default: <project>/photogrammetry.yaml if present.")
    parser.add_argument("--photogrammetry-python", default=sys.executable)
    parser.add_argument("--camera-python", default=sys.executable, help="Python with vmbpy.")
    parser.add_argument("--crosshair-python", default=sys.executable)
    args = parser.parse_args(argv)

    project = args.path_project
    if project is None:
        print("Fill in the metadata, use Export XML + folders, then close the UI.", flush=True)
        project = create_project(args.metadata_python)
        if project is None:
            parser.exit(1, "ERROR: The UI was closed without exporting a project folder.\n")
    try:
        project = project.expanduser().resolve(strict=True)
        project_objects(project)  # Fail now if the SoftMetadata export is missing
    except (OSError, ValueError, ET.ParseError) as error:
        parser.exit(1, f"ERROR: {error}\n")

    # Our package is importable by every interpreter, installed or not.
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(SRC), os.environ.get("PYTHONPATH")])))
    processes = {name: subprocess.Popen(command, env=env) for name, command in commands(args, project).items()}
    print(f"Nodes running for {project.name}: {', '.join(processes)} (Ctrl+C to stop)", flush=True)
    code = 0
    try:
        while all(p.poll() is None for p in processes.values()):
            time.sleep(1)
        for name, p in processes.items():
            if p.poll() is not None:
                print(f"ERROR: node {name} exited (code {p.returncode}), stopping the others.", file=sys.stderr)
                code = 1
    except KeyboardInterrupt:
        pass
    finally:
        for p in processes.values():
            if p.poll() is None:
                p.terminate()
        for p in processes.values():
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
