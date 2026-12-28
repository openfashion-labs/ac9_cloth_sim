---
title: Before you start
sidebar_position: 2.5
---

# Before you start

After installation, check these few preparations and continue to [Your first garment](first-garment.md). You do not need to learn every setting first.

## Save a separate copy {#save-first}

**Save the .blend file**. When using a supplied example, save a separate copy to keep the original. Choose the folder where you want to keep your project.

If you only need the final garment shape, continue with the defaults. Only if you want to replay the movement later, turn **Keep Simulate Frames on before starting**. The defaults are fine for now; see [where to change it](preferences.md#keep-frames) when you need recorded movement.

## Your first simulation {#settings}

- **For the distributed version, leave Newton Python and Simulation Working Directory empty.** You do not need to find a Python executable or create a special folder.
- <a id="first-run"></a>The first run may need preparation time. Watch the status and wait instead of repeatedly pressing the button.
- <a id="f5-starts-and-stops-space-keeps-blenders-action"></a>In the AC9 Work Screen, **Alt+Space** starts and stops Simulate by default. **Space** keeps Blender's action, such as playback.

If you are new to the screen controls, read [Blender basics](blender-basics.md) first, then [Your first garment](first-garment.md). Experienced users can go straight to the garment tutorial.

For the purpose of each setting and when to change it, use the optional [Add-on settings reference](preferences.md).

## Ask an AI about using the add-on (optional) {#ask-ai}

You can give this add-on's documentation to the AI you use and ask it how to do things. Skip this for now if you like, and return when you need help.

1. In Blender, open **Edit > Preferences > Add-ons > AC9 Cloth Sim** and press **Open AI Notes Folder** at the top. The installed add-on's `LLM` folder opens.

   ![AC9 Cloth Sim in Preferences. Open AI Notes Folder is at the top right](img/d_preferences.png)

2. Copy **README.md** from it to your own working folder and attach it to your AI. For button-by-button instructions, also attach `procedures.md` from the same folder. Do not move or edit the installed files, and use the documentation that came with the same version.
3. Include the add-on version, what you want to do, and the current screen state.

<details>
<summary>Opening the folder by hand, and what to check before sharing</summary>

The documentation is installed with the main add-on. You do not need to keep the downloaded ZIP or its extracted folder. To open it without the button: for example, the default Windows user extension repository for Blender 5.2 may contain it here:

```text
%APPDATA%\Blender Foundation\Blender\5.2\extensions\user_default\ac9_cloth_sim\LLM
```

Paste the folder path into File Explorer's address bar. Copy the documents to your own working folder; do not move or edit the installed files. This is an example: Blender versions, repository names and custom locations differ. If missing, check the repository path in Blender's **Preferences > Get Extensions**, and look inside the main `ac9_cloth_sim` add-on, not Runtime.

For example, ask: “Using this version's guide, how should I save my work if I only need the final garment shape?” This does not imply an AI service is built in, data is sent automatically, or your AI is authorized to operate Blender. Check its instructions against your version's screen.

</details>

## More about saving and settings

| Question | Reference |
|---|---|
| <a id="shape-and-frames"></a>Final shape or recorded frames? | [What remains](saving.md#shape-and-frames) |
| <a id="storage"></a>Where is data saved? | [Storage locations](saving.md#storage) |
| <a id="cache"></a>Delete frames or old runs? | [What deletion changes](saving.md#cache) |
| <a id="before-moving"></a>Before deleting or moving? | [Checks before moving](saving.md#before-moving) |
| <a id="backup"></a>Another PC or a backup? | [What to copy](saving.md#backup) |
| First-run preparation and faster starts? | [Fast Simulation Start](preferences.md#fast-start-setting) |
