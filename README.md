<div align="center">


# AUTOMATA · Direct Ingesting

Prepare acquisitions, reconstruct objects, calculate measurement points, and upload to Archeogrid.

</div>

| Step | Task | Command |
| :---: | --- | --- |
| 1 | [Data tree and metadata](#step-1-generate-the-data-tree-and-metadata) | `automata-metadata` |
| 2 | [Photogrammetry](#step-2-launch-photogrammetry) | `automata-photogrammetry` |
| 3 | [HSI registration and points](#step-3-launch-hsi-registration-and-point-calculation) | `automata-crosshair` |
| 4 | [Archeogrid upload](#step-4-upload-to-archeogrid) | `automata-upload` |

## Setup

**Requirements:** Python 3.11+ and Tkinter for the metadata UI.
Install COLMAP 4.2.1 and OpenMVS 2.4.0 separately and add their executables to `PATH`.

Run from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
git submodule update --init
python -m pip install -e ".[processing]"
```

On Windows, create the environment with `py -3 -m venv .venv` and run commands
from `.venv/Scripts/` without activation.

The `processing` extra installs the Python dependencies for photogrammetry and HSI.
For metadata and upload only, use `python -m pip install -e .`.
Tkinter, COLMAP/OpenMVS, OpenGL, and the NVIDIA driver are installed separately.
For GPU processing, install PyTorch/torchvision builds compatible with your GPU
and driver; this workstation uses the CUDA 13.0 builds.

The current working environment uses Python 3.14.4. Dependency ranges in
`pyproject.toml` describe supported packages; they are not an exact environment lock.

## Run the workflow

```bash
automata-pipeline --path_project data/20261019_QB1stTEST --ask-password
```

Runs steps 1–4 in order and stops on any failure. Metadata entry and ROI selection
remain interactive. In the metadata UI, export the named batch under `data/`,
then close the UI. Acquisition files and edited photogrammetry configs must be
in place before step 2; see the individual steps below.

For a **new project**, create the tree first:

```bash
automata-pipeline --path_project data/20261019_QB1stTEST --to-step 1
```

Add the acquisition files and `photogrammetry.yaml` (see step 2). Resume when
the inputs are ready:

```bash
automata-pipeline --path_project data/20261019_QB1stTEST --from-step 2 --ask-password
```

Use `--from-step 3` to resume at HSI processing, or `--to-step 3` to stop before
uploading. `--config` defaults to `configs/sftp.toml` and is required for uploads.
Pass `--photogrammetry-config` to use another photogrammetry settings file. Separate environments
can be selected with `--metadata-python`, `--photogrammetry-python`, and
`--crosshair-python`. The individual commands below remain available.
You can also run `python -m automata_data_ingesting`.

## Run with the AUTOMATA orchestrator

The machine is driven by the [AUTOMATA orchestrator](https://github.com/GDqbrobotics/Automata_Project_Orchestrator).
Three MQTT nodes serve all the objects of a project:

| Node | Orchestrator subsystem | Role |
| --- | --- | --- |
| photogrammetry (`photogrammetry node`) | `imaging_3di` | Waits for the images of the scan, then reconstructs in the background |
| camera (VimbaX client) | — (driven by robot 2) | Writes the images in `<object>/photogrammetry/raw_data/` |
| crosshair (`ai_analysis_service.py`) | `ai_analysis` | Waits for the mesh, then publishes the XRF/Raman points |

```bash
python -m pip install -e ".[processing,orchestrator]"
python launch_gui.py      # in the orchestrator repo
automata-nodes            # in this repo
```

`automata-nodes` first opens the metadata UI: fill it in, use **Export XML +
folders** (under `data/`), then close the UI. The nodes then start on the
exported project. To serve an existing project, skip the UI with
`--path_project data/20261019_QB1stTEST`.

Then set `imaging_3di` and `ai_analysis` to REAL in the GUI (simulation mode)
and press Start. `Ctrl+C` stops the nodes. Options: `--broker`, `--port`,
`--camera-device sim|real`, `--photogrammetry-config`, and one Python per node
(`--metadata-python` with Tkinter, `--photogrammetry-python`, `--camera-python`
with vmbpy, `--crosshair-python`).

The orchestrator names an object by its vision id, the project by the
SoftMetadata names. Each node replaces the id of the commands it receives by
the name, and puts the id back in what it reports (points, camera status), so
the orchestrator only sees its own ids. **Each new id takes the next XML
object**, so put the objects in the box in the XML order. The table is
`<project>/object_ids.json`; edit it to fix a wrong match. No restart is
needed between objects.

## Step 1: Generate the data tree and metadata

```bash
automata-metadata
```

Enter the batch and object metadata in the UI, then select **Export XML + folders**
and choose this repository's `data/` as the parent directory. For example:

```text
data/20261019_QB1stTEST/
├── 20261019_QB1stTEST.xml
├── Calibration/
└── TestMonteLupo/
    ├── photogrammetry/{raw_data,processed_data,paradata}/
    ├── HSI/{raw_data,processed_data,paradata}/
    └── …
```

Use simple object codes such as `TestMonteLupo` so XML object names match their
folder names. Place acquisitions in the corresponding `raw_data/` folders.
The deposit title must match the project folder in `--path_project`.
Use **Session: Save / Load** for unfinished entry and **Load XML** to edit an
existing export. **Export XML only** does not create the folder tree.
See the [SoftMetadata quick guide](src/automata_data_ingesting/metadata/quick-guide-SoftMetadata_V0.1.md)
for the updated UI.

## Step 2: Launch photogrammetry

**Requirements:** the `automata_photogrammetry` dependencies and COLMAP/OpenMVS.
The sibling repo is used by default, falling back to the bundled submodule
(branch `codex-refactor`). Use `--repo` or `--python` to select another
checkout or processing environment.

Put the camera RAW files and their JSON sidecars in `photogrammetry/raw_data/`.
Settings (calibration, bounding box, HDR, color profile) are read from
`<project>/photogrammetry.yaml`, or from `--config`; see the
[photogrammetry README](third_party/automata_photogrammetry/README.md).

```bash
automata-photogrammetry --path_project data/20261019_QB1stTEST
```

**Output:** `processed_data/textured_mesh.glb`, `mesh.ply` and `mesh.frame.json`.
Use `--object NAME` for one object, `--until STAGE` / `--from STAGE` to run part
of the stages, and `--overwrite` to start again from scratch.

## Step 3: Launch HSI registration and point calculation

**Requirements:** The `processing` extra above and OpenGL.

Provide one HSI acquisition per object:

```text
HSI/raw_data/
├── capture/       # Acquisition .raw + matching .hdr; dark/white references allowed
├── metadata/      # Acquisition XML containing datacube_angle
└── results/       # One REFLECTANCE_*.png and one RGBVIEWFINDER_*.png
```

```bash
automata-crosshair --path_project data/20261019_QB1stTEST
```

Draw the ROI box, press **Enter** to segment, then **S** to save. Clustering, registration
on the photogrammetry mesh, and XRF/Raman point generation follow automatically.

**Output:** Results go into `HSI/processed_data/{roi,roi_clustered,crosshair}/`, including PLYs
and JSON point coordinates in centimetres.

Use `--python` for another environment, `--object TestMonteLupo` for one object,
or `--overwrite` to recompute. Resume individual stages with
`--step segment|cluster|points`. Ray casting uses batches of 64; reduce
`--ray-batch-size` if memory is limited. `--grid-size 128` lowers mapping resolution.
Source meshes default to metres; override with `--mesh-units cm|mm`.

## Step 4: Upload to Archeogrid

Copy `configs/sftp.example.toml` to `configs/sftp.toml`. Set the server, username,
and existing writable `remote_root`; keep passwords out of this file.
Before the first upload, connect with `sftp -P 22 username@hostname` and verify
the server fingerprint with its administrator.

```bash
automata-upload 20261019_QB1stTEST --config configs/sftp.toml --ask-password
```

Uploads the complete project folder under `remote_root`. Use `--dry-run` to preview.
For SSH keys, omit `--ask-password`, configure `key_file`, and use
`--ask-passphrase` if encrypted. Existing files are refused; inspect partial
uploads before retrying. Keep the source unchanged during upload.
