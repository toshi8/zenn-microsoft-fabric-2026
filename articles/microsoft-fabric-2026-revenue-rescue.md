---
title: "Microsoft Fabricで5部署の売上漏出3,000万円を救出する：労務ガード付きUDF書き戻し基盤"
emoji: "☕"
type: "tech"
topics: ["microsoftfabric", "powerbi", "pyspark", "dataengineering", "azure"]
published: false
---

## はじめに：単体で見ると「異常なし」のデータたち

今回のコンテストで配布された架空のコーヒー企業「Contoso Coffee」のデータセット（全376ファイル・約380MB）を手元で開いて最初に面白いなと思ったのは、部署ごとのデータを単体で集計している限り、どの部署も「それなりに順調」に見えてしまう点でした。

たとえば、各部署の担当者が見ている数字をそのまま並べるとこうなります。

- マーケ担当が見る広告レポート：Meta広告はコンバージョン（CV）698件、獲得単価（CPA）6,129円と全媒体でトップクラスに効率が良い
- アプリ開発担当が見る障害ログ：Android `v5.4.0` で決済タイムアウトが出たものの、カゴ落ちログの金額列 `SUM(price)` を集計すると `0円` なので実害は出ていない
- 営業担当が見るSFA：春と秋の展示会リードだけ商談化率が落ちるが、「展示会の名刺は温度感が低いから仕方ない」で片づいている

ところが、これら5領域のデータ（営業・マーケ、人事・勤怠、CS問い合わせ、アプリ操作ログ、EC注文・価格マスタ）を Microsoft Fabric の OneLake に集めて横串で結合してみると、まったく違う景色が見えてきます。部署と部署の「つなぎ目」だけで、合計3,000万円を超える売上が静かにこぼれ落ちていました。

![部署別サイロの死角とMicrosoft Fabricによる売上救出の全体像](/images/microsoft-fabric-2026-revenue-rescue/fig01_concept_silo_blindspot.jpg)
*各部署の管理画面では「正常」に見えるKPIの裏で起きていた売上漏出と、OneLake横断結合から現場書き戻しまでの全体像*

さらに今回こだわったのは、ダッシュボードで原因を可視化して終わりにしないことです。異常を見つけても「じゃあ誰が対応するのか」を別ツールへ転記しているうちに現場は動かなくなりますし、特定の営業メンバーにタスクを集中させれば残業が増えてまた対応遅れが起きます。

そこで、**Microsoft Fabric 無料試用版（60日間・0円・Mac のブラウザのみ）** の範囲内で、5領域のデータ統合から Direct Lake レポート、さらにレポート上のボタン1クリックで **「当月残業25時間超のメンバーへのアサインをブロックしつつ Fabric SQL Database へ救出チケットを書き戻す」** 双方向の業務アプリ基盤（RevOps 基盤）を構築しました。

![Fabric Web上で実際に稼働しているDirect LakeレポートとUDF起票ボタン](/images/microsoft-fabric-2026-revenue-rescue/01_powerbi_translytical_report.png)
*Mac のブラウザ上で構築・稼働している Direct Lake レポート `rpt_contoso_revops`。右上の「救出チケット起票 (UDF)」ボタンから Python User Data Functions を直接呼び出し、残業時間のガードレール判定を通過したものだけ `Fabric SQL Database` へ起票する（※画面は初期78件ビルド時点。公開ノートブックでは放置ホットMQL上位20件を加えた全82アクション・期待救出価値 7,647,322円を出力します）*

本記事で作成した PySpark ノートブック（`.ipynb`）、検証用 T-SQL、User Data Functions（`.py`）、実行ランブックはすべて以下の GitHub リポジトリで公開しています。

- GitHub リポジトリ: https://github.com/toshi8/zenn-microsoft-fabric-2026

:::message
**データセット出典**
本記事で使用しているデータは、コンテスト公式配布データセットに基づいています。
出典：Zenn × Microsoft Fabric 記事投稿コンテスト ダミーデータ（日本マイクロソフト株式会社）, CC BY 4.0
:::

---

## 1. 横断結合で見つかった4つの売上漏出（実測サマリー）

個別の実装に入る前に、5領域（約150万行）を突合して判明した数値の全体像をまとめておきます。

| 領域 | 結合したデータ | 単体データでは気づけない原因 | 実測された金額インパクト |
| :--- | :--- | :--- | :--- |
| **① 社名名寄せと赤字広告監査** | `leads` × `opportunities` × `b2b_orders` × `ad_spend_daily` | 社名の表記ゆれ（4,092通り→1,582社）で商談の32.5%が未紐付け。698 CVで好調に見えた Meta広告5本（428万円）は実受注3件の大赤字で、**2026年の2施策は実受注0円** | 完了済赤字5施策の純損失<br>**-3,363,399円** |
| **② 人事退職と営業「72時間の壁」** | `employees` × `attendance` × `resignations` × `leads` | インサイドセールス（IS）課4〜5名体制に展示会流入と退職（課長不在54日など）が重なり、72時間超放置率が最大45.4%へ急増。**退職者名義で放置された交渉中商談（83.1万円）** も残存 | 72h超放置1,291件の期待逸失受注額<br>**22,693,060円**<br>*(リードスコア層別推計)* |
| **③ CSテキストに埋もれた法人需要** | `inquiries.jsonl` × `leads` × `orders` × `customers` | 営業スパム198件を除いた未分類CS票などに、SFA未連携の法人相談34件が残存。さらに会社名宛インボイス領収書を求める「隠れ法人」EC会員90名（累計購入584万円）を確認 | 創出期待商談額 **6,134,663円**<br>（直接期待受注 145万円 ＋ 隠れ法人転換期待値 131万円） |
| **④ アプリ `price: null` 障害とVIP特定** | `08_app_logs` (v4/v5) × `product_price_history` × `orders` × `customers` | `Android 5.4.0` で決済タイムアウトが109回発生し決済成功率が100%→34.3%に低下。カゴ落ち294明細すべて `price: null` だった欠損を価格履歴マスタで復元し、被害会員38名（79%がVIP）を特定 | カゴ落ち復元額 **762,570円**<br>（障害直撃セッション 280,820円） |
| **統合救出キュー** | `gold_revenue_rescue_actions` | 上記から即日対応できる **優先82アクション** を抽出し、当月残業の少ない在籍担当者へ自動配分して Power BI から起票 | 即時救出ターゲット期待価値<br>**7,647,322円** |

---

## 2. アーキテクチャ設計：なぜこの Fabric コンポーネントの組み合わせにしたか

コンテストのメイン記事で Microsoft Fabric CVP の Bogdan Crivat 氏が「AIの課題はモデルの賢さではなく文脈（Context）にある」と語っていましたが、今回の設計でも「複数部署の文脈を OneLake で揃えるレイヤー」と「意思決定を業務トランザクションへ戻すレイヤー」を明確に分けました。

![Microsoft Fabric 双方向 RevOps アーキテクチャ構成図](/images/microsoft-fabric-2026-revenue-rescue/fig02_architecture_closed_loop.jpg)
*上段で5領域データを統合・可視化し、下段の Translytical UDF（残業25hガードレール付き）から Fabric SQL Database へ書き戻して還流する2レーン構成*

上段が「見つけるレーン（左→右）」、下段が「現場へ書き戻すレーン（右→左）」のコの字ループになっています。

- **上段（分析・検知レーン）**: 5領域の CSV / JSONL / JSON を `lh_contoso_revops`（Lakehouse）に置き、PySpark ノートブックで名寄せと価格復元を行って Gold Delta テーブルを作成。そこからコピーなしの **Direct Lake** で Power BI Web レポートへ直結します。
- **下段（業務書き戻し・還流レーン）**: レポート上のボタンから **Translytical Task Flows（データ関数アクション）** で Python の **User Data Functions (`udf_contoso_actions`)** を呼び出し、残業時間チェックを通過したチケットを **Fabric SQL Database (`sqldb_contoso_ops`)** に `MERGE` 起票します。書き戻されたチケットは **API for GraphQL**（実測3ms）で外部アプリへ配信しつつ、SQL 分析エンドポイントの Cross-DB View で元の分析基盤へゼロETL還流させています。

### あえて使わなかった機能とその理由

Fabric は機能が豊富なのでつい全部載せしたくなりますが、今回は以下の2つを意図的に外しています。

1. **Copilot / LLM（AI関数）を使わず、決定論的な PySpark で実装した理由**
   一番の理由は再現性です。Fabric の60日間無料試用版では Copilot や AI Skill が利用制限されているため、そこに依存すると試用版ユーザーがコードを動かせません。また、金額監査や社名名寄せでは実行するたびに結果が揺れる LLM よりも、Unicode NFKC 正規化や価格有効期間の結合で「誰が何回走らせても1円単位で同じ数字が出る」パイプラインにする方が実務でも扱いやすいと判断しました。
2. **Eventstream / KQL（リアルタイム基盤）を入れなかった理由**
   工場のセンサー監視であれば秒単位のストリーミングが必須ですが、日次広告費や営業リード、勤怠データの突合に常時ストリーミングを張るのはコスト（CU消費）に対して過剰です。この領域の本当のボトルネックはデータの秒速取り込みではなく、「レポートを見た後に誰もチケットを切らないこと」にあるため、バッチ/マイクロバッチの Lakehouse と OLTP である Fabric SQL Database の組み合わせに絞りました。

---

## 3. 分析と実装①：社名表記ゆれの名寄せと「Meta広告 698 CV」の監査

### 商談の32.5%が紐付かない表記ゆれを解消する

最初に `03_sales_marketing/leads.csv`（10,547件）と `opportunities.csv`（1,602商談）を社名で突合しようとしたとき、完全一致では 67.48%（1,081件）しかマッチせず、残りの521商談が宙に浮きました。

中身を見ると、Webフォームの手入力や展示会名刺のOCR由来らしき表記ゆれが大量に入っています。象徴的だったのが「株式会社スミレシステムズ」（計17リード・2件受注で総額128.3万円）で、CRM上では7通りの別名に分裂していました。

- `株式会社スミレシステムズ` / `株式会社 スミレシステムズ` / `スミレシステムズ 様` / `（株）スミレシステムズ` / `(株)スミレシステムズ` / `ｽﾐﾚｼｽﾃﾑズ株式会社` など

そこで Silver 層（`silver_leads_resolved`）を作る際、Python の `unicodedata.normalize("NFKC", ...)` で半角カナ・全角英数・カッコ類を一括統一したうえで、空白・敬称（`様`/`御中`）と前後26パターンの法人格を反復除去する正規化キーを入れました。

```python
# scripts/prototype_track_b/fabric_notebook_track_b.py より抜粋
CORP_PATTERNS = [
    r"株式会社", r"\(株\)", r"㈱", r"有限会社", r"\(有\)", r"㈲",
    r"合同会社", r"\(同\)", r"一般社団法人", r"公益社団法人",
    r"医療法人社団", r"医療法人", r"社会福祉法人", r"学校法人",
    r"特定非営利活動法人", r"npo法人", r"弁護士法人", r"税理士法人", # ほか計26種
]

@F.udf(returnType=T.StringType())
def normalize_company_key_udf(raw_name: str) -> str:
    if not raw_name:
        return ""
    s = unicodedata.normalize("NFKC", raw_name).lower()
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(様|御中|殿|さま)$", "", s)
    changed = True
    while changed:
        changed = False
        for pat in CORP_PATTERNS:
            s_new = re.sub(pat + "$", "", re.sub("^" + pat, "", s))
            if s_new != s:
                s = s_new
                changed = True
    return s.strip("・-ー_ ")
```

これでユニーク社名は **4,092通り → 1,582社** に収束し、`opportunities.account_name` との一致率は **100.00%（誤統合ゼロ）** になりました。もちろん現実の日本企業データでは旧社名や英語表記、支店名混入があるのでこれだけで100%にはなりませんが、1段目のクレンジングとしてここまで寄せた上で、2段目に法人番号APIや編集距離を置くのが実用的です（数千万行規模なら `@F.pandas_udf` に変えることで高速化できます）。

名寄せが済んだ状態で Lakehouse の **SQL 分析エンドポイント** から企業単位の接触回数を集計すると、B2B営業の実態がはっきり出ました。

![Lakehouse SQL分析エンドポイントでのマルチタッチ受注分析結果](/images/microsoft-fabric-2026-revenue-rescue/02_sql_endpoint_multitouch.jpg)
*`lh_contoso_revops` の SQL 分析エンドポイント実行画面。ローカル検証スクリプトの集計値と1円単位まで一致した*

1回しかリード獲得していない企業（シングルタッチ54社）の受注率は **3.70%** しかありませんが、複数チャネルから7回以上接触した企業（728社）は商談化率 **78.30%**・受注率 **34.48%** まで上がり、B2B受注総額（3.37億円）の7割にあたる **2億3,723万円** を生んでいました。名寄せをしないまま「ラストタッチの1リード」だけで広告を評価すると判断を誤る構造です。

### 広告費 5,207万円の突合で見えた「Meta広告の実受注0円」

その上で、`ad_spend_daily.csv`（総額 52,072,331円・全46施策）から `leads`、`opportunities`、`b2b_orders` までを繋いだ `gold_campaign_true_roi` を作成しました。

まず媒体管理画面上のコンバージョン数（`platform_conversions` = 7,052件）と実リード数（6,008件）の間に **1,044件（14.8%）の乖離** がありました。フォームの二重送信や離脱分が媒体側ではCVカウントされており、さらにCRM側では個人客などの「対象外」リードが弾かれます。

一番極端だったのが Meta広告です。管理画面上は5施策合計で **698 CV・見かけのCPA 6,129円** と非常に優秀に見えるのですが、B2B受注テーブルまで繋ぐと2年間で427.7万円を投じて **実受注は3件（198.4万円・ROAS 46.38%）** しかありませんでした。特に2026年に入って実施された2本（`CP022`, `CP023`）は284 CVを獲得しながら実受注が0円です。

| ワースト順 | 施策ID | キャンペーン名（媒体） | 期間 | 広告費 | 媒体CV | 実受注 | 受注売上 | ROAS | 純損益 |
| :---: | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `CP025` | ビジネスSNS広告 LinkedIn 2025-08 | 25/08-09 | ¥1,229,573 | 51件 | 1件 | ¥210,000 | 17.08% | **-¥1,019,573** |
| 2 | `CP022` | SNS広告 Meta 新年度オフィス 2026 | 26/03-04 | ¥888,113 | 158件 | **0件** | **¥0** | 0.00% | **-¥888,113** |
| 3 | `CP023` | SNS広告 Meta 秋の福利厚生見直し 2026 | 26/09-10 | ¥866,962 | 126件 | **0件** | **¥0** | 0.00% | **-¥866,962** |
| 4 | `CP020` | SNS広告 Meta 新年度オフィス | 25/03-04 | ¥887,507 | 142件 | 1件 | ¥390,000 | 43.94% | **-¥497,507** |
| 5 | `CP021` | SNS広告 Meta 秋の福利厚生見直し | 25/09-10 | ¥867,244 | 151件 | 1件 | ¥776,000 | 89.48% | **-¥91,244** |

なお、2026年10月に始まったばかりの検索広告2本（`CP017`, `CP018`）も見かけ上はまだ受注売上が立っていませんが、商談が23件進行中でB2Bの検討リードタイム途上にあるため、SQL側で「進行中（停止対象外）」として明確に分けています。完了済み赤字5施策（純損失 **-3,363,399円**）を止め、ROAS 707.7% の Google 検索広告や 834.5% のホワイトペーパー施策へ予算を移すのが1つ目の救出策になります。

---

## 4. 分析と実装②：人事データと繋いでわかった「72時間の壁」崩壊の背景

次に営業リードの初回接触スピード（`first_contact_at - created_at`）を切って商談化率を見てみました。

- 1時間以内に接触（423件）：商談化率 **26.00%**（1リードあたり受注額 41,899円）
- 24時間以内に接触（計7,092件）：商談化率 **17.99%**（1リードあたり受注額 36,438円）
- 72時間超の放置（1,291件）：商談化率 **6.82%**（1リードあたり受注額 16,022円）

丸3日（72時間）を超えると商談化率が約2.6分の1に落ちています。ここまではよくあるSFA分析ですが、「なぜ特定の月だけ72時間超の放置が急増したのか」を調べるために `04_hr_attendance`（従業員・勤怠・退職データ）を月次で結合（`gold_hr_sla_monthly`）したところ、かなり生々しい事情が見えてきました。

インサイドセールス課（`D202`）の実稼働メンバーは常に4〜5名しかいません。普段の月（1人あたり月70〜90件）は72時間超の遅れが0〜4%に収まっているのですが、年2回の大型展示会（4月・10月）でリードが急増するタイミングに限って、メンバーの退職が重なっていました。

- **2025年4月（放置率 38.6%）**：前月3月に1人平均18.9時間の残業が続いた直後、春の東京展示会で347件が流入し、主力メンバーの `E10112` が退職を申し出（翌月退職し実稼働4名へ減少）
- **2025年10月（放置率 45.4%）**：秋の関西展示会とテレアポ施策が重なり、1人あたり月163.4件（通常の2倍超）が殺到して半数近くが72時間超え
- **2026年7月〜10月（課長不在の54日間）**：夏の名古屋展示会直後に **IS課長の `E10110` が退職（9/5最終出社）** し、後任課長が10/29に入社するまで約2ヶ月間マネージャー不在に。さらに第一営業課の `E10102` も10月5日に退職

1人あたりリード負荷と72時間超放置率の相関係数は **`r = +0.8617`** でした。前章で展示会の商談化率が7.51%と低く見えていたのは「展示会の名刺の質が悪い」からではなく、5人のISチームがキャパシティを超えて8割の展示会リードを72時間以上寝かせてしまっていたのが原因です。

### リード品質の差を統制した逸失売上の推計と、放置商談の発見

「もし72時間超の1,291件を24時間以内に架電できていたらいくら売上が増えていたか」を試算する際、展示会リードと検索リードでは元々のリードスコア分布が違うため、全体の平均値をそのまま掛けると過大評価になります。そこでリードスコアを5階層（80点以上、65〜79点、50〜64点、35〜49点、34点以下）に分け、同じスコア層の中で `<=24h` と `>72h` の実績差を比較する層別反実仮想推計を行いました。結果、期待逸失受注額は **22,693,060円**（ブートストラップ95%信頼区間：1,171万〜3,252万円）となりました。

さらに「退職者がオーナーのまま残っている現役案件がないか」をクエリで探したところ、今すぐ拾える案件がそのまま残っていました。

1. **退職者名義で止まっている交渉中商談**：10月5日に退職した `E10102` が担当のまま、**受注確度80%「交渉」ステージの `OP2609-1491 北斗不動産株式会社`（見積額 831,200円 / 期待値 664,960円）** が引き継がれずに残っていました。
2. **退職したIS 2名がオーナーのままの現役リード 1,432件**：このうち即座に営業へ回すべき MQL が276件（スコア70点以上の有望MQLが55件）含まれています。

ちなみに `training_records.csv` も合わせて見ると、研修受講が0〜2講座の正社員は離職率が55.9%なのに対し、7講座以上修了した社員は9.3%（営業本部に限ると50.0% → 6.7%）まで下がっており、法人受注額トップ3の営業社員も全員7講座以上の修了者でした。

---

## 5. 分析と実装③：CS埋没法人票と、アプリログ `price: null` で被害0円に見えるカラクリ

### CS問い合わせ9,523件に紛れたスパムと未連携の法人相談

`06_customer_support/inquiries.jsonl`（9,523件）には、カテゴリが `null`（未分類）のチケットが1,271件あります。テキストを読んでいくと、`【ご提案】SEO対策で売上アップ`（103件）や `業務提携のご案内`（95件）といった外部業者からの営業スパムが計198件混ざっていました。

このスパムを弾いた上で、「社員30名規模でのオフィスコーヒーマシン導入相談」や「記念品の大口注文・請求書払い相談」を抽出し、営業側の `leads.source_inquiry_id` と `LEFT ANTI JOIN`（未連携抽出）をかけると、**SFAへ一度も登録されずCSに埋もれていた直接法人案件が34件**（期待創出商談額 6,134,663円）見つかりました。過去にCSから連携されたリード103件の商談化率は26.21%と全有料広告より高く、見逃すには惜しい案件群です。

あわせて「ECや店舗注文に対して会社名宛て・インボイス登録番号付きの領収書を希望する問い合わせ」129件を顧客マスタに繋ぐと、個人ECアカウントで累計 **5,841,170円** を購入している「隠れ法人（総務や現場の立替購入）」会員が90名いることもわかりました。

### アプリログ単体で `SUM(price)` を叩くと `0円` が返ってくる理由

個人的に今回一番面白かったのが `08_app_logs`（135,723行）の解析です。

まず前処理として、旧バージョン `v4.9.3` のフラットJSON（`eventId`, `itemId`, ミリ秒UNIX時刻）と `v5` のネストJSON（`device.platform`, `params.product_id`, UTC ISO時刻）が混在しているためスキーマを統一し、再送重複の1,496件を除外、さらに `"Android 15"` のようにバージョン番号が混ざった `os` 文字列（8,123件）を正規化しました。

その上で決済エラーを集計すると、`2026-09-16` にリリースされた `Android 5.4.0` だけで `PAYMENT_SDK_TIMEOUT` が109回発生し、他バージョンでは100%通っている決済遷移（`add_payment_info → purchase`）が **34.3%（57/166回）** まで落ちていました（9/22の `5.4.1` で修正済み）。

「じゃあ、この障害でいくらのカゴ落ち被害が出たのか？」を出そうとして、`Android 5.4.0` のカゴ落ちセッションの `add_to_cart` 明細を `SUM(price)` したとき、返ってきた数字は **`0`** でした。最初は自分の JSON パス指定が間違っているのかと思って生ログを開いたのですが、なんとカゴ落ち142セッションに含まれる `add_to_cart` 明細294行すべてで **`params.price` が `null`** で出力されていました。さらにユーザー識別子も匿名の `member_id_hash` しか入っていません。

ログしか持っていない開発チームなら「金額不明・連絡先不明」で詰むところですが、OneLake 上には EC 側のマスタが揃っています。以下の3テーブル結合で復元しました。

![OneLake 3テーブル結合によるprice:null復元と匿名ハッシュ逆引き](/images/microsoft-fabric-2026-revenue-rescue/fig03_onelake_price_null_join.jpg)
*アプリログ単体では `params.price = null` のため0円に見えるカゴ落ち被害を、価格改定履歴マスタと過去注文の `order_id` ブリッジで復元・会員特定する流れ*

1. **価格の復元**：`01_retail_ec/product_price_history.csv`（価格改定履歴マスタ）と `product_id` およびイベント発生日（`valid_from <= event_date < valid_to`）で期間結合し、当時の正確な単価を補完
2. **匿名ハッシュからの会員特定**：同じ `member_id_hash` が過去に正常購入したイベントの `params.order_id` と、EC注文テーブル `orders.customer_id` をブリッジ結合して実会員IDを逆引き（1,257会員を特定）

```python
# scripts/prototype_track_b/fabric_notebook_track_b.py より抜粋
member_bridge_df = (
    unified_events
    .where((F.col("event_name") == "purchase") & F.col("order_id").isNotNull() & F.col("member_id_hash").isNotNull())
    .select("member_id_hash", "order_id")
    .join(orders_df.where(F.col("customer_id").isNotNull()).select("order_id", "customer_id"), on="order_id")
    .select("member_id_hash", F.col("customer_id").alias("bridged_customer_id"))
    .dropDuplicates(["member_id_hash"])
)

silver_app_events_df = (
    unified_events
    .join(
        pph_clean,
        on=(
            (F.col("product_id") == F.col("pph_product_id"))
            & (F.col("event_date") >= F.col("valid_from_dt"))
            & (F.col("valid_to_dt").isNull() | (F.col("event_date") < F.col("valid_to_dt")))
        ),
        how="left",
    )
    .join(prod_fallback, on=(F.col("product_id") == F.col("prd_id")), how="left")
    .join(member_bridge_df, on="member_id_hash", how="left")
    .withColumn("effective_price_jpy", F.coalesce("logged_price_jpy", "master_unit_price_jpy", "fallback_price_jpy", F.lit(0)))
    .withColumn("effective_line_amount_jpy", F.col("effective_price_jpy") * F.col("quantity"))
)
```

復元してみると、`0円` に見えていた `Android 5.4.0` のカゴ落ち総額は **762,570円**（うちタイムアウトエラー直撃セッション分が **280,820円**）でした。しかも会員ランクを紐づけると、特定できた被害会員 **38名のうち30名（79%）がプラチナ（14名）・ゴールド（16名）の上位会員** です。普段アプリで頻繁に買ってくれる常連客ほど新バージョンをすぐ踏んで決済失敗していたわけで、放置するとLTV毀損が大きい層をピンポイントで救出リストに入れられました。

:::message
**補足：同じ基盤で確認できた O2Oクーポンと定期便解約の傾向**
この `silver_app_events_keyed` と店舗POS・定期便テーブルを繋ぐと、①アプリの店頭50円引クーポン `APP50` を表示した特定会員166名は全員（100%）実店舗レジで利用しており、値引額の28.1倍（税抜2,075万円）の売上を作っていること、②2025年4月の定期便+300円値上げ時に「値上げのため」で125件（年間LTV 471万円分）が解約した一方、通算の解約理由1位は値上げではなく **「飲みきれず在庫が余る（353件・年間LTV 1,344万円分）」** であり、継続中顧客にも `skip_count >= 3` の解約予備軍が120契約いることも見えています。
:::

---

## 6. 労務ガードレール付き Translytical UDF による業務書き戻し

ここまでで見つかった救出対象（赤字広告の停止5件、退職放置の交渉中商談1件、未接触リード7件、退職IS放置の有望MQL上位20件、CS埋没法人34件、アプリ障害VIP上位15件＝計82アクション・期待価値 **7,647,322円**）を、1枚の Gold テーブル `gold_revenue_rescue_actions` に集約しました。

このとき第4章の教訓（特定メンバーへの負荷集中 → 残業増・退職 → 72時間の壁崩壊）を繰り返さないよう、2026年10月の勤怠データから **在籍中かつ当月残業時間が少ない担当者** を部門ごとに順番付けし、自動で推奨アサイン先を割り振っています。

さらに書き戻しを実行する **Fabric User Data Functions (`udf_contoso_actions`)** 側にも、**当月残業が `25.0時間` を超えている担当者への起票をトランザクション層で拒否するガードレール** を入れました。

![過重労働を防ぐ労務ガードレール付きTranslytical UDF書き戻しフロー](/images/microsoft-fabric-2026-revenue-rescue/fig04_udf_hr_guardrail_flow.jpg)
*Power BI ボタンから渡された担当者の当月残業時間を Python UDF 内で検証し、25.0時間を超える場合は DB 書き込みをブロックする*

```python
# scripts/prototype_track_b/udf_track_b_writeback.py より抜粋
import datetime, json, uuid
import fabric.functions as fn

udf = fn.UserDataFunctions()
MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS = 25.0

@udf.connection(argName="sqlDB", alias="sqldbcontosoops")
@udf.function()
def dispatch_rescue_ticket(
    sqlDB: fn.FabricSqlConnection,
    actionId: str,
    actionCategory: str,
    targetId: str,
    targetName: str,
    urgency: str,
    expectedRescueValueJpy: int,
    assigneeEmployeeId: str,
    assigneeName: str,
    assigneeDepartment: str,
    assigneeOctOtHours: float,
    actionNote: str = "",
    operatorUpn: str = "revops-lead@contoso-coffee.co.jp",
) -> str:
    if assigneeOctOtHours > MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS:
        raise fn.UserThrownError(
            f"労務ガードレール警告: 担当者 {assigneeName} ({assigneeEmployeeId}) の当月残業時間が "
            f"{assigneeOctOtHours:.1f}h（上限 {MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS:.1f}h）を超過しています。"
            "他の低負荷担当者を選択してください。"
        )
    # 以下、sqldb_contoso_ops.dbo.action_tickets への MERGE 起票と action_audit_log 記録
```

### 実機での動作確認ログ

#### 1. Power BI Web レポートのボタンから起票した場合（残業 8.3h → 成功）
レポートのテーブルで `ACT-0002`（実受注0円の Meta広告 `CP022` 停止依頼、推奨担当：マーケ部 中村湊・当月残業 `8.3h`）を選択して「救出チケット起票 (UDF)」ボタンを押すと、ブラウザ上でそのままデータ関数が走り、以下の結果が返ってきます。

```json
{
  "ok": true,
  "ticket_id": "TKT-0002-8B1AE5",
  "action_id": "ACT-0002",
  "ticket_status": "AD_PAUSE_REQUESTED",
  "assigned_to": "中村湊 (E10043 / マーケティング部)",
  "expected_rescue_value_jpy": 888113,
  "timestamp_jst": "2026-12-29 16:00:24",
  "message": "[AD_PAUSE_REQUESTED] SNS広告 Meta 新年度オフィス 2026 (Meta 広告) を 中村湊（当月残業 8.3h）へ起票しました。"
}
```

同じ流れで起票した退職者放置商談 `OP2609-1491 北斗不動産株式会社`（期待救出価値 664,960円）を `sqldb_contoso_ops` 側で `SELECT` すると、`dbo.action_tickets` と `dbo.action_audit_log` にレコードが入っています。`MERGE` 文で組んでいるので、誤ってボタンを2回押しても重複起票にはなりません。

![Fabric SQL Database に書き戻された救出チケットの実機確認](/images/microsoft-fabric-2026-revenue-rescue/04_sqldb_action_tickets_persisted.png)
*`sqldb_contoso_ops` 上で `SELECT * FROM dbo.action_tickets;` を実行した結果。`TKT-0001-1892D6`（北斗不動産株式会社・期待救出価値 664,960円）が記録されている*

#### 2. 残業 30.0h の担当者を渡した場合（上限 25.0h 超過 → ブロック）
テスト実行で `assigneeOctOtHours` に `30.0` を渡すと、`UserThrownError` が発火して書き込みがブロックされます。

```json
{
  "functionName": "dispatch_rescue_ticket",
  "status": "BadRequest",
  "errors": [
    {
      "errorCode": "UserThrown",
      "message": "労務ガードレール警告: 担当者 営業太郎 (E10105) の当月残業時間が 30.0h（上限 25.0h）を超過しています。他の低負荷担当者を選択してください。"
    }
  ]
}
```

#### 3. API for GraphQL からの参照（データソース実行 3ms）
書き戻し先の `sqldb_contoso_ops` に **API for GraphQL (`gql_contoso_ops`)** を繋ぐと、コードを書かずにスキーマとリゾルバが自動生成されます。実機でクエリを叩いたところ、データソース実行時間 **3 ms**（全体 152 ms）で起票済みチケットが JSON で返ってきました。Slack 通知ボットや現場用の軽量フロントエンドを繋ぐ場合もここを叩くだけで済みます。

![Fabric API for GraphQL による 3ms クエリ応答](/images/microsoft-fabric-2026-revenue-rescue/05_graphql_api_3ms_response.jpg)
*`gql_contoso_ops` のクエリ実行画面。書き戻されたチケット情報がデータソース実行 3 ms（合計 152 ms）で返却されている*

---

## 7. 実機で実際に踏んだ6つのハマりどころ

今回 Mac のブラウザ環境＋Fabric 無料試用版（4 CU）で一通り作るなかで、公式ドキュメントを流し読みしただけでは気づきにくかった罠を6つ踏みました。同じ構成を試す方の参考になるよう残しておきます。

### ① Notebook からのデータ自動取得で `403 Forbidden`
ローカルで展開した何百MBものCSVを手動アップロードするのは面倒なので、Notebook の最初のセルで公式データセットの ZIP（57MB）を直接ダウンロードして必要な5フォルダだけ `/lakehouse/default/Files/` に展開する処理を書きました。ところが最初 `urllib.request.urlretrieve` を使ったところ、配信CDN側でデフォルトの Python User-Agent が弾かれて `HTTP Error 403: Forbidden` になりました。
`requests.get(ZIP_URL, headers={"User-Agent": "Mozilla/5.0 ..."}, stream=True)` に変えることで無事通り、結果として「空の Lakehouse にノートブックをインポートして Run all を押すだけでデータ投入まで全部終わる」形にできました。

### ② Spark のタイムゾーンずれと `TIMESTAMP_NTZ` の罠
CSV に入っている日時文字列はタイムゾーン表記なしの日本時間（`2026-09-16 12:34:56`）なのに対し、`08_app_logs` の v5 JSON は UTC の ISO 8601（`...Z`）です。これをそのまま扱うと9時間ずれるか、あるいは `TIMESTAMP_NTZ` 型を使うと SQL 分析エンドポイント側で列が認識されない問題が出ます。
今回はノートブック冒頭で `spark.conf.set("spark.sql.session.timeZone", "UTC")` に固定して CSV の時刻値をそのまま保持させ、`08_app_logs` だけ `F.from_utc_timestamp(..., "Asia/Tokyo")` で日本時間に変換してから通常の `TIMESTAMP` 型で保存することで統一しました。

### ③ UDF の接続エイリアスからアンダースコア `_` が勝手に消える
これが一番地味に迷ったポイントです。SQL Database を `sqldb_contoso_ops` という名前で作ったあと、UDF 画面の「接続の管理」からその DB を追加すると、発行されるエイリアス名からアンダースコアが自動除去されて **`sqldbcontosoops`** になります。コード側に `@udf.connection(alias="sqldb_contoso_ops")` と書いていると接続先が見つからずエラーになるため、必ず接続管理パネルの「エイリアス」列を確認する必要があります。

![UDF接続管理でアンダースコアが自動除去されたエイリアス](/images/microsoft-fabric-2026-revenue-rescue/03_udf_sqldb_connection_alias.png)
*ソース名 `sqldb_contoso_ops` に対し、UDF 側で発行されたエイリアス列はアンダースコアなしの `sqldbcontosoops` になっている*

### ④ UDF の関数引数に `snake_case` を使うと赤波線エラーになる
同じく UDF の Python エディタで、引数を `action_id: str` のようにアンダースコア区切りで書いたところ、エディタ上でバリデーションエラーが出て発行（Publish）できませんでした。Fabric UDF の公開パラメーターは `actionId`, `assigneeOctOtHours` のように **`camelCase` で統一** する必要があります。

### ⑤ Mac（Web ブラウザのみ）でも Power BI のデータ関数ボタンは設定できる
Translytical Task Flows（ボタンからの UDF 呼び出し）の解説記事は Windows 版の Power BI Desktop を使ったものが多いのですが、試してみたところ **Fabric の Web レポート編集画面だけで最後まで設定できました**。
レポートを編集モードにして［挿入］→［ボタン］→［空白］を置き、［アクション］をオンにして［種類：データ関数］を選ぶと `udf_contoso_actions / dispatch_rescue_ticket` が選択できます。あとはテーブルで選択中の行の各列（`action_id` の最初の値、残業時間の合計など）を10個の引数に割り当てて保存するだけです。

### ⑥ SQL Database で `MERGE` したテーブルが Lakehouse ショートカットで選べない理由
書き戻した `sqldb_contoso_ops.dbo.action_tickets` を、最初に Lakehouse 側の `Tables` へ OneLake ショートカットとしてマウントしようとしたところ、ショートカット作成ウィザード上で `action_tickets` のチェックボックスがグレーアウトして押せなくなっていました。

![OneLake ショートカット画面で見える SQL DB ミラー内部の Deletion Vector](/images/microsoft-fabric-2026-revenue-rescue/06_onelake_sqldb_deletion_vector.jpg)
*OneLake ショートカット作成画面で `sqldb_contoso_ops` のテーブル内部を展開したところ。`MERGE` 実行後に `deletion_vector_*.bin` と `_index_bin` が生成されている*

ウィザード内でフォルダを展開して納得したのですが、`Fabric SQL Database` で `MERGE` や `UPDATE` を実行すると、OneLake ミラー側の Delta テーブルに **`deletion_vector_*.bin`（Deletion Vectors）** と `_index_bin` が出力されます。現時点の Lakehouse テーブルショートカットはこのフラグを持つテーブルの直接マウントを制限しているためでした。

この場合はショートカットを無理に作るのではなく、`lh_contoso_revops` の **SQL 分析エンドポイント** を開いて左上の **`［＋ ウェアハウス］`** から `sqldb_contoso_ops` を追加し、3部構成の名前（`sqldb_contoso_ops.dbo.action_tickets`）で `LEFT JOIN` する View を作るのが一番シンプルです。これなら ETL パイプラインなしで書き戻しステータスをリアルタイムに分析側へ戻せます。

---

## 8. 0円環境での再現手順（約20分）

すべて Microsoft Fabric 無料試用版（60日間・クレジットカード登録不要の組織テナント試用枠）で動作確認しています。詳細なステップはリポジトリの [`docs/phase3-track-b-runbook.md`](https://github.com/toshi8/zenn-microsoft-fabric-2026/blob/main/docs/phase3-track-b-runbook.md) にもまとめています。

1. **Workspace と Lakehouse を作成**
   Fabric ポータルでワークスペース `ws_contoso_fabric_2026` と、スキーマ有効化（`dbo`）オンの Lakehouse `lh_contoso_revops` を作成します。
2. **Notebook をインポートして全セル実行**
   [`scripts/prototype_track_b/nb_track_b_revenue_rescue.ipynb`](https://github.com/toshi8/zenn-microsoft-fabric-2026/blob/main/scripts/prototype_track_b/nb_track_b_revenue_rescue.ipynb) をインポートし、左ペインで `lh_contoso_revops` を既定の Lakehouse にアタッチして「すべて実行」を押します。公式 ZIP のダウンロード・展開から全12個の Delta テーブル作成まで約3分で完走します。
3. **SQL Database と書き戻しテーブルを作成**
   `sqldb_contoso_ops`（Fabric SQL Database）を作成し、[`scripts/prototype_track_b/sql_track_b_queries.sql`](https://github.com/toshi8/zenn-microsoft-fabric-2026/blob/main/scripts/prototype_track_b/sql_track_b_queries.sql) の PART 3（下記折りたたみ内にも記載）を実行します。
4. **User Data Functions と Direct Lake レポートを接続**
   `udf_contoso_actions` を作成して `sqldb_contoso_ops` を接続追加（エイリアス `sqldbcontosoops`）し、[`scripts/prototype_track_b/udf_track_b_writeback.py`](https://github.com/toshi8/zenn-microsoft-fabric-2026/blob/main/scripts/prototype_track_b/udf_track_b_writeback.py) を貼り付けて「発行」します。最後に `lh_contoso_revops` から Direct Lake セマンティックモデルとレポートを作り、ボタンのアクションに `dispatch_rescue_ticket` をバインドすれば完成です。

:::details 付録A：Fabric SQL Database 書き戻しテーブル DDL ＆ 閉ループ還流 View（クリックで展開）
```sql
/* 1. sqldb_contoso_ops 上で実行する書き戻し先テーブル DDL */
CREATE TABLE dbo.action_tickets (
    ticket_id                   NVARCHAR(32)   NOT NULL PRIMARY KEY,
    action_id                   NVARCHAR(24)   NOT NULL UNIQUE,
    action_category             NVARCHAR(48)   NOT NULL,
    target_id                   NVARCHAR(48)   NOT NULL,
    target_name                 NVARCHAR(200)  NOT NULL,
    urgency                     NVARCHAR(16)   NOT NULL,
    expected_rescue_value_jpy   BIGINT         NOT NULL,
    assignee_employee_id        NVARCHAR(16)   NOT NULL,
    assignee_name               NVARCHAR(64)   NOT NULL,
    assignee_department         NVARCHAR(64)   NOT NULL,
    assignee_ot_hours_at_assign DECIMAL(5,1)   NOT NULL,
    action_note                 NVARCHAR(500)  NULL,
    ticket_status               NVARCHAR(24)   NOT NULL DEFAULT 'ASSIGNED',
    created_by_upn              NVARCHAR(128)  NOT NULL,
    created_at_jst              DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME()),
    updated_at_jst              DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME())
);

CREATE TABLE dbo.action_audit_log (
    audit_id      BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    ticket_id     NVARCHAR(32)   NOT NULL,
    action_id     NVARCHAR(24)   NOT NULL,
    event_type    NVARCHAR(32)   NOT NULL,
    operator_upn  NVARCHAR(128)  NOT NULL,
    payload_json  NVARCHAR(MAX)  NOT NULL,
    logged_at_jst DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME())
);
GO

/* 2. lh_contoso_revops SQL 分析エンドポイント（+ ウェアハウスで sqldb_contoso_ops 追加後）のゼロETL閉ループ View */
CREATE OR ALTER VIEW dbo.vw_rescue_actions_closed_loop AS
SELECT
    g.action_id,
    g.priority_rank,
    g.action_category,
    g.target_id,
    g.target_name,
    g.urgency,
    g.expected_rescue_value_jpy,
    COALESCE(t.assignee_name, g.recommended_assignee_name)             AS effective_assignee_name,
    COALESCE(t.assignee_department, g.recommended_assignee_department) AS effective_assignee_department,
    COALESCE(t.assignee_ot_hours_at_assign, g.assignee_oct_ot_hours)   AS assignee_ot_hours,
    COALESCE(t.ticket_status, g.ticket_status)                         AS live_ticket_status,
    t.ticket_id                                                        AS persisted_ticket_id,
    t.updated_at_jst                                                   AS last_dispatched_at_jst
FROM dbo.gold_revenue_rescue_actions AS g
LEFT JOIN sqldb_contoso_ops.dbo.action_tickets AS t
    ON g.action_id = t.action_id;
GO
```
:::

:::details 付録B：リードスコア層別「72時間の壁」期待逸失受注額の検証 T-SQL（クリックで展開）
```sql
WITH lead_outcomes AS (
    SELECT
        l.lead_id,
        l.sla_bucket,
        CASE
            WHEN l.lead_score >= 80 THEN N'Tier1_80_100'
            WHEN l.lead_score >= 65 THEN N'Tier2_65_79'
            WHEN l.lead_score >= 50 THEN N'Tier3_50_64'
            WHEN l.lead_score >= 35 THEN N'Tier4_35_49'
            ELSE N'Tier5_00_34'
        END AS score_tier,
        CASE WHEN o.opportunity_id IS NOT NULL THEN 1.0 ELSE 0.0 END AS is_opp,
        CAST(
            COALESCE(bo.total_contract_value, 0)
            + CASE WHEN o.is_won IS NULL AND o.opportunity_id IS NOT NULL
                   THEN (o.amount * o.probability_pct / 100.0) ELSE 0 END
            AS FLOAT
        ) AS realized_or_expected_jpy
    FROM dbo.silver_leads_resolved AS l
    LEFT JOIN dbo.opportunities AS o ON l.lead_id = o.lead_id
    LEFT JOIN dbo.b2b_orders AS bo ON o.opportunity_id = bo.opportunity_id
    WHERE l.sla_bucket <> 'uncontacted'
),
tier_benchmarks AS (
    SELECT
        score_tier,
        SUM(CASE WHEN sla_bucket IN ('<1h', '1-4h', '4-24h') THEN 1 ELSE 0 END) AS le24_leads,
        AVG(CASE WHEN sla_bucket IN ('<1h', '1-4h', '4-24h') THEN is_opp END)   AS le24_opp_rate,
        AVG(CASE WHEN sla_bucket IN ('<1h', '1-4h', '4-24h') THEN realized_or_expected_jpy END) AS le24_rev_per_lead,
        SUM(CASE WHEN sla_bucket = '>72h' THEN 1 ELSE 0 END)                    AS gt72_leads,
        AVG(CASE WHEN sla_bucket = '>72h' THEN is_opp END)                      AS gt72_opp_rate,
        SUM(CASE WHEN sla_bucket = '>72h' THEN realized_or_expected_jpy ELSE 0 END) AS gt72_actual_rev
    FROM lead_outcomes
    GROUP BY score_tier
)
SELECT
    score_tier,
    gt72_leads,
    CAST(100.0 * gt72_opp_rate AS DECIMAL(5,2)) AS gt72_opp_rate_pct,
    CAST(100.0 * le24_opp_rate AS DECIMAL(5,2)) AS le24_opp_rate_pct,
    CAST(ROUND(gt72_leads * (le24_opp_rate - gt72_opp_rate), 1) AS DECIMAL(8,1)) AS expected_lost_opps,
    CAST(ROUND(gt72_leads * le24_rev_per_lead - gt72_actual_rev, 0) AS BIGINT)   AS expected_lost_revenue_jpy
FROM tier_benchmarks
ORDER BY score_tier;
```
:::

---

## おわりに

実際に5領域のデータを繋いでみて印象に残ったのは、どの部署の数字にも「自分の部署の範囲だけ見ていれば気づかない理由」がちゃんとあったことでした。

媒体CVだけ見ていれば Meta広告は優秀に見えますし、アプリログだけ見ていれば `price: null` のカゴ落ちは0円に見えますし、SFAだけ見ていれば72時間放置の裏で起きていた退職と過重労働には目が向きません。

Microsoft Fabric を使って良かったと感じたのは、Spark での泥臭い前処理（名寄せやスキーマ統合・単価復元）から Direct Lake での可視化、そして **User Data Functions と Fabric SQL Database を使った「残業状況まで踏まえた現場へのタスク書き戻し」** までを、外部の接着剤サービスを増やさずに1つのワークスペース内で完結できた点です。レポートを「眺める画面」から「そのまま業務を動かす画面」へ変える構成として、同じような部門間サイロに悩んでいる現場のヒントになれば嬉しいです。
