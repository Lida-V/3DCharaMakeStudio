# 統合検査 / C++ model inspection

全工程で画面上の「統合検査」を開く。3Dビューに読み込んだ GLB / VRM の表示時点の姿勢を固定し、ドラッグで回転、Shift＋ドラッグで移動、ホイールで拡大する。「現在の3Dモデル」で取り直せる。トゥーン表示では検査時にモデルのUV、頂点色、ベース色または発光色、画像を取得し、検査用のセル影を付ける。口と顎の専用データは識別用の配色を使う。最終シェーダーの確認は保存モデルで行う。ラベルの角度は検査座標系を基準にする。2画面は同じポーズを別方向から見る。

8-1B では専用データを先に開く。全工程の「口と顎」でも選べる。開口の増分は中央の上下唇の高低差から通常顔の差を引く。口幅は左右の口角間の直線距離。下歯の追従誤差は顎の剛体回転に対する最大頂点差。各母音の顎角度は併用時と顎骨単独で共通。部位色で上歯は白、下歯は水色、舌は赤。ドラッグ中の視点は検査用で画角補正ドライバーの再生対象外。変位は通常顔との差。食い込みや見た目は別途確認する。中間確認は対話画面で行い、工程の最終確認には保存版から動画を描画する。このビューアーは完了状態を操作しない。

## 部位と3Dパス

通常モデルでは描画単位を、口の検査版では指定した部位を分離する。口の線は検査版の頂点列から作った透視表示で、隠れた側も描く。上下それぞれの線は個別に消せる。色や画像からの推定は行わない。口角間の直線と、変形後の隣接頂点間を合計した長さを区別する。左右差は左右同数の辺を端から積算した差の絶対値で、中央の辺は両側に半分ずつ配分。中央対応が正しい対称トポロジーで使う。白丸は進行方向が最も変わる内点。頂点密度や口角の意図した曲げにも左右されるので不良判定には使わない。

For optional paths specify paths as two ordered face edge chains, upper then lower, both starting and ending at the same mouth corners. lipRings lists successive complete rings of the line material, aligned vertex for vertex. The first ring is the union of the paths. Measurement compares 3D edge sums and their absolute half differences to Blender. A sharp turn is a review marker only. The trace is an X-ray overlay, including occluded edges. General models use primitive isolation without anatomical labels.

## Inspection data

Snapshot mode captures geometry, UVs, vertex colors and embedded images from Studio. It uses an inspection shader. The jaw mode requires an inspection cache derived from an explicit rig. It supports one rigid world +X hinge, linear blend skinning, local shape corrections and a single pose driver. It does not simulate constraints, other bones, nonlinear modifiers, camera corrections or collisions. Keep the original model unchanged. Never rely on a cache after its source changes.

In a background Blender session on an inspection copy with a neutral resting pose, run the following command with actual file paths. The exporter changes in-memory poses only. The destination must be new.

```text
blender --background inspection-copy.blend --disable-autoexec --python-exit-code 1 --python export_mouth.py -- config.json fresh.jaw
```

Use a JSON configuration with name, armature, jaw, auto (the parent driven by the pose keys), poses (key names), landmarks (face vertex indices in upper lip, lower lip, right corner, left corner, chin order), center (inspection XYZ in mm), span (mm), parts (objects with object and roles fields). Inspection axes correspond to Blender X, Z, minus Y. List the face, upper teeth and lower teeth first. For each object map material slots to skin, lip, line, cavity, upper, lower, tongue, ink, white, iris or hair. The last role covers remaining slots.

Use the .jaw picker or place a verified cache at 05_reports/StudioReview/mouth.jaw in the active project. Only that fixed path is served through the authenticated bridge. The label and hash identify the source at export time. Re-export after edits. The checks compare lip gap, width, chin travel and both rows of teeth at nine opening and closing samples per mode to the embedded Blender reference. The acceptance tolerance of 0.01 mm applies to numerical reproduction only.

## Build

The app embeds the engine and UI. No compiler, upload or external runtime is needed to use it. Rebuild from this directory with Zig 0.13 and Python, and run the test with a known inspection cache.

```sh
zig c++ -std=c++17 -target wasm32-freestanding -nostdlib -fno-exceptions -fno-rtti -Wl,--no-entry -Wl,--export=start -Wl,--export=pose -Wl,--export=measure -Wl,--export=pathMetrics -Wl,--export=camera -Wl,--export-memory -Wl,--strip-all -O3 review.cpp -o review.wasm
node test.cjs fresh.jaw
python -B embed.py
```

## ユーザー確認用動画 / Review video

途中検査には統合検査を使う。形状や動きの確認をユーザーに依頼する時は毎回、同じ保存版の回転動画を作成し再生を確認して渡す。制作版を開き直し、本来の材質・テクスチャ・輪郭線・髪・装飾を使って描画する。簡易ビューの録画や識別色の映像は補助資料に限る。初期表示は検査用トゥーン。輪郭線だけを切り替えられる。検査用の簡易シェーダーであることを明記し、最終承認には保存モデルの本番材質を確認する。

For each user review of form or motion, render, check and deliver a rotating video of the same saved version. Reopen the saved production model and render with its own materials, textures, outlines, hair and accessories. Simplified previews and ID passes are supplementary only. The toon snapshot uses model colors and textures with simplified shading. The jaw rig uses its own inspection palette. For bridge playback put mouth.mp4 and mouth-video.json beside mouth.jaw in 05_reports/StudioReview. The JSON fields jaw_sha256 and mp4_sha256 contain the lowercase SHA-256 hashes of those two files at render time. Regenerate after changes. Local playback requires an exact match and an MP4 up to 128 MiB. Do not change approval state.
