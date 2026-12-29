# Microsoft Fabric ルートB セットアップ手順書（課金事故ゼロ版）

作成日: 2026年12月28日

## 目的
個人の Microsoft アカウントから、追加課金なしで Microsoft Fabric の検証環境（60日間無料試用版、または Azure 無料枠 \$200 内の F2 + Pause 運用）を確立する。

---

## チェックリスト

### Step 1: Azure サブスクリプションの確認
- [ ] `https://portal.azure.com/` にサインインし、「サブスクリプション」を開く
- [ ] サブスクリプションの状態を確認する
  - 無料試用版（\$200クレジット・Spending Limit 有効）がある → そのまま利用可能
  - サブスクリプションがない → Entra ID で組織ユーザーを作成し、先に Fabric 無料試用版が通るか試す（必要時のみ Azure 無料アカウント登録）
  - 既存の従量課金サブスクリプションがある → 自動課金にならないよう、まず Fabric 無料試用版を優先。F2 を使う場合は必ず Pause スクリプト併用

### Step 2: Microsoft Entra ID で組織ユーザー作成
- [ ] Azure Portal で「Microsoft Entra ID」を開く
- [ ] `[管理] → [ユーザー] → [+ 新しいユーザー] → [新しいユーザーの作成]`
- [ ] ユーザー名（例: `fabricadmin`）と初期パスワードを設定して作成（UPN: `fabricadmin@<tenant>.onmicrosoft.com`）
- [ ] 作成したユーザーに **「Fabric 管理者」**（またはグローバル管理者）ロールを割り当て

### Step 3: Microsoft Fabric サインイン ＆ 無料試用版有効化
- [ ] ブラウザのシークレットウィンドウ（または別プロファイル）で `https://app.fabric.microsoft.com/` を開く
- [ ] Step 2 で作成した組織アカウント（`...@<tenant>.onmicrosoft.com`）でサインイン
- [ ] 右上アカウントアイコン → 「無料体験する（Start trial）」を実行
- [ ] もし新規テナント制限エラーが出た場合：
  1. 管理ポータル → テナントの設定で「ユーザーは Microsoft Fabric の有料機能を試すことができます」が有効か確認
  2. それでも不可なら、Azure 無料枠（\$200）で東日本リージョンの **F2 容量** を作成し、作業終了時に必ず **Pause** する運用へ切り替え
