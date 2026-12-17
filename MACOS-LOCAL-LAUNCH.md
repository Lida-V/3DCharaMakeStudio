# macOS: ローカル起動ランチャー / Local launcher

## 日本語

このランチャーは同じフォルダの `start-bridge.command` を実行します。
信頼できる配布元から入手した内容を確認してから使用してください。
署名・公証の代わりではなく、macOSの警告が出ないことを保証しません。

1. ZIPを書き込み可能なフォルダに展開し、Python 3.9以降を用意します。
2. ターミナルで `cd ` と入力し、展開フォルダをFinderからドラッグしてEnterを押します。
   `start-bridge.command` がそのフォルダにあることを確認します。
3. 次をターミナルに入力して、ランチャーを一度だけ作成します。

```sh
(set -C; printf '%s\n' '#!/bin/sh' 'set -eu' \
  'cd -P "$(dirname "$0")"' \
  'exec /bin/sh "$PWD/start-bridge.command" "$@"' \
  > start-studio-local.command) &&
chmod u+x start-studio-local.command
```

既に同名ファイルがある場合は上書きしません。内容を確認してください。
4. Finderで `start-studio-local.command` をダブルクリックします。
   使用中はターミナルを開いたままにし、終了時はCtrl+Cを押します。
   ランチャーだけを別のフォルダに移動しないでください。

## English

This launcher runs `start-bridge.command` in the same folder.
Verify the contents and trust the source before running it. It is not a substitute
for signing or notarization and does not guarantee that macOS will show no warning.

1. Extract the ZIP to a writable folder and install Python 3.9 or later.
2. In Terminal type `cd `, drag the extracted folder from Finder, and press Enter.
   Confirm that `start-bridge.command` is in that folder.
3. Run the commands above once to create the launcher. An existing file is not
   overwritten; inspect it if it already exists.
4. Double-click `start-studio-local.command` in Finder. Keep Terminal open while
   using the app and press Ctrl+C to stop. Do not move the launcher on its own.
