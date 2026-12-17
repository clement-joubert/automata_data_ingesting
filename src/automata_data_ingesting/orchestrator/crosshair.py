"""ai_analysis subsystem of the orchestrator on a SoftMetadata project.

Runs the service of third_party/automata_crosshair (ai_analysis_service.py)
on <project>/<name>/, with two additions so that the submodule is used
unchanged:

  * the object id of the commands is replaced by the SoftMetadata name, and
    the id received is put back in the points sent to the orchestrator
    (see objects.py);
  * the orchestrator asks for the points right after the HSI scan, while the
    mesh is still being reconstructed in the background: the job first waits
    for photogrammetry/processed_data/mesh.frame.json, the last file written by
    the photogrammetry export.

    python -m automata_data_ingesting.orchestrator.crosshair --path_project data/X
"""

import argparse
import logging
from pathlib import Path
import signal
import sys
import threading
import time
from types import SimpleNamespace

from .objects import translate

CROSSHAIR_DIR = Path(__file__).resolve().parents[3] / "third_party/automata_crosshair"
MESH_READY = "photogrammetry/processed_data/mesh.frame.json"


def load_service():
    sys.path.insert(0, str(CROSSHAIR_DIR))
    import ai_analysis_service
    return ai_analysis_service


def project_service(base, project: Path, mesh_timeout: float, poll: float = 5.0):
    class ProjectAIAnalysis(base):
        def _on_message(self, client, userdata, msg):
            msg = SimpleNamespace(topic=msg.topic, payload=translate(project, msg.payload))
            super()._on_message(client, userdata, msg)

        def publish_response(self, topic, payload, *args, **kwargs):
            if topic == self.t_response:
                payload = translate(project, payload, to_name=False)
            return self.mqtt_publish(topic, payload, *args, **kwargs)

        def start(self):
            # The service publishes its points with client.publish directly.
            self.mqtt_publish, self.client.publish = self.client.publish, self.publish_response
            super().start()

        def _run_job(self, name):
            deadline = time.time() + mesh_timeout
            while not (project / name / MESH_READY).is_file():
                if self.cancelled:
                    return
                if time.time() > deadline:
                    logging.error("no mesh for object %s after %.0f s", name, mesh_timeout)
                    self._set_state("error")
                    return
                time.sleep(poll)
            super()._run_job(name)
    return ProjectAIAnalysis


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path_project", "--path-project", type=Path, required=True)
    parser.add_argument("--config", help="JSON config of the service (ai_analysis_config.example.json)")
    parser.add_argument("--broker")
    parser.add_argument("--port", type=int)
    parser.add_argument("--python", help="Python for the crosshair steps (default: this one).")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--mesh-timeout", type=float, default=3600,
                        help="Seconds to wait for the reconstructed mesh (default: 3600).")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                        datefmt="%H:%M:%S")

    project = args.path_project.expanduser().resolve()
    args.data_root = project
    service = load_service()
    node = project_service(service.AIAnalysisService, project, args.mesh_timeout)(
        service.load_config(args))

    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    node.start()
    while not stop.is_set():
        time.sleep(0.2)
    node.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
