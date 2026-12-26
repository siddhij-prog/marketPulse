from main import backtest_alerts


def test_backtest_signal_does_not_use_prices_after_signal_day():
    prices = [100 - i for i in range(24)]
    changed_future_prices = prices.copy()
    changed_future_prices[21:] = [500, 10, 900]
    volumes = [100] * 24
    volumes[20] = 200

    original_result = backtest_alerts(prices, volumes)
    changed_result = backtest_alerts(changed_future_prices, volumes)
    original_signal = next(trigger for trigger in original_result["triggers"] if trigger["index"] == 20)
    changed_signal = next(trigger for trigger in changed_result["triggers"] if trigger["index"] == 20)

    assert original_signal["rsi"] == changed_signal["rsi"]
    assert original_signal["volume_ratio"] == changed_signal["volume_ratio"]
    assert original_signal["direction"] == changed_signal["direction"]
