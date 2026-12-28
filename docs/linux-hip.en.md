# Test steps for Linux with AMD

[日本語](linux-hip.md)

These steps test AC9 Cloth Sim on Linux (x86-64) with an AMD GPU. The calculation uses a Python environment made only for testing and AMD's build of Warp.

A contributor reported dressing a garment and playing back the recording on Fedora 45 with ROCm 7.2, a Radeon RX 6900 XT and Blender 5.3. We are looking for tests on other GPUs and with this release's ZIP.

The whole process and how to report are in [the test steps](gpu-testing.en.md).

## What you need

These steps are for PCs that already have:

- The ROCm 7.2 development environment (`rocm-hip-devel`, `rocm_agent_enumerator`)
- A C++ compiler, Git, uv and Python 3.12
- Access to the GPU
- Blender 5.2 or later

The steps rely on `rpm` and Fedora's ROCm file layout. They do not work on systems that do not manage ROCm with `rpm`, such as Ubuntu. They do not add or update an SDK or OS packages. If your system is not supported or something is missing, report only your OS and GPU model.

## If you have two or more GPUs

An integrated GPU counts as one. Set both of these before you create the environment. With only one GPU, you do not need them.

```sh
export HIP_ARCH=gfx1030
export HIP_VISIBLE_DEVICES=1
```

- `HIP_ARCH`: the build target. The value above is an example. Find the `gfx` value of the GPU you are testing with `rocm_agent_enumerator`.
- `HIP_VISIBLE_DEVICES`: the number of the GPU that runs the calculation. Keep the same value for the build, the GPU check and starting Blender.

## Create the test environment

Extract the ZIP for Linux with AMD to a new folder and run this command in that folder. For `--work-dir`, give the absolute path of a folder that does not exist yet.

```sh
bash tools/hip/build_runtime.sh --work-dir "$HOME/ac9-test/hip-worker-new"
```

It downloads the source of the solver and the packages it needs, and builds them only inside the folder you gave. Existing Python environments and working folders are not overwritten. Python itself is not downloaded; the 3.12 on your PC is used.

If it fails, keep the records and try again with another new folder for `--work-dir`. The same folder cannot be used again.

## Check GPU detection and a short calculation

When the build finishes, a short calculation (the force and Hessian reductions at widths 2, 4, 8 and 16) runs automatically on the AMD GPU. It fails if there is no GPU or if it falls back to the CPU.

- `build_report.json`: the record of the build
- `gpu-check/gpu-summary.json`: the result of the short calculation. Also check that the name and `gfx` value of the GPU that was used match the GPU you are testing.

If the check fails, `gpu-summary.json` is not created. Copy the error shown in the terminal, keep it, and stop there.

To check again, give a new output folder.

```sh
python3.12 tools/hip/check_gpu.py --worker "$HOME/ac9-test/hip-worker-new" --output-dir "$HOME/ac9-test/hip-check-new"
```

## Start the test Blender

```sh
python3.12 tools/hip/launch_test.py --worker "$HOME/ac9-test/hip-worker-new" \
  --blender /path/to/blender --addon-zip /path/to/the-linux-hip.zip \
  --work-dir "$HOME/ac9-test/blender-session-new"
```

For `--blender`, give the executable of Blender 5.2 or later, and for `--addon-zip`, the ZIP you downloaded.

The short calculation is checked once more, and then Blender opens with settings used only for testing. Your normal Blender settings are not used, and preferences are not saved. The start record is `blender-start.json` in the `--work-dir` folder, and Blender's log is `blender.log`. Exit code 0 alone does not mean success; check that `ok` is `true` in `blender-start.json`. To try again, give another new folder for `--work-dir`.

When Blender is open, go on to "Get the test garment" in [the test steps](gpu-testing.en.md).

Use the test environment only on the PC where you made it. It does not work when copied to another PC.
