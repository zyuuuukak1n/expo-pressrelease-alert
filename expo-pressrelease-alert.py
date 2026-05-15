import requests
from bs4 import BeautifulSoup
import time
import os
from dotenv import load_dotenv
import logging
from urllib.parse import urljoin, urlparse
import datetime

# スクリプトの場所を基準にファイルパスを解決
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(SCRIPT_DIR, '.env')
SEEN_ARTICLES_FILE = os.path.join(SCRIPT_DIR, 'seen_articles.txt')
LOG_FILE = os.path.join(SCRIPT_DIR, 'bot.log')

# .envファイルから環境変数を読み込む (存在しない場合は無視)
load_dotenv(dotenv_path=ENV_PATH)

# 環境変数・定数
APP_ENV = os.getenv('APP_ENV', 'development').lower()
DISCORD_WEBHOOK_URL = os.getenv('DISCORD_WEBHOOK_URL')
NEWS_URL = os.getenv('NEWS_URL', 'https://www.expo2025.or.jp/news/category/pressrelease/')
try:
    MAX_NOTIFICATIONS = int(os.getenv('MAX_NOTIFICATIONS_PER_RUN', '10'))
except ValueError:
    MAX_NOTIFICATIONS = 10

USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
ALLOWED_SCHEMES = {'http', 'https'}

# ロギング設定 (ファイル出力とコンソール出力)
log_level = logging.INFO
logging.basicConfig(
    level=log_level,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler()
    ]
)

def is_valid_url(url, allowed_domains=None):
    """URLのスキームとドメインを検証し、悪意のあるURL(javascript:等)を弾く"""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ALLOWED_SCHEMES:
            return False
        if allowed_domains and parsed.netloc not in allowed_domains:
            return False
        return True
    except Exception:
        return False

def validate_webhook_url(url):
    """Discord Webhook URLの基本的な形式検証"""
    if not url:
        return False
    if not is_valid_url(url, allowed_domains=['discord.com', 'discordapp.com']):
        return False
    if '/api/webhooks/' not in url:
        return False
    return True

def get_latest_news():
    """プレスリリースサイトから最新ニュースのリスト（タイトルとURL）を取得する"""
    headers = {'User-Agent': USER_AGENT}
    news_list = []
    
    if not is_valid_url(NEWS_URL):
         logging.error("無効なNEWS_URLが設定されています。")
         return []

    try:
        logging.info("プレスリリースページにアクセスします。")
        response = requests.get(NEWS_URL, headers=headers, timeout=15)
        response.raise_for_status()

        soup = BeautifulSoup(response.content, 'html.parser')

        news_list_container = soup.find('div', class_='news_list')
        if not news_list_container:
            logging.warning("プレスリリースリストのコンテナが見つかりませんでした。サイト構造を確認してください。")
            return []

        ol_element = news_list_container.find('ol')
        if not ol_element:
            return []

        articles = ol_element.find_all('li', class_='news_item')
        if not articles:
            return []
        
        logging.info(f"{len(articles)}件の記事候補が見つかりました。")

        for item_count, item in enumerate(articles):
            link_tag = item.find('a')
            title_div = item.find('div', class_='txt')

            if link_tag and link_tag.has_attr('href') and title_div:
                url = link_tag['href']
                if not url.startswith('http'):
                     url = urljoin(NEWS_URL, url)
                
                # URLのサニタイズ・バリデーション
                if not is_valid_url(url):
                    logging.warning(f"不正なURLが検出されたためスキップします: {url}")
                    continue

                title = title_div.text.strip()
                # 簡易的なXSS対策（テキストとしての利用のみだが念のため）
                title = title.replace('<', '&lt;').replace('>', '&gt;')
                
                news_list.append({'title': title, 'url': url})
            else:
                logging.debug(f"{item_count + 1}番目のアイテムで情報の抽出に失敗しました。")

        return news_list

    except requests.exceptions.Timeout:
        logging.error("ウェブサイトからのニュース取得中にタイムアウトしました。")
        return []
    except requests.exceptions.RequestException as e:
        # 詳細なエラー内容はログレベルDEBUG等に留め、運用ログには概要のみ出力する(パスなどの漏洩防止)
        logging.error("ウェブサイトからのニュース取得中にネットワークエラーが発生しました。")
        return []
    except Exception as e:
        logging.error("ニュースのパース中に予期せぬエラーが発生しました。")
        return []

def load_seen_articles():
    """通知済み記事のURLリストをファイルから読み込む"""
    if not os.path.exists(SEEN_ARTICLES_FILE):
        return set()
    try:
        with open(SEEN_ARTICLES_FILE, 'r', encoding='utf-8') as f:
            # 読み込み時にも簡単な検証を行う
            return set(line.strip() for line in f if line.strip().startswith('http'))
    except Exception as e:
        logging.error("既読記事ファイルの読み込み中にエラーが発生しました。")
        return set()

def save_seen_articles(seen_urls):
    """通知済み記事のURLリストをファイルに保存する"""
    try:
        with open(SEEN_ARTICLES_FILE, 'w', encoding='utf-8') as f:
            for url in seen_urls:
                f.write(url + '\n')
    except Exception as e:
        logging.error("既読記事ファイルの書き込み中にエラーが発生しました。")

def send_bulk_discord_notification(articles_to_send, total_new_articles_count):
    """複数の記事をDiscordにEmbed形式でまとめて送信する"""
    if not validate_webhook_url(DISCORD_WEBHOOK_URL):
        logging.error("有効なDiscord Webhook URLが設定されていません。")
        return

    MAX_EMBEDS_PER_MESSAGE = 10
    EXPO_ORANGE_COLOR = 15258703 # #E8A40F
    
    chunks = [articles_to_send[i:i + MAX_EMBEDS_PER_MESSAGE] for i in range(0, len(articles_to_send), MAX_EMBEDS_PER_MESSAGE)]

    for chunk_index, chunk in enumerate(chunks):
        embeds = []
        for article in chunk:
            embed = {
                "title": article['title'][:256], # Discordの制限対応
                "url": article['url'],
                "color": EXPO_ORANGE_COLOR,
            }
            embeds.append(embed)

        if not embeds:
            continue

        content_message = ""
        if chunk_index == 0:
            content_message = f"大阪・関西万博 公式サイトに {total_new_articles_count}件の新しいプレスリリースが掲載されました！"
            if embeds: 
                embeds[0]["timestamp"] = datetime.datetime.now(datetime.timezone.utc).isoformat()

        payload = {
            "content": content_message,
            "embeds": embeds
        }
        
        if APP_ENV != 'production':
            logging.info(f"[DEV MODE] Discord送信をスキップします。ペイロード: {payload['content']} / 記事数: {len(embeds)}")
            continue

        headers = {'Content-Type': 'application/json'}
        try:
            logging.info(f"Discordに通知を送信します ({chunk_index + 1}/{len(chunks)})。")
            response = requests.post(DISCORD_WEBHOOK_URL, json=payload, headers=headers, timeout=10)
            response.raise_for_status()
            if len(chunks) > 1 and chunk_index < len(chunks) - 1:
                time.sleep(1.5) # レートリミット回避
        except requests.exceptions.Timeout:
            logging.error("Discordへの通知送信中にタイムアウトしました。")
        except requests.exceptions.RequestException as e:
             logging.error("Discordへの通知送信中にエラーが発生しました。")
        except Exception as e:
            logging.error("Discordへの通知送信中に予期せぬエラーが発生しました。")

def main():
    logging.info("プレスリリース監視ボットを開始します。")

    if not validate_webhook_url(DISCORD_WEBHOOK_URL):
        logging.error("DISCORD_WEBHOOK_URLが正しく設定されていません。処理を中断します。")
        return

    initial_run = not os.path.exists(SEEN_ARTICLES_FILE)
    seen_articles_urls = load_seen_articles()
    latest_news = get_latest_news()

    if not latest_news:
        logging.info("取得可能なプレスリリースはありませんでした。処理を終了します。")
        return

    new_articles_to_notify = []
    current_article_urls_on_site = set()

    for news_item in latest_news:
        current_article_urls_on_site.add(news_item['url'])
        if news_item['url'] not in seen_articles_urls:
            new_articles_to_notify.append(news_item)

    if initial_run:
        logging.info("初回実行のため、現在の記事を記録し通知はスキップします。")
        save_seen_articles(current_article_urls_on_site)
    elif new_articles_to_notify:
        total_new_count = len(new_articles_to_notify)
        logging.info(f"{total_new_count}件の新しいプレスリリースが見つかりました。")
        
        # クラウド課金・過負荷防止（異常な大量通知の抑制）
        if total_new_count > MAX_NOTIFICATIONS:
            logging.warning(f"新規記事数({total_new_count})が上限({MAX_NOTIFICATIONS})を超過したため、一部の通知をスキップします。")
            new_articles_to_notify = new_articles_to_notify[:MAX_NOTIFICATIONS]
            total_new_count = len(new_articles_to_notify)

        articles_for_discord = list(reversed(new_articles_to_notify))
        
        send_bulk_discord_notification(articles_for_discord, total_new_count)
        
        # 通知した分も含め、現在サイトにある記事を記録
        save_seen_articles(current_article_urls_on_site)
    else:
        logging.info("新しいプレスリリースはありませんでした。")
        save_seen_articles(current_article_urls_on_site)

    logging.info("プレスリリース監視ボットの処理を終了します。")

if __name__ == '__main__':
    main()