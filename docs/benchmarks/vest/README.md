# AC9 two-panel vest replay

This local synthetic vest gives an NVIDIA tester and a Radeon tester identical worker inputs. Its two pieces, four seams and closed torso collider were authored for this port. The endpoint meshes in fixture.zip come from the Radeon runs. The scripts and synthetic fixture use the repository’s GPL-3.0-or-later license. An upstream NVIDIA reference is still needed.

## Run on NVIDIA

Use the unmodified upstream AC9 **v0.6.1** source on Windows x64, a supported NVIDIA device, and a Python environment that imports NumPy, **warp-lang 1.17.0**, and **newton 1.6.0**. AC9 loads its own patched Newton solver from that checkout. Use the upstream build of Warp for CUDA. The runner checks the active Warp device and records the driver with `nvidia-smi`. Open PowerShell in this directory. Extract the input data and run these commands.

```powershell
Expand-Archive -Path fixture.zip -DestinationPath .
$py = 'C:\ac9-runtime\Scripts\python.exe'
$solver = 'C:\ac9_cloth_sim\ac9_cloth_sim\solver\run_stages.py'
& $py replay.py --solver $solver --backend CUDA --out results\warmup
1..4 | ForEach-Object {
    & $py replay.py --solver $solver --backend CUDA --out "results\cuda-$_"
    if ($LASTEXITCODE -ne 0) { throw "Replay failed" }
}
```

Adjust those example paths to the installed worker Python and checkout. With a wheel-based Blender installation, make the installed extension site-packages available to the external Python as in the upstream worker environment. Each trial needs a new output directory. Leave diagnostic overrides and GPU remapping unset, keep the thermal/power profile stable, and avoid competing GPU work. Record the host CPU, OS, GPU, driver and local storage medium. This benchmark launches the external worker directly. Blender UI startup, interaction, rendering and meshing are outside the timed region.

## Run on the Linux port

Use the port's `solver/run_stages.py` and build the selected runtime first. Extract fixture.zip into this directory with a ZIP utility or `python -m zipfile -e fixture.zip .` before running. The replay script itself only requires Python with NumPy. Use `--python /path/to/worker/python` if a different interpreter should launch the worker. Use `--backend HIP` with AMD Warp, or `--backend VULKAN` with Blender's Python and the compiled Vulkan components. Software Vulkan and CPU execution are rejected. A numerical result from ZLUDA would be a separate comparison.

## Workload and measurement

- Inputs are `scene.idx.npz` (placed and flat garment geometry, face/piece indices, stitches), `pattern.npz` (AC9 pattern), `avatar.npz` (torso), and two stage configs. The runner checks SHA-256 for each before every trial and resolves file references locally.
- The mesh has 3,298 vertices, 6,258 triangles and 72 stitch pairs at 12 mm spacing. Both stages use a 60 Hz simulation timestep and 10 substeps per frame. Stage 1 sews for 140 frames without gravity using 20 iterations. Stage 2 starts from that trial's sewn result and drapes for 160 frames at −9.81 m/s² with 10 iterations. Frame 300 is the comparison endpoint. All fabric, contact and stitch parameters are in the configs.
- This is the first two fixed stages of the local vest's Phase Sim recipe. The optional early-settling final stage is omitted. The guard and jitter diagnostics are off and both workers are asked to update the live mesh every five frames. Identical requested material settings go through each solver's own implementation.
- Primary metric is elapsed wall time from starting the single worker process to its exit after writing both stages. This includes process startup, model construction, physics, and writing the stage outputs. Input verification, driver and runtime metadata checks, end-mesh export, and result verification are outside the timer. A full warm-up is discarded for each backend. Compare medians and ranges from four fresh processes with warmed caches. Cross-machine wall times include CPU, driver and file-system differences.
- `trial.json` records time, validated frame counts, device, input hashes and stitch gaps. `final.obj` is the endpoint cloth mesh in meters, in the original vertex order. Keep the logs and final meshes from all trials. For Newton, the runner verifies GPU graph execution and reports each stage's median and 95th-percentile synchronized frame-loop time from the worker log. Use this secondary metric only for comparisons between the two Newton modes.

## Compare shape

The `reference/` folder contains all eight measured endpoints. Number 1 is the first measured run on each backend. Load the OBJ files together at the same origin and scale, or use:

```sh
python compare.py reference/hip-1.obj results/cuda-1/final.obj
```

This reports distances between matching vertices in the scene coordinate system and the final stitch gaps, in millimeters. Compare CUDA repeats against one another before interpreting a cross-backend difference. An OBJ from a given run is a regression reference for that implementation and workload. Establishing real-world fit requires a physical reference garment.

The Radeon HIP port and original CUDA both use AC9's Newton VBD on their native device paths. Vulkan uses a separate XPBD solver. HIP–CUDA comparisons assess the Newton port across systems. Vulkan–Newton comparisons assess solver modes. Neither isolates a GPU API's intrinsic speed. See the [original solver](https://github.com/openfashion-labs/ac9_cloth_sim/tree/v0.6.1/ac9_cloth_sim/solver) and [upstream simulation guide](https://github.com/openfashion-labs/ac9_cloth_sim/blob/v0.6.1/docs/en/internals/simulation.md).

## Interpreting the Radeon results

See results.json for hardware, stage settings, timings, stitch gaps, endpoint hashes and all pairwise within-backend comparisons. HIP produced identical endpoint OBJs in all four measured trials. Vulkan’s final shape varied across repeats with the same inputs. World-space distances include a garment shifting relative to the torso. A tightly closed stitch measures seam closure only. Compare multiple independent CUDA runs before interpreting differences in drape.

The unmodified upstream v0.6.1 worker loaded the same garment, pattern and avatar arrays in a CPU check with each stage shortened to one frame. Both stages produced finite coordinates. A full run on native NVIDIA CUDA hardware is still needed.
