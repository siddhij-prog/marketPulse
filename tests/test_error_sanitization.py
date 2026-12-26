import main


def test_clean_error_masks_configured_api_key(monkeypatch):
    fake_key = "FAKE_ALPHA_VANTAGE_KEY"
    monkeypatch.setattr(main, "ALPHA_VANTAGE_KEY", fake_key)
    fake_error = f"Provider error included apikey={fake_key}"

    cleaned = main.clean_error(fake_error)

    assert fake_key not in cleaned
    assert cleaned == "Provider error included apikey=***"


def test_clean_error_summarizes_rate_limit(monkeypatch):
    fake_key = "FAKE_ALPHA_VANTAGE_KEY"
    monkeypatch.setattr(main, "ALPHA_VANTAGE_KEY", fake_key)

    cleaned = main.clean_error(f"Rate limit reached for key {fake_key}")

    assert fake_key not in cleaned
    assert cleaned == "Alpha Vantage daily rate limit reached"


def test_clean_error_handles_missing_key(monkeypatch):
    monkeypatch.setattr(main, "ALPHA_VANTAGE_KEY", "")

    assert main.clean_error("provider error") == "provider error"
