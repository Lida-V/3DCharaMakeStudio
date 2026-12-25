# Lida3DCharaMakeStudio v2.7.1.0（3Dキャラメイクスタジオ）

[ブラウザ経由の依頼連携と作業先の確認（WebMCP）](docs/WEBMCP.md)

日本語 · [English](README.en.md) · [main をダウンロード（ZIP）](https://github.com/Lida-V/3DCharaMakeStudio/archive/refs/heads/main.zip) · [バージョン](VERSION) · [変更履歴](CHANGELOG.md)

![3DCharaMakeStudio v2 ー 3Dキャラ制作を10工程でガイド](docs/ogp.png)

イラストやメモを出発点に、デザイン、3D化、リグ、表情、書き出しまでを **10工程** で進めるブラウザアプリです。工程ごとの依頼文を Claude Code や Codex に渡し、返ってきたモデルをその場で動かして確認できます。

**まず試すには**、ZIP を展開して `3DCharaMakeStudio.html` を開きます。Python が入っていれば、Windows は `start-bridge.cmd`、macOS は `start-bridge.command` から起動すると、初回の空の標準ワークスペースで同梱のファイターを試せます。[接続手順を見る](#はじめかた)

Step 4-2 で下着の作成をオンにすると、[形状と画角の参考図2枚](skills/lida-avatar-workflow/assets/underwear/) が依頼に入ります。エージェントには両方を画像生成に添付し、左から正面・斜め前（3/4）・背面を描くよう指示します。「下のみ」は着用範囲です。型や装飾は「脚ぐりがカーブしたショーツ、衣装と同じ花刺繍」のようにメモで指定できます。

## v2 の主な変更

- **同じポーズを2方向から比較**　3Dビューでモデルを開き、「統合検査 · C++」→「現在の3Dモデル」→「2画面」を選びます。正面と横から、瞬きの隙間や衣装の重なりを見比べられます。
- **表情を3段階で確認**　目と瞬き、口と顎を個別に調整してから、笑顔や発話で組み合わせます。パーフェクトシンクでは ARKit 52 項目の不足や、動かないキーも確認できます。
- **工程ごとに資料を選択**　自動で見つかった画像・動画は候補に入ります。子工程と用途ごとに、今回の依頼で使う資料を選べます。

## 使い方動画（約 1 分・旧版の画面）

<a href="docs/howto.mp4"><img src="docs/howto_thumb.jpg" alt="使い方動画を見る" width="560"></a>

起動、10 の工程とエージェントへの依頼、Kanzashi での髪の補正、立体の眼球、爪のモデリング、フェイシャルリグ、3D ビュー、書き出しまでを 1 分で紹介しています（[docs/howto.mp4](docs/howto.mp4)）。

## できること

- **日本語と英語**：画面は右上の 🌐 ボタンで日本語と英語を切り替えられます（`?lang=en` でも開けます。ブラウザが日本語以外なら最初から英語）。英語の画面から送った依頼では、エージェントが英語で返します（工程のルールは日本語のまま届きます）。
- **これ 1 つで全部そろう**：[3DCharaMakeSkills-Lida](https://github.com/Lida-V/3DCharaMakeSkills-Lida) 1.16.0 をベースに顔と水晶体の調整を追加したスキル本体、参照モデル 2 体（ファイター VRM 1.0、フェイシャルリグ付きのエリース Blend）、髪の毛束分けアドオン Kanzashi 0.5.0、試し再生用のモーション 28 本と剣を同梱しています。ダウンロードしてすぐ、エージェント連携と 3D ビューまで使えます。
- **HTML ファイル 1 つで動く**：`3DCharaMakeStudio.html` をダブルクリックするだけで開けます。計画づくり・チェックリスト・依頼文の作成はインストール不要です。
- **10 工程のステップガイド**：工程ごとに、やること・確認チェック・依頼文がそろっています。検品単位ごとに独立して進められます。
- **エージェントへボタンで依頼**：ローカルブリッジ／MCP でつなぐと、「この工程をエージェントへ依頼する」ボタンから直接依頼でき、進み具合・検品画像・モデルがアプリに返ってきます。
- **動き・品質を選ぶだけで自動設定**：入口で「動きのレベル」と「品質」を選ぶと、各工程の計画・診断・リグや貫通補正の深さが自動で調整されます。
- **3D ビュー**：作ったモデル（`.glb` / `.vrm`）をその場で回して、トゥーン表示・表情・手の形・モーションまで確認できます。
- **8 項目の必須診断ボード**：メッシュ・顎・貫通・材質・ボーン・手指・眼球・表情を「未確認／必要／不要／保留／済」で管理し、エージェントの報告で自動更新されます。
- **生成と承認**　指定した上限や残高を超える処理は止めて報告します。表情の参考動画を外部で生成する場合や、不要データを削除する場合は事前に承認を求めます。

## はじめかた

### 方法 1：HTML をそのまま開く（準備不要）

1. `3DCharaMakeStudio.html` をダブルクリックしてブラウザで開きます。
2. 上の欄でキャラ名・動きのレベル・品質を選び、Step 1〜10 を順に進めます。
3. 「📋 依頼文をコピー（手動貼付用）」を押して、お使いのエージェントへ貼り付けます。

### 方法 2：ローカルブリッジでエージェントと直接つなぐ（おすすめ）

1. 書き込みできるフォルダに ZIP を展開し、Python 3.9 以降を用意します。起動するとブラウザで `http://127.0.0.1:8766/` が開きます。使用中はターミナルを開いたままにし、終了時に Ctrl+C を押します。
   - **Windows** では `start-bridge.cmd` を開くか、`python bridge/chara_bridge.py serve --open` を実行します。
   - **macOS** ではターミナルで `python3 --version` を確認し、`start-bridge.command` を開きます。ダブルクリックで開けない場合は、展開先でターミナルを開いて `sh ./start-bridge.command` または `python3 bridge/chara_bridge.py serve --open` を実行します。
   - [macOSローカル起動ランチャーの作成](MACOS-LOCAL-LAUNCH.md)
   - macOS では、以下の MCP 設定とコマンド例の `python` を `python3` に置き換えます。GUI アプリから見つからないときは `command -v python3` で表示されたフルパスを指定してください。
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

MCP に対応していないエージェントでも、`python bridge/chara_bridge.py wait` や `python bridge/chara_bridge.py tool <ツール名> <JSON | @file>` で同じ機能を使えます。運用の詳細は [エージェント手順書](docs/AGENT_GUIDE.ja.md) を参照してください。

## 必要なもの

| 用途 | 必要なもの |
|---|---|
| 計画づくり・チェックリスト・依頼文コピー | 新しめの Web ブラウザ |
| エージェント連携（ブリッジ／MCP） | Python 3.9 以降（標準ライブラリのみ）と、Claude Code・Codex などのエージェント |
| 3D ビューと統合検査 | WebGL 2 と WebAssembly に対応したブラウザ。検査ツールは HTML に組み込み済み |
| 画像・3D 生成・Blender での修正 | [Blender](https://www.blender.org/)、選んだ生成サービスの接続設定と利用枠。既定は Step 1 が [Tripo InfHeartOS](https://infheart.tripo3d.ai/en/index.html)、Step 3 以降の画像が Gemini API、3D が TripoMCP |
| 目の回転動画の検査（8-1A・8-1C） | FFmpeg に含まれる `ffprobe` をブリッジの PATH に追加 |
| 髪の毛束分け（任意） | [Kanzashi](https://github.com/Lida-V/Kanzashi) 0.5.0 を [addons/kanzashi/](addons/kanzashi/README.md) に同梱（Blender に入れるだけ） |
| 100%クワッド化＋UV再展開・ベイク（Lida Retopo & Bake・任意／既定 OFF） | [Lida Retopo & Bake](https://github.com/Lida-V/lida-retopo-bake-Skills)（三角面を 100% クワッド化＋目／口／関節ループ生成＋砂粒 UV 整理＆Cycles ベイク。コード本体は非同梱で Step 4-2 で ON にしたときだけ外部リポジトリを読み込み） |

## 制作の 10 工程

| Step | 工程 | 主な内容 |
|---|---|---|
| 1 | キャラデザイン決め | メモか手元のイラストからデザイン案を作り、採用案を決める（既定：Midjourney／Tripo InfHeartOS） |
| 2 | 制作計画・品質目標 | 用途・動き・品質、表情スタイル、口周りの頂点補正の有無を決める |
| 3 | 三面図・分割 → 粗 3D 一括 | デザインシート・三面図を作り、全身・髪ありの頭・小物を 3D 生成する |
| 4-1 | 組み立て・粗 3D 検品 | パーツを組み、受け取った 3D を検品する（`neck-audit` による浮遊切りカス・露出開境界・襟ギザギザ自動検出＋裸首／着衣 2 モード近接 4 視点監査を含む） |
| 4-2 | 形状補正・眼球／服モデリング・毛束 | 顎・輪郭の補正、**4 層立体眼球の必須モデリング（虹彩の形選択・原画抽出瞳・広い白目と色が連続する内壁）＋旧目完全除去・瞼縁スプライン密着の独立立体リボン睫毛（外向き法線）・`Principled BSDF` 発光透過ハイライト（GLB黒化防止）＋`eye-audit`**、任意で服の肌沿わせ、**Kanzashi で髪を毛束ごとに分けて曲げる**、任意で **100%クワッド化＋UV再展開・ベイク（Lida Retopo & Bake・既定 OFF）**  · [口周りの頂点補正（新規作成時は初期オン）](skills/lida-avatar-workflow/references/mouth-topology.md) |
| 4-3 | ベース再テクスチャ（リグ前） | 髪・顔・上半身・下半身などを再テクスチャする |
| 4-4 | [専用トゥーンと法線編集](skills/lida-avatar-workflow/references/model-toon.md) | 原画から部位別のシェーダーを作り、通常顔の基準画像を残す |
| 5 | オートリグ・骨格・ウェイト | Tripo のオートリグを受け取り、関節とウェイトを整える ・[開脚・手足の回転・ウェイトのずれと戻りを9動作で検査](skills/lida-avatar-workflow/references/rig-motion.md) |
| 6 | 手指リグ・握り補正 | パーからグーまで自然に握れるよう整える。任意で**爪のモデリング・ネイルデザイン** |
| 7 | 飾り・衣装・貫通補正 | 揺れ物・飾り・衣装の貫通を直す |
| 8-1A | 目と瞬き | 目頭の段差、閉眼時の隙間、まつ毛の動きを複数の角度から確認する |
| 8-1B | 口と顎 | 口を開閉し、上歯が動かず下歯が顎についてくるか、唇の形が保たれるかを確認する |
| 8-1C | 統合表情 | 母音と瞬き、目を閉じた笑顔などを組み合わせて動画で見直す |
| 8-2 | 表情の拡張（任意） | **パーフェクトシンク（ARKit 52 種）**や**フェイシャルリグ＋フル表情**へ広げる |
| 9 | シェーダー・質感最終調整 | 表情検品を基に4-4の設定を調整し、必要な部位だけ再テクスチャする |
| 10 | 合流・出力・最終検品 | **VRM 1.0 / Unity / Unreal Engine / Blender** を選んで書き出し、必要に応じて**完全保護付きパーツ・ポリゴン数最適化（`poly-optimize`：VRChat 等の予算対応・超過警告）**と最終確認を行う |

Step 8 の「作業の範囲」で「部分修正」を選ぶと、メモに書いた所だけを直します。工程のチェックは変わりません。どちらの範囲でも、動きと表情が全角度で95%以上の評価になるまで完了しません。ほかの部位は、見える破綻がなければ合格です。

**カメラ連動補正**　8-1Bで補正を切って咀嚼時の頬を確認。8-1Cで「比較してから決める」（初期値）、「検証後に採用」、「基本形を維持」を選びます。対応モデルでは「顔の角度チェック」で目元と顔全体の追加補正を個別に比較できます。強度の変更はプレビュー専用です。[設定と検査記録](skills/lida-avatar-workflow/references/camera-review.md)

**方向性ごとの推奨設定**　Step 1から「モデルの方向性」を選べます。推奨エージェントは Astra6.3 High です。方向性の選択だけで外部への送信や生成は始まりません。

- セルアニメ調・アニメ3D調・ドール調・セミリアル調では、クレイ三面図、眼球の凸構造、表情の多角度資料、法線・デプス画像を推奨します。虹彩は順に平ら・平ら・くぼみ型・ふくらみです。眼球と虹彩は別に指定できます。
- 「原画から自動判断」で高品質を選ぶと表情資料も有効になります。通常顔のみでは表情資料、軽量優先では法線・デプスを自動選択しません。「現在の形状を維持」では凸構造の新規作成を止めます。
- 手動で変更した項目だけを保存します。「方向性の推奨に戻す」でこの範囲の手動固定を解除できます。旧版の保存データは以前の初期値と異なる項目を手動指定として引き継ぎます。
- Step 8 の法線・デプス画像は対応サービスで追加生成する場合に費用がかかります。非対応の画像モデルでは既存形状をBlenderで描画するよう依頼します。いずれも視覚確認用です。

Step 1〜2では表情の動きや唇の見え方を目安に方向性を選びます。後から変える場合は方向性の「変更」を開きます。青は選択欄、黄は費用・形状などの確認欄です。口周りの頂点補正は初期設定でONです。Step 2と4-2のどちらでもオフにできます。唇や口角の変形に問題がある場合だけリグ前の複製で調整します。Step 8の片目閉じは笑い目（にっこり弧）が初期値です。通常の瞬きと保存済みの指定は維持されます。

**表情変化の参考動画（任意）**　Step 8-1A の「表情資料」で「表情変化の参考動画を作る」をオンにし、**動画用MCPサービス名**を入力します。新規設定の例は Higgsfield、HappyWan、30秒、480p です。サービス名とモデルごとの長さ・解像度を保存します。高品質でも初期値はオフです。8-1B以降は既存動画を再利用します。旧設定の生成スイッチは引き継ぎません。

**実モデルの検査**　8-1Aと統合後の8-1Cでは、段差確認、画角補正前後、髪あり・なし、上下瞼と内壁の色分けの回転動画をローカルで描画します。閉眼時の漏れや線の乱れを確認し、全コマの交差、睫毛、光点と白目の検査記録を添えます。

静止画は画像生成モデルの「変更」から「外部MCPサービス（Higgsfield等）」を選び、**画像用MCPサービス名**を入力します。動画とは別に指定できます。

| 動画モデル | 長さ | 解像度 |
| --- | --- | --- |
| HappyWan（初期設定は30秒・480p） | 2〜45秒 | 480p、720p、1080p |
| Kling 4.5 Preview | 3〜45秒 | 480p（下書き）、1080p |
| MAGI-2 | 4〜30秒 | 1080p固定 |

設定変更だけでは素材を送信しません。動画用の名前が空欄のときは、旧設定の復元時も動画生成を依頼しません。表は依頼できる設定の候補です。指定先で対応条件や見積もりを確認できなければ、担当エージェントは別のサービスや設定に切り替えずに中止します。動画はTripoと別料金で、消費クレジットが大きくなります。送信先・画像・費用の承認後に1本だけ生成します。Step 8-2では完成済みの動画を参照します。

表情レベル（標準表情／パーフェクトシンク／フェイシャルリグ＋フル表情／通常顔のみ）は Step 8 で、出力先（複数選択可）は Step 10 で選びます。どちらも動き・品質に合わせた自動設定から手で変えられます。

## 3D ビュー

上部のタブ「🧊 3Dビュー（現在時点）」で、ワークスペース（`02_model_final`・`05_tripo` など）と直近の依頼の成果物から `.glb` / `.vrm` を一覧し、クリックで開けます。

- **表示**：既定は **標準トゥーン表示・クリスタル背景**。通常・グレー・マット・法線・ワイヤーにも切り替えられ、標準トゥーンの輪郭線・2 段影・鼻影はスライダーで調整できます。
- **表情・手**：表情（笑顔・怒り・悲しみ・驚き・瞬き・あいう）と手の形（パー・グー・ピース・指さし・つまむ）を試せます。
- **カメラ目線**：「🧭 首をカメラへ」「👁 視線をカメラへ」で、首・頭と目（目のボーンがあるモデル）をカメラへ向けます。モーションの再生中も使えます。
- **モーション・ポーズ**：歩き・立ち・しぐさ・舞・跳び・剣舞・格闘と、決めポーズ 5 種（肩ごしに振り返る／しゃがんで両手を頬に／ピース／歩きかけて振り向く／猫の手にゃんにゃん）。足は接地中に床へ固定し、体格の違うモデルでも滑らないよう脚を解き直します。
- **剣**：剣舞の「構え・正面斬り・袈裟斬り 二連・横薙ぎ・突き」は剣を持って再生します（両手持ちの間は左手も柄に添えます）。右上の「⚔ 剣」で、ほかのモーションでも持たせたり外したりできます。
- **同梱のサンプル**：初めてブリッジを起動すると、同梱のファイター参照モデル（`Fighter-Reference-r1.vrm`、VRM 1.0）を作業フォルダ（`data/workspace/02_model_final/`）へ置くので、すぐに試せます。作業フォルダにモデルが 1 つでもあるときや、作業フォルダを自分で指定したときは置きません（モデル本体の再配布・改変販売は禁止。[MODEL-TERMS](skills/lida-avatar-workflow/assets/model-reference/fighter/MODEL-TERMS.md)）。
- **エージェント用の参照モデル**：ファイター（VRM）に加えて、エリースの編集用 Blend（`skills/lida-avatar-workflow/assets/model-reference/elyse/Elyse-Reference-r4.blend`、Blender 5.3、骨151本・ドライバー360本）を同梱しています。エージェントが表情、画角補正、膝の補正を観察するための物で、3D ビューには出ません（[README](skills/lida-avatar-workflow/assets/model-reference/elyse/README.md)）。

モーション 28 本と剣の形は [motions/](motions/README.md) に同梱しています（`data/settings.json` の `motion_library_dir` を書くと、そちらを優先）。**M で始まる 14 本は、取り出しに使ったツールの条件により非商用のみ**です（K・P・S の 14 本と剣は商用も可）。作り直しは `bridge/convert_motions.py`（元データ → JSON）・`bridge/pose_motions.py`（決めポーズ）・`bridge/sword_motions.py`（剣のモーションと形）です。

### 口と顎を詳しく調べる

「統合検査」の「口と顎」では、Blender から出力した専用の `.jaw` ファイルを使います。「顎骨のみ」「口形のみ」「併用」を切り替え、唇の開きや下歯の動きを Blender の値と比較できます。モデルを修正したら検査データを作り直してください。最終的な質感と動きは保存したモデルの動画で確認します。[検査データの作り方](tools/review/README.md)

## 画像・3D 生成の役割分担

<details>
<summary>工程ごとの生成モデル、設定の引き継ぎ、クレジット上限</summary>

- **画像生成モデル**　初期設定はStep 1がMidjourney（Tripo InfHeartOS）、Step 3からはNano Banana 3（Gemini API）です。接続先による自動変更はありません。モデルやパラメータを手動で変えると、以降の画像工程に外部MCP名・連携メモを含めて引き継ぎます。各工程の「変更」から元の設定に戻せます。3Dバックエンドは独立しています。
- **Step 3 の流れ**：採用したコンセプトから正式なキャラクターデザインシート（無地背景・正面／背面／側面・衣装構造・小物分解・配色）を作り、①全身（T ポーズ正面＋三面図）→ 3D、②髪ありの頭（短い首まで）→ 3D で頭を差し替え、③小物は 1 点ずつ単体画像から 3D、の順に進めます。監査に合格した画像から順に 3D へ投入し、できた物をその都度アプリへ返します。基準に届かない画像は 1 対象 2 回まで自動で作り直し、それを超えたら確認待ちにします。Tripo のパーツ分解は既定で OFF（不要な切断面を避けるため）。
- **3D（Step 3〜5・9）**：既定は TripoMCP（詳細設定で Tripo InfHeartOS へ切替可）。新規 3D は **Smartmesh P2.0（T ポーズ）→ スマート UV → 2K テクスチャ**。続けてリグ前のベース再テクスチャ、オートリグ、ポーズでの伸び検査、手指リグ、揺れ物を経て、Step 9 で変えた部位だけを部分的に再テクスチャします。
- **クレジット上限**：Tripo InfHeartOS と TripoMCP は別々に設定します。空欄は上限なしで、もう一方の上限は適用されません。0 は消費不可です。見込み額は上限ではありません。

</details>

## ワークスペースの整理

- **📁 フォルダ整備**：`01_design` / `02_model_final` / `03_blender` / `04_renders` / `05_tripo`（再テクスチャ・リグの往復）/ `99_work` の標準 6 フォルダを、既存のファイルを壊さずに作ります。
- **🧹 不要データ整理**：参照中のファイルを保護したうえで、整理の候補と減らせる容量を示します。承認を得るまで削除しません。
- **参照素材の選択**　`01_design/` などから見つかった資料は候補として表示します。依頼前に子工程と用途を確認し、使う画像や動画を選びます。
- **キャラごとの進捗分離＆進捗リセット**：進捗・チェックリスト・依頼履歴・参照画像（`project.json`, `requests/`, `library/`）は**作業フォルダ内の `<作業フォルダ>/.chara_studio/` に自動保存**され、ソフト共通設定（`settings.json`, `secrets.json` 等）のみアプリ本体の `data/` に残ります。別キャラの新しい作業フォルダへ切り替えると自動で真っさらな Step 1（0%）から始められ、旧バージョン（`v1.0〜v1.3`）の既定ワークスペースからは初回起動時に非破壊コピーで自動移行されます。画面の「**🔄 進捗リセット**」ボタン（`POST /api/project/reset`）で、3D モデル・画像・共通設定を消さずにその作業フォルダの進捗だけを Step 1 へ戻せます。

## 3DCharaMakeSkills-Lida との連携

`3DCharaMakeSkills-Lida` 1.16.0 をベースに顔と水晶体の調整を追加したスキル本体を `skills/lida-avatar-workflow/` に同梱しているので、追加の取得は要りません（同梱した版は `skills/SKILLS_VERSION`）。ブリッジは起動時に、次の順でスキル本体（`SKILL.md`）を探します（読み取りのみ）。新しい版の Skills を使いたいときは、1 の設定で場所を指定します。

1. `data/settings.json` の `"skills_dir"` に指定したフォルダ
2. 同梱：`./skills/lida-avatar-workflow`
3. 隣接フォルダ：`../3DCharaMakeSkills-Lida/skills/lida-avatar-workflow`

アプリの外にある制作フォルダから起動すると、空のフォルダでもその場所をセッションの作業フォルダにします。以前の `workspace_dir` は書き換えません。アプリ内から起動した場合は、隣に `.chara_studio`・`01_design`・`02_model_final`・`05_tripo` がある制作フォルダ、設定の `workspace_dir`、`data/workspace/` の順に選びます。`--workspace "フォルダのパス"` を指定すると最優先になります。

Skills・Blender・作業フォルダの場所を指定したいときは、`data/settings.json` を作ります。

```json
{
  "skills_dir": "<3DCharaMakeSkills-Lida のフォルダ>/skills/lida-avatar-workflow",
  "blender": "<Blender のインストールフォルダ>/blender.exe",
  "workspace_dir": "<キャラクター制作データの保存先フォルダ>",
  "retopo_bake_dir": "<任意: ローカル配置した lida-retopo-bake-Skills のフォルダ>"
}
```

macOS では `/Applications` と `~/Applications` から Blender を探します。手動で指定するときは `"blender": "/Applications/Blender.app"` またはアプリ内の実行ファイルのパスを使えます。

## プライバシーと安全

- ブリッジはこの PC 内の `127.0.0.1:8766` を優先し、別のプロジェクトが使用中なら空きポートで開きます。ソフト共通の設定・クレジット記録はアプリ本体の `data/` に、キャラごとの進捗・依頼履歴・参照画像・エージェント接続状態は `<作業フォルダ>/.chara_studio/` に保存されます（いずれも git 管理対象外）。起動時の MCP 設定の検出は `tripo` サーバー名の有無だけを見て、トークンや秘密情報は読みません。
- 外部 API キー（GPT-Image 2.6 用など）は、ブラウザの `localStorage`・依頼文・`request.json` には保存せず、ローカルの `data/secrets.json`（git 管理対象外）にだけ保存します。画面や `/api/state` には末尾 4 文字だけを表示します。
- フォルダ登録では、対応する拡張子のファイル数だけを数えます。依頼には、エージェントが参照できるようそのパスが含まれます。
- HTML の直開き（`file://`）とブリッジ起動（`http://127.0.0.1:8766/`）では、ブラウザの自動保存の領域が別です。行き来するときはヘッダーの「💾 保存」「📂 開く」で JSON を引き継いでください。
- クレジット上限は、エージェントが止める判断に使う目安です。実際の残高は Tripo 側でも確認してください。

## 紹介リンク・Tripo の導入

アプリ内の Tripo 登録と API クレジット追加のリンクは**紹介（アフィリエイト）リンク**です。ここから登録・購入すると、作者に特典が入ることがあります。特典の内容は変わる場合があるので、最新の条件は Tripo の公式ページで確認してください。

- [Tripo に登録（500 クレジット）](https://tripo.pxf.io/c/7830352/3975844/55781?p.invite_code=VQRZ86)
- [Tripo API クレジット](https://developers.tripo3d.ai/?invite=U2UHUNVKWZ)
- [Tripo InfHeartOS 公式導入ページ](https://infheart.tripo3d.ai/en/index.html)（Blender アドオン公式ページ）

## 版と変更履歴

今の版は [VERSION](VERSION) にあり、アプリの見出しの横にも出ます。変わった所は [CHANGELOG.md](CHANGELOG.md) に版ごとに書いています。リポジトリを更新したのに見出しの版に ⚠ が出るときは、前の版のブリッジが動いたままです。ブリッジの窓を閉じて、Windows は `start-bridge.cmd`、macOS は `start-bridge.command` で再起動してください。

## ライセンス

本アプリの利用条件は [LICENSE](LICENSE)（Lida3DCharaMakeStudio License 1.0、[英語の参考訳](LICENSE.en.md)）です。基本は [3DCharaMakeSkills-Lida](https://github.com/Lida-V/3DCharaMakeSkills-Lida) と同じ「Lida Attribution License 1.0」で、**アプリ等への組み込みには事前の相談が必要**です。

| 使い方 | 条件 |
|---|---|
| アプリを使ってモデル・画像・動画を作る（商用も可） | 成果物へのクレジットは不要 |
| 自分の制作のために手元で改変して使う | 相談は不要 |
| アプリ本体を改変せずに再配布する | LICENSE と NOTICE を保持。参照モデルを含む一式 ZIP の再配布は不可。別条件の同梱物は下表を参照 |
| 他のアプリ・Web サービス・ツール・プラグイン・Skills・製品へ組み込む／改変・流用したアプリを公開・配布・販売する | **事前に相談して許可を得る**（相談先：[GitHub Issues](https://github.com/Lida-V/3DCharaMakeStudio/issues)）。許可後も README 等へ名称・Lida・URL・変更点を記載 |

キャラクターデザイン・3D モデル・第三者の素材・商標などの利用許可は含みません。同梱している物のうち、次はそれぞれの条件に従います。

| 同梱物 | 条件 |
|---|---|
| `skills/lida-avatar-workflow/`（3DCharaMakeSkills-Lida 1.16.0） | Skills の [LICENSE](skills/lida-avatar-workflow/LICENSE)（Lida Attribution License 1.0）。中の補助スクリプトの一部は GPL-3.0-or-later（[NOTICE](skills/lida-avatar-workflow/NOTICE.md)） |
| ファイター参照モデル（`Fighter-Reference-r1.vrm`） | [モデル専用条件](skills/lida-avatar-workflow/assets/model-reference/fighter/MODEL-TERMS.md)。モデル本体の再配布・改変による販売は禁止 |
| エリース参照モデル（`Elyse-Reference-r4.blend`） | [モデル専用条件](skills/lida-avatar-workflow/assets/model-reference/elyse/MODEL-TERMS.md)。モデル本体の再配布・改変による販売は禁止 |
| `addons/kanzashi/`（Kanzashi 0.5.0） | **GPL-3.0**（[LICENSE](addons/kanzashi/scripts/LICENSE)）。本アプリの LICENSE は上乗せしない |
| `motions/` の M で始まる 14 本 | **非商用のみ**（[motions/README.md](motions/README.md)） |

## 出典

表紙と動画サムネイルは、エリースの制作モデル（Body61）に髪飾りとイヤリングを合わせ、表情キーで笑顔とウィンクを作って動画用のトゥーンシェーダーで描画しました。アプリには編集用の[エリース参照モデル r4](skills/lida-avatar-workflow/assets/model-reference/elyse/README.md)を同梱しています。

本アプリの制作手順・工程ガイド・必須診断・AI への指示設計は、Lida の「**3DCharaMakeSkills-Lida**」を参照・組み込みしています。

- **名称**：3DCharaMakeSkills-Lida
- **著作者**：Lida
- **配布元**：<https://github.com/Lida-V/3DCharaMakeSkills-Lida>
- **利用・組み込み内容**：ワークフロー（`SKILL.md` / `references/process-index.md`）、制作計画と必須診断（`references/production-plan.md`）、TripoMCP の新規 3D 生成条件（Smartmesh P2.0 かつ T ポーズ）とオートリグ手順、機械検査と目視・動作確認の分離、制作補助スクリプト群の案内を、UI・ブリッジ・手順書へ組み込み（本アプリでは 10 工程・8 項目診断に拡張）

**標準トゥーン**（旧 Elyse Toon）は、Lida がエリースの Step 5 で作成した Cycles シェーダーの WebGL2 移植版です。「素材別（標準）」ではメッシュや素材の名前から11種類の陰影を選び、判別できない場合は衣装用を使います。輪郭線はモデルの単位をメートルとして計算します。髪の艶を抑え、距離に応じた線幅安定を初期状態で有効にします。鼻筋の専用線はモデル側の `_FACE_INK` に従い、鼻先座標などを他の顔に転用しません。Step 4-4 は標準表示を比較基準に専用材質を作ります。Cycles の光線追跡による接触影は省略しています。旧版の出典は [LidaAngelToon / Lida](https://github.com/Lida-V/LidaAngelToon)（`LicenseRef-Lida-Attribution-1.1`）です。

詳しい出典、補助スクリプト（GPL-3.0-or-later）と参照モデル（ファイター参照 VRM `Fighter-Reference-r1.vrm` を含む）の利用条件は、[NOTICE.md](NOTICE.md) と [model-reference/fighter/MODEL-TERMS.md](https://github.com/Lida-V/3DCharaMakeSkills-Lida/blob/main/model-reference/fighter/MODEL-TERMS.md) を参照してください。
