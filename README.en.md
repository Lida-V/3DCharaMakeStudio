# Lida3DCharaMakeStudio v2.7.1.0

[日本語](README.md) · English · [Download main (ZIP)](https://github.com/Lida-V/3DCharaMakeStudio/archive/refs/heads/main.zip) · [Version](VERSION) · [Changelog](CHANGELOG.md)

![3DCharaMakeStudio v2 guides you through 10 steps of 3D character creation](docs/ogp.png)

Turn a sketch or written brief into a rigged, expressive 3D character in **10 steps**. Studio runs in your browser. Send each step to an agent such as Claude Code or Codex, then inspect the returned model in motion before export.

**Try it first.** Extract the ZIP and open `3DCharaMakeStudio.html`. To try Fighter in an empty default workspace, start the Python bridge with `start-bridge.cmd` on Windows or `start-bridge.command` on macOS. [See setup instructions](#getting-started).

Use 🌐 or `?lang=en` for English. The agent guide and step rules remain in Japanese. Requests from the English interface ask the agent to reply in English.

Enable underwear in Step 4-2 to include [two shape and angle guides](skills/lida-avatar-workflow/assets/underwear/) in the request. The agent is instructed to attach both images and generate front, front three-quarter and back views from left to right. “Bottom only” selects which garments to fit. Specify the cut and details in the memo, such as briefs with curved leg openings and floral embroidery matching the outfit.

## What's new in v2

- **Compare two angles of one pose.** Load a model in the 3D view, then choose **Inspect · C++ → Current 3D model → Dual**. Check eyelid gaps or clothing overlaps from the front and side.
- **Review expressions in three stages.** Test eyes and blinking, then mouth and jaw motion, then combine them in speech and smiles. Perfect Sync also flags missing or inactive ARKit channels across all 52 shapes.
- **Choose references for each request.** Review suggested images and videos, then select the ones you need by substep and purpose.

## How-to video (about 1 minute, Japanese narration, earlier interface)

<a href="docs/howto.mp4"><img src="docs/howto_thumb.jpg" alt="Watch the how-to video" width="560"></a>

Starting the app, the 10 steps and sending requests to an agent, hair fixes with Kanzashi, 3D eyeballs, nail modeling, facial rigs, the 3D view, and export — in one minute ([docs/howto.mp4](docs/howto.mp4)).

## Features

- **Everything in one download**: bundles the skill from [3DCharaMakeSkills-Lida](https://github.com/Lida-V/3DCharaMakeSkills-Lida) 1.16.0, two reference models (Fighter VRM 1.0 and an Elyse Blend with a facial rig), the Kanzashi 0.5.0 hair-strand add-on, and 28 motions plus a sword for preview playback. Agent connection and the 3D view work right after downloading.
- **Runs from a single HTML file**: double-click `3DCharaMakeStudio.html`. Planning, checklists, and request text need no installation.
- **A guide for all 10 steps**: each step has its tasks, inspection checklist, and request text. Steps can be worked on independently, one inspection unit at a time.
- **Send requests with a button**: with the local bridge / MCP connected, the "send this step to the agent" button sends the request directly, and progress, inspection images, and models come back to the app.
- **Automatic settings from motion and quality**: choose a motion level and a quality target at the start, and the plan, diagnostics, and depth of rig and penetration fixes for each step are adjusted.
- **3D view**: rotate the models you made (`.glb` / `.vrm`) and check toon shading, expressions, hand poses, and motions on the spot.
- **An 8-item diagnostic board**: tracks mesh, chin, penetration, material, bones, hands, eyes, and expressions as unchecked / needed / not needed / on hold / done, updated automatically from the agent's reports.
- **Generation and approval.** The agent stops and reports insufficient balance or a specified limit. Generating external expression reference footage and deleting unused files require prior approval.

## Getting started

### Option 1: open the HTML file (no setup)

1. Double-click `3DCharaMakeStudio.html` to open it in a browser.
2. Enter the character name, motion level, and quality at the top, then go through Steps 1–10.
3. Press "📋 Copy" (copy the request text) and paste it into your agent.

### Option 2: connect an agent with the local bridge (recommended)

1. Extract the ZIP to a writable folder and install Python 3.9 or later. The bridge opens `http://127.0.0.1:8766/`. Keep the terminal open while using the app. Press Ctrl+C to stop the bridge.
   - **Windows** — Open `start-bridge.cmd` or run `python bridge/chara_bridge.py serve --open`.
   - **macOS** — Check `python3 --version` in Terminal and open `start-bridge.command`. If double-clicking is unavailable, open Terminal in the extracted folder and run `sh ./start-bridge.command` or `python3 bridge/chara_bridge.py serve --open`.
   - [Create a local macOS launcher](MACOS-LOCAL-LAUNCH.md)
   - On macOS, replace `python` in the MCP and CLI examples below with `python3`. If a GUI client cannot find it, use the full path printed by `command -v python3`.
2. Register the MCP server `3d-chara-make-studio` once.

   **Claude Code:**
   ```sh
   claude mcp add 3d-chara-make-studio -- python "<this folder>/bridge/chara_bridge.py" mcp
   ```

   **JSON settings (common to MCP clients):**
   ```json
   {
     "mcpServers": {
       "3d-chara-make-studio": {
         "command": "python",
         "args": ["<this folder>/bridge/chara_bridge.py", "mcp"]
       }
     }
   }
   ```

3. Tell your agent once: "**Listen for 3D Chara Make Studio requests**" (or in Japanese, "3Dキャラメイクスタジオを待ち受けて"). After that, press the "🚀 Send this step to the agent" button in the app to proceed.

Agents without MCP can use the same features with `python bridge/chara_bridge.py wait` and `python bridge/chara_bridge.py tool <tool name> <JSON | @file>`. For details, see the [agent guide](docs/AGENT_GUIDE.ja.md) (Japanese).

## Requirements

| Purpose | Requirements |
|---|---|
| Planning, checklists, copying request text | A recent web browser |
| Agent connection (bridge / MCP) | Python 3.9 or later (standard library only) and an agent such as Claude Code or Codex |
| 3D view and inspection | A browser with WebGL 2 and WebAssembly. The HTML file includes the inspection engine |
| Image and 3D generation, fixes in Blender | [Blender](https://www.blender.org/) and access and credits for your chosen providers. Defaults are [Tripo InfHeartOS](https://infheart.tripo3d.ai/en/index.html) for Step 1, Gemini API for images from Step 3, and TripoMCP for 3D |
| Eye orbit video checks in 8-1A and 8-1C | Add FFmpeg's `ffprobe` to the bridge's PATH |
| Hair strand splitting (optional) | [Kanzashi](https://github.com/Lida-V/Kanzashi) 0.5.0, bundled in [addons/kanzashi/](addons/kanzashi/README.md) (just install it in Blender) |
| 100% Quad Retopo & Clean UV Bake (Lida Retopo & Bake, optional / off by default) | [Lida Retopo & Bake](https://github.com/Lida-V/lida-retopo-bake-Skills) (converts rough triangles to 100% quads with eye/mouth/joint loops and clean Cycles-baked UVs; not bundled, loaded from the external repository only when enabled in Step 4-2) |

## The 10 steps

| Step | Step name | Main work |
|---|---|---|
| 1 | Character design | Make design proposals from notes or your own illustrations and choose one (default: Midjourney via Tripo InfHeartOS) |
| 2 | Plan and quality | Choose expression style independently of rig level and plan the optional mouth adjustment |
| 3 | Turnarounds and splitting → rough 3D in one pass | Make the design sheet and turnarounds, then generate 3D for the full body, the head with hair, and accessories |
| 4-1 | Assembly and rough 3D inspection | Assemble the parts and inspect the received 3D (including `neck-audit` for floating scraps, exposed cut loops, and jagged collar rims plus bare-neck vs. clothed 4-view close-up checks) |
| 4-2 | Shape fixes, eyeballs / clothing, hair strands | Chin and outline fixes, **required 4-layer 3D eyeball modeling (iris shape selector, source-extracted iris texture, wide sclera and a continuous sclera-toned socket wall) + complete old-eye removal, lid-rim spline-fitted outward-normal 3D ribbon eyelashes, and `Principled BSDF` transparent emissive highlights (no GLB blackening) + `eye-audit`**, optional clothing fitted to the skin, **splitting and bending hair strands with Kanzashi**, and optional **100% Quad Retopo & Clean UV Bake (Lida Retopo & Bake, off by default)**  · [Mouth topology adjustment, on by default for new projects](skills/lida-avatar-workflow/references/en/mouth-topology.md) |
| 4-3 | Base retexture (before rigging) | Retexture the hair, face, upper body, lower body, and so on |
| 4-4 | [Model-specific toon shader](skills/lida-avatar-workflow/references/en/model-toon.md) | Build the graph and tune normals before rigging. Save neutral reference views |
| 5 | Auto-rig, skeleton, weights | Receive Tripo's auto-rig and adjust joints and weights · [Nine motion checks for limb rotation, weight drift and return](skills/lida-avatar-workflow/references/en/rig-motion.md) |
| 6 | Hand and finger rig, grip fixes | Make the hand close naturally from open to fist; optional **nail modeling and nail design** |
| 7 | Accessories, costume, penetration fixes | Fix secondary motion, accessories, and costume penetration |
| 8-1A | Eyes and blinking | Check the inner corners, eyelid closure and lash movement from several angles |
| 8-1B | Mouth and jaw | Check that the upper teeth stay fixed, the lower teeth follow the jaw and the lips retain their shape as the mouth opens and closes |
| 8-1C | Combined expressions | Review vowels with blinks and closed-eye smiles in motion |
| 8-2 | Expression expansion (optional) | Extend to **Perfect Sync (52 ARKit shapes)** or a **facial rig with full expressions** |
| 9 | Shader and material polish | Refine the 4-4 shader using expression checks and retexture changed parts |
| 10 | Merge, export, final inspection | Choose **VRM 1.0 / Unity / Unreal Engine / Blender**, export, run **protected part/polygon optimization (`poly-optimize` for VRChat and other platform budgets, with over-budget warnings)** when needed, and do the final check |

Choose **Fix one area** under Scope in Step 8 to edit only what you describe in the notes. Stage checks stay unchanged. Either way, completion requires motion and expression to score 95% or higher from every angle. Other areas pass when no breakage is visible.

**Camera tracking**  In 8-1B check chewing cheeks with tracking off. In 8-1C compare first (default), apply after validation, or keep the base. In the face viewer, models with an extra layer can preview it independently of eye correction. The preview slider does not change the model or the request. [Setup and evidence](skills/lida-avatar-workflow/references/en/camera-review.md)

**Model preferences** are available from Step 1. Recommended agent: Astra6.3 High. Selecting a style does not submit a job. Cel, 3D anime, doll and semi-realistic styles recommend clay views, convex eye fitting, multi-angle expressions and normal/depth views. Iris defaults are flat, flat, recessed and bulging respectively. High quality also enables expression guides in automatic mode. Neutral-only skips expression aids. Lightweight skips maps. Keep geometry prevents convex reshaping.

Manual choices stay fixed until you restore the style defaults. Older saves retain choices that differ from the old defaults. Step 8 can incur additional image costs on supported providers. Otherwise the request asks for local Blender inspection renders from existing geometry.

**Optional expression reference video** is off by default even at high quality. In Step 8-1A, enable “Create an expression reference video” and enter the **Video MCP service name**. New settings start with Higgsfield, HappyWan, 30 s and 480p. Studio saves the service name and remembers duration and resolution for each model. Use the clip to compare intermediate lip and eyelid poses.

For still images, click **Change** beside the image model, select **External MCP service (Higgsfield, etc.)** and enter the independent **Image MCP service name**.

Editing settings sends no media. A blank or missing video service name excludes video generation, including on older saves. The table lists request presets. If the chosen service cannot support the settings or provide a quote, the agent must stop without switching services or settings. Video credits are separate from Tripo and can be substantial. Approve the destination, images and cost before generating one clip. Steps 8-1B, 8-1C and 8-2 reuse existing footage. Older opt-ins do not transfer.

**Model review** in 8-1A and again in 8-1C requires local orbits for the base socket, view correction, hair and color-coded lid contact. Inspect closed-eye leaks and contour jitter. Include every frame in the intersection, lash and visibility checks and inspect the sclera and highlight materials.

| Video model | Duration | Resolution |
| --- | --- | --- |
| HappyWan (default 30 s at 480p) | 2–45 s | 480p, 720p, 1080p |
| Kling 4.5 Preview | 3–45 s | 480p draft, 1080p |
| MAGI-2 | 4–30 s | 1080p only |

Choose a style in Steps 1–2 based on lip shape and expression range. Use Change to edit it later. Blue marks choices and amber marks review items. Mouth topology adjustment is on by default. Turn it off in Step 2 or 4-2. Only change a pre-rig copy when lip or corner deformation needs correction. The Step 8 wink defaults to a happy arc. Saved choices and regular blinks stay unchanged.

The expression level (standard / Perfect Sync / facial rig with full expressions / neutral face only) is chosen in Step 8, and the export targets (multiple allowed) in Step 10. Both can be changed by hand from the automatic settings.

## 3D view

The "🧊 3Dビュー（現在時点）" (3D view) tab lists `.glb` / `.vrm` files from the workspace (`02_model_final`, `05_tripo`, and others) and recent request results; click one to open it.

- **Display**: the default is **Standard Toon shading on a crystal background**. You can switch to normal, gray, matte, normals, or wireframe, and adjust Standard Toon's outline, two-step shading and nose shadow with sliders.
- **Expressions and hands**: try expressions (smile, anger, sadness, surprise, blink, a/i/u) and hand poses (open, fist, peace, point, pinch).
- **Look at the camera**: "🧭 首をカメラへ" and "👁 視線をカメラへ" turn the neck, head, and eyes (on models with eye bones) toward the camera, also during motion playback.
- **Motions and poses**: walk, stand, gestures, dance, jumps, sword dance, martial arts, and five signature poses. Feet are pinned to the floor during contact, and the legs are re-solved so they do not slide on models with different proportions.
- **Sword**: the sword-dance clips (guard, vertical cut, double diagonal cut, horizontal sweep, thrust) play with a sword in hand, with the left hand on the hilt during two-handed grips. The "⚔ 剣" button at the top right adds or removes the sword in other motions.
- **Bundled sample**: the first time the bridge starts, it places the bundled Fighter reference model (`Fighter-Reference-r1.vrm`, VRM 1.0) in the workspace (`data/workspace/02_model_final/`) so you can try things right away. It does not do this when the workspace already has a model or when you set your own workspace (redistribution and sale of modified versions of the model are prohibited; see [MODEL-TERMS](skills/lida-avatar-workflow/assets/model-reference/fighter/MODEL-TERMS.en.md)).
- **Reference models for the agent**: besides the Fighter VRM, the editable Elyse Blend (`skills/lida-avatar-workflow/assets/model-reference/elyse/Elyse-Reference-r4.blend`, Blender 5.3, 151 bones, 360 drivers) is bundled so the agent can study expressions, view and knee correctives. It does not appear in the 3D view ([README](skills/lida-avatar-workflow/assets/model-reference/elyse/README.en.md)).

The 28 motions and the sword shape are bundled in [motions/](motions/README.md) (`motion_library_dir` in `data/settings.json` takes precedence if set). **The 14 motions whose IDs start with M are non-commercial only** because of the terms of the tools used to extract them (the 14 K/P/S motions and the sword may be used commercially). They are rebuilt with `bridge/convert_motions.py` (source data → JSON), `bridge/pose_motions.py` (signature poses), and `bridge/sword_motions.py` (sword motions and shape).

### Inspecting the mouth and jaw

In **Inspect**, choose **Jaw rig** and load a `.jaw` file exported from Blender. Switch between **Bone**, **Shape** and **Both** to compare lip opening and lower tooth motion with Blender measurements. Export a fresh inspection file after editing the model. Check the final materials and movement in a video rendered from the saved model. [How to export inspection data](tools/review/README.md)

## Roles of image and 3D generation

<details>
<summary>Generation models by step, saved settings and credit limits</summary>

- **Image model** defaults to Midjourney (Tripo InfHeartOS) for Step 1 and Nano Banana 3 (Gemini API) from Step 3. Manual choices including parameters, external MCP service and notes carry forward until overridden. Use Change to restore previous settings. Connecting an agent leaves the model unchanged. The 3D backend is independent.
- **Step 3 flow**: from the chosen concept, make a formal character design sheet (plain background, front/back/side, costume structure, accessory breakdown, palette), then generate 3D in this order: (1) full body (T-pose front plus turnarounds), (2) the head with hair (down to a short neck) to replace the head, (3) accessories one at a time from single images. Images that pass inspection go to 3D one after another, and each result is returned to the app as it is ready. Images below the bar are regenerated up to twice per target before the app waits for your confirmation. Tripo part splitting is off by default (to avoid unneeded cut surfaces).
- **3D (Steps 3–5 and 9)**: TripoMCP by default (switchable to Tripo InfHeartOS in the detailed settings). New 3D uses **Smartmesh P2.0 (T-pose) → smart UV → 2K texture**, followed by a base retexture before rigging, auto-rig, a stretch check in poses, the finger rig, and secondary motion; Step 9 retextures only the changed parts.
- **Credit limits**: Tripo InfHeartOS and TripoMCP have independent limits. Leaving a field blank means unlimited for that service. Zero prevents spending. Estimates do not set limits.

</details>

## Workspace housekeeping

- **📁 Folder setup**: creates the six standard folders `01_design` / `02_model_final` / `03_blender` / `04_renders` / `05_tripo` (retexture and rig round trips) / `99_work` without touching existing files.
- **🧹 Cleanup**: protects files that are still referenced, then shows cleanup candidates and the space they would free. Nothing is deleted until you approve.
- **Reference selection.** Studio suggests materials from `01_design/` and similar folders. Choose images and videos by substep and purpose before sending a request.
- **Per-workspace progress & reset**: character progress, checklists, request history, and reference libraries (`project.json`, `requests/`, `library/`) are automatically saved inside each character's workspace at **`<workspace>/.chara_studio/`**, while shared app settings (`settings.json`, `secrets.json`, etc.) stay in the app's `data/` folder. Switching to a new character's workspace starts cleanly at Step 1 (0%), and existing default workspaces from older versions (`v1.0–v1.3`) are migrated non-destructively on first launch. Use the **"🔄 Reset progress"** button (`POST /api/project/reset`) to reset only that workspace's progress back to Step 1 without deleting 3D models, images, or shared settings.

## Connection to 3DCharaMakeSkills-Lida

The skill from `3DCharaMakeSkills-Lida` 1.16.0 with additional face and lens tools is bundled in `skills/lida-avatar-workflow/`, so nothing else needs to be downloaded (the bundled version is in `skills/SKILLS_VERSION`). At startup, the bridge looks for the skill (`SKILL.md`) in this order (read-only); to use a newer Skills release, set the path in item 1.

1. The folder given as `"skills_dir"` in `data/settings.json`
2. Bundled: `./skills/lida-avatar-workflow`
3. The adjacent folder `../3DCharaMakeSkills-Lida/skills/lida-avatar-workflow`

Start the bridge from a project folder outside the app to use that folder, even when empty. Starting inside the app uses an adjacent project with `.chara_studio`, `01_design`, `02_model_final`, or `05_tripo`, then `workspace_dir`, then `data/workspace/`. Pass `--workspace DIR` to override the selection for one session. To set the Skills, Blender, or workspace locations, create `data/settings.json`:

```json
{
  "skills_dir": "<3DCharaMakeSkills-Lida folder>/skills/lida-avatar-workflow",
  "blender": "<Blender install folder>/blender.exe",
  "workspace_dir": "<folder for character production data>",
  "retopo_bake_dir": "<optional: local lida-retopo-bake-Skills folder>"
}
```

On macOS the bridge looks for Blender in `/Applications` and `~/Applications`. To select a specific install, set `"blender": "/Applications/Blender.app"` or supply the executable path inside the bundle.

## Privacy and safety

- The bridge prefers `127.0.0.1:8766` and uses another local port when a different project is running. Shared app settings and credit records are stored in the app's `data/` folder, while per-character progress, agent status, request history, and reference images are stored in `<workspace>/.chara_studio/` (all excluded from git). At startup, MCP settings are checked only for the presence of a server named `tripo`; tokens and secrets are not read.
- External API keys (for GPT-Image 2.6 and others) are never stored in the browser's `localStorage`, in request text, or in `request.json`; they are kept only in the local `data/secrets.json` (not tracked by git). The screen and `/api/state` show only the last four characters.
- Folder registration only counts files with supported extensions. Requests include the folder path so the agent can read it.
- Opening the HTML directly (`file://`) and through the bridge (`http://127.0.0.1:8766/`) use separate browser autosave storage. When switching between them, carry the JSON over with "💾 保存" (save) and "📂 開く" (open) in the header.
- Credit limits are guides that the agent uses to decide when to stop. Check the actual balance on the Tripo side as well.

## Referral links and Tripo setup

The Tripo sign-up and API credit links in the app are **referral (affiliate) links**. Signing up or purchasing through them may give the author a bonus. Bonus terms can change, so check Tripo's official pages for the current conditions.

- [Sign up for Tripo (500 credits)](https://tripo.pxf.io/c/7830352/3975844/55781?p.invite_code=VQRZ86)
- [Tripo API credits](https://developers.tripo3d.ai/?invite=U2UHUNVKWZ)
- [Tripo InfHeartOS official setup page](https://infheart.tripo3d.ai/en/index.html) (the official Blender add-on page)

## Versions and changelog

The current version is in [VERSION](VERSION) and is shown next to the app title. Changes per version are in [CHANGELOG.md](CHANGELOG.md). If the version in the title shows ⚠ after you update the repository, the bridge from the previous version is still running: close its window and restart it with `start-bridge.cmd` (Windows) or `start-bridge.command` (macOS).

## License

The terms of use for this app are in [LICENSE](LICENSE) (Lida3DCharaMakeStudio License 1.0; the Japanese text is authoritative, see the [informational English translation](LICENSE.en.md)). They are basically the same as the "Lida Attribution License 1.0" of [3DCharaMakeSkills-Lida](https://github.com/Lida-V/3DCharaMakeSkills-Lida), except that **integrating the app into other apps or products requires prior consultation**.

| Use | Condition |
|---|---|
| Use the app to make models, images, and videos (commercial use allowed) | No credit needed on the outputs |
| Modify it locally for your own production work | No consultation needed |
| Redistribute the unmodified app | Keep LICENSE and NOTICE. Do not redistribute the full ZIP containing reference models. See the separate terms below. |
| Integrate it into other apps, web services, tools, plug-ins, skills, or products, or publish, distribute, or sell an app made by modifying or reusing it | **Consult the author and get permission first** (contact: [GitHub Issues](https://github.com/Lida-V/3DCharaMakeStudio/issues)). With permission, still credit the name, Lida, the URL, and your changes in a README or similar |

These terms do not grant permission for character designs, 3D models, third-party assets, trademarks, and the like. The following bundled items follow their own terms:

| Bundled item | Terms |
|---|---|
| `skills/lida-avatar-workflow/` (3DCharaMakeSkills-Lida 1.16.0) | The Skills [LICENSE](skills/lida-avatar-workflow/LICENSE.en.md) (Lida Attribution License 1.0); some helper scripts inside are GPL-3.0-or-later ([NOTICE](skills/lida-avatar-workflow/NOTICE.en.md)) |
| Fighter reference model (`Fighter-Reference-r1.vrm`) | [Model-specific terms](skills/lida-avatar-workflow/assets/model-reference/fighter/MODEL-TERMS.en.md); redistribution of the model itself and sale of modified versions are prohibited |
| Elyse reference model (`Elyse-Reference-r4.blend`) | [Model-specific terms](skills/lida-avatar-workflow/assets/model-reference/elyse/MODEL-TERMS.en.md); redistribution of the model itself and sale of modified versions are prohibited |
| `addons/kanzashi/` (Kanzashi 0.5.0) | **GPL-3.0** ([LICENSE](addons/kanzashi/scripts/LICENSE)); the app's LICENSE does not apply on top of it |
| The 14 motions in `motions/` whose IDs start with M | **Non-commercial only** ([motions/README.md](motions/README.md)) |

## Credits

The cover and tutorial thumbnail show the Elyse production model (Body61) with hair ornaments and earrings. Both portraits use the model's expression keys and the toon shader from the facial animation video. Studio includes the editable [Elyse r4 reference model](skills/lida-avatar-workflow/assets/model-reference/elyse/README.en.md).

The production procedures, step guide, diagnostics, and AI instruction design of this app reference and incorporate Lida's **3DCharaMakeSkills-Lida**.

- **Name**: 3DCharaMakeSkills-Lida
- **Author**: Lida
- **Source**: <https://github.com/Lida-V/3DCharaMakeSkills-Lida>
- **What is used**: the workflow (`SKILL.md` / `references/process-index.md`), the production plan and required diagnostics (`references/production-plan.md`), the TripoMCP conditions for new 3D (Smartmesh P2.0 with a T-pose) and the auto-rig procedure, the separation of machine checks from visual and motion checks, and the guidance to the helper scripts — built into the UI, bridge, and agent guide (extended in this app to 10 steps and 8 diagnostics)

**Standard Toon** (formerly Elyse Toon) adapts Lida’s Elyse Step 5 Cycles shader for WebGL2. Auto mode uses mesh and material names to select 11 shading profiles, with cloth as the fallback. Outlines use the model’s metre scale. Subtle hair highlights and distance-stabilized outlines are standard. Nose strokes use model-specific `_FACE_INK` data. Step 4-4 compares custom materials against this baseline. Cycles ray-traced contact shadows are omitted. Earlier versions used [LidaAngelToon by Lida](https://github.com/Lida-V/LidaAngelToon) (`LicenseRef-Lida-Attribution-1.1`).

For detailed credits and the terms of the helper scripts (GPL-3.0-or-later) and reference models (including the Fighter reference VRM `Fighter-Reference-r1.vrm`), see [NOTICE.md](NOTICE.md) (Japanese) and [model-reference/fighter/MODEL-TERMS.md](https://github.com/Lida-V/3DCharaMakeSkills-Lida/blob/main/model-reference/fighter/MODEL-TERMS.md).

Tripo, InfHeartOS, Blender, Unity, Unreal Engine, Claude, and Codex are trademarks or registered trademarks of their respective owners.
