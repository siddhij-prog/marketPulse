from datetime import datetime

from main import pool_backtest_results


def test_pool_backtest_results_combines_directions_and_clustering():
    per_symbol_results = [
        {
            "symbol": "AAA",
            "triggers": [
                {"index": 4, "date": datetime(2024, 1, 2), "direction": "oversold", "price_change_percent": 2.0},
                {"index": 5, "date": datetime(2024, 1, 3), "direction": "overbought", "price_change_percent": -1.0},
            ],
        },
        {
            "symbol": "BBB",
            "triggers": [
                {"index": 1, "date": datetime(2024, 1, 2), "direction": "oversold", "price_change_percent": -2.0},
            ],
        },
        {
            "symbol": "CCC",
            "triggers": [
                {"index": 8, "date": datetime(2024, 1, 2), "direction": "overbought", "price_change_percent": 1.0},
            ],
        },
    ]

    result = pool_backtest_results(per_symbol_results)

    assert result["oversold"]["count"] == 2
    assert result["oversold"]["average_percent_change"] == 0
    assert result["oversold"]["directional_moves"] == 1
    assert result["overbought"]["count"] == 2
    assert result["overbought"]["directional_moves"] == 1
    assert result["consecutive_trading_day_trigger_pairs"] == 1
    assert result["market_wide_clustering_dates"] == ["2024-01-02"]
    assert result["oversold"]["warning"] is not None
