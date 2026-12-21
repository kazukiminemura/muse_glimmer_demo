# Muse-Glimmer × NVIDIA NOCA

[NVIDIA NOCA](https://github.com/NVIDIA/NOCA) の Python エージェントを単体で動かします。計画、ツール実行、画像認識、結果の評価には、すべてローカルの [Muse-Glimmer-1.5-30B-GGUF](https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF) を使います。推論用の外部 API キーは不要です。

## ブラウザから操作する

[自動割り当て・2台同時表示](http://127.0.0.1:19300/dual) ／ [1台目の Studio](http://127.0.0.1:19300/) ／ [2台目の Studio](http://127.0.0.1:19301/) ／ [ライブ操作のスクリーンショット](evidence/studio-live.png)

構築済みの2台は OS 起動時に systemd で自動起動します。1台目で上記の URL を開いてください。状態確認には `./services/status` を使います。初回セットアップと手動起動の手順は、新しい環境向けです。

### 2台に自動で割り当てる

[共通の入力画面](http://127.0.0.1:19300/dual) で「自動割り当て」のまま、次のように1回で2台に指示できます。1台目の個別画面で「自動割り当て」を選んで送信してもこの画面に移ります。自動割り当てとサーバー指定では、新規タスクの VM 内ツール操作をすべて事前承認します。自動実行時に操作結果が不明になった場合、NOCA はバックグラウンド処理を確認し、現在の状態を検証するよう最大3回再計画します。処理の終了を確認できない場合や、アプリ中断からの復旧、判断が必要な質問では停止することがあります。手動承認モードと、既に再承認が必要になったタスクは自動承認に切り替わりません。

Web 画面は VM 内の `/home/nocalab/site/プロジェクト名/` に保存し、`http://127.0.0.1:8765/プロジェクト名/` で確認します。ブラウザの `file:` は無効です。

~~~text
テーマ：GPU監視ダッシュボード
サーバー1：一覧表を中心に管理者向け画面を作成
サーバー2：グラフを中心に大画面向け画面を作成
【共通】
サンプルデータと明記し、各自のブラウザで表示する。
~~~

行頭の担当見出しで分割します。先頭の説明と「【共通】」以降は両方に渡します。従来の例文に合わせ、2つの見出しがあり「【共通】」がない場合は、最後の担当本文の最初の空行以降を共通条件とします。担当の中に空行を入れる場合は「【共通】」を明記してください。各担当は指定先が空くまで待ちます。成果物の転送や統合は自動では行いません。

- 両方が空いているときは交互に割り当てます。処理中、承認待ち、一時停止、推論未接続のサーバーは自動割り当てを待ちます。見出しのない指示は1件として扱います。同じ VM で続けたい作業には「1台目を指定」「2台目を指定」を使います。
- 待機中の指示は「待機を取消」で取り消せます。割り当て後は一覧のリンクから詳細・停止操作を開けます。1台目の `.local/dispatch.sqlite3` に待機中の指示を保存し、再起動後も未割り当ての指示を処理します。送信結果が不明な操作は再送せず、該当するサーバーの履歴で確認します。

### サーバーを指定して操作する

1. 左上の「＋」から指示例を選ぶか、入力欄に日本語で指示を書き、送信ボタンか Ctrl+Enter で実行します。指示ごとに新しいタスクが作られます。画面の状態は VM 内に残ります。
2. 個別画面でも「自動実行」が初期状態でオンです。手動で確認したい場合は送信前にチェックを外してください。次の送信時にはオンに戻ります。公開サイトには信頼できない指示が含まれる場合があります。
3. 右上は現在の VM 画面です。noVNC で閲覧でき、全画面にもできます。ブラウザ操作用に開いたタブは NOCA が終了時に閉じる場合があります。下部のログはツールの呼び出しを新しい順に表示します。操作の成否は最終回答と画面で確認してください。
4. 一時停止・停止は処理の区切りで反映されます。時計アイコンから過去の指示、ログ、結果を確認できます。履歴の選択中も右側は現在のライブ映像です。

GUI は各ホストのループバックでのみ待ち受けます。ログイン機能はありません。同じホスト上のユーザーはアクセスできるため、共有環境での利用や外部公開は避けてください。VNC はゲストのループバックだけで待ち受け、SSH 経由で閲覧専用の映像を配信します。GPU 負荷と使用メモリは nvidia-smi、直近の生成速度は llama-server のログから取得します。

## 初回セットアップと手動起動（自動起動を使わない場合）

Linux、NVIDIA GPU、CUDA Toolkit、C++ コンパイラ、CMake、Git、curl、uv が必要です。検証環境は Ubuntu 24.04、RTX PRO 5000 Blackwell 48 GB、CUDA 12.9 です。モデルと画像用プロジェクターだけで約 17.7 GB、別途ビルド用の空き容量が必要です。

```bash
./setup.sh  # 初回のみ
./serve.sh
```

別の端末で実行します。モデルが起動済みなら、以下から始められます。

```bash
./agent
./agent ./screen.png 'この画面に表示されたエラーの原因と対処方法を教えてください'
./agent --json ./screen.png '画面の数値を表にしてください'
```

引数なしのデモはビルド結果のサンプル画面を生成します。正しく読み取るとバージョン 7.4.2、成功 128 件、失敗 3 件が得られます。任意の静止画は長辺最大 1920 px に縮小されます。デモ用の一時サーバーは指定画像を NOCA のスクリーンショットとして返すだけで、ホストの実画面は取得しません。承認が必要な操作は自動実行しません。

推論サーバーは 127.0.0.1:18930 で待ち受けます。停止は起動端末で Ctrl+C を押してください。モデルは UD-Q4_K_XL、画像用プロジェクターは Q8_0、コンテキストは 65,536 トークンです。`setup.sh` で依存先のリビジョンを固定し、両 GGUF の SHA-256 を照合します。並列ビルド数は `JOBS=4 ./setup.sh` などで変更できます。

## 構築済みのローカル隔離 VM

この作業環境では VM と推論サーバーを起動済みです。`./vm/agent` は専用の証明書、トークン、転送ポート、履歴ディレクトリを設定します。タスク ID は実行ごとに変更してください。

```bash
./vm/agent list
./vm/agent result --task-id browser-01
./vm/agent result --task-id desktop-01
./vm/agent run --task-id check-02 --mode sequential --query 'computer_use で現在の画面を確認し、日本語で報告してください'
./vm/agent run --task-id form-02 --mode sequential --query 'browser_use で http://127.0.0.1:8765/ を開き、Test reference に LAB-02 と入力し Confirm を押して結果を報告してください'
```

CLI では通常、操作ごとに承認を求めます。必要な場合は以下のように応答します。検証時は指定したローカルテストのみに `--approve-tools` を付けました。

```bash
./vm/agent status --task-id form-02
./vm/agent respond --task-id form-02 --request-id REQUEST_ID --decision approve
./vm/agent resume --task-id form-02
```

- QEMU/KVM、Debian 12、4 vCPU、6 GiB RAM、24 GiB の仮想ディスク。Xvfb と Openbox の画面は 1280×800 です。常時表示されるウィンドウはありません。
- ホストの 127.0.0.1 のみで SSH (19022)、NOCA computer (19023)、browser (19024)、terminal (19025) を転送します。サービスは TLS とトークンで認証します。テスト用 Web サーバーと Chromium の CDP は VM 内のループバックでのみ待機します。
- 通常起動ではゲストの nftables で公開 IPv4 宛ての HTTP・HTTPS（TCP 80/443）を許可し、ホストへの経路、プライベートアドレス、リンクローカルなどへの新規接続を拒否します。QEMU の仮想 DNS と DHCP、VM 内のループバック、管理接続への返信は許可しています。IPv6 は無効です。ホストとの共有フォルダはありません。GUI とコントローラーは VM 内の非管理者 nocalab で動きます。エージェント本体はホスト上のスタンドアロン版で、OpenShell の保護はありません。信頼できない指示には一括承認を使わないでください。
- 自動起動時は VM 内で shutdown すると systemd が VM を起動し直します。意図的に停止する場合は下記のサービス管理コマンドを使ってください。
- 新規構築用の `./vm/create` は Ubuntu 24.04 amd64 と /dev/kvm の読み書き権限が必要です。初回のパッケージ導入後、サービス開始前にファイアウォールを設定して起動し直します。既存ディスクは上書きしません。鍵・ディスク・実行履歴は Git 対象外の `.local/vm/` に保存します。

### 検証結果

[Chromium の確認画面](evidence/browser.png) ではフォームに MUSE-4827 を入力して送信し、HTTP ログにも対応する GET を確認しました。[Mousepad の保存画面](evidence/desktop.png) では事前に開いた空のファイルに GUI で文字を入力し、Ctrl+S で保存しました。VM 内の `/home/nocalab/desktop-test.txt` は `NOCA DESKTOP 7305` とバイト単位で一致しました。

### 公開ウェブへの接続

ライブ画面の「VM オンライン」はゲストから Google の接続確認用 URL（https://www.google.com/generate_204）への HTTPS 接続が成功したことを示します。約45秒ごとに確認します。特定サイトの障害や接続確認先のブロックによって実際の閲覧可否と異なる場合があります。LIVE は画面配信の状態です。

- ウェブ接続設定は `vm/web.nft` と `.local/vm/web-enabled` で管理します。起動時に nftables が失敗した場合、NOCA サービスは起動しません。現在の LAN はプライベート IPv4 です。グローバル IPv4 を使う社内ネットワークに移動する場合は、そのアドレス範囲も拒否リストに追加してください。
- 通信を一時的に遮断するには VM を停止後、`RESTRICT=on ./vm/boot` で起動します。通常の `./vm/boot` で外部ウェブ接続に戻ります。
- Web 接続を設定した VM の `./vm/agent` はホスト側のシェル・ファイル操作と転送ツールをエージェントに渡しません。VM 内のブラウザ、デスクトップ、端末は引き続き利用できます。ホスト上の NOCA 自体は OpenShell 内ではありません。
- 接続確認には `./vm/ssh 'sudo nft list chain inet noca_web output'` を使用できます。再起動で以前のブラウザセッションが破棄された場合、実行ログと画面を確認し、復旧欄で完了済みの操作と再試行を許可する範囲を明記してください。

## 別の VM に接続する場合

[NOCA のセットアップ](https://github.com/NVIDIA/NOCA/blob/main/hosted_docs/docs/quickstart/index.mdx) に従って別の隔離環境に computer、browser、terminal の各サービスを用意してください。ここでは NOCA の [スタンドアロン実行](https://github.com/NVIDIA/NOCA/tree/main/agent) を使用します。OpenShell や VM は自動作成されません。NOCA にはエージェント側でコマンドを実行する機能もあるため、信頼できないタスクはエージェント自体も隔離した環境で実行してください。

```bash
export NOCA_AGENT_SERVICES__BASE_HOST=vm.example.internal
export NOCA_AGENT_SERVICES__CA_FILE=/path/to/service-ca.pem
read -rsp 'NOCA service token: ' NOCA_AGENT_SERVICES__AUTH_TOKEN
export NOCA_AGENT_SERVICES__AUTH_TOKEN
./agent vm config --check
./agent vm run --task-id desktop-01 --mode sequential --query 'デスクトップ上のウィンドウを確認して日本語で報告してください'
./agent vm status --task-id desktop-01
./agent vm events --task-id desktop-01 --after 0
```

公開 CA の証明書なら CA_FILE は省略できます。config --check は設定のみを確認します。各タスクには新しい ID を指定します。操作の承認待ちになったら status の requests で操作内容と ID を確認して応答します。却下する場合は approve を deny に変更します。

```bash
./agent vm respond --task-id desktop-01 --request-id REQUEST_ID --decision approve
./agent vm resume --task-id desktop-01
./agent vm result --task-id desktop-01
```

画像モードは `.local/observations/`、VM モードは `.local/state/` に質問、画像、実行履歴などを保存します。機密情報の取り扱いに注意してください。VM モードでは NOCA の JSON 応答に含まれる data.status でタスクの成否を確認します。

## テスト

```bash
.local/NOCA/agent/.venv/bin/python -m unittest -v
```

モデルを起動せずに、画像配信の認証、書き込みの拒否、NOCA Lite による画像取得と画素の一致を検証します。

### Web GUI の結合テスト

`gui/smoke.py` は実際の VM とモデルを使用します。他のタスクを実行していない状態で実行してください。自動実行の初期値を確認してオフにし、テストページの入力・送信に必要なブラウザ操作を検査し、GUI 上で承認します。テスト中の画像は `.local/gui-test.png` に保存されます。

```bash
uv run --with playwright==1.66.1 playwright install chromium
uv run --with playwright==1.66.1 python gui/smoke.py
```

既存の Chromium 実行ファイルを使う場合は最初の行を省略し、環境変数 `CHROMIUM_PATH` にその絶対パスを指定できます。

## 1台目の NOCA で2台の GPU と隔離 VM を管理する

「自動割り当て」では2台の VM の映像、GPU 使用率、直近の指示と実行ログを並べて確認できます。共通欄から送信し、各パネルで操作内容を確認して承認・拒否・回答できます。どちらの Studio も1台目で動きます。ヘッダーの「1台目」「2台目」からもう一方を別タブで開けます。各画面から1件ずつ同時に指示できます。各タブのタイトルと GPU 欄に推論ホストが表示されます。

| 1台目で開く管理画面 | 推論と VM の稼働先 | 1台目から見た推論 API | 1台目の履歴 |
|---|---|---|---|
| [1台目](http://127.0.0.1:19300/) | intel-Z890-Steel-Legend-WiFi | 127.0.0.1:18930 | .local/vm/tasks |
| [2台目](http://127.0.0.1:19301/) | rtx5000 | 127.0.0.1:18931 | .local/remotes/intel@localhost-2222/tasks |

NOCA の計画・承認・実行管理は1台目で操作先別のプロセスに分けています。各 GPU に Muse-Glimmer をロードし、推論先と操作する VM は固定の組み合わせです。2台目の推論 API は SSH で 18931 から rtx5000 の 127.0.0.1:18930 に転送します。VM の操作用通信は 19123〜19125 から 19023〜19025 に転送し、ライブ画面も SSH 経由です。SSH が切れると2台目への指示と画面配信が停止します。1台目の GPU への自動切り替えは行いません。

### OS 再起動後の動作

1台目は intel のユーザーサービスをログイン前に起動するため、linger を有効にしています。2台目ではシステムサービスを intel 権限で実行します。各ホストの推論・VM は独立して起動します。NOCA Studio は推論 API、ゲストのコントローラーとファイアウォールを確認してから起動します。準備が整わない場合は8秒間隔で再試行します。NOCA の各エージェントは指示を受けたときに1台目で起動します。中断された指示は自動で再実行しません。

2台目から1台目の `192.168.220.142:22` に逆方向の SSH トンネルを張り、1台目の `localhost:2222` から2台目に接続します。両方向で専用鍵と既知のホスト鍵を使います。1台目の IP アドレスは固定または DHCP 予約を推奨します。変更したときは2台目の `noca-reverse` の接続先と known_hosts を確認してください。外部に推論ポートを公開する必要はありません。

1台目での確認と管理は以下のとおりです。

```bash
./services/status
systemctl --user status noca-{model,vm,local,link,remote}
journalctl --user -u noca-link -u noca-remote -n 40
# 全体を手動停止する場合
systemctl --user stop noca-{local,remote,link,vm,model}
# 手動で復帰する場合
systemctl --user start noca-{local,remote}
```

2台目では `systemctl status noca-model noca-vm noca-reverse` を使います。VM の手動停止・起動は2台目で `sudo systemctl stop noca-vm` と `sudo systemctl start noca-vm` を使います。SSH 経由で noca-reverse を停止すると管理経路も切断されます。

1台目の /dev/kvm の権限は現在デスクトップのログインに依存します。起動時に権限がない場合は QEMU のソフトウェア処理（TCG）で VM を起動します。GPU 推論は引き続き CUDA を使います。ログイン後に KVM へ切り替える場合、VM 内の作業を保存後に `systemctl --user restart noca-vm` を実行します。2台目では VM サービスに kvm グループを指定済みです。

設定の再生成は既存の鍵と VM を前提に1台目で `./services/install manager`、2台目の ~/noca-lab で `./services/install worker` を使います。サービス稼働中に従来の手動起動スクリプトを重ねて実行しないでください。

2台目には同じ llama.cpp のビルドとプロジェクト内の CUDA 12 ランタイムを使用します。モデルと mmproj のハッシュは `setup.sh` にあります。2台目の画面テストは1台目で `NOCA_TEST_REMOTE=1 uv run --with playwright==1.66.1 python gui/smoke.py` を使います。

## GPU を共有して別のサーバーに VM だけを追加する（オプション）

この方式を選ぶと、推論と NOCA エージェントは今の GPU マシンで動作し、追加先には VM とコントローラーだけを配置します。追加先の GPU は不要です。既存 VM の Studio は 19300、追加先の Studio は 19301 です。追加サーバーの接続は同時に1台までです。

追加先は Ubuntu 24.04 amd64 で、SSH ユーザーに /dev/kvm の読み書き権限、ホームディレクトリの空き容量、SSH のローカルポート転送が必要です。VM は 4 vCPU、6 GiB RAM、最大 24 GiB の仮想ディスクを使います。ホストの 19022〜19025 番ポートが空いていることを確認します。ホスト鍵を確認済みで、SSH 鍵か ssh-agent による非対話ログインができる接続先を指定してください。

以下は現在の GPU マシン上での実行例です。SSH ポートを省略すると 22 を使います。

```bash
./vm/remote check user@server.example 22
./vm/remote create user@server.example 22
./vm/remote studio user@server.example 22
```

- `check` は接続・OS・KVM・ポートを確認し、空き容量とメモリを表示します。
- `create` は初回だけ実行します。追加先の `~/noca-lab` が既に存在する場合は停止します。モデル、既存 VM のディスクや鍵は転送しません。新しい VM のインストール後にファイアウォールを有効にして再起動します。
- `studio` は SSH 経由でコントローラーを手元の 127.0.0.1:19123〜19125 に転送します。起動中は [追加先の Studio](http://127.0.0.1:19301/) を開けます。画面上の接続先を確認してから指示を送ってください。ライブ配信は閲覧専用です。認証用トークンと証明書およびタスク履歴は手元の `.local/remotes/` に接続先ごとに保存されます。追加先の VM 用 SSH 秘密鍵は追加先に残ります。
- タスク終了後の Ctrl+C で追加先の Studio と SSH 転送を終了します。VM は停止しません。VM が停止しているときは `./vm/remote boot user@server.example 22` の後に `studio` を実行してください。
