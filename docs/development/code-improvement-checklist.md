# `src/majsoulrpa` コード改善チェックリスト

## 目的

次の機能改修へ進む前に、`src/majsoulrpa/` 配下の責務、依存方向、公開 API、
失敗モデル、テスト容易性をファイルツリーごとに確認する。

この確認は動作を維持する内部リファクタリングだけに限定しない。設計上の理由があれば、
引数の渡し方、例外の型・発生条件などの公開契約も変更候補に含める。ただし、既存動作を
無条件に契約とみなすことも、改善のためという理由だけで互換性を軽視することもしない。

このリストは変更内容を先に決めるものではない。各項目を確認し、変更が必要なら先に
`docs/development/test-plan.md` へ具体的なテスト項目を追加してから、t_wada の TDD 手順で
ひとつずつ実施する。ファイルが大きいことや `Protocol` が多いことだけを理由に分割・統合しない。

## 完了の記録方法

- [ ] 各ファイルまたは資産グループについて、現状維持、変更、後続タスク化のいずれかを判断する。
- [ ] 変更する場合は、守る振る舞いと失敗経路をテストリストへ先に追加する。
- [ ] 引数、戻り値、例外などの契約を変更する場合は、理由、影響範囲、互換性の扱いを記録し、テストと公開ドキュメントを更新する。
- [ ] 公開 API、wire schema、生成物、画像資産に影響する変更は、影響範囲を明記する。
- [ ] 1 項目の変更ごとに関連テストを通し、まとまりごとに品質ゲートを通す。

## 全ファイル共通の確認観点

この節は、すでに個別確認を完了したファイルにも遡及して適用する。追加された観点は
該当サブツリーの完了までに再確認し、必要なら個別項目を再度開く。

- [ ] 責務が現在のアーキテクチャと一致し、別 component の都合を抱え込んでいない。
- [ ] 依存方向が `RPAApp -> client runtime -> Screen / browser client / Sniffer` を逆流しない。
- [ ] 抽象化は fake への置換、実装差し替え、lifecycle 管理、公開拡張点のいずれかに寄与する。
- [ ] 単なる横流し wrapper、重複 DTO、将来予測だけの interface が増えていない。
- [ ] public と private の境界、export、命名、型注釈が実際の契約と一致する。
- [ ] 関数・メソッドの各引数について positional / keyword-only の選択に明確な理由があり、特に optional 引数を慣例だけでキーワード専用にしていない。
- [ ] デフォルト値の`None`が「値が存在しない」という契約を表すか確認し、immutableまたはstatelessで安全に共有できるデフォルト値がある場合は、mutable defaultへの警戒だけを理由に`None`と初期化分岐を使っていない。
- [ ] timeout と cancellation を握りつぶさず、cleanup の失敗も見えなくしていない。
- [ ] decode・validation・remote 操作の失敗を空値や成功へ変換していない。
- [ ] mutable state の所有者、初期化条件、不変条件、terminal / stale 遷移が明確である。
- [ ] ログ、`repr`、例外、serialization に secret、user data、個人情報が漏れない。
- [ ] 実通信 payload、実メール、実画像を test、fixture、example、docs に持ち込んでいない。
- [ ] optional dependency は必要な module まで遅延 import され、core import を重くしていない。
- [ ] 重複を除去する場合も、異なる失敗モデルや lifecycle を無理に共通化していない。
- [ ] 対応する unit / lifecycle / cancellation / failure test があり、振る舞いを説明できる。

## ルート

- [x] `__init__.py`: `AppConfig`、`RPAApp`、version だけの小さい公開 surface、および core import の軽さを確認する。
- [x] `_clock.py`: UTC aware clock とテスト用注入点の必要性・配置を確認する。
- [x] `_tasks.py`: browser/client runtimeで共通するtask cancellation・回収と複数例外報告だけを共有し、component固有のlifecycle判断を持ち込まない。
- [x] `app.py`: callback 登録、重複検出、runtime composition への委譲、data 非介入を確認する。
  - [x] async callbackだけを登録し、重複を拒否し、登録順を維持することをテストする。
  - [x] callback間でdataの型とidentityを保ったまま受け渡し、表現・log出力しないことをテストする。
  - [x] callback例外・cancellation・画面検出timeoutを伝播し、runtime cleanupを実行することをテストする。
  - [x] `detection_timeout`の検証は期限計算と直接利用を担う`RPARuntime.run()`へ置き、`RPAApp.run()`は委譲に留める。
  - [x] 注入されたruntime factoryをtruthinessで置き換えず、falsey callableでも使用することをテストする。
  - [x] callback registryは共有mappingのままruntimeへ渡す。検出対象typeはruntime loop開始時にsnapshotされ、公開APIでは既存callbackの置換・削除を許可しない。
  - [x] `runtime_factory`はstatelessな既定factoryを安全に共有できるため、`None`と初期化分岐を使わず直接デフォルト値にする。
- [x] `cli.py`: CLI 引数から config への変換、終了コード、secret 非表示、browser runner との境界を確認する。
  - [x] config fileを読み、指定されたCLI overrideだけをimmutableな`AppConfig`へ反映してrunnerへ渡すことをテストする。
  - [x] 正常終了を`0`、`KeyboardInterrupt`をtracebackなしの`130`として返すことをテストする。
  - [x] browser runnerの起動例外を成功終了へ変換せず、そのまま伝播することをテストする。
  - [x] 不正なCLI overrideではbrowser runnerを呼ばず、config validation errorを伝播することをテストする。
  - [x] `--version`がpackageの`__version__`を表示して`0`で終了することをテストする。
- [x] `config.py`: default、strict validation、immutable 性、secret の `repr` / validation error 非表示を確認する。
  - [x] `email_address` を `YostarEmailConfig` と `AppConfig` の `repr` に表示しないことをテストする。
  - [x] 型不正な `email_address` を含む validation error にメールアドレスを表示しないことをテストする。
  - [x] endpoint host が空白だけの場合を拒否し、後段へ不正な ZeroMQ endpoint を渡さないことをテストする。
  - [x] `remote_port` と `sniffer_port` が同じ場合を bind 前に拒否することをテストする。
  - [x] TOML の型誤りを拒否し、port・boolean・整数設定の契約をテストする。
- [x] `constants.py`: component 固有値がルートへ流出していないか、定数の単位と根拠を確認する。
- [x] `endpoint.py`: browser/client の接続先 semantics、IPv4・hostname・IPv6 literal の整形重複を確認する。
  - [x] browser command と Sniffer の4経路が、接続側の `browser_host`、bind側の `client_host`、対応するportを選ぶことをテストする。
  - [x] IPv4・hostnameを維持し、IPv6 literalをZeroMQのauthority用に角括弧で囲むことをテストする。
  - [x] IPv6判定を共通化し、browser REQ/REPでもsocketの `ZMQ_IPV6` をbind/connect前に有効化することをテストする。
  - [x] `make_tcp_endpoint()`の必須引数`host, port`は自然な順序と異なる型を持つため、キーワード専用を解除する。
- [x] `timing.py`: delay の範囲・単位・乱数注入、固定 sleep の代用になっていないことを確認する。
  - [x] `base_delay` と `sigma` の `NaN`・無限大を拒否し、再標本化 loop が終了不能にならないことをテストする。
  - [x] 最初の標本が 0 以下なら再標本化し、正の delay を返す分岐をテストする。
- [x] `types.py`: callback generic が公開 API を正しく表し、不要な共通型置き場になっていないことを確認する。
- [x] `viewport.py`: 対応 viewport の制約と config / template scale との責務分担を確認する。

### rootの`None`デフォルト確認

- [x] `RPAApp.run()`の`detection_timeout`は期限なし、`cli.main()`の`argv`はprocess引数の利用、config modelのoptional fieldは機能・設定の欠如をそれぞれ表すため、`None`を維持する。
- [x] `timing.py`の`rng`はstatefulな既定乱数源への委譲を表し、mutableな乱数源を関数デフォルトへ直接保持しないため、`None`を維持する。
- [x] `__init__.py`、`_clock.py`、`constants.py`、`endpoint.py`、`types.py`、`viewport.py`には見直すべき`None`デフォルトがない。

### rootのキーワード専用引数確認

- [x] `__init__.py`、`_clock.py`、`constants.py`、`types.py`、`viewport.py`には、キーワード専用にするか判断すべき複数引数のcallableがない。
- [x] `app.py`: `RPAApp.run()`の`detection_timeout`は主要入力の`config, data`と異なるruntime policyで、同じ位置に固定せず呼び出し側で名前を読めるため、キーワード専用を維持する。
- [x] `app.py`: `RPAApp.on()`の`screen_type`、`run()`の`config, data`、runtime factoryの`callbacks, config`は主要入力または自然な順序を持つため、位置引数を維持する。`RPAApp.__init__()`のfactoryは単独引数なので位置指定も許容する。
- [x] `cli.py`: `argv`は`main()`の主要入力として位置指定を維持し、`run_browser_host`はCLI利用者向けオプションではなく注入用collaboratorなのでキーワード専用を維持する。
- [x] `config.py`: Pydantic modelのfieldは名前付き設定schemaであり、同型fieldの取り違え防止とfield追加時の安定性が必要なため、constructorのキーワード指定を維持する。validatorとTOML loaderの単独引数は位置指定を維持する。
- [x] `endpoint.py`: `make_tcp_endpoint()`の`host, port`だけはキーワード専用を強制する理由が弱いため解除する。その他のendpoint helperは単独の主要入力を位置指定のまま維持する。
- [x] `timing.py`: `base_delay`は主要入力として位置指定を維持する。`sigma`は同じfloat型の分布調整値、`rng`は注入用collaboratorなので、取り違え防止のためキーワード専用を維持する。

## `browser/`

- [x] `browser/__init__.py`: lazy export が optional Playwright import を隔離し、不足 extra を明示することを確認する。
  - [x] lazy import中の`ModuleNotFoundError`は不足しているmoduleがPlaywright自身の場合だけinstall案内へ変換し、Playwright module内の別のimport失敗を隠さないことをテストする。
- [x] `browser/messages.py`: command / response の判別共用体、strict schema、secret を含まない wire 契約を確認する。
  - [x] wire modelをstrictかつ`NaN`・無限大を拒否する設定にし、文字列から数値への型変換や非有限の座標・delayを受理しないことをテストする。
  - [x] malformed payloadのvalidation errorに入力値を表示せず、textや認証関連値が例外経由で漏れないことをテストする。
- [x] `browser/transport.py`: client と server の最小 `Protocol` が fake と remote I/O の分離に実際に使われることを確認する。
- [x] `browser/controller.py`: Screen 向け操作 semantics、型付き request 共通処理、unexpected response の失敗を確認する。
- [x] `browser/history.py`: command / response summary の網羅性、座標以外の text・認証情報の redaction を確認する。
- [x] `browser/server.py`: 1 request / 1 response、stop response 後の停止、executor 例外の伝播を確認する。
- [x] `browser/zmq.py`: REQ/REP 順序、bind/connect、socket lifecycle、transport error の情報量を確認する。
  - [x] Windows向けRuntimeWarningは、Tornadoによる既定のfallbackで利用者の対応が不要なため、category・module・messageを限定したglobal filterをruntime初期化時に設定する。
- [x] `browser/playwright.py`: 操作の原子性、mouse down 後 cleanup、HTTP response 待機、raw auth response の隔離を確認する。
  - [x] headless user-agent取得を外部Googleへのnavigationに依存させず、blank pageで取得できることをテストする。
  - [x] user-agent取得中の失敗も起動failure cleanupの対象に含め、開始済みPlaywrightを停止することをテストする。
  - [x] Yostar応答の`Code`にJSON booleanを整数として受理せず、明示的なerror responseにすることをテストする。
- [x] `browser/runner.py`: backend・server・Sniffer の開始順、逆順 cleanup、主例外と副次例外の扱いを確認する。
  - [x] 既定ZMQ contextを作成直後からcleanup対象にし、backend start・Sniffer start・navigationの失敗でも`term()`することをテストする。
  - [x] serverまたはSnifferの主失敗後、兄弟taskがcancellation cleanupで別の例外を出しても主失敗を失わず、副次例外も確認できることをテストする。
  - [x] `command_executor_factory`はstatelessな既定factoryを安全に共有できるため、`None`と初期化分岐を使わず直接デフォルト値にする。

### `browser/`の`None`デフォルト確認

- [x] `runner.py`のbrowser backendは呼び出しごとに生成するstateful resource、Sniffer backendは既定構成の選択またはcustom backend利用時のSniffer欠如、request server factoryは実行時config・ZMQ contextへの依存を表すため、`None`を維持する。
- [x] `controller.py`の`rng`はstatefulな既定乱数源への委譲、`runner.py`と`playwright.py`の`page_ready`はhookの欠如を表すため、`None`を維持する。
- [x] `playwright.py`と`zmq.py`の`None`初期値は未開始・停止済みというlifecycle state、`messages.py`のnullable fieldはwire上の操作省略を表し、関数の便宜的なデフォルト値ではない。
- [x] `__init__.py`、`transport.py`、`history.py`、`server.py`には見直すべき`None`デフォルトがない。

### `browser/`のキーワード専用引数確認

- [x] `messages.py`のPydantic fieldはwire schemaの名前付きfieldであり、同型の座標・delay・textを順序で渡さないため、constructorのキーワード指定を維持する。
- [x] `controller.py`はtransportを主要入力として位置指定し、乱数源・delay設定と`click()`の`warp`は省略可能なpolicyで取り違えやすいため、キーワード専用を維持する。
- [x] `playwright.py`の`page_ready`は起動途中へ差し込むhook、browser起動helperの各引数は同型値を含む設定群であるため、キーワード専用を維持する。Playwright互換Protocolの`delay`と`timeout`も接続先APIの署名に合わせる。
- [x] `runner.py`はconfigを主要入力として位置指定し、backend・Sniffer・factory群は通常利用から分離した注入点なので、キーワード専用を維持する。
- [x] `zmq.py`のrequest server constructorはcontext・endpoint・executor・IPv6設定をcomposition rootで明示する配線用APIなので、キーワード専用を維持する。
- [x] `__init__.py`、`transport.py`、`history.py`、`server.py`には解除を検討すべきキーワード専用引数がない。

## `client/`

- [x] `client/__init__.py`: 空の package root を維持する必要性と、意図しない public export がないことを確認する。
- [x] `client/runtime.py`: 登録 Screen の検出順、callback/data loop、兄弟 task、timeout・stop・cleanup を確認する。
  - [x] 登録順の検出、未登録 Screen の除外、callback 間の data 引き継ぎ、background service の異常終了・通常終了・ready待機・正常停止時cancelは既存テストで固定されている。
  - [x] `detection_timeout`を`None`または有限の正数に限定し、`NaN`・無限大・0以下で終了不能にならないことをテストする。
  - [x] `should_stop`はstatelessなdefault predicateを直接デフォルト値とし、falseyなcallableも指定値として保持して置き換えないことをテストする。
  - [x] `cleanup`は共通のasync no-opを直接デフォルト値として常にawait可能にし、`None`分岐だけのwrapperを置かない。
  - [x] callback・background service等の本処理とcleanupがともに失敗した場合に、一方を隠さず報告する契約をテストする。
  - [x] main loop終了後のbackground task cancel、background service終了後のmain task cancel、runtime自体のcancellationで、兄弟taskのcancellation cleanup失敗を握りつぶさず併せて報告する。
  - [x] background service callableの呼び出しまたはtask化が失敗しても、先に開始したmain taskを残さずcancel・回収する契約をテストする。
  - [x] `background_ready`は共通のasync no-opを直接デフォルト値として常にawait可能にし、`None`分岐を置かない。
  - [x] `RPARuntime.run()`の`detection_timeout`はruntime policyとしてキーワード専用を維持する。`ScreenshotScreenDetector`のcontextはscreenshotと型・役割が異なるため、キーワード専用にする必要はない。
  - [x] `RPARuntime` constructorはcallbacks・detectorを主要入力として位置指定し、取り違えやすい残りのoptional callable群はキーワード専用にする。
- [x] `client/controller_runtime.py`: composition root として ZMQ、controller、Sniffer、session、`ScreenContext` だけを組み立てることを確認する。
  - [x] REQ transport、browser controller、stop flag、Sniffer queue・subscriber・decoder・runtime、session state、`ScreenContext`、screen detectorの配線だけを担い、画面処理やdecode処理を持ち込んでいない。
  - [x] Sniffer subscriberのconnect完了をmain loopのready境界とし、session observerをqueueより前に呼ぶ契約は`SnifferClientRuntime`のテストで固定されている。
  - [x] REQ socket、Sniffer SUB socket、contextをruntime終了時に回収し、IPv6 optionをconnect前に設定する通常・callback失敗・cancellation経路をテストする。
  - [x] context作成後のREQ socket生成失敗、またはsocket生成後のoption・connect・後続composition失敗でも、作成済みsocketとcontextを即座に逆順で回収する契約をテストする。
  - [x] `context_factory`はstatelessな既定factoryを直接デフォルト値としてfalsey callableも保持し、`None`とtruthiness分岐を使わない。
  - [x] constructorの`context_factory`は単独の注入用引数で取り違える対象がないため、キーワード専用を解除する。
  - [x] Windows向けRuntimeWarningの限定的なglobal filterは`browser/zmq.py`で合意したprocess方針と一致する。
- [x] `client/session.py`: decode 後 enqueue 前の account ID 観測、正値・再観測・不一致の不変条件を確認する。
  - [x] 初期値を`None`とし、`oauth2Login.account_id`と`createRoom.room.owner_id`の正値を取得し、対象外message・欠落field・0以下を無視することをテストする。
  - [x] 同じaccount IDの再観測を許容し、異なる正値を`AccountIDMismatchError`として値を例外messageへ出さないことをテストする。
  - [x] 既知fieldにJSON boolean・文字列・null等の非整数がある場合と、存在する`createRoom.room`がobjectでない場合を黙って無視せず`AccountIDDecodeError`にする契約をテストする。
  - [x] account ID不一致を拒否した後も、最初に確定したaccount IDを変更しないことをテストする。
  - [x] constructor引数と便宜的な`None`デフォルトはなく、内部`account_id=None`は未観測というsession stateを表す。

## `presentation/`

- [x] `presentation/__init__.py`: OpenCV を core import から隔離する lazy export と公開名の一貫性を確認する。
  - [x] `rpa` extra の直接の欠落だけを案内用`ModuleNotFoundError`へ変換し、template module内の無関係なimport失敗を隠さないことをテストする。
  - [x] `Region`は通常importし、OpenCV・NumPyを必要とする公開名だけをlazy exportする構成と、`__all__` / `__dir__()` / cacheの一貫性は既存テストで確認できる。
  - [x] constructor引数と`None`デフォルトはない。
- [x] `presentation/region.py`: immutable value object、scale、座標境界、random point の決定可能なテストを確認する。
  - [x] 座標・size・viewport・`boundary_sigma`の`NaN` / infinityを拒否し、`random_point()`が非有限値で無限loopにならない契約をテストする。
  - [x] 負の`left` / `top`をscreen座標として拒否し、right / bottomを含む座標境界をテストする。
  - [x] falseyな`Random`実装も注入値として保持し、`None`のときだけ既定乱数源を使う。
  - [x] 4つの同型fieldを持つ`Region` constructorは取り違え防止のためキーワード専用にする。`scale_to_viewport()`のwidth / heightと`random_point()`の調整・注入引数も現状のキーワード専用を維持する。
  - [x] `rng=None`は呼出しごとの任意注入を表し、共有mutable defaultを避けるため必要である。
- [x] `presentation/template.py`: TOML validation、PNG adapter と ndarray matcher の分離、scale・margin・threshold の不変条件を確認する。
  - [x] 公開されるpydantic設定modelが文字列・boolean等を数値へ暗黙変換せず、全座標・size・margin・thresholdで非有限値を拒否する契約をテストする。
  - [x] ndarray matcherのtemplate / screenshotについて、2次元grayscale・`uint8`・非空という入口契約を明示し、OpenCV固有の例外へ漏らさないことをテストする。
  - [x] OpenCVが非有限scoreを返してもthreshold判定で一致扱いしないことと、`TemplateMatchResult.score`の範囲をテストする。
  - [x] PNG adapterは公開名と利用境界に合わせ、PNG以外のdecode可能な画像形式を拒否する。
  - [x] TOMLのunknown key、基本的な値域、template size、scale、margin、threshold、探索領域、decode失敗と、PNG bytes adapter / ndarray matcherの分離は既存テストで確認できる。
  - [x] `TemplateMatcher`のtemplate / settingsは型と役割が異なる主要入力なので位置指定のままでよく、`load_png_template_matcher()`の2 pathは同型で取り違えやすいためキーワード専用を維持する。他のconstructor・classmethodは単独または型の異なる入力だけである。
  - [x] constructor引数と便宜的な`None`デフォルトはない。

## `screens/` 共通

- [x] `screens/_json_fields.py`: 外部JSONのscalar/list/object取得をRoom/Matchで共有する。取得キーのnameを診断にも使い、field wrapperを削除する。入力値を出さず、必須fieldとoptional objectの欠落規則を維持する。内部MessageDecodeErrorへdecode失敗を統一し、正値/人数/seat等は各画面に残す。
- [x] `screens/errors.py`: 内部MessageDecodeError(ValueError)を共通定義し、_decode_errors.pyは削除する。公開exportには追加しない。Screen側で画像付き不整合例外へ変換し、対象外種別・状態遷移・browser/cancellationは統合しない。

- [x] `screens/__init__.py`: 共通基底・context・検出spec・共通例外のみのexportを維持する。標準Screenは各moduleからimportする設計を明記し、公開API設計の古いimport例を修正した。export一覧と具体Screenの非読込は既存package testで確認する。
- [x] `screens/errors.py`: 例外階層と組込み例外との多重継承を維持する。画像は属性だけに保持し、明示保存まで書き出さず、str・repr・args・生成ファイル名へ含めない。mkdir/write失敗はそのまま伝播する。created_atはaware datetimeを生成時にUTCへ正規化し、環境依存のファイル名になるnaive/offset未定義日時をValueErrorで拒否する。互換性の変更は公開API設計へ記録した。message/screenshotは主要入力、created_atは任意の時刻指定としてキーワード専用を維持し、Noneは実行時clockの利用を表す。
- [x] `screens/base.py`: 依存はbrowser操作・message source・account参照・停止要求に限定し、runtimeや具体queueへ逆依存しない。検出spec、stale guard、API log、region/template/Sniffer helperは共通Screen拡張点として維持し、行数だけを理由に分割しない。追加の実装修正は不要と判断した。
  - [x] reload成功後だけstaleになり、失敗/cancellationは伝播してactiveを維持する。API logはScreen/API名だけを記録し、finallyで深度を戻す。既存関連88テストとsynthetic browserで失敗/cancellation後のログ深度復元を確認した。
  - [x] Screenと派生Screen・ScreenshotScreenDetectorのcontextは必須にする。未指定の利用はテストのみで、実runtimeは常に渡し、後から配線する経路もなかったためNoneと未設定チェックを削除する。テストはfake contextを注入し、検出Screenで同じcontextを使って操作することを確認する。rng=Noneはstatefulな既定乱数源への委譲なので維持する。account state・停止callable・検出predicateのstatelessな既定値は共有できる。region/value/template等の主要入力は位置指定、warp/clear/message/復元optionは操作policyや同型値の識別のためキーワード指定を維持する。
  - [x] 先頭への復元を明示するためsourceの差し戻しAPIをprepend/prepend_manyに改名し、protected helperと復元option・全呼び出し・fake・設計資料を揃える。旧名は維持せず、独自sourceの移行方法をSniffer設計へ記録する。名前だけの新規テストは追加しない。
  - [x] 単一prependも先頭復元へ統一し、複数messageの復元はprotectedな一括helperへ委譲する。Home/Matchの複数復元ループを移行し、通知の内部順序とstep整列を維持する。末尾追加の旧契約からの移行はSniffer設計へ記録した。
  - [x] 名前待機helperは一括差し戻しで読み取った列を未読列の前へ戻し、差し戻し済み未読messageがあっても順序を維持する。標準queueは全件の予算確認後に追加し、上限違反で部分追加しない。独自sourceにprepend_manyの実装が必要となる影響はSniffer設計へ記録した。
  - [x] Sniffer名前待機helperの差し戻し失敗は意図的に最初の例外で打ち切る。後続messageだけを戻すと欠落した列をqueueに残すため、復旧せず例外を伝播してRPAを終了する。
  - [x] `goto_log()`は空文字・ASCII英数字と`-`/`_`以外を遷移前にscreenshot付き不正引数例外で拒否し、入力値を例外・通常ログへ含めない。基本・視点指定・匿名化形式に対して構造や実在は検証しない。URLのpercent-encodeは維持し、通常のIDのURLは変えない。以前受理した不正文字の拒否は公開API設計へ記録した。
  - [x] `ScreenContext.request_stop`はstatelessな無処理関数を直接デフォルトにし、falsey callableを置き換えずawaitする。停止処理の失敗・cancellationは元の例外を伝播する。明示的な`None`指定の廃止は公開API設計へ記録した。
  - [x] `ScreenContext`のbrowser/sourceは役割が異なる主要依存として位置指定を維持する。request_stop・viewport幅/高さ・rng・account_stateは設定/注入点であり、特に同型の幅と高さを取り違えないためキーワード専用にする。第3引数以降の位置指定を廃止する影響と移行方法を公開API設計へ記録した。
- [x] `screens/login.py`: メール送信の再入力間隔・認証コード入力順・ASCII6桁検証・メンテナンス判定・720p同意領域を維持する。HTTP待機はbrowser側のrequest-scoped操作へ委譲し、raw tokenはScreenへ持ち込まない。遷移完了後だけstale化し、正常ログはAPI名だけにする。追加の実装修正は不要と判断した。
  - [x] メール検証のValidationErrorを処理し終えてから診断画像を取得する。診断失敗/cancellationの例外contextに検証入力が残る問題を修正し、traceback・通常ログの非漏洩と元の診断例外の伝播をsynthetic emailで確認した。
- [x] `screens/home.py`: 前処理は告知/報酬の画像判定と既処理検出を維持し、高レベル遷移は画面操作・操作別失敗理由・stale化を区別する。共通のresponse走査とerror.code抽出だけを共有し、状態遷移やtemplate操作は無理に統合しない。入力型は型チェックを信頼する。追加の実装修正は不要と判断した。
  - [x] 入室と大会入場の目的Req/Res走査を共通化する。関連51テストで後続messageを残す停止位置・不整合例外・入室成功時のmessage引き渡しを維持する。選択messageのログ方針は操作ごとに明示し、公開APIは変更しない。
  - [x] 入室と大会入場のresponse error.code抽出・外部JSON構造検証だけをprivate helperへ共通化する。操作別Enumへの変換と未知codeのログは分離したまま維持し、既存51テストで成功・不正構造・拒否・画面復旧等の振る舞いを確認した。公開APIと例外messageは変更しない。
  - [x] 月間チケットのjade検出期限は自身のasyncio.timeoutがexpiredの場合だけ検出エラーへ変換する。browser由来のTimeoutErrorを誤変換せず元の例外を伝播し、診断画像の再取得も行わないことを回帰テストした。
  - [x] `enter_tournament()`のIDもASCII数字6桁へ限定する。Unicode数字を画面操作前に拒否し、active維持と入力値の例外/log非表示を回帰テストする。regexの表記だけを固定するテストは削除した。
  - [x] `join_room()`のID検証をASCII数字5桁へ限定する。Unicode数字を受理して画面操作へ進んでいた問題を修正し、画面操作前の拒否・active維持・入力値の例外/log非表示を回帰テストする。regexの表記だけを固定するテストは削除し、APIの振る舞いで確認する。

### `screens/room/`

- [x] `screens/room/__init__.py`: state/errorの通常exportとRoomScreenのlazy exportを維持する。具体Screenを読むまで画像照合を読み込まない価値があり、一覧と遅延importは既存package testで確認する。新しいwrapperは追加しない。
- [x] `screens/room/state.py`: frozen snapshot、derived host state、active / terminal status の表現を確認する。
  - [x] 最終照合を完了した。playerの変更禁止、入力listの変更からの独立、host/ready変更後の派生値と旧snapshot保持、1/3/4人の満員境界を追加確認した。terminalは最後の部屋情報を維持する既存表現を採用し、docstringへ明記した。追加の構造変更は不要と判断した。
  - [x] 最大人数のPython引数型再検証と対応する型違反テストを除去し、値域検証へ整理した。直接構築での正値・人数・self所属・重複ID・host人数の制約を追加テストし、外部decodeでのboolean拒否と既存のimmutable/derived/terminalテストを維持した。
- [x] `screens/room/_decode.py`: synthetic mapping の strict decode、field error、正値・重複・人数制約の分担を確認する。
  - [x] ready_listの整数列・personsのobject列の型検証を共通JSON helperへ統合した。正値・ready所属はdecode、重複player ID・人数・host/self所属はRoomStateへ維持する。必須field欠落、boolean/float/string・非正値・非object要素の拒否と診断への入力値非漏洩を追加テストし、現行設計との照合を完了した。
- [x] `screens/room/store.py`: instance-local state、snapshot/update/terminal 遷移、message 履歴を保持しないことを確認する。
  - [x] 実装・設計・関連テストの最終照合を完了した。storeが保持するのはinstance-localな最新snapshotのみで、message履歴・response・waiterは保持しない。初期化・同一/変更snapshot・別room拒否・terminal遷移/再初期化拒否と更新の原子性を確認し、現在の確認範囲で追加の実装変更は不要と判断した。
  - [x] ready通知の整数・boolean検証を共通JSON helperへ揃え、正値・所属検証はRoom側に維持した。不正入力時のsnapshot保持、設定・解除、再受信時のidentity/version維持、terminal後の古いready通知の無視を回帰テストで確認した。
  - [x] player updateの不正要素を読み飛ばす予備走査を削除し、decode済みplayerへ既存readyを引き継ぐ順序へ整理した。不正入力時のsnapshot保持、残存者・新規参加者のready、同一更新時のidentity/version維持を回帰テストで確認した。
  - [x] createRoom / joinRoom / fetchRoomの完全snapshotにもOUTBOUND requestを要求し、leaveRoomと方向検証を共通化した。成功・失敗responseと初期化前・active・terminalの組合せで、不整合の拒否とsnapshot identityの保持を確認した。
  - [x] プレイヤー更新と同様、対局開始/kick通知もINBOUNDだけを受理する。方向不整合を状態更新前に拒否し、初期化前/active/terminalのsnapshotを変更しないことをsynthetic messageで確認した。
- [x] `screens/room/errors.py`: operation と reason Enum、未知 server code、例外 message の個人情報非表示を確認する。
  - [x] 既存の例外階層とEnumを維持し、属性での分岐方法をdocstringへ明記した。全理由・全操作で属性保持、上位例外による捕捉、str/reprへのscreenshot内容・未知codeの非漏洩を確認した。server messageを取り込まない既存実装を維持し、設計資料の未使用ROOM_INACTIVEとRoom専用stale派生の記述を現行仕様へ揃えた。
- [x] `screens/room/screen.py`: source drain、逐次操作と事前条件検証、Req/Res と notice の相関、terminal 後 stale、画面消失待機を確認する。
  - [x] 実装・設計・関連テストの最終照合を完了した。初期化・操作前drain、権限/人数/ready検証、response方向/ready要求値、responseと通知の先着順、過去response除外、terminal/kick、画面消失待機、例外/cancellation伝播を確認した。現在の確認範囲で追加の実装変更は不要と判断した。
  - [x] 実ゲーム確認: guestのcallback中にkick通知を受け、その通知がsourceに到着した後のadd_aiがclickせずScreenStaleErrorとなり、同じinstanceのget_stateもScreenStaleErrorで拒否されることをユーザーが確認した。screenshot取得失敗の注入は自動テストで確認済み。
  - [x] add_aiの操作前に古い成功responseをqueueへ置き、click後のAI追加通知だけでは完了せず次のresponseを待つことをEvent同期で確認した。キャンセル後もAI数とactive状態を保持する。過去responseを今回の成功に流用しない既存実装を維持した。
  - [x] 設計資料に残っていた操作lockとrace完全防止の記述を修正した。現行の並行呼び出し非対応・操作前drainと条件検証・検証後のresponse/notice確認を明記し、チェック項目も同方式へ揃えた。既存の最新権限・過去response除外・通知先着・kick中断テストと照合した。実装変更は不要と判断した。
  - [x] guestのjoinRoom→開始通知→画面消失確認でscreenshot取得失敗・キャンセルが起きる経路を追加テストした。元の例外伝播、MATCH_STARTED/version保持、clickなし、以後のAPI拒否を確認し、既存finallyを維持した。wait_for_state_changeのループ内で重複する初期化検証だけを除去し、入口の検証は維持した。
  - [x] 操作拒否responseのerror object/code検証を共通JSON helperへ揃え、ScreenInconsistentMessageErrorのcauseへMessageDecodeErrorを保持する。不正object・欠落code・boolean/string/float/nullの拒否、入力値非漏洩、screenshotとWAITING状態の保持をleaveの既存テストへ統合した。正常な未知codeの処理は維持する。
  - [x] runtimeがbefore_callback完了後だけcallbackを実行するため、重複する初期化フラグ・検証helper・全呼び出しを削除した。hook前のAPI拒否だけを固定していた5ケースも削除した。snapshot未取得は_get_room_stateで検出し、hookの成功・失敗・キャンセルとRoom全APIの既存テストを維持する。
  - [x] terminal検出時にscreenshot取得が失敗してもstale確定を失わないよう、_ensure_waiting_stateの順序を修正した。add_aiの操作前drainでkickを検出する回帰テストで、元の取得失敗の伝播・click/受信待機なし・以後のAPI拒否を確認した。実ゲーム確認も完了した。

### `screens/match/` の基盤

- [x] `screens/match/__init__.py`: public state/event/operation 型の export、lazy export の要否、union の網羅性を確認する。
  - 値型は定義元と同一objectを通常exportし、`MatchScreen`だけを遅延importする現状を維持する。新規processで値型import時に画像依存・Screen・protocol生成物を読み込まないことと、Screenのlazy cacheをテストした。event / operation / Fuluのunionは現在のconcrete variantを明示列挙しており、内部specificationはexportしない。
- [x] `screens/match/types.py`: `Seat` / `Tile` の型と runtime validator が全入口で一貫して使われることを確認する。
  - 外部入力はJSON helperで型を確認してから共通validatorへ渡す。内部での直接`Tile()`構築は定数または検証済み牌からの赤五変換に限られるため維持する。不正牌の例外には入力値を表示せず、形式だけを示すよう変更し、live / restoreのcause chainもテストした。値域・戻り値・例外型は維持する。
- [x] `screens/match/_common.py`: tile 正規化・並び順・鳴き条件の共通化が domain invariant に限られることを確認する。
  - 赤五の同種判定・牌順・順子・上家判定だけを共有する現状を維持する。state・I/O・lifecycle・失敗変換を持たず、event / materializer / reducerの既存テストで異なる牌・人数・鳴き条件を確認する。追加の層やwrapperは作らない。
- [x] `screens/match/_decode.py`: field wrapperだけのmoduleは削除し、event/operationで共通JSON helperを直接使う。取得キーのnameを診断にも使い、欠落や型不正を既定値へ変換しない。
- [x] `screens/match/_metadata.py`: human / robot / seat / rank decode と match metadata の不変条件を確認する。
  - session accountをhuman listへ必須化し、通常robots・VS_AI補完のどちらでも自分をCPUにしない。空のhuman nicknameは初心段位でもdecode時に拒否し、`is_cpu`の誤分類を防ぐ。正常な三麻・四麻・大会のsynthetic metadata、既存CPU経路、参加者・rank不整合、Screenでのscreenshot/cause保持をテストした。大会wire形式と特殊mode識別の未確認事項は既存test-planに残し、今回のsynthetic確認を実通信確認の代用にしない。
- [x] `screens/match/_action.py`: live / restore adapter、deobfuscation、API 名と action 名の対応、未知 action の失敗を確認する。
  - encoding差はadapter内で解消し、同じevent decoderへ渡す現状を維持する。未知action・不正base64/protobuf・event fieldの失敗を成功へ変換しない。必須fieldの欠落/null、liveのAPI名・direction、不正牌のcause非表示を追加テストし、既存のlive/restore同値性と未知protobuf field許容を回帰確認した。
- [x] `screens/match/state.py`: immutable snapshot、四麻・三麻、round state、event 列、version の不変条件を確認する。
  - `RoundState`の局情報の値域、人数に対する親・未解決対象seatの所属、同一seatのliqi / wliqi排他性をconstructorでも検証する。`MatchState`のself seatはhumanを要求する。従来受理していた不整合な直接構築・replaceは`ValueError`で拒否するが、正常snapshotと引数・fieldの契約は維持する。
  - `test_state.py`をRoundState / MatchState / rank・playerの対象別に構造化し、三麻・四麻のseat境界、値域、既存の配列長・identity・version・step末尾検証、frozenと以前のsnapshot保持を確認する。Fuluの既存テストは維持し、同じ仕様の任意値違いだけのテストは追加しない。
  - stateはI/O・runtimeへの依存とログを持たず、rank・participant・牌・event・operationはimmutableな値として保持する。検証済みSeat / Tileは再検証せず、event全履歴の整合性・versionの単調増加・terminal遷移はreducer側へ残す。元のsnapshotを持たないconstructorへ履歴検証を重複させない。
  - `None`は未取得ツモ牌・未解決対象なし・候補なしを表す必須nullable fieldで、便宜的なdefaultはない。既存dataclassの位置指定を維持し、多数のfieldは既存の呼び出しどおり名前を付けて構築する。引数指定の強制変更や追加のDTO・抽象化は行わない。wire schema・生成物・画像資産への変更はない。
- [ ] `screens/match/store.py`: live と restore の同一 reducer、atomic restore、step reorder、rollback 禁止、状態更新の責務境界を確認する。
  - [x] 局中のstep検証をapply_eventの分岐前に集約した。不連続なstepは`ValueError`で拒否し、診断は期待値と受信値を示す。次局開始のstep 0は専用経路で検証する。
  - [x] 局中のstep重複・巻き戻り・欠落でsnapshotを保持し、正しい次のstepを適用すると履歴とversionが一度だけ進むことをstoreの回帰テストで確認した。
  - [x] 初局と次局で局状態の構築を共有し、河・副露・北抜き・局内フラグの初期値を一か所で定義する。履歴と世代は各開始経路で決め、候補生成が成功してからsnapshotを更新する。
  - [x] 次局の候補生成に失敗した場合は前局のsnapshotを保持する。修正した入力を適用した時点でversionとgenerationを一度だけ進めることを回帰テストで確認した。
  - [x] storeの初期化でも、対局開始イベントがあれば初局step 1、なければstep 0を要求する。不整合では初期状態を確定せず、正しい入力で再試行できる。Screenはmetadataの到着前にも不整合を検出するため受信時の検証を維持する。
  - [x] 局終了後は次局開始だけを受理する。連番でも終了済みの局へのイベントを拒否し、直前のsnapshotを保持する。続く正しい次局ではgenerationとversionを進める。
  - restoreと再同期の実装は現行のScreen／storeに未接続。liveのstep整列はScreenが受信キュー上で行い、storeは適用時に連番を検証する。restore時のatomic commitと巻き戻り防止は既存のテスト計画に残す。
- [ ] `screens/match/screen.py`: bootstrap、fresh/recovery 判定、message buffering、callback lifecycle、画面操作が一つの責務へ混在していないか確認する。
  - [x] `wait_for_state_change()`はキューを読む前に、保持中のsnapshotを基準に引数を検証する。別対局と同versionで内容の異なるsnapshotの拒否時に、未読イベントと現在のsnapshotが保たれることを確認した。
  - [x] 打牌操作中に異なる牌や座席の打牌を観測した場合は操作エラーにする。観測した打牌は履歴と河に反映し、追加クリックは行わないことを確認した。
  - [x] 次局イベントの適用後に画面確認が中断された場合は、次の状態取得で画面確認を再開し、次局イベントを二重適用しない。
  - [x] 終局通知の待機をキャンセルしたとき、先読みした複数の復帰メッセージを同じ順序で差し戻し、終局確認前のScreenとsnapshotを利用できることを確認した。
  - [x] 局結果画面の待機中に先読みした復帰メッセージも終局通知と同じ列に保留し、後続の進行イベントとともに受信順で差し戻す。
  - [x] 局終了後の遷移待ちで終局通知より早く受信した復帰メッセージを保留し、受信順でキューへ戻す。終局確認後に同じメッセージを次の画面へ渡すことを確認した。
  - [x] 対局情報が後着する初期化でも、初局イベントの打牌候補と受信時刻を保持する。受信時刻が異なる合成メッセージで確認した。
  - [x] 初期化独自の期限だけを画面画像付き不整合例外に変換する。受信側のTimeoutErrorと呼び出し側の期限切れでは画面画像を取得せず、元のエラーを伝播することを確認した。
  - [x] `NotifyGameEndResult`は受信方向のNoticeを要求し、誤った種別・方向では対局終了を記録する前にscreenshot付き不整合例外にする。
  - [x] 結果画面の先読みでは正しい受信通知だけを保留し、不正な通知を発見した時点で通常の不整合処理へ渡す。
  - [x] イベント報酬通知も受信方向のNoticeを要求する。結果確認後の探索が不整合で中断しても、次画面のメッセージを受信順で引き渡す。
  - [x] live actionの欠落stepを受信待機中にキャンセルされたら、保留中のactionを受信順で一括差し戻しし、キャンセルを伝播する。呼び出し側の期限満了後にキューとsnapshotが保たれることを確認する。

`screen.py` と `store.py` は大きいが、行数だけでは分割しない。分割する場合は、独立した不変条件、
異なる lifecycle、または単独でテストする価値のある境界を先に示す。

今回確認した基盤5ファイルには便宜的な`None`デフォルトがなく、mutable stateも所有しない。
validator / decoder / sort keyの主要入力は位置指定、`is_preceding_seat`の基準seatと人数、
actionのencoding policy、participant索引の診断用kindは意味を識別するためキーワード専用を維持する。
metadataのfrozen DTOと共有CPU rankはimmutableであり、通常のlog / 例外へmetadataを出力しない。
wire schema・生成物・画像資産への変更はない。`store.py` / `screen.py`および
concrete event / operationの全観点レビューは後続として未完了のまま残す。

### `screens/match/event/`

- [x] `event/__init__.py`: `MatchEvent` の13型はconcrete eventと一致し、reducerとScreenの分岐は`assert_never()`で網羅性を型検査する。公開の補助値型はunionに含めない。
- [x] `event/_base.py`: 共通baseは`action_step`と非負の検証を持ち、13型すべてが検証を呼ぶ。種別は具象型で区別する。
- [x] `event/_constants.py`: 局風・ドラ表示牌数・残り枚数の上限をeventとsnapshotで共有する。鳴きの通信配列長は各デコーダ固有の定数として配置する。
- [x] `event/start_match.py`: 対局開始イベントのstep 0制約はコンストラクタで保証する。従来は直接構築で受理された正のstepを`ValueError`で拒否する。最初の局の履歴にのみ含まれる役割と、デコード時の既知フィールドの拒否は既存の契約に従う。
- [x] `event/new_round.py`: 配牌順を直接構築時にも検証する。局情報、点数配列の人数、ドラ表示牌数の検証を確認した。
- [x] `event/zimo.py`: 残り枚数とドラ表示牌数はeventで検証し、非公開ツモ牌はdecode時に`None`へ変換する。自他の公開範囲、stepの連続性、参加seatと嶺上ツモの判定は直前の状態を持つreducerで検証する。現行の責務分担を維持し、暗槓直後の別seatのツモを拒否してsnapshotを保持する回帰テストを追加した。
- [x] `event/dapai.py`: 打牌のドラ表示牌数は直接構築・デコードとも最大5枚とし、超過は`ValueError`で拒否する。空は更新なしを表す。立直とダブル立直の排他性はeventで保証し、自家のツモ切りと手牌の照合はreducerが行う。立直成立情報は後続イベントで扱う。
- [x] `event/liqi_success.py`: 通信の点数と`failed`を保持し、供託は非負を要求する。通信上のseatの値域はデコード時に、実際の参加人数との対応はreducerで検証する。値型の境界を回帰テストで確認した。
- [x] `event/chi.py`: eventは赤五を五として順子を判定し、牌の赤五表現を保持する。デコーダは消費牌の取得元を検証し、reducerは四麻・上家・直前打牌との対応を検証する。現行実装を維持し、赤五と不正な取得元の回帰テストを追加した。
- [x] `event/peng.py`: デコード時に取得元を確認し、eventで赤五と黒五を同種と判定する。reducerは手牌消費と直前打牌を照合し、取得牌の赤・黒が異なる場合も拒否する。現行実装を維持し、この差を回帰テストで確認した。
- [x] `event/daminggang.py`: 牌と取得元の配列は各4要素を要求し、先頭3枚は鳴いた席の牌とする。4枚の同種判定はevent、直前打牌との照合・手牌消費・嶺上ツモへの遷移はreducerが担う。現行実装を維持し、配列の過不足を拒否する回帰テストを追加した。
- [x] `event/angang.py`: 五は赤五1枚と黒五3枚の並びへ正規化し、直接構築でも同じ並びを要求する。赤五なしの実際の手牌から黒五4枚を消費する処理と、嶺上ツモへの遷移はreducerが担う。現行実装を維持し、直接構築の不正な並びと牌種混在の回帰テストを追加した。
- [x] `event/jiagang.py`: eventは追加牌を保持し、そこから3枚の正規化表現を作る。reducerは既存ポンを照合し、元の取得元と牌を保持して置換し、追加牌を搶槓対象にする。現行実装を維持し、ドラ表示牌数の境界を回帰テストに追加した。
- [x] `event/babei.py`: eventは座席・ツモ切りの有無・ドラ表示牌を保持する。三麻限定の判定、座席別の履歴への追加、補充牌への遷移はreducerが担う。現行実装を維持し、補充牌も北の場合に続けて北抜きできることを確認した。
- [x] `event/hule.py`: 和了者の重複検証をreducerからイベント構築へ移した。直接構築・デコードとも重複を`ValueError`で拒否し、別座席の複数和了は受信順を保つ。参加座席・親・直前の状態との照合と局終了への遷移はreducerが担う。
- [x] `event/no_tile.py`: 聴牌情報と公開手牌を保持する。流し満貫フラグと対象座席の対応はイベント構築時に検証し、矛盾を`ValueError`で拒否する。牌山・直前打牌・現在の点数との照合はreducerが担う。
- [x] `event/liuju.py`: 既知4種と九種九牌の座席規則を維持する。未知種別は`ValueError`で拒否し、デコード成功時のログが出る前に失敗するため、例外文にフィールド名と整数の種別コードを含める。

各 concrete event は `@final`、`frozen=True`、`slots=True` の方針、`kw_only=True` の必要性、
constructor の runtime invariant、live / restore 双方から同じ object が作られることをまとめて確認する。

13型ともfinal・frozen・slotsを確認した。step・seat・点数などを引数名で区別できる既存の
キーワード専用構築を維持する。liveとrestoreのデコーダは同じevent構築経路を使う。

### `screens/match/operation/`

- [x] `operation/__init__.py`: exportは`MatchOperation`の全具象型、unionと候補型に限り、定義元と同一であることをテストで確認した。
- [x] `operation/models.py`: immutableな操作のunionを維持する。`OperationCandidates`は等しい操作の重複を直接構築時に`ValueError`で拒否する。異なる操作と指定順は保持し、通信からの候補生成では従来どおり最初に現れた操作を残す。
- [x] `operation/_specification.py`: デコード直後の禁止牌と組合せ順をimmutableな内部表現に保持する。取得牌・取得元・ツモ切りなどはイベントと適用後の手牌から確定するため、公開候補への変換はその時点で行う。フィールドを持たない指定も、変換の分岐と文脈の検証に使うため現行構成を維持する。
- [x] `operation/_decode.py`: 必須の`operation_list`は共通JSON helperで検証し、形の不整合は`MessageDecodeError`に揃える。空配列を候補なしとして扱い、正常な組合せ順と未知typeの整数診断を維持する。
- [x] `operation/_materialize.py`: 操作種別ごとに直前イベント、手牌、副露、座席の必要条件を確認して候補を組み立てる。既存の構成を維持し、チーの重複候補を最初の出現順で一つにまとめ、スキップを末尾に置くことを回帰テストで確認した。

`_materialize.py` を分割する場合は、牌操作種別ごとの見た目ではなく、共有 validation と各 operation の
独立した invariant が明確に分かれるかを基準にする。

## `sniffer/`

- [x] `sniffer/__init__.py`: raw / decoded 利用者向け event だけを export し、wire model や backend を漏らさないことを確認する。
  - [x] `Direction`、raw / decoded event とその union だけを export し、wire publication、capture、parser、correlator、decoder、transport、worker、backend を公開しないことを synthetic import test で固定した。
- [x] `sniffer/events.py`: raw bytes と decoded JSON-compatible body、timestamp、direction の immutable 契約を確認する。
  - [x] raw / decoded event は `frozen=True, slots=True` の値 object とし、raw bytes、timestamp、direction、decoder が作る JSON-compatible body を保持する。属性の再代入を拒否する契約を synthetic test で固定した。
- [x] `sniffer/playwright.py`: listener 登録解除、binary frame 限定、bounded queue、connection/capture sequence を確認する。
  - [x] `queue_size` は `int` 型注釈を前提とし、型検査で許容されるbooleanと0以下を生成時に拒否する。容量1の再利用とoverflowをsynthetic testで確認する。
  - [x] `clock` / `connection_id_factory` はstatelessな既定関数を直接デフォルト値とし、falsey callableも注入値として保持する。便宜的な `None` とtruthiness分岐を除去し、frame / close eventで注入結果を確認する。
  - [x] `stop()` はpage / 各WebSocketのlistener解除を一通り試み、単一の失敗はそのまま、複数の失敗は例外groupで報告する。解除失敗で後続listenerのcleanupを飛ばさないことをテストする。
  - [x] connection close時も全listenerの解除を試みて失敗を伝播し、capture側の保持参照を解放する。stopと解除処理を共有し、他のconnectionを維持することと後続stopで二重解除しないことをテストする。
  - [x] WebSocket listenerの部分登録に失敗したら、登録完了済みのlistenerを逆順に解除する。rollback失敗時も残りの解除を試み、元の登録失敗を例外chainに保持することをテストする。
  - [x] `receive()` はqueue待機から再開した時点でも致命的エラーを優先する。frame投入直後のoverflow / text frameを正常受信として返さないことをテストする。
  - [x] page listener登録前の失敗では起動状態を確定せず元の例外を伝播する。起動済みcaptureの同じpage / 別pageへの再startは拒否し、元のlistenerと停止対象を保つ。実装は維持し、回帰テストを追加した。
  - [x] `receive()` の待機中とframe到着後の再開前のcancellationはそのまま伝播し、未受信frameを失わないことをテストする。実装は `asyncio.Queue.get()` への直接委譲を維持する。
  - [x] stop後の再startは拒否し、古いqueue・failure・sequenceを別の監視へ再利用しない。起動前stopとcleanup失敗もterminalとし、標準runtimeは従来どおり起動ごとに新しいcaptureを生成する。
  - [x] `queue_size` は唯一の整数設定として位置指定を許可し、既存のキーワード指定も維持する。2つのcallable注入引数は取り違えを防ぐためキーワード専用とする。内部frame生成helperは文字列を含む複数のmetadataを明示するためキーワード専用を維持し、単一入力のstartやevent emitterの自然なevent/callback順は位置指定のままとする。
  - [x] capture eventはfrozen/slotsの内部値object、queue・sequence・failure・listenerはinstance所有であり、decode・保存・Screen処理を持ち込まない。`None` は未観測failure / 未登録pageを表す。例外messageにはpayloadを出さず、Playwright自体のimportも不要な狭いProtocol境界を維持する。
  - [x] binary限定、connection ID、全connection共通のframe sequence、close通知、queue上限は既存テストで固定されている。追加したlifecycleテストは異なる失敗経路を守るため維持し、位置指定の確認は既存の容量再利用テストに統合した。
- [x] `sniffer/envelope.py`: message kind、request number、Wrapper、API 名の byte-level strict decode を確認する。
  - [x] Request / Responseの2 byte little endian番号は符号なし16 bitの両端を許容し、番号が0 / 1 byteならヘッダー不正とする。実装は維持し、境界テストと既存の非対称byte値のテストで固定する。
  - [x] Wrapperの不正UTF-8名・途中で切れた本文fieldはprotobuf DecodeErrorを原因に持つSnifferDecodeErrorとする。空本文は全kindで許容し、空WrapperのResponseを受理する。実装は維持し、synthetic bytesで回帰テストを追加した。
  - [x] Notice / RequestのAPI名省略・明示的空文字・空Wrapperを拒否し、Responseの非空名を拒否する。Responseの例外messageにAPI名・本文を出さない契約を既存テストへ追加した。未知APIの判定はclient decoderへ委譲し、名前の正規化や推測を行わない。
  - [x] parserは単一bytes入力を位置指定し、helperのlabelは診断用の補助情報としてキーワード専用を維持する。内部envelopeはfrozen/slotsの値objectで、本文とraw payloadを別の役割として保持する。mutable state、便宜的なNone default、async lifecycle、optional dependencyの追加はなく、生成Wrapperによるparseとkind別の検証という分担を維持する。
- [x] `sniffer/correlator.py`: connection/direction/number key、duplicate/unmatched/incomplete exchange の失敗を確認する。
  - [x] `CorrelatedRequestResponse` の同型request / responseは取り違え防止のためキーワード専用にする。単一入力のprocess / connection_closed / CorrelatedNoticeは位置指定を維持し、ObservedEnvelopeは型・役割の異なる観測metadataを保持する内部値objectとして現状を維持する。
  - [x] pendingはinstance所有で、Noticeは即時出力、Requestだけを保持し、対応付け時・close・stopで解放する。decode・配送・Screen処理や履歴保存は持たない。便宜的なNone defaultはなく、processのNoneはRequest保留、popのNoneは対応Requestなしを表す。payload本文は例外messageに含めない。テストは各失敗経路を維持し、既存ケースへ状態保持・解放の確認を統合した。
  - [x] connection closeは対象connectionの両方向のpendingだけを解放し、他connectionは正常に対応付けできる。stopは全connection・両方向を解放し、未完了件数を報告する。再close / stopと解放済みRequestへのResponse拒否も既存テストの補強で確認した。
  - [x] connection・番号の不一致と同方向Responseの拒否では元のpending Requestを消費せず、正しいResponseとの対応付けに保持する。実装は維持し、未対応Responseの回帰テスト追加と既存direction mismatchテストの補強で固定した。
  - [x] 同一connection・direction内の異なる番号は逆順のResponseでも独立して対応する。完了済み番号への重複Responseは拒否し、新Requestによる番号再利用では古いRequestを再使用しない。実装は維持し、回帰テストを追加した。
- [x] `sniffer/publication.py`: schema version、base64 validation、sequence metadata、unknown field rejection を確認する。
  - [x] 全sequence fieldの0拒否と有効な最小値、request numberの0 / 65535受理と-1 / 65536拒否をJSON受信経路で確認した。既存の値域制約を維持し、境界値テストを追加した。
  - [x] 未知fieldの拒否を両kindで確認した。kind欠落・未知値は本文が既知の形でも種別を推測せず拒否する。既存テストを拡張し、実装は維持した。
  - [x] 3つのpayload fieldでbase64の空文字・改行・padding不足・非ASCII文字の拒否を確認した。全byte値とpaddingの有無を含むJSON往復でpayload保持を確認し、実装は維持した。
  - [x] schema_versionを必須fieldにして、version欠落のJSONを両kindで拒否する。標準publisherはversionを明示して生成する。
  - [x] schema_versionのLiteral検証前に整数型を検証し、JSONのtrue / 1.0をversion 1として受理しない。文字列・未対応整数の拒否も両kindで確認する。
  - [x] modelとunion TypeAdapterの両方で検証エラー文字列の入力値表示を無効化する。各payload fieldのbase64失敗とReq/Res model検証失敗で確認した。構造化errors()の入力保持は別の扱いとする。
  - [x] Req/Resのresponse frame sequenceはrequestより大きいことをmodelで検証し、生成とJSON受信の両経路で同値・逆行を拒否する。連番は要求せず、wall clock逆行は許容する。
  - [x] publication/frame sequenceとrequest numberをstrictな整数fieldにし、JSONの文字列・boolean・floatを整数へ暗黙変換しない。Notice / ReqResの全該当fieldでwire入力をテストした。
- [x] `sniffer/event_adapter.py`: wire publication から raw event への変換境界が decoder と重複せず、bytes 復元を一元化することを確認する。
  - [x] decoderはadapterで復元したbytesを使い、envelope / protobuf解析を担う。publicationのbase64検証とは責務が異なるため維持する。既存の変換テストを両direction・全byte値へ拡張し、payloadとmetadataの保持、Request / Responseの取り違え防止を確認した。
- [x] `sniffer/decoder.py`: descriptor map、Notice/Req/Res body decode、publication/envelope API 一致、未知 API の失敗を確認する。
  - [x] synthetic descriptorを注入し、Noticeとservice methodのRequest / Response型を解決すること、標準decoderとのAPI mapの独立性を確認した。既存実装を維持した。
  - [x] Notice / RequestのAPI名不一致と、Notice / Request / Response各欄のenvelope種別不一致を拒否することを確認した。別種別として有効なpayloadで照合の失敗経路をテストし、実装は維持した。
  - [x] Notice / Request / Responseそれぞれの不正本文をLiqiBodyDecodeErrorとして拒否し、原因のDecodeErrorを保持することを確認した。有効な空本文はscalar既定値と未設定messageを区別してdecodeする。既存テストを補強し、実装は維持した。
  - [x] 番号0の正常decodeとpublication / Request / Responseの各番号不一致の拒否を確認した。Response番号0を既定値へ置き換えていたテストhelperを修正し、既存の番号照合テストを拡張した。decoder実装は維持した。
- [x] `sniffer/stream.py`: restart、gap、rollback、途中参加を区別し、欠落を補完したふりをしないことを確認する。
  - [x] Notice / ReqResと複数connectionの混在でもpublication番号で連続性を判定する。frame番号の飛び・巻き戻りを許容し、frameが連続でもpublication欠落は拒否するテストを追加した。実装は維持した。
  - [x] 先頭 / 途中参加ともgap・重複・巻き戻りの拒否でstream ID・最終番号・途中参加状態を保持する。欠落後の後続も拒否し、実際に次番号を受け取った場合だけ進むことを既存テストへ追加した。実装は維持した。
  - [x] stream ID変更を番号の重複・連続・欠落より優先して再起動と判定する。先頭 / 途中参加とも拒否時の状態保持と元streamの次番号による進行を既存テストの拡張で確認し、実装は維持した。
- [x] `sniffer/message_queue.py`: message 件数と payload byte の両上限、put-back 順序、overflow の明示失敗を確認する。
  - [x] capacity / max_payload_bytesはint型注釈を前提にboolと0以下を拒否する。Trueを上限1として受理していた箇所を修正し、既存の入力検証テストへboolean・負数を追加した。
  - [x] get / get_nowaitとも差し戻し順を優先し、未読・新着messageの到着順も保持することを確認した。既存の差し戻しテスト2件を混在ケースへ統合し、実装は維持した。
  - [x] getの空待機中とenqueue直後・再開前のキャンセルを確認した。CancelledErrorを伝播し、未読messageとbyte上限を保持し、取り出し後は容量を再利用できる。実装は維持した。
  - [x] Req/Resは両payloadの合計byteで単体上限を判定することをenqueue / prependで確認した。Noticeとの混在、getによる容量解放、prependによる再計上も確認し、実装は維持した。
  - [x] enqueue / prependに保持したmessageが両経路の件数・byte上限へ算入されることを確認した。overflow後も既存messageを保持し、取り出し後に容量を再利用できることを既存テストの統合・拡張で確認した。実装は維持した。
- [x] `sniffer/worker.py`: capture -> envelope -> correlation -> publication の順序と、stop 時 pending request の失敗を確認する。
  - [x] connection closeは対象のpendingだけを解放し、他connectionの同番号ReqResは対応できる。再closeと閉じた側の遅延Response拒否も既存テストへ統合し、実装は維持した。
  - [x] Request保留中のcapture待機をrunのキャンセルで中断し、続くstopが未完了を報告・解放することを確認した。再stopの成功とpublish未呼び出しも既存の停止テストへ統合し、実装は維持した。
  - [x] publish待機中は後続captureを消費せず、runのキャンセルをpublishへ伝播し、再試行しないことを同期用Eventで確認した。実装は維持した。
  - [x] Request保留中にheartbeatとNoticeが挟まっても対応付けを維持する。heartbeatをpublishせずNoticeを即時publishし、Response到着後にReqResを出力してpendingを解放することを既存テストへ統合した。実装は維持した。
  - [x] decode失敗と未対応Responseによるcorrelation失敗でrunが停止し、publishを呼ばず後続captureを未消費で残すことを確認した。既存のdecode失敗テストを拡張し、実装は維持した。
  - [x] Notice / ReqResのpublish失敗でrunが元の例外を伝播し、再試行せず後続captureを未消費で残すことを既存テストの拡張で確認した。実装は維持した。
  - [x] 注入したcorrelatorを真偽値で置き換えず、Noneの場合だけ既定instanceを生成する。falseyなinstanceへRequestが保留され、stopで未完了を検出できる回帰テストを追加した。
- [x] `sniffer/runtime.py`: context・publisher・capture・worker の開始順、逆順 cleanup、失敗伝播を確認する。
  - [x] 正常stop後も新しいresourceを取得して再起動し、前回のresourceを再実行・再cleanupしないことを既存の再起動テストへ統合した。実装は維持した。
  - [x] worker / capture / publisher / contextすべての停止失敗でも全cleanupを実行し、全例外をチェーンに保持することを確認した。再stopで二重cleanupせず、runは未起動として拒否する。実装は維持した。
  - [x] 起動失敗とcleanup失敗が重なると起動例外が失われる問題を修正した。両例外をBaseExceptionGroupで保持し、bind / capture startの失敗・キャンセルと複数cleanup失敗でcontext解放まで確認した。
  - [x] worker実行中の例外をrunがそのまま伝播し、続くstopで全resourceを一度ずつcleanupすることを確認した。停止後のrun拒否も回帰テストへ含め、実装は維持した。
  - [x] bind / capture start失敗後に同じbackendを再起動し、factoryから新しいresourceを取得して配線・run・cleanupできることを確認した。失敗した起動のworkerを実行・停止せず、古いresourceを再cleanupしないことも確認し、実装は維持した。
  - [x] 4種のfactoryを引数のデフォルト値へ直接指定し、None分岐をなくした。falseyなcallableも保持し、注入先への引数・起動・run・cleanupを回帰テストで確認した。
  - [x] bind / capture start待機中の起動タスクをキャンセルし、capture→publisher→contextのcleanupとCancelledError伝播を確認した。未起動状態でのrun拒否とstopの二重解放防止も確認し、実装は維持した。
  - [x] 各factoryの失敗時に後続生成を止め、生成済みresourceだけをcleanupすることを確認した。元の例外の伝播、失敗後のrun拒否とstopでの二重cleanup防止もテストし、実装は維持した。
  - [x] worker / capture / publisher各stopの単独失敗でも残りを逆順にcleanupし、元の例外を伝播する。失敗後の再stopでcleanupを繰り返さないことも既存テストへ統合し、実装は維持した。
- [x] `sniffer/zmq.py`: PUB/SUB topic、bind/connect、IPv6、socket/context cleanup、multipart validation を確認する。
  - [x] bind / connect失敗後に新しいsocketを取得して再試行し、送受信・停止できることを確認した。失敗socketを再利用・再closeせず、contextの所有と解放はruntimeへ委ねる。実装は維持した。
  - [x] bind / connect / option設定失敗にclose失敗が重なる5経路を既存テストへ追加した。元の設定例外をチェーンに保持し、以後の送受信拒否と二重close防止を確認した。実装は維持した。
  - [x] recv_multipartの失敗・キャンセルをそのまま伝播し、受信済み番号と途中参加状態を保持することを確認した。失敗後も重複を拒否し、次番号の受理とstopが可能である。実装は維持した。
  - [x] 送信失敗テストを成功後の失敗・キャンセルへ拡張した。元の例外を伝播し、失敗時に番号を進めず、後続の成功送信JSONが連番・同じstream IDで返り値と一致することを確認した。実装は維持した。
  - [x] subscriber経由のgap検出テストを重複・巻き戻り・再起動へ拡張した。各例外を区別して伝播し、拒否後も元streamの次番号を受理して途中参加状態を保持することを確認した。実装は維持した。
  - [x] publisher / subscriberのclose失敗でも停止済み状態を保持し、元の例外を伝播することを確認した。再stopでcloseを繰り返さず、以後の送受信を拒否する。実装は維持した。
  - [x] 二重bind / connectをsocket追加生成なしで拒否して元の接続を維持すること、stopを繰り返してもcloseは1回で停止後の送受信を拒否することを正常系テストへ統合した。実装は維持した。
  - [x] 不正JSONと未対応schema versionのValidationError伝播を確認した。正常受信後に不正な次番号を拒否してもstream番号を進めず、次の正常な同番号publicationを受理する。実装は維持した。
  - [x] bind / connect失敗テストをIPv6・SUBSCRIBE設定失敗へ拡張した。元の例外を伝播し、socketをlinger=0で一度だけ閉じ、送受信可能な状態を残さないことを確認した。実装は維持した。
  - [x] 空・1part・3partと不一致topic（接尾辞付きも含む）の拒否を確認した。正常JSONを使ってtopic検証を分離し、不正受信でstreamを初期化せず後続の正常publicationを受理できることを既存テストへ追加した。実装は維持した。
- [x] `sniffer/client_runtime.py`: receive -> stream validation -> raw adapter -> protobuf decode -> observer -> queue の順序を確認する。
  - [x] 接続失敗時に元の例外を伝播し、readyを通知せず受信・decode・observer・queueへ進まずsubscriberを停止することを既存テストへ追加した。実装は維持した。
  - [x] 実decoder・queueのReqRes統合テストで本文・raw bytes・観測時刻を両側で区別して保持し、observer→queueへ同一eventを配送することを確認した。Noticeと共通の配送確認をhelperへ整理し、実装は維持した。
  - [x] synthetic Noticeを実decoder・queueへ通し、本文decodeとraw bytes・観測情報の保持、observer→queueへの同一event配送を確認した。実装は維持した。
  - [x] decode失敗 / 受信キャンセルとsubscriber停止失敗が重なる場合、元の原因を例外チェーンに保持することを確認した。停止試行は1回で、observer・queueへ進まない。実装は維持した。
  - [x] wait_until_readyは接続完了まで待機し、接続待機中のキャンセルではreadyを通知せず、受信せずsubscriberを停止することをEventで同期して確認した。実装は維持した。
  - [x] 正常受信後のreceive失敗とstream gapで元の例外を伝播し、再受信・追加decodeを行わずsubscriberを停止することを確認した。observer / queueの処理済みmessageも保持される。実装は維持した。
  - [x] decode失敗で元の例外を伝播し、observer・queueを呼ばず後続publicationを未受信で残してsubscriberを停止することを既存テストへ追加した。実装は維持した。
  - [x] 実queueの件数 / byte上限でoverflowを起こし、例外伝播・後続受信停止・subscriber停止を確認した。投入前のobserver呼び出しと保持済みmessageの保存も確認し、実装は維持した。
  - [x] observer失敗時は元の例外を伝播し、queue投入と後続受信を行わずsubscriberを停止することを確認した。decode済みmessageをそのままobserverへ渡すことも確認し、実装は維持した。

Sniffer の各段は異なるデータ完全性を守るため、ファイル数だけを理由に大きな service へ統合しない。
統合候補は、失敗分類と synthetic unit test の境界を維持できる場合だけ検討する。

## `yostar_email/`

- [x] `yostar_email/__init__.py`: optional integration の公開 surface と boto3 非依存 import を確認する。
  - [x] parser、provider Protocol、メール例外の4 exportが定義元と同一objectであることを確認した。新規processでboto3 / botocore / S3型stubのimportを禁止してもpackageを利用でき、S3 moduleを読み込まない回帰テストを追加した。既存実装を維持した。
- [x] `yostar_email/constants.py`: sender、subject、期限などの値と調査根拠を確認する。
  - [x] 件名のcodeをASCII 6桁に限定し、LoginScreenの入力条件へ揃えた。Unicode数字・桁数・空白・前後文字の拒否と期限境界をsynthetic MIMEで確認した。送信元・件名の既存値と30分の受理期間を維持した。有効期限30分は認証メール本文の記載に基づく（2026-10-06ユーザー補足）。送信元・件名の調査根拠の未記録と期限の根拠を[設計資料](../design/yostar-email.md)へ明記した。
- [x] `yostar_email/errors.py`: 利用者が再試行可否を判断でき、secret を message に含めない例外階層を確認する。
  - [x] 不正メールと未着を共通baseで捕捉でき、型で区別できる既存階層を維持した。例外docstringと[設計資料](../design/yostar-email.md)へ再試行条件を明記し、未着以外の例外・キャンセルの一度だけの伝播とstr / reprへのメール情報・S3設定の非漏洩を回帰テストで確認した。
- [x] `yostar_email/provider.py`: `VerificationCodeProvider` が実際の公開差し替え点として最小であることを確認する。
  - [x] 2つのasync methodと削除optionだけのProtocolを維持した。継承しない独自providerを型付きconsumerへ渡し、両APIの戻り値と削除optionの省略・明示指定をpytest / tyで確認した。docstringと[設計資料](../design/yostar-email.md)へ構造的な差し替え方法と責務を明記した。
- [x] `yostar_email/email.py`: MIME sender/recipient/subject と受信日時の strict validation、code/email/body 非漏洩を確認する。
  - [x] 最終確認でSubjectの不正base64文字を無視して受理する問題を修正し、厳密なbase64検証を追加した。日時はMIME Dateではなくreceived_atを使用する設計を明記し、Dateの欠落・不正・未来の値に左右されない有効・期限切れを確認した。現行の確認範囲を完了した。
  - [x] MIME構造defectを無視して件名からコードを取得・削除対象にする問題を修正した。全partの構造defectを確認し、header/body区切り不正・multipart境界欠落の拒否と正常なmultipartの受理をコード取得・削除条件の両経路で確認した。
  - [x] 不正charsetの件名がparserの補正で受理される問題を修正した。Subjectのdefectを確認し、raw headerのencoded wordを宣言charsetで検証する。不明charsetと指定charsetでdecodeできないbytesをコード取得・削除条件の両経路で拒否する回帰テストを追加した。
  - [x] 同じtzinfo内でUTC offsetが変わると壁時計の差で期限を誤判定する問題を修正し、UTCへ変換して実経過時間を求める。synthetic timezoneでoffset変更時の有効・期限切れ・未来の3経路を回帰テストした。
  - [x] now / received_atのtzinfo存在だけで日時を受理する問題を修正し、utcoffsetが未定義なら減算前にValueErrorで拒否する。両引数のtzinfo欠落・offset未定義、例外への情報非漏洩、異なる固定UTC offsetでの有効・期限切れを確認した。
  - [x] 構文不正なToをparserの補正結果で受理する問題を修正した。単一headerかつdefectなしを要求し、閉じ括弧欠落をコード取得・削除条件の両経路で拒否する回帰テストを追加した。
  - [x] 構文不正なFromをparserの補正結果で受理する問題を修正した。Fromは1 headerかつdefectなしを要求し、欠落・重複・複数送信元・閉じ括弧欠落の拒否と正常な表示名付き送信元の受理を確認した。削除条件は宛先・件名による既存判定を維持する。
  - [x] To headerの重複時に複数headerをまとめて宛先として受理する問題を修正した。欠落・重複をコード取得・削除条件の両経路で拒否し、単一To内の複数宛先は維持する。header名の大文字小文字によらない拒否も回帰テストで確認した。
  - [x] Subject headerが1つの場合だけ件名を照合し、重複時に先頭の件名だけでコードを取得・削除対象にする問題を修正した。欠落・重複とheader名の大文字小文字によらない拒否をコード取得・削除条件の両経路で確認した。
  - [x] VerificationEmailの全fieldをreprから除外し、repr / strと通常ログへの送信元・宛先・コードの漏洩を修正した。synthetic MIMEで非漏洩とコード取得・削除条件判定の維持を確認した。
- [x] `yostar_email/s3.py`: boto3 遅延 import、候補順、polling 条件、任意削除の対象制約、client lifecycle を確認する。
  - [x] 実装・関連テスト・設計資料の最終照合を完了した。現在の確認範囲で追加の実装変更は不要と判断し、yostar_emailの関連pytestとRuff・format・tyを再確認した。
  - [x] poll_intervalの重複するisfinite検証を除去し、正数・有効期限未満の比較でNaN・無限大も拒否する。極端に大きい整数でOverflowErrorが出る経路をValueErrorへ修正し、既存の不正値テストへ追加した。
  - [x] closeとメール取得のshield・キャンセル待機処理を_await_operationへ共通化し、処理側のCancelledError保持と呼び出し側の再キャンセル耐性を一か所へ整理した。既存の失敗・キャンセル・解放テストで動作を維持した。
  - [x] thread終了待ち中の再キャンセルで内部生成clientを解放し損ねる問題を修正した。終了待ちをshield付きhelperへまとめ、close中も終了を待つ。生成・処理のキャンセルテストを再キャンセルの有無へ拡張して確認した。
  - [x] 内部生成clientが解放されない問題を修正し、取得呼び出しの成功・失敗・キャンセルでcloseする。注入clientは利用者所有としてcloseしない。生成・処理中のキャンセルはthread終了を待って解放し、close失敗と処理失敗の原因も保持する。所有・失敗・キャンセルの回帰テストを追加した。
  - [x] 取得したcode・受信日時のtuple添字参照を名前付き変数へ展開し、削除後の期限判定と返却の関係を明確にした。削除なしではcodeを直接返し、tupleは削除後の再検証に必要な場合だけ保持する。
  - [x] 読取前の期限判定を削除なしの候補除外へ限定し、削除ありでは不要なclock取得とis_current状態を除去した。コード取得前・削除後の期限検証は維持し、既存の取得中・削除中の期限境界テストで確認した。
  - [x] clock取得と候補生成の入口で日時をUTCへ正規化し、並び替え・期限判定ごとの変換重複を整理した。内部候補・期限helperのUTC前提を明記し、既存の時刻巻き戻り・期限境界テストで動作を維持した。
  - [x] 任意削除中に取得済みcodeが期限切れになる経路を修正した。codeと受信日時を保持し、削除後の返却前に期限を再検証する。clock取得・offset検証の重複を_current_timeへ整理し、先頭の検証も維持した。
  - [x] 取得前の期限判定を各候補の処理時点のclockへ変更した。一覧取得中に期限へ達した候補を削除なしでは読まず除外する回帰テストを追加し、先頭のclock検証・本文取得後の再検証は維持した。
  - [x] 本文取得中の時間経過で期限切れになったメールをcodeとして返す問題を修正した。取得後のclockで期限を再検証し、削除optionの有無とも未着例外を返す回帰テストを追加した。期限切れメールの任意削除は既存条件を維持する。
  - [x] 削除ありで有効code・削除候補を取得した後の本文取得失敗でも、元の例外を伝播し、後続読取・削除・polling再試行をしないことを回帰テストで確認した。実装は維持した。
  - [x] 2page目の取得失敗で、先のpageに有効候補があっても部分一覧を使わず元の例外を伝播することを確認した。本文取得・削除・polling再試行へ進まない回帰テストを追加し、実装は維持した。
  - [x] 期限切れメールしかない場合に、削除option有効時は対象を削除しても取得成功とせず未着例外を返すことを確認した。削除なしでは読取も行わない回帰テストを追加し、実装は維持した。
  - [x] Body.readのbytes返却契約を信頼し、冗長な型検証と一時変数を除去した。closing内で直接返却し、read / closeの成功・失敗4経路を既存テストで確認した。
  - [x] ObjectTypeDefの型契約に従いKey / LastModifiedの冗長なisinstanceをNone判定へ整理した。欠落・UTC offset未定義・prefix外の除外は維持し、field欠落時の読取・削除防止と有効候補の取得を回帰テストで確認した。
  - [x] _list_objectsの戻り値・蓄積listをAnyからtypes-boto3のObjectTypeDefへ変更し、候補選択まで型情報を保持する。TYPE_CHECKING内のimportで実行時依存を増やさず、既存pytestとtyで確認した。
  - [x] IsTruncatedはboto3の型契約を信頼し、実行時の型検証と専用テストを削除した。正常なpage継続・終了は既存の一覧取得テストで確認する。
  - [x] falseyな注入S3 clientもfetch / fetch_nowaitでそのまま使用し、内部clientを生成しないことを回帰テストで確認した。注入先での一覧・本文取得と削除なしの動作も確認し、既存のNone判定を維持した。
  - [x] client生成失敗をfetch / fetch_nowaitが元の例外のまま伝播し、一度だけ生成を試み、S3操作・polling再試行へ進まないことを回帰テストで確認した。AWS profileの生成関数への配送も確認し、実装は維持した。
  - [x] poll_interval=Trueを1秒として受理する問題を修正し、booleanをValueErrorで拒否する。既存の不正待機間隔テストへTrue / Falseを追加した。
  - [x] 未着によるpolling待機中のキャンセルでCancelledErrorを伝播し、追加のS3アクセスを行わないことをEventで同期した回帰テストで確認した。指定した待機間隔の使用も確認し、実装は維持した。
  - [x] 削除なしの有効code取得後に古い候補を読み続ける処理を終了するよう修正した。不要な読取失敗で取得済みcodeを返せなくなる経路を回帰テストし、既存の候補順テストの読取期待も更新した。削除ありでは全対象の確認を継続する。
  - [x] 削除の最初・途中の失敗で、有効code取得済みでも成功として返さず元の例外を伝播することを確認した。後続削除とpolling再試行をしない回帰テストを追加し、実装は維持した。
  - [x] 一覧APIへのPrefix指定に加えて候補keyのstartswithを確認し、prefix外を読取・削除の候補から除外する。類似prefix・key途中のprefixを削除optionの有無とも拒否し、prefix内の有効メールだけを取得する回帰テストを追加した。
  - [x] 本文のread / close成功・失敗を既存テストの4組合せへ統合した。close失敗を元の例外のまま伝播し、read失敗との同時発生ではread例外をcontextへ保持する。closeは一度で、失敗後に削除しないことを確認し、実装は維持した。
  - [x] LastModifiedのUTC offset未定義を日時候補として受理する問題を修正した。既存のtzinfo欠落の除外と同じく候補から外し、削除option有効時も読取・削除せず、有効なメールの取得を継続することを確認した。
  - [x] 候補順をUTC日時で比較し、時刻巻き戻りで古いメールを先に選ぶ問題を修正した。両候補が有効な状況で実時刻の新しいメールを優先する回帰テストを追加し、synthetic timezoneを既存の期限判定テストと共用した。
  - [x] 注入clockのtzinfo欠落・UTC offset未定義をValueErrorで拒否する。空一覧でもメール未着として扱わず、一覧取得・本文読取・削除を呼ばない回帰テストを追加した。
  - [x] S3候補の期限判定をUTCの実経過時間へ変更し、同じtzinfo内の時刻巻き戻りで期限切れメールを有効と誤判定する問題を修正した。期限切れ候補を読まず、有効なメールだけを取得する回帰テストを追加した。
  - [x] falseyな注入clockが既定clockへ置き換わる問題を修正した。clockのデフォルトへutc_nowを直接指定し、注入値をそのまま保持する。注入clockの時刻でメールを取得し、既定clockを呼ばない回帰テストを追加した。
  - [x] 一覧の空・再出現した継続tokenで取得を繰り返す問題を修正した。欠落・型不正・空文字・同token再出現・cycleを不正なレスポンス値としてValueErrorで拒否し、追加取得・読取・削除を行わない。正常な複数pageの継続token配送と全pageからの最新メール選択も確認した。
  - [x] get_objectのBodyが読み取り後に閉じられない問題を修正し、closingで解放する。読み取り成功・失敗の両経路でストリームのcloseと元の読み取り例外の伝播をprovider経由の回帰テストで確認した。
  - [x] poll_intervalを認証メールの有効期限未満へ制限した。上限はVERIFICATION_EMAIL_EXPIRATIONから取得し、30分ちょうど・超過の拒否と上限直前の受理を回帰テストで確認した。
  - [x] poll_intervalのNaN・正の無限大を受理する問題を修正し、有限の正数を要求する。既存のゼロ拒否テストを負数・NaN・正負の無限大へ拡張し、provider構築時の失敗を確認した。
  - [x] boto3内部の依存不足までextra未導入として誤報告する問題を修正した。欠落module名がboto3の場合だけ導入案内へ変換し、元の原因を保持する。内部依存不足・欠落名不明は同じ例外を伝播する回帰テストを追加した。

## `assets/`

- [ ] `assets/__init__.py`、`assets/templates/__init__.py`: package data のためだけの初期化ファイルとして不要な API を持たないことを確認する。
- [ ] `assets/templates/login/`: `__init__.py` の loader、PNG/TOML の対、命名、viewport 設定、個人情報非包含を確認する。
- [ ] `assets/templates/home/`: root、`create_room/`、`join_room/`、`tournament_lobby/` の loader と PNG/TOML 対応を確認する。
- [ ] `assets/templates/room/`: detection / leave / add-ai / ready / start / cancel の loader、共有 PNG、variant TOML の対応を確認する。
- [ ] `assets/templates/match/`: action、seat indicator、round/match result、skip、liuju の loader と PNG/TOML 対応を確認する。
- [ ] `assets/templates/tournament/`: leave template の loader と PNG/TOML 対応を確認する。
- [ ] `assets/protocol/__init__.py`: 生成 protocol package の境界と import 経路を確認する。
- [ ] `assets/protocol/liqi.proto`: 手編集せず、更新理由、入手元、安全性、生成手順が明示されていることだけを確認する。
- [ ] `assets/protocol/liqi_pb2.py`、`liqi_pb2.pyi`: 生成物として手編集せず、`.proto` との再生成可能性と package inclusion を確認する。

画像、`.proto`、protocol 生成物の追加・更新が必要な場合はエージェントだけで行わず、目的と
安全性を明示してユーザーにコミットを依頼する。

## サブツリー完了時の品質ゲート

- [ ] 対象サブツリーの関連 pytest が成功する。
- [ ] `uv --cache-dir .uv_cache run python -m ruff check .` が成功する。
- [ ] `uv --cache-dir .uv_cache run python -m ruff format --check .` が成功する。
- [ ] `uv --cache-dir .uv_cache run python -m ty check` が成功する。
- [ ] 共有基盤、config、runtime、Screen、Sniffer を変更した場合は全 pytest が成功する。
- [ ] 公開 API と設計判断を変えた場合は Design と、必要なら新しい ADR を更新する。
- [ ] 高レベル Screen API の振る舞いを変えた場合は、次の API へ進む前に実雀魂での手動確認をユーザーへ依頼する。
- [ ] secret、実メール、Cookie、token、実 payload、個人情報入り画像が差分にないことを確認する。
