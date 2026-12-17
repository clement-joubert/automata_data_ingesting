"""VimbaX camera client that writes each acquisition into its object folder.

Same program as third_party/mqtt_client_tutorial/applications/VimbaX, except
for the saved files: the object id sent by the robot is replaced by the
SoftMetadata name (see objects.py), and the files go to
<project>/<name>/photogrammetry/raw_data. The status still carries the id
received. All the other options are those of vimbax_mqtt_app.py.

    python -m automata_data_ingesting.orchestrator.camera --path_project data/X --device real
"""

import argparse
from pathlib import Path
import sys

from .objects import object_name

VIMBAX_DIR = Path(__file__).resolve().parents[3] / "third_party/mqtt_client_tutorial/applications/VimbaX"


def load_vimbax():
    sys.path.insert(0, str(VIMBAX_DIR))
    import vimbax_mqtt_app
    return vimbax_mqtt_app


def project_camera_app(base, project: Path):
    class ProjectCameraApp(base):
        def _save_measurement(self, object_id, *args, **kwargs):
            name = object_name(project, object_id)
            self._measures_dir = str(project / name / "photogrammetry/raw_data")
            return super()._save_measurement(name, *args, **kwargs)
    return ProjectCameraApp


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument("--path_project", "--path-project", type=Path, required=True)
    args, camera_args = parser.parse_known_args(argv)
    project = args.path_project.expanduser().resolve()

    vimbax = load_vimbax()
    vimbax.VimbaXCameraApp = project_camera_app(vimbax.VimbaXCameraApp, project)
    # The initial folder is only used for the processing logs of the client.
    sys.argv = [sys.argv[0], *camera_args, "--measures-dir", str(project / "camera_logs")]
    return vimbax.main()


if __name__ == "__main__":
    raise SystemExit(main())
