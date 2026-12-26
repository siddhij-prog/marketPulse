from datetime import datetime

from main import pool_backtest_results


def test_pool_merges_consecutive_triggers_into_first_trigger_episode():
    results = [
        {
            "symbol": "AAA",
            "tested_day_changes": [1.0, -1.0, 3.0],
            "tested_date_range": ("2024-01-02", "2024-01-04"),
            "triggers": [
                {"index": 20, "date": datetime(2024, 1, 2), "direction": "oversold", "price_change_percent": 2.0},
                {"index": 21, "date": datetime(2024, 1, 3), "direction": "oversold", "price_change_percent": 4.0},
                {"index": 23, "date": datetime(2024, 1, 5), "direction": "oversold", "price_change_percent": -2.0},
            ],
        }
    ]

    pooled = pool_backtest_results(results)

    assert pooled["oversold"]["count"] == 3
    assert pooled["oversold"]["episode_count"] == 2
    assert pooled["oversold"]["episodes"][0]["date"] == datetime(2024, 1, 2)
    assert pooled["oversold"]["episodes"][0]["price_change_percent"] == 2.0
    assert pooled["oversold"]["episodes"][0]["trigger_count"] == 2


def test_pool_baseline_uses_every_tested_day_and_reports_signal_differences():
    results = [
        {
            "symbol": "AAA",
            "tested_day_changes": [1.0, 3.0],
            "tested_date_range": ("2024-01-02", "2024-01-03"),
            "triggers": [
                {"index": 20, "date": datetime(2024, 1, 2), "direction": "oversold", "price_change_percent": 5.0},
            ],
        },
        {
            "symbol": "BBB",
            "tested_day_changes": [-1.0, 1.0],
            "tested_date_range": ("2024-01-02", "2024-01-03"),
            "triggers": [
                {"index": 20, "date": datetime(2024, 1, 2), "direction": "overbought", "price_change_percent": -3.0},
            ],
        },
    ]

    pooled = pool_backtest_results(results)

    assert pooled["baseline_average_percent_change"] == 1.0
    assert pooled["baseline_days_tested"] == 4
    assert pooled["oversold"]["average_percent_change_from_baseline"] == 4.0
    assert pooled["overbought"]["average_percent_change_from_baseline"] == -4.0
    assert pooled["oversold_leave_one_symbol_out"]["AAA"]["count"] == 0
