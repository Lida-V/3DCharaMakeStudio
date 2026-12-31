# 変更履歴 / Changelog

現在の版は [VERSION](VERSION) とアプリの見出しで確認できます。変更の種類に応じて該当する番号を1つ上げ、それより右は0に戻します。旧版の3桁表記は第4番号を0として扱います。

| 変更内容 / Change | 位置 / Position | コマンド引数 / Argument | 1.5.6.1 からの例 / Example |
| --- | --- | --- | --- |
| 大幅な改修 / Major overhaul | 1 | `major` | 2.0.0.0 |
| 機能追加 / New feature | 2 | `feature` | 1.6.0.0 |
| 機能修正 / Feature revision | 3 | `revision` | 1.5.7.0 |
| 不具合修正 / Bug fix | 4 | `bugfix` | 1.5.6.2 |

`python tools/bump_version.py bugfix` の末尾にある `bugfix` を表の引数に置き換えて実行し、変更履歴を記入してコミットした後、`vX.Y.Z.W` タグを付けます。

Run `python tools/bump_version.py <argument>` using the table above. The tool resets lower positions to zero and treats a missing fourth number as zero. Update this changelog, commit, and tag `vX.Y.Z.W`.

## [2.7.1.1] - 2026-12-31

- エリースの参照Blendをr5に更新。握ったときに崩れていた手を直しました。手の形、爪、指の関節位置、指のウェイトだけが変わり、表情のキー、ドライバー、画像、手以外の形はr4と同じです。
- Updated the editable Elyse reference to r5. The hand shape, nails, finger joints and finger weights were rebuilt to hold up when gripping. Expression keys, drivers, images and other parts match r4.

## [2.7.1.0] - 2026-12-25

- 表情工程の95%採点を、動きと表情の2つに絞りました。正面・左右45°・左右90°・俯瞰・煽りの7方向すべてで95%以上が必要です。形、線、歯、睫毛などは点数を付けず、採点用の動画で見える破綻がなければ合格です。
- 監査の指摘のうち、どの角度・コマでも見えないものは、理由と確かめた画像を記録すれば残して完了できます。監査は採点が通った保存版で1回だけ行います。
- 採点のわずかな揺れで不合格にならないよう、95%以上なら前の版より点が下がっても完了できます。
- 睫毛の再構築は8-1A・8-1C、開口時の真横の確認は8-1B以降だけに指示します。
- Expression stages now score only motion and expression, at 95% or higher from seven angles. Shape, lines, teeth and lashes pass when no breakage is visible in the scored footage.
- Audit findings that cannot be seen from any angle or frame may stay with a recorded reason and evidence. Audits run once, on the version that passed scoring.
- Small score changes no longer block completion while every angle stays at 95% or higher.
- Lash rebuilding is requested only in 8-1A and 8-1C, and open-mouth profile checks only from 8-1B.

## [2.7.0.0] - 2026-12-24

- 表情工程（8-1A〜8-2）の依頼に、サブエージェントの評価が全項目95%以上になるまで修正と検証を繰り返す指示を追加。評価は修正と別の担当が行い、前の版より下がった変更は戻します。通常顔のみ・現状維持の検品は対象外です。
- Expression requests (8-1A to 8-2) now ask for repeated fixes until sub-agent reviews score every item at 95% or higher against the references. Reviewers are separate from fixers, and changes that lower a score are reverted. Review-only requests are excluded.
- 表情工程の完了に、項目別の点数とリファレンスとの比較画像を必須にしました。95%未満、前の版からの低下、画像の欠落や差し替えは完了になりません。
- 「作業の範囲」に「部分修正」を追加。書いた所だけを直して採点し、工程のチェックは変えません。
- 同じ指示の二重送信をなくし、長い資料は工程ごとに読む章を示します。手順書も工程を指定して必要な節だけ取得できます。
- 8-1C は、8-1A から目の形が変わっていなければ目頭の段差の動画を作り直しません。
- Completing an expression stage requires a score for every item with reference comparison images. Scores below 95%, regressions and missing or replaced images block completion.
- Add a partial-fix scope that edits and scores only the described area and leaves stage checks unchanged.
- Send each instruction once, list the chapters to read per stage and return only the relevant guide sections on request.
- Skip the repeated eye-corner video in 8-1C when the eye shape has not changed since 8-1A.

## [2.6.0.0] - 2026-12-23

- Step 4-2 の下着生成依頼に形状と画角の参考画像2枚を追加。正面・斜め前（3/4）・背面で統一し、意匠はキャラに合わせます。Step 5・7 では採用済みの下着を再利用します。
- Step 4-2 supplies two garment shape references for front, front three-quarter and back views with character-specific styling. Steps 5 and 7 reuse the approved garment.

## [2.5.1.0] - 2026-12-23

- 同梱の Kanzashi を 0.4.2 から 0.5.0 に更新。毛束を溝と髪の流れに沿って根元まで分け、検出でメッシュを切らなくなりました。前の版で検出したファイルは、そのまま続きができます。髪の手順の説明も合わせました。
- Update the bundled Kanzashi from 0.4.2 to 0.5.0. Strands now split along grooves and hair flow up to the root, and detection no longer cuts the mesh. Files detected with earlier versions can be continued as they are. The hair workflow guide matches the new behavior.

## [2.5.0.1] - 2026-12-21

- 顔の角度チェックで向き・左右反転・高さ・レンズを変更したとき、読み込んだ表情クリップの再生や一時停止位置がリセットされる不具合を修正。
- Keep loaded facial clips playing or paused at the selected frame when changing the camera angle, side, elevation or lens.

## [2.5.0.0] - 2026-12-21

- 8-1Bに頬の基本動作の検査、8-1Cに顔全体のカメラ連動補正の比較・採否と部位別の検証を追加。3Dビューで既存補正と追加層の強度を切り分けて確認できます。
- Check cheek motion in 8-1B. Compare, apply or decline full-face camera tracking in 8-1C with regional measurements and an independent preview layer.

## [2.4.0.0] - 2026-12-19

- Step 4-1 に鎖骨から顎下の距離と頭高比を測る検査を追加。キャラクター別の基準を指定できます。
- Step 4-1 measures clavicle-to-chin proportions with optional character-specific targets.

## [2.3.1.2] - 2026-12-19

- Step 4-2 の「衣装・髪の追加作業」を初期表示で開きます。手動で折りたたむ操作と各項目の選択状態は維持します。
- Step 4-2 now opens clothing and hair extras by default. Manual folding and option selections remain independent.

## [2.3.1.1] - 2026-12-19

- Step 8-1A のカメラ指示で、頭部中心を固定支点とした球面上の視点回転を指定。煽りと俯瞰を上下の平行移動と区別し、画面内の跳ねを抑えるようにしました。
- Step 8-1A now requests a fixed-radius orbit around the head with a centered pivot. Changes in elevation reveal the chin or crown without vertical panning or bouncing.

## [2.3.1.0] - 2026-12-19

- Step 8-1A の表情参考動画で、カメラが3Dビューのように左右に回りながら煽り・俯瞰を重ねるよう指示を変更。カメラの往復回数と通過時刻の指定を外し、表情の時間割は維持しました。
- Step 8-1A now requests continuous side-to-side camera motion with high and low angles, like a 3D viewport. The expression timeline stays intact while the camera moves without fixed pass counts or timestamps.

## [2.3.0.0] - 2026-12-19

- Step 5 に開脚と左右別の手足の動作検査を追加。静止検査・9動作の計測・再生時の目視記録を同じ保存版で照合します。
- Step 5 now checks wide poses and independent limb motion. Completion requires static and dynamic reports plus playback observations for the same rig.

## [2.2.2.0] - 2026-12-18

- 4-4 に頬の主輪郭と顎下の補助線、8-1B・8-1C・9 に歯列と輪郭の図解を追加。日英の同梱Skillsから作り方を参照できます。
- 8-1A の20秒以上の参考動画では180度を2往復する時刻を指定し、表情の切替と正面通過を分けて検査します。
- Added illustrated guides for dental arches and independent under-chin shading. References of 20 seconds or more now request two 180-degree round trips and assess the orbit separately from acting.

## [2.2.1.0] - 2026-12-18

- 日英の README 見出しに4桁の版番号を表示し、バージョン更新時に同期します。
- Both README headings now show the full version and update with the version tool.
- 8-1A で参考動画の時間割を確認できます。20秒以上では困惑・怒り・悲しみ・困り顔を別々に指定し、実際に映った表情を照合します。8-1B/C に開口と歯の弧、顎下の線、笑顔の途中の検査を追加しました。
- Preview reference timing in 8-1A. Shots of 20 seconds or more separate confusion, anger, sadness and concern. Check actual coverage, mouth opening, dental arcs, chin lines and intermediate smiles in the staged review.

## [2.2.0.0] - 2026-12-18

- Step 10 で UE 出力を選ぶと AnimeFX Toon の方針を指定できます。自動・Standard・Advanced・既存を維持に対応。
- Added Auto, Standard, Advanced and Keep current options to UE export requests in Step 10.

## [2.1.1.0] - 2026-12-17

- macOS向けローカル作成ランチャーの手順を追加。
- Documented a locally created macOS launcher.

## [2.1.0.0] - 2026-12-17

- macOS 用の `start-bridge.command` とフォルダ選択を追加。Blender.app の検出、Python 3 の案内、Finder が作る付随ファイルの除外に対応。エリース r4 とファイターの専用条件が公式 Studio 配布にも適用されることを明記しました。
- Added a macOS launcher, native folder selection, Blender.app detection and Python 3 instructions. Scans ignore Finder metadata. Clarified how the Elyse r4 and Fighter terms apply to official Studio downloads.

## [2.0.1.0] - 2026-12-17

- エリースの参照Blendをr4に更新。左右の画角と表情の連動、髪の差し色、髪飾り、イヤリングを確認できます。
- Updated the editable Elyse reference to r4 with view-dependent facial correctives, hair streaks, a floral ribbon and earrings.

## [2.0.0.1] - 2026-12-17

- 顔の角度補正は画角に応じて頂点を動かせるモデルでだけ表示します。舌や閉唇の補助キーは表情の一覧に出さず、引き続き口の動きに連動します。
- 左右の補正を滑らかに補間し、横顔の笑顔補正は従来の happy と ARKit の左右の笑顔に対応しました。

Show angle correction only for usable view morphs. Keep oral helpers internal. Blend both sides smoothly and support ARKit smile pairs alongside happy for profile correction.

## [2.0.0.0] - 2026-12-17

v1.9.0.0 からの主な変更 / Highlights since v1.9.0.0

- 全工程から統合検査を開き、同じ姿勢を2方向から比較できます。専用の `.jaw` データでは顎骨と口形を個別に再生し、Blender の計測値と照合できます。
- 表情を目と瞬き、口と顎、統合表情の順で検品します。パーフェクトシンクでは ARKit 52 項目と視線を確認できます。
- 子工程と用途ごとに参照画像・動画を選択できます。標準トゥーンの鼻影、膝の曲げ・ひねりの確認、エリース参照モデル r3 を追加しました。

Open **Inspect** from any step to compare two angles of a pose. With a `.jaw` file, isolate jaw and mouth controls and compare measurements with Blender. Step 8 separates eye, jaw and combined expression checks, with optional ARKit 52 and gaze checks. Other changes include reference selection by substep and purpose, view-dependent nose shading, knee tests and the Elyse r3 reference model.

各変更の詳細は以下の 1.10.0.0〜1.19.0.0 に記載しています。 / See 1.10.0.0 through 1.19.0.0 below for details.

## [1.19.0.0] - 2026-12-17

- 参照素材を子工程と用途で選択。自動追加は候補とし、動画、折りたたみ、工程4・8の一体表示に対応。 Filter references by substage and role, keep imports pending, and group stages 4 and 8.

## [1.18.3.2] - 2026-12-17

- 統合検査の白一色の表示を修正。モデルの頂点色、テクスチャと鼻影を使い、切り替え時に画像を解放。 Fixed white inspection snapshots with per-vertex color, textures, nose shading and resource cleanup.

## [1.18.3.1] - 2026-12-17

- 発光材質に色を格納した GLB が通常・標準トゥーンで黒くなる問題を修正。 Fixed black GLB previews for emission-only materials in both shaded modes.

## [1.18.3.0] - 2026-12-17

- 標準トゥーンに画角連動の鼻影と独立スライダーを追加。骨格・衣装・最終検査で二次揺れ分離と全コマの交差確認を共有。 Added a view-dependent nose shadow and a separate slider. Rig, clothing and final checks now cover motion isolation and frame-by-frame contacts.

## [1.18.2.0] - 2026-12-17

- 表情の工程を順番に表示し、詳細検査は展開式に整理。歯列単独の確認と統合演技の時刻比較を依頼文に反映。 Ordered facial review, dental inspection and synchronized acting comparison.

## [1.18.1.0] - 2026-12-17

- 検査画面に顎の上下画角補正と俯瞰・あおり35°を追加。口と顎の検査手順を改訂。 Support pitch-dependent chin correction and ±35° views in mouth review.

## [1.18.0.1] - 2026-12-17

- 右欄の動画を状態確認ごとに再生成していた問題を修正。動画は再生時に読み込み、長いカードの常時アニメーションを停止。 Preserve media across status checks, defer video loading and stop looping effects on long result cards.

## [1.18.0.0] - 2026-12-17

- 確認動画には制作版の本来の材質を使用。下歯の見え方を開閉で確認。 Use production materials for review videos and inspect lower teeth in motion.

- 統合検査に輪郭線付きトゥーンと検査版に対応する口の動画再生を追加。形状・動きのユーザー確認には動画を提出。 Added outlined toon preview and matching jaw review video playback.

## [1.17.0.0] - 2026-12-17

- 全工程にC++統合検査を追加。8-1Bでは口の検査データを読み込み、顎骨・口形・併用をBlenderと比較。 [Viewer documentation](tools/review/README.md)

## [1.16.3.0] - 2026-12-17

- 8-1Aで任意の参考動画を設定。8-1Aと8-1Cの完了時に閉眼・線・全コマの交差・睫毛法線・光点の遮蔽と材質を照合。旧依頼履歴を保持。 Optional footage moves to 8-1A. Both stages verify synchronized lid footage and per-frame measurements.

## [1.16.2.0] - 2026-12-16

- 4-2・8-1A・8-1Cで画角補正前に目頭の段差を回転動画と左右の所見で確認。 Require a neutral eye socket review before view correction.

## [1.16.1.0] - 2026-12-16

- 8-1A・8-1Cの検収に画角変形の連続回転動画と実測を追加。既存履歴を保持。動画の確認には ffprobe が必要。

## [1.16.0.0] - 2026-12-16

- 8-1A 目、8-1B 口と顎、8-1C 統合表情の3工程に分け、8-2と旧依頼履歴を維持。
- Separate eye, jaw and integrated reviews with ordered evidence checks. Keep Step 8-2 and existing history.

## [1.15.4.0] - 2026-12-16

- 4-2と8で髪を外した目の5方向比較、8の動く口で顎骨からの開口と歯の実測を必須化。
- Require paired eye views and measured jaw-bone motion before completion.

## [1.15.3.0] - 2026-12-16

- 8-1でカメラと表情の動きを分け、表情ごとの正面戻りを防ぐ指示と、原画に合う表情の作り方を追加。動画の料金と承認手順は従来どおり。
- Step 8-1 separates camera movement from facial acting and tailors each expression to the approved character design. Billing and approval rules are unchanged.

## [1.15.2.0] - 2026-12-16

- 4-4で頬・顎・髪の輪郭線を保存モデルに作成。新規依頼では線あり・なしの比較画像を確認して完了。8・9の再検査と同梱ツールも更新。
- Step 4-4 now builds silhouette lines on the saved model. New requests require matching outline-on/off review images. Updated the bundled tools and checks in Steps 8 and 9.

## [1.15.1.0] - 2026-12-16

- エージェント用のエリースを編集用Blend r3へ差し替え、顔・口内・膝補正の参照手順を更新しました。
- Updated the editable Elyse reference to r3 and revised the face, mouth and knee checks.

## [1.15.0.0] - 2026-12-16

- 膝の検品に左右・曲げ・ひねり・もも上げ・対応モデルの補正シェイプ切替を追加。座り90°の角度、補助骨への重み転送と重複防止を修正。膝と顔の図を工程内に追加。
- Added knee checks for side, bend, twist, thigh lift and supported corrective shapes. Corrected the seated angle, revised knee weight transfer, guarded against duplicate helpers and added knee and face diagrams.

## [1.14.0.1] - 2026-12-16

- 膝の補助骨と補正キーを指定したGLBで、座り姿勢やモーションの膝裏が潰れる問題を修正。脚ごとに補助骨を半角で動かし、曲げに応じて補正を補間します。
- Preview now drives half-angle knee helpers and interpolates corrective shapes per leg for GLBs declaring kneeFlex metadata.

## [1.14.0.0] - 2026-12-16

- パーフェクトシンクを選ぶと8-2で52項目の照合と虹彩の中間検査を案内。プレビューで不足名、変位のないキー、目の部品ごとの視線キーの不足を表示し、両目を上下左右に5段階で確認できます。
- Step 8-2 now includes ARKit channel checks and intermediate iris checks for Perfect Sync. Preview lists missing names, static morphs and eye parts missing gaze motion, with five strengths per direction.

## [1.13.0.0] - 2026-12-15

- Step 8 の顎の動きを方向性・表情レベル・工程から選択し、手動指定と自動の判定結果を別々に保持。頭部の検品に42度、口形の段階比較、関節と形状キーの表示を追加。髪あり頭部からの制作と口形の確認手順を日英で更新。
- Step 8 resolves jaw motion by style, expression level and stage while retaining manual choices. Review exported joints and shapes, mouth poses in quarter steps, and the 42-degree view. Updated both workflow languages.

## [1.12.0.0] - 2026-12-15

- Step 8-1に任意の表情変化の参考動画を追加。初期設定はOFF。画像用とは別に動画用MCPサービス名を保存し、HappyWan、Kling 4.5 Preview、MAGI-2の長さと解像度を個別に記憶。未指定・非対応時の自動切替は禁止。8-2では再利用のみ。
- Optional Step 8-1 expression reference clip, off by default. Save separate image and video MCP service names and per-model duration and resolution. No automatic fallback for missing or unsupported services. Step 8-2 reuses existing footage only.

## [1.11.0.0] - 2026-12-15

- 口周りの頂点補正は新規作成時にON。保存済みのOFFと形状維持を優先し、リグや表情キーがある場合は検品のみ。
- Mouth topology adjustment defaults to on. Keep saved opt-outs and existing geometry in preservation mode. Review only for rigged meshes and shape keys.
- Step 1〜2で方向性を選び、以降は「変更」から調整。費用・生成量・形状の確認を目立たせ、Step 8の片目閉じは笑い目を初期値に変更。
- 画像は初期デザインにMidjourney、Step 3からNano Banana 3を使用。接続先の検出で選択を変えず、手動設定を引き継ぎます。
- Choose a style in Steps 1–2 and review costs and geometry separately. New projects use a smiling wink. Image defaults switch from Midjourney to Nano Banana 3 in Step 3. Manual settings persist across steps and reconnects.

## [1.10.2.0] - 2026-12-15

- 素材別の標準トゥーンを3D表示とStep 4-4の比較基準に設定。髪の艶と線幅の安定化を顔の検査データから独立。衣装のみの表示を「衣装」に改称。
- Use Standard Toon for material-aware preview and Step 4-4 comparisons. Hair glints and outline stabilization no longer depend on portrait metadata.

## [1.10.1.0] - 2026-12-15

- 画像生成モデルを Tripo InfHeartOS、エージェント・外部MCP、API連携に整理。既存の選択と工程ごとの引き継ぎを維持。
- Group image models by provider while retaining saved selections and per-step overrides.

## [1.10.0.0] - 2026-12-15

- 方向性・品質・表情レベルに応じてクレイ三面図、目の凸構造と虹彩、多角度表情、法線・デプスの推奨を設定。手動指定を保持。推奨エージェントを Astra6.3 High に更新。
- Set style defaults for clay views, convex eyes, iris shape, expression views and normal/depth guides. Keep individual overrides and use local review requests when guide generation is unavailable.

## [1.9.0.0] - 2026-12-14

- 3Dプレビューで頂点アルファを反映し、透過と輪郭の切り抜きを修正。眼窩内壁の明暗差を検出する検査と、表情別の歯列作成・貫通検査用のBlenderスクリプトを追加しました。
- Apply vertex alpha to blended surfaces and masked outlines. Check socket contrast and build and inspect dental arches across expressions in Blender.

## [1.8.0.0] - 2026-12-14

- 表情レベルと独立した6種類の表情スタイルと、口周りの頂点補正の任意選択を追加。4-4で専用シェーダーと法線を準備し、Step 8で3表示を比較。Step 9で最終調整します。
- Blenderで保護範囲を避けて補助ループを追加でき、Step 8の検品ギャラリーで表示別に画像を切り替えられます。
- Choose one of six expression styles independently of rig level and opt into mouth topology changes. Build the shader and tune normals in 4-4, compare three views in Step 8 and refine materials in Step 9.

## [1.7.0.0] - 2026-12-13

- 眼窩内壁を指定すると、実際のまぶたの開口に沿って眼球の奥行き、遮蔽、白目の欠けを検査できるようになりました。
- The optional socket-based eye audit checks depth, occlusion and gaps across the actual eyelid opening.
- Step 4-2 に任意の口周り頂点補正を追加（初期オフ）。Step 8 で開口を再検品。Step 9 は原画からモデル専用トゥーンを新規構築し、材質別に設定を保存する工程に変更。
- Added optional pre-rig mouth topology adjustments and expression review. Step 9 builds custom toon materials from the model artwork and records per-part settings.

## [1.6.0.0] - 2026-12-13

- Step 4-2 に目尻と顎幅の調整・比較・検品を追加。同梱スキルに眼球全体を覆う水晶体と顔の補正候補を作る Blender 補助スクリプトを追加。ビューアーで水晶体を輪郭線の対象から除外。
- Step 4-2 supports adjusting, comparing and inspecting outer eye corners and jaw width. Added a Blender helper for face candidates and full-eye lenses. The viewer skips lens outlines.

## [1.5.8.0] - 2026-12-12

- 表情の検査手順と既存リグの扱いを更新し、アプリのバージョン横に推奨エージェントを表示。 / Updated expression checks and driver guidance and displayed the recommended agent beside the app version.

- エリースの編集用参照モデルを Step 10 v20 ベースの r2 に更新。 / Updated the editable Elyse reference to r2, based on Step 10 v20.

- 3Dビューの標準表示を Elyse Toon に変更。素材別の陰影、髪と宝石の光沢、部位別の色付き輪郭線を反映。
- Updated the default 3D preview to Elyse Toon with material-specific shading, hair and gem highlights, and colored outlines.

## [1.5.7.0] - 2026-12-11

- 画像生成モデル・パラメータ・外部MCP名・連携メモを後続の画像工程へ引き継ぎ、工程別の変更と解除に対応。画面・依頼文・ブリッジで同じ指定を使用。
- Tripo InfHeartOS と TripoMCP の上限を分離。空欄は上限なし、0 は消費不可。依頼範囲内の生成は事前承認不要。
- Image settings carry forward across stages with per-stage overrides. Blank credit limits are unlimited per service. Generation within the request requires no additional approval.

## [1.5.6.2] - 2026-12-11

- 同じ制作フォルダで複数のエージェントが受注・更新できた問題を修正。担当が替わると旧担当の待ち受けを停止する。
- Step 8-2 の顔リグ検査で、まぶた・口腔・唇・眉・頬のウェイト不良を見逃していた問題に対応。既存の参照モデルは変更していない。
- Prevent competing bridge agents from handling requests in the same project. Check facial skin weights during Step 8-2 rig review.

## [1.5.6.1] - 2026-12-10

- Codex と Claude Code の切り替え時に、待ち受け中や作業中の表示に前回の接続名が残る問題を修正した。
- 制作フォルダから起動したときに、別のプロジェクトが開く問題を修正した。別のプロジェクトが起動中の場合は空きポートを使い、古いタブからの誤保存も防ぐ。
- Fixed stale agent names when switching between Codex and Claude Code during request handling and standby.
- Fixed project selection when launching from a production folder. Concurrent projects use separate ports, and stale tabs cannot save to another project.

## [1.5.6] - 2026-12-10

- 3Dビューア（AngelToon）へ 2D イラスト調ハードセル表現プリセット **`✨ イラスト調(CelInk)`**（`celink`・帯状セルスペキュラ＋フレネル溝インク＋デフォルト輪郭 `outlinePx: 2.0 / outlineDark: 0.78`）を追加し、Step 9 のツール一覧へ `lida_cel_toon.py` を登録した。
- 新規 3D 生成ルール（`bridge_policies.py` / `3DCharaMakeStudio.html`）へ Smartmesh P2.0（`quad=true`）の部位別 `face_limit` 標準目安（頭部［髪あり］`20,000〜25,000`・全身［体＋衣装］`20,000〜25,000`・小物/下着単体 `3,000〜8,000` クワッド、省略時 `5,000` 回避）を追記し、同梱スキル（`lida_cel_toon.py` および日英参照文書）を `3DCharaMakeSkills-Lida` と同期した。
- Added the `celink` (`✨ イラスト調(CelInk)`) hard-cel illustration preset with stepped specular and Fresnel crease ink to the WebGL2 3D viewer, registered `lida_cel_toon.py` in Step 9, documented Smartmesh P2.0 per-part `face_limit` targets (`20,000–25,000` head/body, `3,000–8,000` standalone props/underwear), and synced bundled skills with `3DCharaMakeSkills-Lida`.

## [1.5.5] - 2026-12-09

- Step 3 / Step 4-1 に「Smartmesh 投入用グレースケール 3D クレイ三面図（`#chkGrayscaleClayThreeview`・標準 ON・日英対応）」を追加し、`grayscale_clay_threeview_policy` と `plan_summary.grayscaleClayThreeview` を実装した（形はグレースケール 3D クレイ三面図、色・テクスチャはカラー三面図で分離）。
- `PARTS_POLICY` にチョーカー等の首・肌密着細身アクセサリーは体／首へ付けた状態で生成してよい旨を追記し、同梱スキル 4 ファイル（`expression-sheets.md`・`part-generation.md` 日英）を `3DCharaMakeSkills-Lida v1.17.0` と同期した。
- Added default-ON grayscale 3D clay three-view option (`#chkGrayscaleClayThreeview` / `grayscale_clay_threeview_policy`) for Smartmesh input across Steps 3 and 4-1, updated `PARTS_POLICY` to allow skin-hugging slim accessories (e.g. chokers) to stay attached during generation, and synced bundled skills with `3DCharaMakeSkills-Lida v1.17.0`.

## [1.5.4] - 2026-12-09

- Step 4-2 の下着オプション ON 時に画像生成モデル／サービスを選択できる `#underwearImageModelSel`（`plan.underwearImageModel`）を追加し、Bridge の `underwear_fit_audit`・`plan_summary` へ反映した。
- Step 4-2（下着）・Step 4-3（再テクスチャ）・Step 8（表情シート）・Step 9 で外部 MCP サービス（`#extMcpWrap`）や API キー設定欄（`#gpt26KeyWrap`）を表示し、`design_config` へ正しく送信するよう修正した。
- Added `#underwearImageModelSel` (`plan.underwearImageModel`) for Step 4-2 underwear generation and enabled external MCP service / API key input fields (`#extMcpWrap` / `#gpt26KeyWrap`) and full `design_config` propagation across Steps 4-2, 4-3, 8, and 9.

## [1.5.3] - 2026-12-09

- 任意の下着 3D 生成・着せ付け＆監査オプション（`#chkUnderwear`・既定 OFF、着用範囲 `#underwearWearSel`：`bottom_only` 既定／`both` 切替・JP/EN 対応）を追加した。
- ON 時のみ Step 4-2 / 5 / 7 へ `underwear_fit_audit`（Nanobanana3 単体 3D アセット三面図生成 → TripoMCP 3D 化 → `lida_cloth_fit.py` フィッティング、外衣装突き抜け `lida_penetration_check.py`、2 モード多視点＆裏面非表示確認、リグ後股関節曲げ確認）を注入し、Step 4-2 完了ゲートで `lida_cloth_fit` 証跡も必須要求するようにした。
- Added optional underwear 3D workflow & audit gate (`underwear_fit_audit`, default OFF; wear scope `bottom_only` default / `both`): Nanobanana3 standalone 3D asset three-view -> TripoMCP 3D -> `lida_cloth_fit.py` fitting, outer-clothing penetration & hip-bend checks, and Step 4-2 `lida_cloth_fit` evidence enforcement (UI ja/en & bridge).

## [1.5.2] - 2026-12-09

- Step 8 表情シートのノーマル／デプスガイド版生成（`exprSheetMaps`）の許可モデルを `Gemini API（Nanobanana3）`・`Antigravityで生成する`・`外部MCPサービス（Higgsfield等）` の 3 モデルへ拡張した（UI 日英・ブリッジポリシー・回帰テスト同期）。
- Expanded allowed models for Step 8 expression-sheet normal/depth visual guide generation (`exprSheetMaps`) to `Gemini API (Nanobanana3)`, `Generate with Antigravity`, and `External MCP service (Higgsfield, etc.)` across UI (ja/en), bridge policies, and regression tests.

## [1.5.1] - 2026-12-09

- Step 4-3 および Step 9 に再テクスチャ用 2D 参照画像の生成モデル選択（`#retexImageModelSel` / `plan.retextureImageModel`）を追加し、ブリッジの `tripo_rule` および `plan_summary` へ反映した（JP/EN 対応）。
- 表情シート強化オプション（`#step3ExprOptBar` / `expression_sheet_policy`）を **Step 8 専用**へ移動し、表情シート用画像生成モデル選択（`#exprSheetModelSel` / `plan.exprSheetImageModel`、既定 `Gemini API（Nanobanana3）`）を追加した。
- ノーマル／デプスガイド版生成（`exprSheetMaps`）は `Gemini API（Nanobanana3）` 選択時のみ有効（他モデル選択時は UI で自動無効化・ブリッジ側でも抑止）へ制御した。
- Added Step 4-3/9 retexture 2D image model selector (`#retexImageModelSel` / `plan.retextureImageModel`), moved expression-sheet options exclusively to Step 8 with `#exprSheetModelSel` (`plan.exprSheetImageModel`, default `Gemini API (Nanobanana3)`), and restricted normal/depth visual guide generation strictly to `Gemini API (Nanobanana3)` (UI ja/en & bridge policies).

## [1.5.0] - 2026-12-09

- Step 1・Step 3 の画像生成モデル選択肢およびブリッジ `tripo_rule` に `Gemini API（Nanobanana3）` と `Antigravityで生成する` を追加した（JP/EN 対応）。
- Step 3 に表情シート強化チェックポイント 2 段階（既定 OFF：①2D アニメ風 3D ベース＋多角度［正面・斜め 45°・真横 90°］、②任意の立体確認用ノーマル／デプス視覚ガイド版※数値マップ直接適用禁止）を追加し、ON 時のみ `expression_sheet_policy` を注入・`plan_summary` へ反映するようにした。
- Added `Gemini API (Nanobanana3)` and `Generate with Antigravity` image generation options (UI ja/en & `tripo_rule`), and added optional Step 3 expression-sheet checkpoints (default OFF: 2D anime-style 3D base multi-angle + optional visual-reference-only normal/depth guide, emitting `expression_sheet_policy` only when enabled).

## [1.4.9] - 2026-12-09

- `complete_request` に「検査漏れ物理ブロック」を追加し、監査レポート JSON 内の非空 `warnings` 配列（トップレベル・`mechanical.warnings`）を `ValueError` で拒否するとともに、必須監査ステップ（Step 4-1 `neck-audit` / Step 4-2 `eye-audit` / Step 5 `rig-audit` / Step 6 `lida_hand_rig` / Step 8-1 `shape_key_sweep`＋`eye-audit` / Step 8-2 `shape_key_sweep`）で `audit_evidence` の省略や必須ツール欠落を物理的に拒否するようにした。
- 同梱スキル 9 ファイル（`lida_facial_builder.py` の `smooth-eyelid-depth`・`blink-key --sync-eyelash-objects` 追加、および日英 `eye-modeling.md` / `expression-adjustment.md` / `texture-touchup.md` / `model-tools.md` の目元実制作知見反映）を同期した。
- Enforced step-required audit tools (`neck-audit`, `eye-audit`, `rig-audit`, `lida_hand_rig`, `shape_key_sweep`) and non-empty `warnings` list rejection in `complete_request`, and synced 9 bundled skill files (`lida_facial_builder.py` `smooth-eyelid-depth` & `--sync-eyelash-objects`, plus ja/en eye-area workflow docs).

## [1.4.8] - 2026-12-08

- `complete_request` の `audit_evidence` で `report_path` のエイリアス（`report` / `path` / `file`）をすべて正規化・認識するとともにレポートパス指定を必須化し、パス省略や別キー名による JSON 実体照合すり抜けを完全に封鎖した。
- Step 4-2 のクワッド化（`retopoBake`）を標準 ON（不要時は UI で OFF 可・原本上書き禁止＆Before/After 3 段階監査で悪化時は即原本ロールバック）へ変更した。
- 同梱スキル `lida_facial_builder.py` の `eyelash-ribbon` 法線反転修正版（`eye-audit` 法線反転 0% 保証）を同期した。
- Required audit report paths with alias normalization (`report`/`path`/`file`) in `complete_request`, enabled Step 4-2 quad retopo (`retopoBake`) by default with 3-stage rollback policy, and synced the `lida_facial_builder.py` `eyelash-ribbon` normal orientation fix.

## [1.4.7] - 2026-12-08

- Bridge の `complete_request` に「監査 JSON 実体照合ガード」を追加し、`audit_evidence` の `report_path` JSON を Bridge 自身が直接読み込んで `status`（`findings` / `completed_with_findings` / `error` 等）・`with_problems > 0`・`finding_count > 0` を機械検証し、虚偽 `exit_code: 0` 申告を物理的に拒否するようにした。
- 新規自動化ツール `lida_facial_builder.py`（5 サブコマンド：`eyelash-ribbon` / `blink-key` / `mouth-vowels` / `inpaint-skin` / `bleed-alpha`）および更新済み日英 `model-tools.md` / `texture-touchup.md` を同梱同期し、Step 8 / Step 8-1 の `tools` へ追加した。
- Added audit report JSON content verification in `complete_request` to physically reject forged `exit_code: 0` reports (`with_problems > 0`, `finding_count > 0`, or failing `status`), bundled `lida_facial_builder.py` (5 subcommands: `eyelash-ribbon`, `blink-key`, `mouth-vowels`, `inpaint-skin`, `bleed-alpha`) with synced docs (ja/en), and added it to Step 8 / 8-1 `tools`.

## [1.4.6] - 2026-12-08

- 3D ビューで新しい `.glb` / `.vrm` の追加または最新モデルの上書き更新（`mtime` 変化）を自動検知し、キャッシュバスト付きで最新モデルへ自動切替する機能を追加した（ユーザーが過去の別モデルを手動比較している間は新規更新が来るまで維持）。
- 3D ビューの `HAND_PRESETS`（グー・ピース・指さし）を過度な内曲げ（掌貫通）にならない自然な握り角へ調整した。
- Step 6（手・指）専用の監査ゲート `step6_hand_rig_audit`（`lida_hand_rig.py` 必須実行・`--z-toward palm` ロール統一・親指浮き＆掌潰れ監査・左右両手目視・正規キー `"hand"`）と `STEP_DEFAULT_REFS[6]` の `model-tools.md` を追加し、同梱スキル `lida_hand_rig.py`（`fist`/`point` 184° 化・`place` 手首ロール統一）および日英 `hand-rig.md` を同期した。
- Added automatic 3D viewer switching to newly added/updated latest models with cache busting, refined `HAND_PRESETS` (fist/peace/point) to natural curl angles, added Step 6 `step6_hand_rig_audit` policy gate + `STEP_DEFAULT_REFS[6]` `model-tools.md`, and synced updated bundled `lida_hand_rig.py` (184-deg curl & wrist roll alignment) and `hand-rig.md` (ja/en).

## [1.4.5] - 2026-12-08

- Step 5 専用のボーン・膝ヒンジ監査ゲート（`step5_rig_hinge_audit`）を追加し、`lida_model_tools.py rig-audit` による標準ボーン軸・左右 180° ロール反転・膝ヒンジ反転（`knee_hinge_inverted`＝鳥足逆曲がり）・つま先横倒しロール（`toe_roll_sideways`）の機械検査、5 関節曲げ＆歩行目視確認、および診断ボード正規キー `"bone"` の使用を明文化した。
- 同梱スキルの `lida_model_tools.py`（`--human-bones` 省略時の `J_Bip_*` / `mixamorig:*` 自動推定、Z 軸符号付き 180° 反転検出、`knee_hinge_inverted` / `toe_roll_sideways` 検査）および日英 `model-tools.md` を同期した。
- Added Step 5 `step5_rig_hinge_audit` policy gate (`rig-audit` mechanical check, knee hinge / toe roll checks, canonical `"bone"` diagnostic key) and synced enhanced bundled `lida_model_tools.py` (standard humanoid bone auto-inference, signed 180-deg roll check, `knee_hinge_inverted`, `toe_roll_sideways`) and `model-tools.md` (ja/en).

## [1.4.4] - 2026-12-08

- Step 4-3（ベース再テクスチャ）および `retexture` 依頼で `infheart_cli` を常時提供するように変更し、パーツ分離（髪と顔の分離等）や 4-1/4-2 の形状修正で元の三面図と輪郭・構成が変わった組は、`lida_retexture_kit.py export` ガイドから Tripo InfHeartOS（または指定の画像生成手段）で組ごとの前後 2D 参照画像を作り直し → `lida_retexture_kit.py fit-refs` → TripoMCP（`tripo_import_model` / `tripo_texture_model`）で 3D 貼り直しを行う方針へ統一した。
- 4-2 で原画から正面抽出した 4 層立体眼球（L1〜L4）は 4-3 の再テクスチャ対象から除外して保持する旨を UI（JP/EN）およびブリッジポリシーへ明記した。
- Enabled `infheart_cli` for Step 4-3 / `retexture` requests, unified the workflow so groups changed by part separation or Step 4-1/4-2 modeling regenerate front/back 2D reference images via Tripo InfHeartOS (or specified image generator) from `lida_retexture_kit.py export` guides -> `fit-refs` -> TripoMCP 3D retexture, and preserved Step 4-2 4-layer eyes from retexture overwrite (UI ja/en & bridge policies).

## [1.4.3] - 2026-12-08

- パーツ未分離の Step 4-2 で睫毛を分離・再構築する際の前髪巻き込みや肌色ベタ塗り事故を防ぐため、睫毛の分離・顔側旧 3D まつ毛突起除去・目周り調和補間・対称 3D リボン再構築＆全表情追従（`lida_model_tools.py eye-audit --eyelash` 合格）を **Step 8（8-1 基本表情・瞬き／ウインクと同時）** へ集約した。
- Step 4-2 は元の睫毛領域と近接する前髪をロック・保護したまま、内側の旧目メッシュ除去・4 層立体眼球（L1〜L4）・広い白目・眼窩内壁・`eye-audit`（`--eyelash` なし）に専念する構成へ整理した（UI・ブリッジポリシー・同梱スキル日英章を同期）。
- Moved eyelash separation, old 3D lash protrusion removal, harmonious eye-area touchup, and symmetric 3D ribbon reconstruction (`eye-audit --eyelash`) from Step 4-2 to Step 8-1 (after hair/head separation), keeping Step 4-2 focused on 4-layer eye modeling with original eyelashes and nearby bangs locked/protected; synced UI, bridge policies, and bundled skills (ja/en).

## [1.4.2] - 2026-12-08

- ブリッジのポリシー注入をステップ／サブ工程別（`active_audit_gates`＋該当工程ポリシーのみ）へ絞り込み、Step 4-2 の旧 3D まつ毛突起除去・目周り調和補間・`eye-audit` 強引クランプ禁止・`rim_pts` 必須使用・二重ハイライト防止を明文化した。
- `resolve_skill_references` を強化し、`plan.refs` 空・未設定時の `STEP_DEFAULT_REFS` 自動補完、先頭 `references/` 正規化、英語 UI 時の `references/en/` 優先、未解決参照の `unresolved_skill_refs` 明示に対応した。
- 完了ゲート（`complete_request` / `fail_request` の `cancelled`/`done` 上書き拒否、`audit_evidence`・`read_refs` 検証、`results` 0 件時の `check_all` スキップ警告）と依頼ライフサイクル（`run_wait` の `resume_pending` 先食い解消、`/api/resume` 空回答クリア、`/api/retry` 残留フラグ掃除、`t_list` 拡張、`plan_summary` 常時返却、`write_json` 一時ファイル一意化）を修正した。
- UI に Step 8 のウインク閉じ方・口開閉方式オプションと全ステップの `plan.refs` 補完を追加し、同梱スキル（根元側 p40 基準の `eye-audit`・首帯限定の `neck-audit`・日本語保護トークン対応 `poly-optimize`・`lida_vrm_check.py` 強化・日英参照章）を同期した。
- Added step-scoped policy filtering (`active_audit_gates`), `STEP_DEFAULT_REFS` fallback with English preference and `unresolved_skill_refs`, completion/lifecycle guards (`audit_evidence`, status protection, `run_wait`/`resume`/`retry` fixes, `plan_summary`), Step 8 UI options with full `plan.refs`, and synced updated bundled skills.

## [1.4.1] - 2026-12-08

- Step 4-2 に「虹彩の形（平ら／くぼみ型／ふくらみ／事前比較）」選択 UI を追加し、元顔／採用原画からの瞳テクスチャ正面抽出保持（プロシージャル描画禁止）・広い白目＆眼窩内壁色分け・瞼開口縁スプライン密着睫毛をルールおよびチェック項目へ補強した。
- ブリッジの `for_agent()` で `plan.refs` から参照スキル章の実ファイル絶対パス（`skill_reference_paths`）と着手前精読ルール（`skill_read_rule`）を自動付与するようにした。
- `wait`（`t_wait` / `run_wait`）が、確認待ち（`waiting_user`）から承認・再開（`working`）へ戻った依頼も即座に 1 回検知して返却するように修正した。
- 同梱スキルの `lida_model_tools.py eye-audit` を更新し、開口縁基準の `recess_mm` 計測および新監査 3 項目（狭い白目球冠 `eye_narrow_sclera_coverage`・睫毛〜瞼縁密着距離 `eyelash_lid_gap`・L1 眼球画像テクスチャ欠落 `eye_missing_image_texture`）に対応した。
- Added Step 4-2 Iris shape selector and eye texture/sclera/eyelash rules, embedded resolved `skill_reference_paths` in `for_agent()`, enabled `wait` pickup on `waiting_user -> working` resume, and synced updated `eye-audit` (lid-rim `recess_mm` and 3 new checks).

## [1.4.0] - 2026-12-08

- キャラごとの進捗・チェックリスト・依頼履歴・参照画像を、作業フォルダ内の `<作業フォルダ>/.chara_studio/` に紐づけて保存するように変更した（ソフト共通設定 `settings.json`・`secrets.json` 等のみ `data/` に保持）。別キャラの新しい作業フォルダへ切り替えると自動で Step 1（0%）から開始できる。
- 旧バージョン（v1.0〜v1.3）の既定 `data/workspace` 利用者向けに、初回起動時の非破壊自動マイグレーション（元ファイル保持＋`.migrated_v14` マーカー）を追加した。
- モデルや共通設定を消さずに現在の作業フォルダの進捗・依頼履歴だけを Step 1（0%）へ戻せる「🔄 進捗リセット」ボタンおよび `POST /api/project/reset` を追加した。
- 再開合言葉のコピー時（依頼カード・サイドバー）に該当の依頼 ID を自動で付与するようにした。
- Bound per-character progress, requests, and references to `<workspace>/.chara_studio/` with non-destructive migration from v1.0–v1.3, added the Reset progress button (`POST /api/project/reset`), and included the active request ID when copying the resume phrase.

## [1.3.0] - 2026-12-07

- Step 4-2 の `lida_model_tools.py eye-audit` とチェック項目（計 9 項目）を強化し、旧目メッシュの切り残し／前面遮蔽・睫毛の法線裏返り・`Mix Shader` による L4 ハイライトの GLB 黒化を自動検出できるようにした。
- Step 10 に完全保護付きパーツ・ポリゴン数最適化（`lida_model_tools.py poly-optimize`：顔・手・シェイプキー・`LW_StrandUV` 髪を完全保護したまま非保護パーツのみ非破壊減面＆未使用材質スロット整理）と専用チェック項目（計 6 項目）を追加した。
- 出力先プラットフォームと品質目標の不一致警告、および 3D ビューワー上のポリゴン・材質予算超過警告表示を追加した。
- Hardened Step 4-2 `eye-audit` (old eye leftovers/occlusion, inverted eyelash normals, `Mix Shader` GLB blackening), added Step 10 protected `poly-optimize` workflow, and added platform/budget mismatch and 3D viewer budget warnings.

## [1.2.0] - 2026-12-07

- Step 4-1 に `lida_model_tools.py neck-audit`（孤立浮遊片・首帯開境界・襟ギザギザ自動検出）と裸首／着衣 2モード近接 4視点アップの 3層監査を追加し、同梱スキルを同期した。
- Step 4-2 で 4層立体眼球モデリングと睫毛の顔からの分離・対称立体リボン再構築を条件なしの必須工程へ統一し、`lida_model_tools.py eye-audit`（過陥没・法線反転・睫毛溶け・L4ハイライト黒化防止）を組み込んだ。
- Step 4-2 の任意トグル表記を「100%クワッド化＋UV再展開・ベイク（Lida Retopo & Bake・任意）」へ改善し、OFF 時でも用途が一目でわかる説明を追加した。
- Step 3 で上部の画像生成モデルプルダウンが無効化・非表示になる不具合を修正し、詳細パネル側と双方向同期するようにした。
- Added Step 4-1 `neck-audit` 3-layer gate and Step 4-2 mandatory 4-layer eye + independent eyelash ribbon rebuild with `eye-audit`, clarified the optional 100% Quad Retopo & Clean UV Bake toggle, and fixed Step 3 image model selection.

## [1.1.0] - 2026-12-07

- 品質目標（軽量優先・実用標準・高品質）で、予算と工程ごとの作業が変わるようにした。工程の欄に予算とその工程の品質ルールを出し、依頼に【品質プロファイル】と `quality_profile` を付け、ブリッジがエージェントへ `quality_rule` を渡す。予算は VRChat のアバターの性能ランク（軽量＝Quest の Medium、標準＝PC の Good）を基準にし、Step 10 では `lida_vrm_check.py` で数えて報告させる。
- 軽量優先と ARKit 52種・フェイシャルリグを一緒に選ぶと注意を出す。
- 版の番号を付けた（`VERSION`、見出しの版表示、`/api/ping`・`/api/state` の `version`、MCP の serverInfo）。動いているブリッジの版が画面と違うときは、版の表示に ⚠ を出す。
- Quality goals (lightweight / standard / high) now change the budgets and per-step work, shown in the step card, written into requests, and passed to the agent as `quality_rule`.
- Added version numbers, shown in the header; a ⚠ appears when the running bridge is another version.

## [1.0.0] - 2026-12-07

最初の公開版。/ First public release.

- 10 工程の制作の流れ（Step 4・8 の小工程）、品質の確認の決まり、モーションのビューワー、ローカルの MCP ブリッジ。
- Skills・参照モデル（ファイター・エリース）・Kanzashi・モーション 28 本を同梱し、このリポジトリだけで動く。
- 英語の画面（`?lang=en` か 🌐 ボタン）。
- Step 4-2 の Lida Retopo & Bake（任意、既定は OFF）。
- 作業フォルダごとに画面の保存を分けた（`workspaceId`）。
