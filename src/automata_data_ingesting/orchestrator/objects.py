"""Translate the orchestrator object ids into the SoftMetadata object names.

The orchestrator names an object by an id from the vision system, the project
tree by the names entered in SoftMetadata. Each node replaces the id of an
incoming command by the name, and puts the id back in what it sends to the
orchestrator. A new id takes the next XML object not used yet, so the objects
must be put in the box in the XML order.

The table is <project>/object_ids.json ({id: name}), shared by the nodes and
locked while a new id is added. Edit it by hand to fix a wrong match.
"""

import fcntl
import json
from pathlib import Path

from ..photogrammetry.pipeline import project_objects

TABLE = "object_ids.json"
ID_FIELD = "object_id"  # mqtt_formats.yaml of the orchestrator


def read_table(project: Path) -> dict[str, str]:
    path = project / TABLE
    return json.loads(path.read_text()) if path.is_file() else {}


def object_name(project: Path, object_id) -> str:
    object_id = str(object_id)
    names = [obj.name for obj in project_objects(project)]
    if object_id in names:
        return object_id  # Already a SoftMetadata name
    with open(project / TABLE, "a+") as table:
        fcntl.flock(table, fcntl.LOCK_EX)  # Released on close
        table.seek(0)
        ids = json.loads(table.read() or "{}")
        if object_id not in ids:
            free = [name for name in names if name not in ids.values()]
            if not free:
                raise ValueError(f"No object left in {project.name} for id {object_id}")
            ids[object_id] = free[0]
            table.seek(0)
            table.truncate()
            json.dump(ids, table, indent=2)
            print(f"[INFO] Object id {object_id} -> {free[0]}", flush=True)
        return ids[object_id]


def orchestrator_id(project: Path, name: str) -> str:
    for object_id, value in read_table(project).items():
        if value == name:
            return object_id
    return name


def translate(project: Path, payload: bytes, to_name: bool = True) -> bytes:
    """Replace the object id of a JSON command (to_name) or report (not to_name)."""
    try:
        message = json.loads(payload)
    except ValueError:
        return payload
    if not isinstance(message, dict) or message.get(ID_FIELD) is None:
        return payload
    try:
        value = message[ID_FIELD]
        message[ID_FIELD] = object_name(project, value) if to_name else orchestrator_id(project, value)
    except ValueError as error:
        print(f"[ERROR] {error}", flush=True)
        return payload
    return json.dumps(message).encode()
