# Test steps for Linux with NVIDIA

[日本語](linux-cuda-testing.md)

These steps test AC9 Cloth Sim on Linux (x86-64) with an NVIDIA GPU.

A short calculation and starting Blender have been confirmed on WSL2 (Linux on Windows). Dressing, playback and simulation time on a regular Linux system are not tested. If you test on WSL2, say so in your report.

The whole process and how to report are in [the test steps](gpu-testing.en.md).

## What you need

- 64-bit (x86-64) Linux with an NVIDIA GPU and its driver already installed
- Blender 5.2
- Python 3.12, including venv
- The test ZIP for Linux with NVIDIA (its name ends in `linux-cuda-test.zip`)

Drivers and OS packages are not installed automatically. If something required is missing, the steps stop there. The ZIP for Linux with AMD cannot be used for this test.

## Create the environment and start Blender

In a new, empty folder, run these commands in order. Replace the paths of the ZIP and Blender with your own absolute paths.

```sh
python3.12 -m zipfile -e /path/to/linux-cuda-test.zip addon
python3.12 addon/tools/cuda/prepare_runtime.py --work-dir "$PWD/runtime"
python3.12 addon/tools/cuda/launch_test.py \
  --blender /absolute/path/to/blender \
  --python "$PWD/runtime/venv/bin/python" \
  --addon-zip /path/to/linux-cuda-test.zip \
  --work-dir "$PWD/test-session"
```

The second command creates a new Python environment used only for testing, installs Warp 1.17.0 and Newton 1.6.0, and runs a short calculation on the NVIDIA GPU. Existing Python environments are not changed. It fails if it falls back to the CPU or uses the Warp for AMD.

The third command checks the short calculation once more and then opens Blender with settings used only for testing. Your normal add-ons and preferences are not used, and no settings are saved. Close that Blender when you have finished testing.

If it fails, keep the records and try again in another empty folder.

## Check that it started

1. In `test-session/runtime-check-summary.json`, `ok` and `is_cuda` are `true`, and `is_hip` is `false`.
2. In `test-session/blender-start.json`, `ok` is `true`.

When both are confirmed, go on to "Get the test garment" in [the test steps](gpu-testing.en.md).

In your report, use only the shareable summaries such as `runtime-check-summary.json`. The other JSON files and logs can contain user and folder names.

## Building the ZIP (for the development team)

```sh
python3.12 ac9_cloth_sim/tools/build_linux_cuda.py \
  --blender /absolute/path/to/blender \
  --output-dir /absolute/path/to/new-output
```

This creates a ZIP for Linux x64 without solver packages, Windows binaries or the AMD settings, and runs Blender's validation on it. The checks before publishing are separate and still required.
