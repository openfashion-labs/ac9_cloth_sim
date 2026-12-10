# Choose a simulation backend on Linux

Build the **Linux Compute** extension ZIP from this checkout using the instructions below, then install it in Blender with **Preferences → Add-ons → Install from Disk**. Enable **AC9 Cloth Sim (Linux Compute)**. In the AC9 workspace, open **Run → Compute Backend**. The same setting is available in the add-on preferences. Stop the current simulation before switching. The choice applies to the next run.

| Choice | What runs the cloth solver | Setup |
| --- | --- | --- |
| Vulkan Compute | A Vulkan compute shader running an extended position-based dynamics (XPBD) solver | Install a Vulkan 1.1 driver. The Linux Compute ZIP includes the native library and shader. Leave both Python paths blank for this mode. |
| HIP | AC9’s patched Newton VBD solver on an AMD GPU | Build the AMD Warp runtime below. Set **Newton Python** to the absolute path of its Python executable. |
| CPU | AC9’s patched Newton VBD solver on the host processor | Set **CPU / CUDA Python** to the separate Newton environment below. |
| CUDA | AC9’s patched Newton VBD solver on an NVIDIA GPU | Use the CPU / CUDA environment and a compatible NVIDIA driver. Hardware verification is pending. |

Linux defaults to HIP so existing AMD installations keep their selected runtime. A source checkout also recognizes its own environments. Explicit HIP and CUDA selections report an error when their device is unavailable. Vulkan selects a compatible GPU in preference to a software implementation. The stage’s `run_log.json` identifies the actual device and marks software Vulkan with `"software": true`.

## Build the Linux x86-64 package

Use Blender 5.2 or later, Python 3.11 or later for the builder, a C++17 compiler, Vulkan development headers and libraries, and `glslc`. On Fedora the development packages include `gcc-c++`, `vulkan-headers`, `vulkan-loader-devel`, and `glslc`. From the project root, run the following command with the path to your Blender executable.

```sh
python3 ac9_cloth_sim/tools/build_linux_hip.py --vulkan --blender /path/to/blender
```

The builder compiles both Vulkan components, packages the extension, validates the ZIP with Blender, and puts the compiled files in `.venv/vulkan-build/` for source-checkout runs. The output for version 0.6.1 is `dist/ac9_cloth_sim-0.6.1-linux-compute.zip`. Vulkan runs with Blender’s bundled Python and NumPy. The packaged solver uses the system Vulkan loader and has no dependency on CUDA, ROCm, Warp, or Newton.

## Set up the Newton environments

For CPU or CUDA, create a Python 3.12 environment and install the upstream wheels.

```sh
uv venv --python 3.12 .venv/newton
uv pip install --python .venv/newton/bin/python 'warp-lang==1.17.0' 'newton==1.6.0' 'numpy==2.5.5'
realpath .venv/newton/bin/python --no-symlinks
```

Enter that environment’s executable path in **CPU / CUDA Python**. HIP uses AMD’s build of Warp. On Fedora with ROCm 7.2, run the following from the project root and enter the printed **Newton Python** path in the add-on preferences.

```sh
bash ac9_cloth_sim/tools/hip/build_runtime.sh
```

For a staged regression on a synthetic two-panel garment, set `AC9_TEST_BACKEND` to `VULKAN`, `HIP`, `CPU`, or `CUDA` before starting Blender.

```sh
AC9_TEST_BACKEND=VULKAN /path/to/blender -b --factory-startup -noaudio --offline-mode --python-exit-code 1 --python ac9_cloth_sim/tests/check_hip_garment.py
```

## Sewing and draping with experimental Vulkan Compute

Place the pattern pieces and pair their seam edges as usual. Select **Vulkan Compute**, press **Simulate**, and watch the stitches close. With gravity enabled and a collision body assigned, the garment drapes as the sewing phase finishes. Press **Stop** to keep the displayed shape. **Keep Simulate Frames** also retains frames for playback, up to the Live recording limit.

Vulkan handles flat-pattern stretch, shear and bending, per-piece fabric mass and stiffness, stitch constraints, gravity, frozen pieces, avatar contact and vertex-to-triangle cloth contact. It uses its own contact and bending models. Its drape, friction and fold behavior can differ from Newton’s. Live restarts from the displayed garment shape. Newton-specific features such as prescribed fold angles, multilayer bindings, Native 3 checkpoints and the smoothing brush require a Newton backend. CPU and Vulkan start a fresh worker for each simulation.

The Linux Compute package targets x86-64 Linux. Validation on Fedora 45 and Blender 5.3.0 used a Radeon RX 6900 XT with RADV for Vulkan. CUDA execution requires testing on NVIDIA hardware.

Repeated Vulkan runs on the same input can settle into different drapes even when the seams close tightly. Use a Newton backend for comparisons that depend on a repeatable final shape. The [synthetic vest replay](benchmarks/vest/README.md) provides fixed inputs and measured endpoints for contributors testing another device.
