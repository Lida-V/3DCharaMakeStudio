# 3Dキャラメイクスタジオ（3D Chara Make Studio）

`3DCharaMakeSkills-Lida` の制作ワークフローと **Tripo InfHeartOS（画像生成基本） / TripoMCP（3D 生成基本） / Blender** 連携を、キャラデザイン決めから最終検品までの全 10 工程でガイドする 3D キャラクター制作支援アプリです。

## できること

- **HTML ファイル 1 つで動作**：`3DCharaMakeStudio.html` をダブルクリックするだけで開けます（デザイン整理・計画づくり・チェックリスト・依頼文生成はインストール不要）。
- **全 10 工程のステップガイド**：キャラデザイン決め → 制作計画 → 三面図・表情シート → 粗 3D 生成（`4-1`〜`4-3`） → オートリグ・骨格 → 手指リグ・握り補正 → 飾り・衣装・貫通補正 → 表情・口・睫毛仕上げ（`8-1` 基本表情完全クリア → `8-2` ARKit 52 種 / フェイシャルリグ段階拡張） → UV・材質仕上げ → 合流・出力・最終検品まで、検品単位ごとに独立して進められます。
- **動きプリセット自動連動＆ Step 8 表情レベル（2 段階ゲート）・Step 10 出力先選択**：入口では「動きのレベル（配信・アバター標準／全身アクション・ダンス／軽い動き・立ち絵／静止画・展示用）」を選ぶだけで、各工程の計画・8項目診断・リグ/貫通の深さが自動調整されます。Step 8（表情・口・睫毛仕上げ）は **`8-1`（基本表情完全クリア）→ `8-2`（ARKit 52 種 / フェイシャルリグ段階拡張、標準表情・通常顔のみ時はスキップ）** の 2 段階構成で、表情レベル（既定：標準表情／VRM パーフェクトシンク対応 ARKit 52 種／フェイシャルリグ＋フル表情／通常顔のみ）を選べます。出力先（VRM 1.0 / Unity / Unreal Engine / Blender のみ）は Step 10（合流・出力・最終検品）で複数選択して書き出せます。
- **画像＝Tripo InfHeartOS 基本／3D＝TripoMCP 基本の役割分担**：
  - **画像生成（Step 1 / Step 3）**：Step 1（キャラデザイン決め）は通常 **`Midjourney（Tripo InfHeartOS）`** が既定で、コンセプトイラスト（デザイン案）の作成・採用を行います。Step 3（三面図・パーツ準備）は通常 **`GPT-Image 2.6（APIキー）`** が既定（`Codex（画像生成）`・`GPT-Image 2.6（Tripo InfHeartOS）`・`NanoBanana Pro（Tripo InfHeartOS）`・`GPT-Image 2.5（Tripo InfHeartOS）`・`外部 MCP サービス（Higgsfield 等）` へも切替可能）です。なお、**接続エージェントが Codex の場合（Codex 環境からの接続、または `report_connection_status` で `agent_name: "Codex"` 報告時）は、Step 1 / Step 3 ともに自動で `Codex（画像生成）` が優先設定**されます（手動で他モデルへ切替可）。Step 3 では**最初に採用コンセプトから正式な「キャラクターデザインシート」（無地背景・フラット光・正面／背面／側面・衣装構造・小物分解・配色、`01_design/` 保存）を作成し、監査合格なら確認待ちで止めずそのまま自動進行**します。正本 `part-generation.md` に従い、基本フローは **①全身（Tポーズ正面＋三面図）→ 3D 生成、②髪ありの頭（短い首まで・肩／衣装なし）→ 3D 生成（頭皮補完）して頭を差し替え（`head-neck-join.md`）、③小物は 1 点ずつ単体画像から生成** とし（**Tripo パーツ分解は不要な切断面・曲げ空洞を避けるため既定 OFF の任意設定**。「衣装付きの体」「髪なしの頭」「素体」「飾りのシート」も必要時のみ任意追加。無地の明るい背景色 `#E8EAEE` 指定、基準未達画像は 3D 化前に 1 対象あたり最大 2 回まで自動再生成、未達 2 回超・上限超過時のみ確認待ちで相談）、**完了・監査合格した画像から順次・並行で分割／3D 投入を進めながら、完成物をその都度アプリへ返却する一括パイプライン**にも対応しています。
  - **3D 生成・オートリグ・2 段階再テクスチャ（Step 3〜5 / 9）**：基本 **TripoMCP**（詳細設定で `Tripo InfHeartOS` へも切替可）。新規 3D 生成時はいずれのバックエンドでも **Smartmesh P2.0（Tポーズ）→ スマートUV → 2K テクスチャ** を標準パイプラインとして実行します。Step 4 では首の傾き・うなじ・後頭部 S 字ライン補正（`head-neck-join.md`）・顎の長さ・輪郭比率（`lida_face_ratio.py`・`adjustment-methods.md` エリース方式）検品と必要時の非破壊形状補正、任意で**指定箇所の服モデリング＆肌沿わせ**（`part-generation.md` / 図解 `cloth-skin-modeling`）や別配布アドオン **[Kanzashi](https://github.com/Lida-V/Kanzashi)**（Lida 作・任意・非同梱）による毛束分け・曲げ・毛束 UV（`hair-workflow.md`、毛束 UV 付き髪は再テクスチャ時 Smart UV 不使用）を実施し、続けて**リグ前のベース再テクスチャ（髪・顔・目・上半身・下半身／必要時は腕・服・足・靴に分割可）**を行います。その後、オートリグ受領（`lida_rig_return.py`）・ポーズ伸び検査（`lida_pose_stretch.py`）・Step 6 の手指リグ（任意で**爪モデリング・ネイルデザイン**選択可）・揺れ物構築（`lida_spring_build.py`）を経て、Step 9 で**変更部位のみ必要に応じて部分再貼り替え（腕・服・足・靴に分割可）＋最終材質・質感仕上げ**（`tripo-retexture.md` / `lida_retexture_kit.py` / `texture-touchup.md`）まで最新正本 Skills の補助ツール群と連携します。
  - **クレジット上限の分離管理＆TripoMCP 見込み不足警告**：クレジット上限は **Tripo InfHeartOS 側** と **TripoMCP 側** で混同せず分けて設定できます。TripoMCP の新規 3D 生成見込みは **1 パーツ約 130 cr（Smartmesh 100 cr ＋ UV 20 cr ＋ テクスチャ 2K 10 cr）** を目安に自動算出し、TripoMCP 上限や残高が不足する恐れがある場合は画面上に警告を表示します。
- **8項目必須診断ボード＆チェックリスト自動更新**：`mesh`（メッシュ補正・補完）・`chin`（顎の長さ・輪郭検品）・`penetration`（貫通補正）・`material`（マテリアル補正）・`bone`（ボーン軸・接地・モーション品質監査）・`hand`（手指の動き補正）・`eye`（眼球モデリング・調整）・`expression`（表情・口・歯・滲み監査［5本柱］）の 8 項目を「未確認／必要／不要／保留／済」で管理できます。エージェントが工程完了・診断を行うと、チェックリストと 8 項目必須診断ボードがアプリへリアルタイム自動反映されます。
- **指示の事前診断＆意図確認（全工程共通）**：メモ欄などの追加指示もそのまま実行せず、`3DCharaMakeSkills-Lida` の技術観点から方向性・後工程への影響を診断し、具体的な実行計画やより良い代替案を精査したうえで「確認待ち」で意図を確認してから着手します。
- **参照素材自動登録・モデルフォルダ登録**：原画・三面図・表情シート・問題箇所画像に役割と部位タグを付けて登録し、依頼と一緒にエージェントへ渡せます。Step 4 以降へ進む（または Step 1〜3 完了／「🔄 自動登録」押下）と、ワークスペースの `01_design/` 等にあるデザインシート・三面図・頭部/小物画像を重複なしで自動登録するため、追加したい参考画像だけをドロップすれば進められます。
- **「🧊 3Dビュー（現在時点）」タブ**：上部のタブから制作ワークフローと「🧊 3Dビュー（現在時点）」を切り替えられます。ワークスペース（`02_model_final` / `05_tripo` 等）および直近の依頼成果物から `.glb` / `.vrm` モデルを自動一覧表示し、最新モデルや過去モデルをクリックして回転・シェーダー確認・ワイヤーフレーム表示が行えます。Step 10 の最終検品でも、この実ブラウザ WebGL ビューワー上で視線追従（`👁 視線をカメラへ`）・表情・透過描画を確認します。
  - **既定サンプルモデル（ファイター参照 VRM）**：`data/workspace/02_model_final/Fighter-Reference-r1.vrm` に `3DCharaMakeSkills-Lida` 同梱のファイター参照モデル（VRM 1.0）を既定サンプルとして配置でき、起動後すぐに 3D ビュー・シェーダー・モーション確認を試せます（`data/` は git 管理対象外。モデル本体の再配布・改変販売は禁止、利用条件は [model-reference/fighter/MODEL-TERMS.md](https://github.com/Lida-V/3DCharaMakeSkills-Lida/blob/main/model-reference/fighter/MODEL-TERMS.md) を参照）。
  - **モーション・ポーズの試し再生**：全身リグのあるモデルでは、モーションをカードから選んで再生できます（歩き・立ち・しぐさ・舞・剣舞・格闘と、決めポーズ 5 種：肩ごしに振り返る／しゃがんで両手を頬に／ピース／歩きかけて振り向く／猫の手にゃんにゃん）。足は接地中に床へ固定し、体格の違うモデルでも足が滑らないよう脚を解き直します。歩きなどは進みながらつながってくり返します。
  - **剣のモーション**：剣舞の「構え・正面斬り・袈裟斬り 二連・横薙ぎ・突き」は、右手に剣を持って再生します（両手持ちのあいだは左手も柄に添えます）。ビュー右上の「⚔ 剣」で、ほかのモーションやポーズでも剣を持たせたり外したりできます。剣の形はモーション集の `PROP_sword.json`（`bridge/sword_motions.py prop <剣の GLB> <出力>` で作成）で、本リポジトリには含みません。
  - **カメラ目線**：「🧭 首をカメラへ」「👁 視線をカメラへ」で、首・頭と目（目のボーンがあるモデル）をカメラへ向けられます。モーションの再生中も使えます。
  - **モーションの置き場**：モーション集（`motion_library_dir`、既定は隣接の `モーションデータ/studio_motions`）の JSON を読みます。作り直しは `bridge/convert_motions.py`（元データ → 清書 → JSON）、決めポーズは `bridge/pose_motions.py` に定義があります。モーション集は本リポジトリに含みません。
- **標準 6 フォルダ整備＆安全な不要データ整理**：右欄の「📁 フォルダ整備」ボタン（`POST /api/init_folders`）で `01_design`（原画・`parts_threeview`・表情） / `02_model_final` / `03_blender` / `04_renders` / `05_tripo`（`retex_send`・`retex_returned`・`rig_send`・`rig_returned` 等の往復ペア） / `99_work`（`iterations`・`temp` 等）の標準 6 フォルダを既存ファイルを壊さず一括作成できます。「🧹 不要データ整理」ボタン（`type: "cleanup"`）では、`lida_reference_check.py` で参照中ファイルを保護した上で `99_work/temp` や `99_work/iterations` 等の整理候補と削減見込み容量を提示し、利用者の承認を得るまで無断削除を行わない安全手順で整理できます。
- **エージェント連携・自動接続確認＆3D プレビュー（任意）**：ローカルブリッジ／MCP（`3d-chara-make-studio`）経由で、起動時に「エージェント」「TripoMCP (3D)」「Tripo InfHeartOS (画像)」の 3 行接続ステータスを自動確認・ランプ表示（Tripo InfHeartOS 未起動時はワンクリック起動＆再確認ボタン付き）します。ボタンから直接依頼を送り、進捗や検品画像・動画、さらに `.glb` / `.vrm` モデルをアプリ内の 3D プレビューアーで確認できます。クレジット確認やデザイン採否など利用者の確認が必要なときは「確認待ち（`waiting_user`）」のゴールド発光とクリスタル通知音（ON/OFF 切替可）でお知らせします。作業状態はサーバー側（`GET/POST /api/project`）へ自動永続化されるため、ブラウザをリロードしても消えません。
- **`3DCharaMakeSkills-Lida` の自動検出**：隣接フォルダまたは設定済みのスキル一式（`SKILL.md`、補助スクリプト群、参照モデル r35 の有無）を自動で検出します。

## 必要なもの

| 用途 | 必要なもの |
|---|---|
| 計画づくり・チェックリスト・依頼文コピー | 新しめの Web ブラウザ |
| エージェント連携（ブリッジ／MCP） | Python 3.9 以降（標準ライブラリのみ）と Claude Code・Codex などのエージェント |
| 画像・3D 生成・Blender 修正 | [Blender](https://www.blender.org/)、TripoMCP（3D 基本）、[Tripo InfHeartOS](https://infheart.tripo3d.ai/en/index.html) アドオン（画像基本）、Tripo アカウントとクレジット |

## はじめかた

### 方法 1：HTML をそのまま開く（準備不要）

1. `3DCharaMakeStudio.html` をダブルクリックしてブラウザで開きます。
2. キャラ名・動きのレベル・品質・参照素材を入力し、上部の Step 1〜10 を進めます（表情レベルの選択は Step 8、出力先の選択は Step 10 で行います）。
3. 「📋 依頼文をコピー（手動貼付用）」を押して、お使いのエージェントへ貼り付けます。

### 方法 2：ローカルブリッジでエージェントと直接つなぐ

1. `start-bridge.cmd` を開きます（またはコマンドで `python bridge/chara_bridge.py serve --open` を実行）。
   ブラウザで `http://127.0.0.1:8766/` が開きます。
2. MCP サーバー `3d-chara-make-studio` を 1 回だけ登録します。

   **Claude Code の登録例：**
   ```sh
   claude mcp add 3d-chara-make-studio -- python "<このフォルダ>/bridge/chara_bridge.py" mcp
   ```

   **JSON 設定（MCP クライアント共通）の例：**
   ```json
   {
     "mcpServers": {
       "3d-chara-make-studio": {
         "command": "python",
         "args": ["<このフォルダ>/bridge/chara_bridge.py", "mcp"]
       }
     }
   }
   ```

3. エージェントに「**3Dキャラメイクスタジオを待ち受けて**」と 1 回伝えます。以後はアプリの「🚀 この工程をエージェントへ依頼する」ボタンを押すだけで進みます。

MCP に対応していないエージェントでも、`python bridge/chara_bridge.py wait` や `python bridge/chara_bridge.py tool <ツール名> <JSON | @file>` で同じ機能を使えます。詳しい運用と Step 1〜10 の進め方は [エージェント手順書](docs/AGENT_GUIDE.ja.md) を参照してください。

## 3DCharaMakeSkills-Lida との連携

ブリッジは起動時に、以下の順で `3DCharaMakeSkills-Lida` のスキル本体（`SKILL.md`）を自動検出します（読み取りのみ）。

1. `data/settings.json` の `"skills_dir"` に指定されたフォルダ
2. 隣接フォルダ：`../3DCharaMakeSkills-Lida/skills/lida-avatar-workflow`
3. アプリ配下：`./skills/lida-avatar-workflow`

別の場所にスキルを配置している場合や、Blender・作業ワークスペースの場所を明示指定したい場合は、`data/settings.json` を作成してパスを指定してください。

```json
{
  "skills_dir": "<3DCharaMakeSkills-Lida のフォルダ>/skills/lida-avatar-workflow",
  "blender": "<Blender のインストールフォルダ>/blender.exe",
  "workspace_dir": "<キャラクター制作データの保存先フォルダ>"
}
```

## プライバシーと安全

- ブリッジの待ち受けは `127.0.0.1:8766`（この PC 内のみ）です。プロジェクト自動保存・接続状態・依頼履歴・検品画像・設定は `data/` に保存されます（git 管理対象外）。起動時の MCP 設定検出は `tripo` サーバー名の有無のみを確認し、トークンや秘密情報は読み取り・返却しません。
- 外部 API キー（GPT-Image 2.6 用など）はブラウザの `localStorage`・依頼文・`request.json` には一切保存せず、ローカル専用の `data/secrets.json`（git 管理対象外）にのみ保存します。画面や `/api/state` にはマスク表示（末尾 4 文字のみ）だけが返ります。
- フォルダ登録時は対応拡張子のファイル数のみを走査します。依頼にはエージェントが参照できるようそのパスが含まれます。
- HTML 直開き（`file://`）とブリッジ起動（`http://127.0.0.1:8766/`）ではブラウザの自動保存領域が別になります。両方を行き来する場合はヘッダーの「💾 保存」「📂 開く」で JSON を引き継いでください。
- クレジット上限はエージェントが参照して停止判断するためのガイド値です。実際の残高は Tripo 側でもあわせて確認してください。

## 紹介リンク・Tripo 導入

アプリ内の Tripo 登録および API クレジット追加のリンクは**紹介（アフィリエイト）リンク**です。これらのリンクから登録・購入すると、作者に特典が入ることがあります。特典の内容は変更される場合があるため、最新の条件は Tripo の公式ページで確認してください。

- [Tripo に登録（500 クレジット）](https://tripo.pxf.io/c/7830352/3975844/55781?p.invite_code=VQRZ86)
- [Tripo API クレジット](https://developers.tripo3d.ai/?invite=U2UHUNVKWZ)
- [Tripo InfHeartOS 公式導入ページ](https://infheart.tripo3d.ai/en/index.html)（Blender アドオン公式ページ）

## 出典・ライセンス

本アプリの制作手順・工程ガイド・8項目必須診断・AI への指示設計は、Lida の「**3DCharaMakeSkills-Lida**」を参照・組込みしています。

- **名称**：3DCharaMakeSkills-Lida
- **著作者**：Lida
- **配布元**：<https://github.com/Lida-V/3DCharaMakeSkills-Lida>
- **利用・組込み内容**：7 工程ワークフロー（`SKILL.md` / `references/process-index.md`）、制作計画と 5 項目必須診断（`references/production-plan.md`）、TripoMCP 新規 3D 生成条件（Smartmesh P2.0 かつ Tポーズ）とオートリグ手順、機械検査と目視・動作確認の分離、制作補助スクリプト群の案内導線を UI・ブリッジ・手順書へ組込み

また、内蔵 WebGL2 3D ビューアーの「AngelToon」表示および輪郭線・2段影のリアルタイム調整計算は、Lida の「**LidaAngelToon**」をもとに移植しています。

- **名称**：LidaAngelToon（`core/LidaAngelToonCore.hlsl` / `presets.py`）
- **著作者**：Lida
- **配布元**：<https://github.com/Lida-V/LidaAngelToon>（`LicenseRef-Lida-Attribution-1.1`）

詳細な出典情報、補助スクリプト（GPL-3.0-or-later）および参照モデル（既定サンプルのファイター参照 VRM `Fighter-Reference-r1.vrm` を含む）の利用条件については [NOTICE.md](NOTICE.md) および [model-reference/fighter/MODEL-TERMS.md](https://github.com/Lida-V/3DCharaMakeSkills-Lida/blob/main/model-reference/fighter/MODEL-TERMS.md) を参照してください。
