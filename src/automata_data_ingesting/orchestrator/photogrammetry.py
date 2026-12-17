"""imaging_3di subsystem of the orchestrator on a SoftMetadata project.

Runs `photogrammetry node` of automata_photogrammetry, with the object id of
the commands replaced by the SoftMetadata name (see objects.py): the node then
finds <project>/<name>/ directly. Its status carries no object id.

    python -m automata_data_ingesting.orchestrator.photogrammetry --path_project data/X
"""

import argparse
from pathlib import Path
import sys
from types import SimpleNamespace

from ..photogrammetry.pipeline import default_repo
from .objects import translate


def project_node(base, project: Path):
    class ProjectImaging3DNode(base):
        def on_message(self, client, userdata, message):
            message = SimpleNamespace(topic=message.topic, payload=translate(project, message.payload))
            super().on_message(client, userdata, message)
    return ProjectImaging3DNode


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path_project", "--path-project", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=default_repo())
    parser.add_argument("--config", type=Path, help="Default: <project>/photogrammetry.yaml if present.")
    parser.add_argument("--broker")
    parser.add_argument("--port", type=int)
    args = parser.parse_args(argv)

    sys.path.insert(0, str(args.repo.expanduser().resolve()))
    from automata_photogrammetry.config import load_config
    from automata_photogrammetry.node import Imaging3DNode

    project = args.path_project.expanduser().resolve()
    config = load_config(project, args.config)
    node = project_node(Imaging3DNode, project)(project, config)
    try:
        node.run(args.broker or config["node"]["broker"], args.port or config["node"]["port"])
    except KeyboardInterrupt:
        print("\n[INFO] Node stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
