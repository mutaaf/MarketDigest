"""Crowd sentiment lines: mocked HTTP, no real key."""

from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import requests

from src.digest.formatter import crowd_sentiment_block
from src.fetchers.assetfeed_fetcher import AssetFeedFetcher

LAST = (date.today() - timedelta(days=2)).isoformat()


def response(status=200, value=61.6):
    resp = MagicMock(status_code=status)
    resp.json.return_value = {
        "data": {"as_of": LAST, "current": {"value": value, "label": "Bullish"}, "insufficient_data": False}
    }
    return resp


def test_reads_seven_days_for_each_symbol():
    with patch("requests.get", return_value=response()) as get:
        rows, note = AssetFeedFetcher("test-key", "etf:SPY,crypto:BTC").get_crowd_sentiment()

    assert note is None
    assert [row["symbol"] for row in rows] == ["SPY", "BTC"]
    assert rows[0]["value"] == 62
    kwargs = get.call_args_list[1].kwargs
    assert kwargs["params"] == {"class": "crypto", "identifier": "BTC", "days": 7}
    assert kwargs["headers"] == {"Authorization": "Bearer test-key"}
    assert kwargs["allow_redirects"] is False


def test_key_problem_stops_and_is_reported():
    with patch("requests.get", return_value=response(401)) as get:
        rows, note = AssetFeedFetcher("test-key").get_crowd_sentiment()

    assert rows == []
    assert note == "AssetFeed API key rejected"
    assert get.call_count == 1


def test_unknown_assets_and_network_errors_are_skipped():
    with patch("requests.get", side_effect=[response(422), requests.ConnectionError(), response()]):
        rows, note = AssetFeedFetcher("test-key").get_crowd_sentiment()

    assert [row["symbol"] for row in rows] == ["BTC"]
    assert note is None


def test_block_text_and_empty_case():
    text = crowd_sentiment_block([{"symbol": "SPY", "value": 62, "label": "Bullish", "as_of": LAST}], None)
    assert "Crowd sentiment" in text
    assert "SPY" in text and "62/100" in text and LAST in text
    assert crowd_sentiment_block([], None) == ""
    assert "rejected" in crowd_sentiment_block([], "AssetFeed API key rejected")


def _morning(assetfeed, enabled):
    from src.digest import morning

    builder = MagicMock()
    builder.assetfeed = assetfeed
    builder.fetch_all_prices.return_value = {}
    builder.run_technicals.return_value = {}
    builder.compute_sentiment.return_value = {"composite_score": 50, "classification": "Neutral"}
    builder.fetch_custom_sources.return_value = {}
    out = {}
    with patch.object(morning, "get_enabled_sections", return_value=enabled), \
            patch("src.retrace.snapshot.save_snapshot"):
        return morning.build_morning_digest(builder, out_data=out), out


def test_morning_digest_shows_lines_without_feeding_digest_data():
    fetcher = MagicMock()
    fetcher.get_crowd_sentiment.return_value = ([{"symbol": "SPY", "value": 62, "label": "Bullish",
                                                  "as_of": LAST}], None)

    text, out = _morning(fetcher, ["sentiment"])

    assert "62/100" in text
    assert "62" not in str(out)


def test_nothing_requested_without_key_or_section():
    text, _ = _morning(None, ["sentiment"])
    assert "Crowd sentiment" not in text

    fetcher = MagicMock()
    _morning(fetcher, ["crypto"])
    fetcher.get_crowd_sentiment.assert_not_called()
