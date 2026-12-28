# Test steps for Windows with AMD (for developers)

[日本語](windows-hip.md)

These steps test AC9 Cloth Sim on Windows with an AMD GPU. You build the solver on your own PC, so they are for people who have used development tools before.

Building for gfx1030 and gfx1100 and loading the DLLs have been confirmed. On a Windows PC with an AMD GPU, nothing is tested yet: not GPU detection, dressing, playback or simulation time. This does not mean that every AMD GPU is supported.

The whole process and how to report are in [the test steps](gpu-testing.en.md).

## What you need

These steps are for PCs that already have:

- 64-bit (x64) Windows and Blender 5.2
- Python 3.12 and Git
- Visual Studio Build Tools (MSVC x64)
- HIP SDK 7.2
- About 12 GiB of free space, not including the HIP SDK

The steps do not install an SDK, a driver or development tools, or agree to their licenses. If something is missing, report only your OS and GPU model.

## Check that you have everything

Extract the ZIP for Windows with AMD to a new folder and open PowerShell in that folder. The paths below are examples. Replace them with your own.

- For `$worker`, give a folder that does not exist yet.
- For `$arch`, find and give the `gfx` value of the GPU you are testing. Do not simply use `gfx1030` or `gfx1100`.

```powershell
$python = 'C:/Python312/python.exe'
$sdk = 'C:/Program Files/AMD/ROCm/7.2'
$msvc = 'C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools'
$worker = 'C:/AC9-Test/hip-worker-new'
$arch = 'the gfx value of your GPU'
& $python tools/hip/build_windows_runtime.py --python $python --rocm-path $sdk --msvc-path $msvc --arch $arch --check
```

`ok: true` means that you have the required files. It does not mean that the GPU works or that the build succeeds.

### If you have two or more GPUs

An integrated GPU counts as one. Select the GPU that runs the calculation with `HIP_VISIBLE_DEVICES`.

```powershell
$env:HIP_VISIBLE_DEVICES = '1'
```

Use the same PowerShell window for the build, the GPU check and starting Blender. Set `$arch` to the value of that GPU, too.

## Create the test environment

```powershell
& $python tools/hip/build_windows_runtime.py --python $python --rocm-path $sdk --msvc-path $msvc --arch $arch --work-dir $worker --build
```

It downloads the source of the solver, the packages it needs and LLVM, and builds them only inside the `$worker` folder. If you already have an LLVM SDK for Warp, add `--llvm-path 'its folder'` to use it.

If it fails, keep the records and try again with another new folder for `$worker`. The same folder cannot be used again.

When it finishes, there are two new files:

- `build_report.json`: the record of the build. `gpu_tested: false` means that no calculation on the GPU has been checked yet.
- `worker-check.json`: the record of whether the separate Python, Newton, and the Warp and HIP DLLs were loaded correctly.

Use the test environment only on the PC where you made it. It does not work when copied to another PC.

## Check GPU detection and a short calculation

```powershell
& $python tools/hip/check_gpu.py --worker $worker --output-dir 'C:/AC9-Test/gpu-check-new'
```

This runs a short calculation (the force and Hessian reductions at widths 2, 4, 8 and 16) on the AMD GPU. It fails if it falls back to the CPU or to an NVIDIA GPU.

Go on only if `gpu-summary.json` says `ok: true`. This file contains no folder paths, so you can use it in your report. If the check fails, `gpu-summary.json` is not created. Copy the error shown in PowerShell, keep it, and stop there. To check again, give another new folder for `--output-dir`.

## Start the test Blender

```powershell
& $python tools/hip/launch_test.py --worker $worker --blender 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe' --addon-zip 'the absolute path of the Windows HIP ZIP you downloaded' --work-dir 'C:/AC9-Test/blender-session-new'
```

The short calculation is checked once more, and then Blender opens with settings used only for testing. Your normal add-on is not overwritten, and preferences are not saved. The Python and settings that were used are kept in `blender-start.json`, and Blender's log in `blender.log`. Exit code 0 alone does not mean success; check that `ok` is `true` in `blender-start.json`. To try again, give another new folder for `--work-dir`.

When Blender is open, go on to "Get the test garment" in [the test steps](gpu-testing.en.md).
