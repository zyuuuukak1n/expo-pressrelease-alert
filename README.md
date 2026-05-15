# 🗼 Expo Press Release Alert

大阪・関西万博（Expo 2025）の公式サイトに掲載される新しいプレスリリースを自動で検知し、Discordに通知するBotです。
新着情報をいち早くキャッチしたいチームやコミュニティに最適です！✨

## 🌟 主な機能

- **自動検知**: 公式サイトのプレスリリースページを監視し、新規記事を抽出します。
- **Discord通知**: 新しい記事が見つかると、見やすいEmbed形式でDiscordの指定チャンネルに即座に通知します。
- **安全設計**: 開発環境と本番環境の分離、悪意のあるURLのブロック、過負荷防止（レートリミット）など、安全に運用できるアーキテクチャを採用しています🔒
- **スマートな処理**: 一度通知した記事は記憶し、次回以降は通知しないため、重複して通知されることはありません。

## 🛠️ 使用技術

- Python 3.x
- `requests`: Webページの取得とDiscord APIへの送信
- `beautifulsoup4`: HTMLの解析
- `python-dotenv`: 環境変数の安全な管理

## 🚀 セットアップ方法

1. **リポジトリのクローン**
   ```bash
   git clone https://github.com/zyuuuukak1n/expo-pressrelease-alert.git
   cd expo-pressrelease-alert
   ```

2. **依存関係のインストール**
   ```bash
   pip install -r requirements.txt
   ```
   *(※ 動作には `requests`, `beautifulsoup4`, `python-dotenv` が必要です。)*

3. **環境変数の設定**
   `.env.example` をコピーして `.env` ファイルを作成し、必要な設定を記述します。
   ```bash
   cp .env.example .env
   ```
   `.env` ファイルを開き、DiscordのWebhook URLを設定してください。

   ```env
   # .env の設定例
   APP_ENV=production
   DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
   ```
   > 💡 **Tip:** `APP_ENV=development` に設定すると、Discordへの実際の送信は行われず、ログでの確認（Dry-run）が可能です。テスト時にご活用ください！

## 🏃 実行方法

以下のコマンドを実行するだけでBotが起動します。
cronなどのスケジューラに登録して、定期実行（例: 1時間に1回など）させるのがおすすめです⏰

```bash
python expo-pressrelease-alert.py
```

## 🔒 セキュリティと運用について

このプロジェクトは、安全に運用できるように以下の対策を施しています：
- **シークレット情報の保護**: Webhook URL等の機密情報はすべて `.env` で管理され、Gitにはコミットされません。
- **入力値の検証**: 取得したURLが安全なもの（http/https）であるか厳格にチェックします。
- **ログの安全性**: 内部のディレクトリ構造や詳細なエラートレースが外部に漏れないよう、安全なエラーハンドリングを行っています。

## 📄 ライセンス

このプロジェクトは [MIT ライセンス](LICENSE) の下で公開されています。自由に改変・利用していただけます。
