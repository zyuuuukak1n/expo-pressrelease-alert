import os
import pytest
import responses
import importlib.util
from unittest.mock import patch, mock_open

# 動的にテスト対象のモジュールを読み込む
SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET_SCRIPT_PATH = os.path.join(SCRIPT_DIR, 'expo-pressrelease-alert.py')

spec = importlib.util.spec_from_file_location("expo_alert", TARGET_SCRIPT_PATH)
expo_alert = importlib.util.module_from_spec(spec)
spec.loader.exec_module(expo_alert)

# モック用データ
VALID_WEBHOOK_URL = "https://discord.com/api/webhooks/123/abc"
INVALID_WEBHOOK_URL = "http://example.com/webhook"
MOCK_NEWS_URL = "https://www.expo2025.or.jp/news/category/pressrelease/"

MOCK_HTML_VALID = """
<div class="news_list">
    <ol>
        <li class="news_item">
            <a href="/news/item1">
                <div class="txt">Test News 1</div>
            </a>
        </li>
        <li class="news_item">
            <a href="https://www.expo2025.or.jp/news/item2">
                <div class="txt">Test News 2</div>
            </a>
        </li>
    </ol>
</div>
"""

MOCK_HTML_MALICIOUS_URL = """
<div class="news_list">
    <ol>
        <li class="news_item">
            <a href="javascript:alert(1)">
                <div class="txt">Malicious Link</div>
            </a>
        </li>
        <li class="news_item">
            <a href="file:///etc/passwd">
                <div class="txt">File Link</div>
            </a>
        </li>
    </ol>
</div>
"""

class TestURLValidation:
    def test_valid_urls(self):
        assert expo_alert.is_valid_url("https://example.com") is True
        assert expo_alert.is_valid_url("http://example.com/path?query=1") is True

    def test_invalid_urls(self):
        # セキュリティ系: スキーム検証
        assert expo_alert.is_valid_url("javascript:alert(1)") is False
        assert expo_alert.is_valid_url("file:///etc/passwd") is False
        assert expo_alert.is_valid_url("ftp://example.com") is False

    def test_webhook_validation(self):
        assert expo_alert.validate_webhook_url(VALID_WEBHOOK_URL) is True
        assert expo_alert.validate_webhook_url(INVALID_WEBHOOK_URL) is False
        assert expo_alert.validate_webhook_url("") is False
        assert expo_alert.validate_webhook_url(None) is False

class TestScraping:
    @responses.activate
    def test_get_latest_news_success(self):
        responses.add(
            responses.GET,
            MOCK_NEWS_URL,
            body=MOCK_HTML_VALID,
            status=200
        )
        
        expo_alert.NEWS_URL = MOCK_NEWS_URL
        news = expo_alert.get_latest_news()
        
        assert len(news) == 2
        assert news[0]['title'] == "Test News 1"
        assert news[0]['url'] == "https://www.expo2025.or.jp/news/item1" # URL解決確認
        assert news[1]['title'] == "Test News 2"
        assert news[1]['url'] == "https://www.expo2025.or.jp/news/item2"

    @responses.activate
    def test_get_latest_news_malicious_urls_skipped(self):
        responses.add(
            responses.GET,
            MOCK_NEWS_URL,
            body=MOCK_HTML_MALICIOUS_URL,
            status=200
        )
        
        expo_alert.NEWS_URL = MOCK_NEWS_URL
        news = expo_alert.get_latest_news()
        
        # 不正なURLはフィルタリングされることを確認 (セキュリティ系)
        assert len(news) == 0

    @responses.activate
    def test_get_latest_news_timeout(self):
        # 異常系: タイムアウト処理の検証
        from requests.exceptions import Timeout
        responses.add(
            responses.GET,
            MOCK_NEWS_URL,
            body=Timeout("Connection timed out")
        )
        expo_alert.NEWS_URL = MOCK_NEWS_URL
        news = expo_alert.get_latest_news()
        assert news == []

class TestDiscordNotification:
    @responses.activate
    def test_discord_notification_dev_mode(self, caplog):
        # Devモードではリクエストが飛ばないことを確認
        expo_alert.APP_ENV = 'development'
        expo_alert.DISCORD_WEBHOOK_URL = VALID_WEBHOOK_URL
        articles = [{'title': 'Test', 'url': 'https://example.com'}]
        
        expo_alert.send_bulk_discord_notification(articles, 1)
        
        # ログにスキップのメッセージが出ていることを確認
        assert "DEV MODE" in caplog.text
        # responsesモジュールにより、リクエストが飛べばエラーになるがパスする

    @responses.activate
    def test_discord_notification_prod_mode(self):
        expo_alert.APP_ENV = 'production'
        expo_alert.DISCORD_WEBHOOK_URL = VALID_WEBHOOK_URL
        articles = [{'title': 'Test', 'url': 'https://example.com'}]
        
        responses.add(
            responses.POST,
            VALID_WEBHOOK_URL,
            json={"status": "ok"},
            status=200
        )
        
        expo_alert.send_bulk_discord_notification(articles, 1)
        assert len(responses.calls) == 1
