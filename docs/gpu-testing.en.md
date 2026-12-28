# Testing Linux and AMD GPUs

[日本語](gpu-testing.md)

These steps are for people who help test AC9 Cloth Sim on Linux with AMD, Linux with NVIDIA, or Windows with AMD.

Do not install the test ZIP in the Blender you normally use. It counts as the same add-on as the regular package and would overwrite it. These steps start Blender with separate settings, used only for testing. On Windows with NVIDIA, keep using the regular package.

## Choose your environment

| Environment | Steps | What has been confirmed |
|---|---|---|
| Linux with AMD | [Steps for Linux with AMD](linux-hip.en.md) | A contributor reported dressing a garment and playing back the recording on a Radeon RX 6900 XT. Other GPUs and this release's ZIP are not tested |
| Linux with NVIDIA | [Steps for Linux with NVIDIA](linux-cuda-testing.en.md) | A short calculation and starting Blender on WSL2 with an RTX 5070 Ti. Dressing, playback and simulation time on a regular Linux system are not tested |
| Windows with AMD | [Steps for Windows with AMD](windows-hip.en.md) | For developers. Building and loading for gfx1030 and gfx1100. On a PC with an AMD GPU, nothing from GPU detection to dressing is tested |

Before you start, check your GPU model, OS and Blender version. If you do not have everything you need, reporting only your OS and GPU model still helps. You do not need to install an SDK, a driver or development tools for this test.

## The test garment and the reference

The test garment is `BenchmarkDress_after.blend` on [Google Drive](https://drive.google.com/drive/folders/1mOpKyqi-aSr4oIJ0In0nBvgebelk88bh). You can download it without signing in. It is a dress of 14 pieces, and the shape you see when you open it is frame 146, calculated on the development team's NVIDIA GPU.

The SHA256 of the file is `cc9eee4262ddb16023bce39e8afec9b6905526697bfa2facf93ba36bf16cf1d2`.

Compare **frame 146** and **frame 302** on the timeline. One frame is recorded for every two solver steps, so these are solver steps 290 and 602.

![Frame 146 on Windows with NVIDIA: front, side and back](https://raw.githubusercontent.com/openfashion-labs/ac9_cloth_sim/main/docs/img/gpu-reference-146.png)

![Frame 302 of the same run: the skirt is wider and still swinging](https://raw.githubusercontent.com/openfashion-labs/ac9_cloth_sim/main/docs/img/gpu-reference-302.png)

These values come from two runs of a pre-release build of 0.8.0 on Windows with a GeForce RTX 5070 Ti.

| | Run 1 | Run 2 |
|---|---|---|
| Solver step at which the seams closed | 61 | 62 |
| Largest seam gap at frame 146 | 0.41 mm | 0.42 mm |

**Two runs on the same PC do not give exactly the same shape.** At frame 146, the vertices of the two runs above were about 4 mm apart at the median and about 70 mm at most. Skirt folds in different places, or a skirt at a different point of its swing, are not a problem by themselves.

## Steps

If a step fails, stop there and report the results up to that point.

1. **Download the ZIP**
   Download the test ZIP for your environment from the official [Release page](https://github.com/openfashion-labs/ac9_cloth_sim/releases) and extract it to a new folder. Write down the name of the ZIP and its SHA256. Do not mix it with an earlier ZIP.
2. **Create the test environment**
   Follow the steps for your environment to create a Python environment and a working folder used only for testing. Your normal Blender settings and existing Python environments are not changed. If you would need to install an SDK or a driver, or need administrator rights, stop there.
3. **Check GPU detection and a short calculation**
   Run the check in the steps for your environment. If it fell back to the CPU, or used a different GPU from the one you are testing, report it as a failure. Passing this check does not mean that a garment is calculated correctly.
4. **Start the test Blender**
   Start it with the command in the steps for your environment. In the start record (`blender-start.json`), confirm that `package_sha256` matches the SHA256 of the ZIP you downloaded and that `selected_python` is the Python you checked in step 3. If there is no start record, do not count it as a success.
5. **Get the test garment**
   Download `BenchmarkDress_after.blend` from [Google Drive](https://drive.google.com/drive/folders/1mOpKyqi-aSr4oIJ0In0nBvgebelk88bh), check that its SHA256 matches the value above, and copy it to your working folder.
6. **Dress the garment**
   In the Blender you started in step 4, open the copy with **File > Open**. Double-clicking the file may open your normal Blender.
   1. Deselect everything.
   2. In the Properties editor's **Tool** tab, under **AC9 Garment > Actions**, press **Back to Adjusted Shape**, and press it again in the confirmation.
   3. Under **AC9 Run > Settings**, turn on **Keep Simulate Frames**.
   4. Leave the other settings as they are and press **Simulate**. When the frame number shown on screen (the solver step) passes 610, press **Stop**.

   If you change contacts, seams, Draft or other settings to avoid an error, always say so in your report.
7. **Compare the shape**
   At frames 146 and 302 on the timeline, save front, side and back pictures from the same views as the reference. Write down the time from pressing **Simulate** to stopping, and the frame number at which you stopped. Check that no seams are open, that the cloth does not pass through the body or other cloth, that the collar, gathers and folds keep their shape, and that the cloth does not fly apart or stretch a lot. Do not leave the judgment to an AI alone; a person should always look at the pictures.
8. **Save and play back**
   Save under a new name in the **same folder** as the copy, and reopen the file in the same Blender with **File > Open**. Move along the timeline and check that the garment changes shape. The recording is in the `AC9_ClothSim_jobs` folder next to the file and is not duplicated when you save under a new name.

## Report your results

Post your report in the Issue for testers, linked from the [Release page](https://github.com/openfashion-labs/ac9_cloth_sim/releases). Copy this template and fill in what you know.

```text
OS and version:
GPU model and VRAM:
Driver (for AMD, also ROCm or HIP SDK):
Blender version:
Name of the test ZIP and its SHA256:
Run in the test environment: yes / no
GPU detection and short calculation: passed / failed / not done
SHA256 of the test garment:
Settings changed: none / what you changed
Seconds until you stopped, and the frame number at that point:
Differences you noticed in shape, seams or contacts:
Playback after saving: passed / failed / not done
Pictures: front / side / back
Not checked:
```

- Anyone can read the Issue. Before you post, check that pictures and logs do not show your name, e-mail address, folder paths or unpublished work.
- Use the shareable summaries (files with `summary` in the name) first, and only the parts of the detailed logs that are needed.
- You do not need to send Blender files or the recording folder.
- Add GPU usage only if you already have a way to measure it, with the name of the tool and the interval you measured.
- Results are never sent automatically.

To get help from your own AI, copy [the prompt for your AI](ai-gpu-testing-prompt.en.md).
