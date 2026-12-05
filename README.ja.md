# 3Dキャラメイクスタジオ（3D Chara Make Studio）

`3DCharaMakeSkills-Lida` の制作ワークフローと TripoMCP / Blender 連携を、キャラデザイン決めから最終検品までの全 8 工程でガイドする 3D キャラクター制作支援アプリです。

## できること

- **HTML ファイル 1 つで動作**：`3DCharaMakeStudio.html` をダブルクリックするだけで開けます（デザイン整理・計画づくり・チェックリスト・依頼文生成はインストール不要）。
- **全 8 工程のステップガイド**：キャラデザイン決め → 制作計画 → 三面図・表情シート → TripoMCP 粗 3D → オートリグ・骨格 → 表情・手指・貫通補正 → UV・材質仕上げ → 合流・出力・最終検品まで、抜け漏れなく進められます。
- **動き・表情プリセット自動連動＆ Step 8 出力先選択**：入口では「動きのレベル（配信・アバター標準／全身アクション・ダンス／軽い動き・立ち絵／静止画・展示用）」と「表情レベル（フル表情／標準表情／通常顔のみ）」を選ぶだけで、Step 2〜7 の計画・5項目診断・リグ/表情の深さが自動調整されます。出力先（VRM 1.0 / Unity / Unreal Engine / Blender のみ）は Step 8（合流・出力・最終検品）で複数選択して書き出せます。
- **生成モデルの使い分けと TripoMCP ルール**：Step 1（キャラデザイン決め）はデザイン生成モデルを選択でき、既定は **`Midjourney`**（末尾パラメータ既定 `--ar 16:9 --niji 8`、編集・消去可）、`TripoMCP（画像生成）` や `その他 / おまかせ` へも切替可能です。Step 3 の三面図・髪あり／髪なし頭部・表情シート等の画像生成は引き続き **TripoMCP 既定**、新規 3D 生成時は **Smartmesh P2.0** かつ **Tポーズ（T-pose）** 条件およびクレジット上限を画面上で設定・送信できます。
- **5項目必須診断ボード**：メッシュ補正・貫通補正・マテリアル補正・手指の動き補正・眼球モデリングを「未確認／必要／不要／保留／済」で管理できます。
- **参照素材・モデルフォルダ登録**：原画・三面図・表情シート・問題箇所画像に役割と部位タグを付けて登録し、依頼と一緒にエージェントへ渡せます。
- **エージェント連携＆3D プレビュー（任意）**：ローカルブリッジ／MCP（`3d-chara-make-studio`）経由で、開いているエージェントへボタンから直接依頼を送り、進捗や検品画像・動画、さらに `.glb` / `.vrm` モデルをアプリ内の 3D プレビューアーで確認できます。
- **`3DCharaMakeSkills-Lida` の自動検出**：隣接フォルダまたは設定済みのスキル一式（`SKILL.md`、補助スクリプト群、参照モデル r35 の有無）を自動で検出します。

## 必要なもの

| 用途 | 必要なもの |
|---|---|
| 計画づくり・チェックリスト・依頼文コピー | 新しめの Web ブラウザ |
| エージェント連携（ブリッジ／MCP） | Python 3.9 以降（標準ライブラリのみ）と Claude Code・Codex などのエージェント |
| 画像・3D 生成・Blender 修正 | [Blender](https://www.blender.org/)、TripoMCP 環境、Tripo アカウントとクレジット |

## はじめかた

### 方法 1：HTML をそのまま開く（準備不要）

1. `3DCharaMakeStudio.html` をダブルクリックしてブラウザで開きます。
2. キャラ名・動きのレベル（および必要に応じ詳細設定の表情レベル）・品質・参照素材を入力し、上部の Step 1〜8 を進めます（出力先の選択は Step 8 で行います）。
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

MCP に対応していないエージェントでも、`python bridge/chara_bridge.py wait` や `python bridge/chara_bridge.py tool <ツール名> <JSON | @file>` で同じ機能を使えます。詳しい運用と Step 1〜8 の進め方は [エージェント手順書](docs/AGENT_GUIDE.ja.md) を参照してください。

## 3DCharaMakeSkills-Lida との連携

ブリッジは起動時に、以下の順で `3DCharaMakeSkills-Lida` のスキル本体（`SKILL.md`）を自動検出します（読み取りのみ）。

1. `data/settings.json` の `"skills_dir"` に指定されたフォルダ
2. 隣接フォルダ：`../3DCharaMakeSkills-Lida/skills/lida-avatar-workflow`
3. アプリ配下：`./skills/lida-avatar-workflow`

別の場所にスキルを配置している場合や、Blender の実行ファイルが自動検出されない場合は、`data/settings.json` を作成してパスを指定してください。

```json
{
  "skills_dir": "<3DCharaMakeSkills-Lida のフォルダ>/skills/lida-avatar-workflow",
  "blender": "<Blender のインストールフォルダ>/blender.exe"
}
```

## プライバシーと安全

- ブリッジの待ち受けは `127.0.0.1:8766`（この PC 内のみ）です。依頼履歴・検品画像・設定は `data/` に保存されます（git 管理対象外）。
- フォルダ登録時は対応拡張子のファイル数のみを走査します。依頼にはエージェントが参照できるようそのパスが含まれます。
- HTML 直開き（`file://`）とブリッジ起動（`http://127.0.0.1:8766/`）ではブラウザの自動保存領域が別になります。両方を行き来する場合はヘッダーの「💾 保存」「📂 開く」で JSON を引き継いでください。
- クレジット上限はエージェントが参照して停止判断するためのガイド値です。実際の残高は Tripo 側でもあわせて確認してください。

## 出典・ライセンス

本アプリの制作手順・工程ガイド・5項目必須診断・AI への指示設計は、Lida の「**3DCharaMakeSkills-Lida**」を参照・組込みしています。

- **名称**：3DCharaMakeSkills-Lida
- **著作者**：Lida
- **配布元**：<https://github.com/Lida-V/3DCharaMakeSkills-Lida>
- **利用・組込み内容**：7 工程ワークフロー（`SKILL.md` / `references/process-index.md`）、制作計画と 5 項目必須診断（`references/production-plan.md`）、TripoMCP 新規 3D 生成条件（Smartmesh P2.0 かつ Tポーズ）とオートリグ手順、機械検査と目視・動作確認の分離、制作補助スクリプト群の案内導線を UI・ブリッジ・手順書へ組込み

詳細な出典情報、補助スクリプト（GPL-3.0-or-later）および参照モデルの扱いについては [NOTICE.md](NOTICE.md) を参照してください。
