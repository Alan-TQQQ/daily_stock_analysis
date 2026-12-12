"""Offline regression tests for this fork's Traditional Chinese presentation policy."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from email.header import decode_header, make_header
from html import unescape
from unittest.mock import MagicMock, patch

import pytest

from src.config import Config
from src.report_locale import traditional_markup, traditional_payload, traditional_text


def test_markup_preserves_urls_code_metadata_and_financial_values():
    source = (
        '# 股票分析报告\n\n风险警报：价格 120.50 USD，涨幅 +2.30%。\n'
        '[新闻](https://example.invalid/简体?q=风险)\n'
        '`decision_type="buy"; 中文代码`\n'
        '```json\n{"decision_type": "buy", "说明": "原始数据"}\n```\n'
        '[dsa-market-region]: # (tw)\n'
    )
    actual = traditional_markup(source)
    assert '# 股票分析報告' in actual
    assert '風險警報：價格 120.50 USD，漲幅 +2.30%。' in actual
    assert '[新聞](https://example.invalid/简体?q=风险)' in actual
    assert '`decision_type="buy"; 中文代码`' in actual
    assert '{"decision_type": "buy", "说明": "原始数据"}' in actual
    assert '[dsa-market-region]: # (tw)' in actual
    assert traditional_markup(actual) == actual


def test_html_preserves_attributes_styles_scripts_and_localizes_accessibility_copy():
    source = (
        '<!DOCTYPE html><html><head><style>.风险 { color: red; }</style></head>'
        '<body><a href="https://example.invalid/风险" data-title="控制值" title="查看报告">'
        '风险警报</a><img src="/图片.png" alt="分析报告">'
        '<p>&#25253;&#21578; &amp; TQQQ 120.50</p>'
        '<script>const raw = "原始数据";</script></body></html>'
    )
    actual = traditional_markup(source)
    assert 'href="https://example.invalid/风险" data-title="控制值" title="檢視報告"' in actual
    assert 'src="/图片.png" alt="分析報告"' in actual
    assert '<style>.风险 { color: red; }</style>' in actual
    assert '<script>const raw = "原始数据";</script>' in actual
    assert '風險警報' in actual
    assert '報告 & TQQQ 120.50' in unescape(actual)


def test_card_conversion_copies_only_display_fields():
    raw = {
        'title': {'tag': 'plain_text', 'content': '股票分析报告'},
        'body': {'elements': [{'tag': 'markdown', 'content': '风险警报'}]},
        'url': 'https://example.invalid/风险', 'code': 'TQQQ', 'decision_type': 'buy',
        'schema': '2.0', 'token': '原始令牌', 'amount': 120.50,
    }
    original = copy.deepcopy(raw)
    actual = traditional_payload(raw)
    assert actual['title']['content'] == '股票分析報告'
    assert actual['body']['elements'][0]['content'] == '風險警報'
    for key in ['url', 'code', 'decision_type', 'schema', 'token', 'amount']:
        assert actual[key] == raw[key]
    assert raw == original


def test_parallel_conversion_uses_independent_converters():
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(traditional_text, ['风险报告'] * 20)) == ['風險報告'] * 20


def test_reference_link_display_changes_without_changing_reference_identifiers():
    source = '[新闻][来源]\n[新闻][]\n\n[来源]: https://example.invalid/新闻\n[新闻]: https://example.invalid/原始\n'
    actual = traditional_markup(source)
    assert '[新聞][来源]' in actual
    assert '[新聞][新闻]' in actual
    assert '[来源]: https://example.invalid/新闻' in actual
    assert '[新闻]: https://example.invalid/原始' in actual


def test_inline_link_does_not_hide_adjacent_prose_or_change_balanced_url_parentheses():
    source = '[新闻](https://example.invalid/原始(一))风险警报'
    assert traditional_markup(source) == '[新聞](https://example.invalid/原始(一))風險警報'
    assert traditional_text('风险\x00报告') == '風險\x00報告'


@pytest.mark.parametrize('legacy_value', [None, '', 'zh', 'zh-TW', 'zh_CN', 'en', 'ko', 'invalid'])
def test_runtime_forces_chinese_branch_even_with_legacy_configuration(legacy_value):
    assert Config._parse_report_language(legacy_value) == 'zh'


@pytest.mark.parametrize('requested', ['zh', 'en', 'ko'])
def test_api_request_languages_cannot_bypass_the_fork_policy(requested):
    from api.v1.schemas.analysis import AnalyzeRequest, MarketReviewRequest

    assert AnalyzeRequest(stock_code='TQQQ', report_language=requested).report_language == 'zh'
    assert AnalyzeRequest(stock_code='TQQQ', reportLanguage=requested).report_language == 'zh'
    assert MarketReviewRequest(report_language=requested).report_language == 'zh'
    assert MarketReviewRequest(reportLanguage=requested).report_language == 'zh'


@pytest.mark.parametrize('class_name,config,method,reply', [
    ('AstrbotSender', {'astrbot_url': 'https://example.invalid/astrbot'}, 'send_to_astrbot', {'status': 'ok'}),
    ('CustomWebhookSender', {'custom_webhook_urls': ['https://example.invalid/custom']}, 'send_to_custom', {}),
    ('DiscordSender', {'discord_webhook_url': 'https://example.invalid/discord'}, 'send_to_discord', {}),
    ('DingtalkSender', {'dingtalk_webhook_url': 'https://example.invalid/dingtalk'}, 'send_to_dingtalk', {'errcode': 0}),
    ('FeishuSender', {'feishu_webhook_url': 'https://example.invalid/feishu'}, 'send_to_feishu', {'code': 0}),
    ('GotifySender', {'gotify_url': 'https://example.invalid', 'gotify_token': 'token'}, 'send_to_gotify', {}),
    ('NtfySender', {'ntfy_url': 'https://example.invalid/topic'}, 'send_to_ntfy', {}),
    ('PushoverSender', {'pushover_user_key': 'user', 'pushover_api_token': 'token'}, 'send_to_pushover', {'status': 1}),
    ('PushplusSender', {'pushplus_token': 'token'}, 'send_to_pushplus', {'code': 200}),
    ('Serverchan3Sender', {'serverchan3_sendkey': 'sctp123t_test'}, 'send_to_serverchan3', {'code': 0}),
    ('SlackSender', {'slack_webhook_url': 'https://example.invalid/slack'}, 'send_to_slack', {}),
    ('TelegramSender', {'telegram_bot_token': 'token', 'telegram_chat_id': '123'}, 'send_to_telegram', {'ok': True}),
    ('WechatSender', {'wechat_webhook_url': 'https://example.invalid/wechat'}, 'send_to_wechat', {'errcode': 0}),
])
def test_actual_sender_wire_payloads_are_traditional(class_name, config, method, reply):
    import src.notification_sender as senders

    sender = getattr(senders, class_name)(Config(stock_list=[], **config))
    response = MagicMock(status_code=200, text='ok')
    response.json.return_value = reply
    with patch('requests.post', return_value=response) as post:
        assert getattr(sender, method)('# 股票分析报告\n\n风险警报：TQQQ 120.50 USD')
    assert post.called
    payloads = json.dumps(
        [call.kwargs for call in post.call_args_list], ensure_ascii=False,
        default=lambda value: value.decode('utf-8') if isinstance(value, bytes) else str(value),
    )
    # Custom webhooks serialize their body to UTF-8 before transport.
    payloads += ''.join(
        call.kwargs['data'].decode() for call in post.call_args_list
        if isinstance(call.kwargs.get('data'), bytes)
    )
    assert '風險警報' in payloads
    assert '风险警报' not in payloads
    assert 'TQQQ' in payloads and '120.50' in payloads
    assert '分析报告' not in payloads


def test_email_text_html_and_image_subject_are_traditional():
    from src.notification_sender import EmailSender

    sender = EmailSender(Config(stock_list=[], email_sender='sender@gmail.com', email_password='test'))
    with patch('src.notification_sender.email_sender.smtplib.SMTP') as smtp:
        assert sender.send_to_email('# 股票分析报告\n\n风险警报：TQQQ 120.50')
        assert sender._send_email_with_inline_image(b'fake png')
    sent = smtp.return_value.send_message.call_args_list
    assert len(sent) == 2
    for call in sent:
        message = call.args[0]
        assert '股票智慧分析報告' in str(make_header(decode_header(message['Subject'])))
        for part in message.walk():
            if part.get_content_maintype() == 'text':
                body = part.get_payload(decode=True).decode('utf-8')
                assert '报告' not in body and '风险' not in body


def _market_vm():
    from src.services.report_viewmodel import MarketReviewViewModel

    return MarketReviewViewModel(
        report_date='2026-12-12', report_language='zh', title='大盘复盘', indices=(),
        breadth=(), leading_boards=(), lagging_boards=(), board_kind_label='行业',
        summary_markdown='风险警报：谨慎操作，价格 120.50 USD。',
        markdown_fallback='# 大盘复盘\n\n风险警报：谨慎操作，价格 120.50 USD。',
    )


def test_structured_cards_html_and_chunk_budgets():
    from src.services.email_card_renderer import render_email_card_html
    from src.services.feishu_card_builder import build_feishu_cards_v2
    from src.services.telegram_html_renderer import render_telegram_html_chunks
    from src.services.wecom_markdown_renderer import render_wecom_markdown_chunks

    vm = _market_vm()
    original = copy.deepcopy(vm)
    email_html = render_email_card_html(vm)
    cards = build_feishu_cards_v2(vm, keyword='精确校验关键词')
    telegram = render_telegram_html_chunks(vm, max_utf16=512)
    wecom = render_wecom_markdown_chunks(vm, max_bytes=512)
    for output in [email_html, json.dumps(cards, ensure_ascii=False), *telegram, *wecom]:
        assert '風險警報' in output
        assert '风险警报' not in output
        assert '120.50' in output
    assert '精确校验关键词' in json.dumps(cards, ensure_ascii=False)
    assert all(len(chunk.encode('utf-16-le')) // 2 <= 512 for chunk in telegram)
    assert all(len(chunk.encode('utf-8')) <= 512 for chunk in wecom)
    assert vm == original


def test_image_converts_after_original_heading_parsing():
    from src.share_image import build_share_image_html

    source = '# 贵州茅台 600519 分析报告\n\n## 核心判断\n\n- 趋势偏多\n'
    output = build_share_image_html(source)
    assert 'class="poster stock"' in output
    assert '貴州茅臺' in output
    assert '600519' in output
    assert '分析报告' not in output and '个股决策卡' not in output
    assert '個股決策卡' in output


def test_image_parser_accepts_a_report_already_written_in_traditional_chinese():
    from src.share_image import build_share_image_html

    market = build_share_image_html('# 大盤復盤\n\n## 市場總結\n\n量能回升，價格 120.50。')
    assert 'class="poster market"' in market
    assert '120.50' in market
    stock = build_share_image_html(
        '# 貴州茅臺 (600519) 分析報告\n\n> 評分: **65** | 看多\n\n'
        '## 核心結論\n\n**買入**: 趨勢偏多，價格 120.50。'
    )
    assert 'class="poster stock"' in stock
    assert '趨勢偏多' in stock
    assert '600519' in stock and '120.50' in stock
    assert '<div class="action-chip positive">買入</div>' in stock
