---
title: Add-on settings reference
sidebar_position: 6.6
---

# Add-on settings reference

Use this page to look up a setting or change it for your workflow. First-time users can follow [Before you start](before-start.md) without changing everything here.

Open **Edit > Preferences > Add-ons > AC9 Cloth Sim**. These are mainly settings of the add-on **on this computer**. Garment-specific fabrics and seams are edited in the Work Screen.

Above the settings are two buttons. **AC9 Cloth Sim Docs** opens these docs. **Open AI Notes Folder** opens the `LLM` folder with the files to give your AI when you [ask an AI about using the add-on](before-start.md#ask-ai).

![AC9 Cloth Sim in Preferences: the two buttons at the top, then the settings](img/d_preferences.png)

## Regular settings

The rows follow the screen order. Defaults refer to a fresh installation; settings you changed previously may differ.

<a id="fast-start"></a>

| Setting | Purpose | Default and when to change it |
|---|---|---|
| <a id="newton-python"></a>**Newton Python** | Selects the Python environment used for cloth calculation | **Empty**. The distributed version uses its supplied calculation environment. Normally leave it unchanged. Developers using a separate environment should see [For developers](internals/for-developers.md) |
| <a id="simulation-work-dir"></a>**Simulation Working Directory** | Holds data during calculation and a copy until results reach the folder beside the project; it is not the project location | **Empty** uses Blender/OS temporary storage. Set a writable working folder on another disk if space is insufficient. This does not move an existing project's result folder |
| <a id="default-unit"></a>**Units** | Chooses the initial display unit for a new garment | **mm**. Change it to work in cm or another unit; the Setup unit buttons also update this preference. A scene with units already set is not overwritten |
| <a id="keep-frames"></a>**Keep Simulate Frames** | Keeps intermediate shapes from start to stop for timeline playback | **Off** keeps the final shape only. Turn it on before starting to replay movement later. Longer runs use more disk and recording has a limit. Failed runs keep frames even when off. This setting belongs to this computer, not to each file |
| <a id="keep-old-runs"></a>**Keep Old Runs** | Keeps earlier result folders of the same garment | **Off** cleans older results while keeping the latest for each garment. Enable to compare runs. This is separate from keeping intermediate frames of the current run |
| <a id="fast-start-setting"></a>**Fast Simulation Start** | Keeps calculation resources ready and prepares the next start after editing | **On**. It uses GPU memory while waiting and can briefly pause after an edit. Consider switching it off if GPU memory is insufficient; each run then prepares afresh |
| <a id="show-hints"></a>**Show Hints** | Shows short how-to lines in panels | **On**. Turn it off once familiar with the controls if you prefer less text |
| <a id="cursor-notes"></a>**Show Refusals by the Cursor** | Shows the reason near the cursor when an action in a view cannot be performed | **On**. Turn it off if distracting; the status-bar message remains |
| <a id="experimental"></a>**Experimental Features** | Shows features still being tried and diagnostic settings | **Off**. Leave it off for the regular tutorial. Enable only when trying those features, following their [specific instructions](features/roles.md) |

Keep Simulate Frames also appears under **AC9 Run > Settings** in the Properties editor. **Both places change the same value.**

## Display Settings {#display-settings}

Use **Display Settings** in the Work Screen sidebar for these per-user settings. They are not stored per garment. See [Appearance](features/appearance.md).

![Display Settings in the N sidebar](img/d_display_panel.png)

| Display setting | Default and purpose |
|---|---|
| <a id="display-name-size"></a>Piece Name Size | **13**. Font size for pattern piece names |
| <a id="display-shadow"></a>Silhouette Strength | **1.0**. Strength of the reference silhouette |
| <a id="display-shadow-on-pieces"></a>Over Pattern Pieces | **On**. Draw the reference silhouette over pattern pieces |
| <a id="display-seam-width"></a>3D Seam Line Width | **2.0** px. Width of 3D seam lines |
| <a id="display-rung-px"></a>3D Seam Cross-Line Spacing | **15.0** px. Use 0 to show every cross-line. Selected seams always show every cross-line |

## Hotkeys {#hotkeys}

By default, **Alt+Space** starts and stops Simulate in the AC9 Work Screen. Change the assigned key under Hotkeys, or clear its checkbox to disable the assignment. Outside the AC9 Work Screen this key does not start simulation. Space keeps Blender's action.

## When the runtime section is present {#runtime}

This section manages the components needed for calculation and is shown in distribution configurations that use it. Do not press these buttons before every normal run.

| Action | Purpose |
|---|---|
| <a id="runtime-install"></a>**Install Runtime** | Installs the calculation components using Blender's extension installer |
| <a id="runtime-repair"></a>**Repair Runtime** | Restores missing files from installed components without downloading; use when repair is requested |
| <a id="runtime-cancel"></a>**Cancel Repair** | Appears only during cancellable stages of repair. Check the status afterwards |

See [Installation and requirements](install.md#runtime) for installation and update requirements. Supplying a development Newton Python environment is different from installing the distributed runtime components.

## Additional items with Experimental Features enabled {#timing}

| Setting or action | Purpose and default |
|---|---|
| <a id="latency-recording"></a>**Record UI Timing** | **Off**. Records local operation timing to investigate slow responses. There is no automatic upload. Logs older than seven days are deleted |
| <a id="open-timing-logs"></a>**Open Timing Logs** | Opens the timing-log folder. It is not needed for ordinary garment work |

## Recorded frames and calculation preparation

To replay movement after a run, use **Keep Simulate Frames**. It serves a different purpose from **Fast Simulation Start**, which keeps calculation resources ready. The word “cache” alone does not mean intermediate movement is recorded.

See [Saving, frames and backups](saving.md) for storage locations and the effects of deleting data.
