from datetime import datetime
from fastapi import FastAPI , Depends
from database import SessionLocal
from sqlalchemy.orm import Session
from models import Stock
import os 
import requests
import time
import re


app = FastAPI()

@app.get("/")
def read_root():
    return {"status" : "MarketPulse is alive"}

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.post("/stocks/")
def create_stock(symbol: str, price: float, db: Session = Depends(get_db)):
    new_stock = Stock(symbol=symbol, price=price, timestamp=datetime.now())
    db.add(new_stock)
    db.commit()
    db.refresh(new_stock)
    return new_stock

@app.get("/stocks/")
def read_stocks(db: Session = Depends(get_db)):
    return db.query(Stock).all()

ALPHA_VANTAGE_KEY = os.getenv("ALPHA_VANTAGE_KEY")
# Keep the user-selected, pre-result symbol order fixed for every pooled run.
SYMBOLS = ["AAPL", "MSFT", "NVDA", "AMD", "JPM", "XOM", "JNJ", "WMT", "KO", "TSLA", "AMZN", "GOOGL", "META", "NFLX", "BAC"]

def clean_error(text):
    # Remove the configured credential before error text can reach a client.
    message = str(text)
    lowered_message = message.lower()
    if "rate limit" in lowered_message or "call frequency" in lowered_message or "frequency of your api calls" in lowered_message:
        return "Alpha Vantage daily rate limit reached"
    if ALPHA_VANTAGE_KEY:
        message = message.replace(ALPHA_VANTAGE_KEY, "***")
    return message

def clean_error(text):
    text = str(text)
    if ALPHA_VANTAGE_KEY:
        text = text.replace(ALPHA_VANTAGE_KEY, "***")
    # second layer: mask whatever follows apikey= even if it isn't the loaded key
    return re.sub(r"(apikey=)[^&\s'\"]+", r"\1***", text, flags=re.IGNORECASE)

def fetch_stock_price(symbol:str):
    url = "https://www.alphavantage.co/query"

    params = {
        "function" : "GLOBAL_QUOTE",
        "symbol" : symbol,
        "apikey" : ALPHA_VANTAGE_KEY
    }

    response = requests.get(url, params=params)
    data = response.json()
    price= float(data["Global Quote"]["05. price"])
    return price

def fetch_daily_history(symbol: str):
    url = "https://www.alphavantage.co/query"
    params = {
        "function": "TIME_SERIES_DAILY",
        "symbol": symbol,
        "apikey": ALPHA_VANTAGE_KEY,
        "outputsize": "compact"
    }
    response = requests.get(url, params=params)
    data = response.json()
    # Alpha Vantage can return an informational message instead of price data.
    if "Time Series (Daily)" not in data:
        reason = data.get("Note") or data.get("Information") or data.get("Error Message") or "Daily history was missing"
        raise ValueError(reason)
    return data["Time Series (Daily)"]


def backtest_alerts(prices: list[float], volumes: list[int], horizon: int = 3):
    triggers = []
    days_tested = 0
    
    # Stop when the future price needed to measure the signal is unavailable.
    for i in range(20, min(len(prices), len(volumes)) - horizon):
        days_tested += 1
        # Slice through today only so future data cannot affect the signal.
        rsi_value = calculate_rsi(prices[:i + 1])
        volume_result = is_volume_unusual(volumes[:i + 1])
        if "error" in volume_result:
            continue
        
        if (rsi_value > 70 or rsi_value < 30) and volume_result["is_unusual"]:
            direction = "overbought" if rsi_value > 70 else "oversold"
            price_change = ((prices[i + horizon] - prices[i]) / prices[i]) * 100
            triggers.append({
                "index": i,
                "rsi": rsi_value,
                "volume_ratio": volume_result["ratio"],
                "direction": direction,
                "price_change_percent": price_change
            })
    
    # Keep signal outcomes separate because each direction implies a different move.
    stats = {}
    for direction in ["oversold", "overbought"]:
        group = [trigger for trigger in triggers if trigger["direction"] == direction]
        directional_moves = sum(
            trigger["price_change_percent"] > 0 if direction == "oversold"
            else trigger["price_change_percent"] < 0
            for trigger in group
        )
        stats[direction] = {
            "count": len(group),
            "average_percent_change": (
                sum(trigger["price_change_percent"] for trigger in group) / len(group)
                if group else None
            ),
            "directional_moves": directional_moves,
            "directional_move_rate": (
                directional_moves / len(group) * 100 if group else None
            )
        }
    
    warning = (
        "Sample too small to trust: fewer than 20 triggers in at least one group"
        if any(group["count"] < 20 for group in stats.values()) else None
    )
    return {
        "days_tested": days_tested,
        "total_triggers": len(triggers),
        "oversold": stats["oversold"],
        "overbought": stats["overbought"],
        "triggers": triggers,
        "warning": warning
    }


def calculate_rsi(prices: list[float], period: int = 14):
    gains = []
    losses = []
    
    for i in range(1, len(prices)):
        change = prices[i] - prices[i - 1]
        if change > 0:
            gains.append(change)
            losses.append(0)
        else:
            gains.append(0)
            losses.append(abs(change))
    
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    
    if avg_loss == 0:
        return 100
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

def is_volume_unusual(volumes: list[int], multiplier: float = 1.5):
    if len(volumes) < 20:
        return {"error": "Not enough data (need at least 20 days)"}
    
    recent_volumes = volumes[-20:]
    today_volume = recent_volumes[-1]
    avg_volume = sum(recent_volumes[:-1]) / len(recent_volumes[:-1])
    
    is_unusual = today_volume > (avg_volume * multiplier)
    
    return {
        "today_volume": today_volume,
        "average_volume": avg_volume,
        "is_unusual": is_unusual,
        "ratio": today_volume / avg_volume
    }

@app.post("/fetch_stock/{symbol}")
def fetch_and_store(symbol: str, db: Session = Depends(get_db)):
    try:
        price = fetch_stock_price(symbol)
        new_stock = Stock(symbol=symbol, price=price, timestamp=datetime.now())
        db.add(new_stock)
        db.commit()
        db.refresh(new_stock)
        return new_stock
    except Exception as error:
        # Return a sanitized failure instead of an exception that may contain provider data.
        db.rollback()
        return {"error": clean_error(error)}

@app.post("/backfill/{symbol}")
def backfill_stock_history(symbol: str, db: Session = Depends(get_db)):
    try:
        history = fetch_daily_history(symbol)
        return store_daily_history(symbol, history, db)
    except Exception as error:
        # Keep provider messages and exception details from exposing the API key.
        db.rollback()
        return {"error": clean_error(error)}

def store_daily_history(symbol: str, history: dict, db: Session):
    # Share the same date check so single and pooled backfills stay idempotent.
    # Check existing dates so repeated backfills do not add duplicate rows.
    existing_timestamps = {
        timestamp
        for (timestamp,) in db.query(Stock.timestamp).filter(Stock.symbol == symbol).all()
    }
    inserted = 0
    skipped = 0
    for date_str, day_data in history.items():
        timestamp = datetime.strptime(date_str, "%Y-%m-%d")
        if timestamp in existing_timestamps:
            # Skip dates already stored for this symbol.
            skipped += 1
            continue

        close_price = float(day_data["4. close"])
        volume = int(day_data["5. volume"])
        stock_entry = Stock(
            symbol=symbol,
            price=close_price,
            volume=volume,
            timestamp=timestamp
        )
        db.add(stock_entry)
        inserted += 1
    
    db.commit()
    return {
        "symbol": symbol,
        "inserted": inserted,
        "skipped": skipped,
        "message": f"Backfilled {inserted} days of data for {symbol}; skipped {skipped} existing rows"
    }

@app.post("/backfill_all")
def backfill_all(db: Session = Depends(get_db)):
    succeeded = []
    failed = []
    for position, symbol in enumerate(SYMBOLS):
        if position:
            # Leave the required gap between Alpha Vantage requests.
            time.sleep(15)
        try:
            result = backfill_stock_history(symbol, db)
            if "error" in result:
                failed.append({"symbol": symbol, "reason": clean_error(result["error"])})
            else:
                succeeded.append(result)
        except Exception as error:
            # One failed or rate-limited symbol should not stop the remaining batch.
            db.rollback()
            failed.append({"symbol": symbol, "reason": clean_error(error)})
    return {"succeeded": succeeded, "failed": failed}

def pool_backtest_results(per_symbol_results: list[dict]):
    # Keep each symbol attached to its triggers for pooled date and clustering summaries.
    pooled_triggers = [
        {**trigger, "symbol": result["symbol"]}
        for result in per_symbol_results
        for trigger in result["triggers"]
    ]
    pooled = {}
    pooled_baseline_changes = [
        change
        for result in per_symbol_results
        for change in result.get("tested_day_changes", [])
    ]
    pooled_baseline = (
        sum(pooled_baseline_changes) / len(pooled_baseline_changes)
        if pooled_baseline_changes else None
    )

    # Count consecutive signals once per symbol and direction, using the first signal's outcome.
    all_episodes = []
    for result in per_symbol_results:
        for direction in ["oversold", "overbought"]:
            group = sorted(
                (trigger for trigger in result["triggers"] if trigger["direction"] == direction),
                key=lambda trigger: trigger.get("trading_day_index", trigger.get("index"))
            )
            current_episode = []
            for trigger in group:
                trigger_index = trigger.get("trading_day_index", trigger.get("index"))
                if current_episode:
                    previous_index = current_episode[-1].get("trading_day_index", current_episode[-1].get("index"))
                    if trigger_index != previous_index + 1:
                        first = current_episode[0]
                        all_episodes.append({
                            "symbol": result["symbol"], "direction": direction,
                            "date": first.get("date"),
                            "price_change_percent": first["price_change_percent"],
                            "trigger_count": len(current_episode)
                        })
                        current_episode = []
                current_episode.append(trigger)
            if current_episode:
                first = current_episode[0]
                all_episodes.append({
                    "symbol": result["symbol"], "direction": direction,
                    "date": first.get("date"),
                    "price_change_percent": first["price_change_percent"],
                    "trigger_count": len(current_episode)
                })

    for direction in ["oversold", "overbought"]:
        group = [trigger for trigger in pooled_triggers if trigger["direction"] == direction]
        episodes = [episode for episode in all_episodes if episode["direction"] == direction]
        directional_moves = sum(
            trigger["price_change_percent"] > 0 if direction == "oversold"
            else trigger["price_change_percent"] < 0
            for trigger in group
        )
        episode_moves = sum(
            episode["price_change_percent"] > 0 if direction == "oversold"
            else episode["price_change_percent"] < 0
            for episode in episodes
        )
        average_change = sum(trigger["price_change_percent"] for trigger in group) / len(group) if group else None
        episode_average = sum(episode["price_change_percent"] for episode in episodes) / len(episodes) if episodes else None
        pooled[direction] = {
            "count": len(group),
            "average_percent_change": average_change,
            "average_percent_change_from_baseline": average_change - pooled_baseline if average_change is not None and pooled_baseline is not None else None,
            "directional_moves": directional_moves,
            "directional_move_rate": directional_moves / len(group) * 100 if group else None,
            "episode_count": len(episodes),
            "episode_average_percent_change": episode_average,
            "episode_directional_moves": episode_moves,
            "episode_directional_move_rate": episode_moves / len(episodes) * 100 if episodes else None,
            "episodes": episodes,
            "warning": "Sample too small to trust: fewer than 20 episodes" if len(episodes) < 20 else None
        }

    consecutive_pairs = 0
    for result in per_symbol_results:
        indices = sorted(
            trigger.get("trading_day_index", trigger.get("index"))
            for trigger in result["triggers"]
        )
        consecutive_pairs += sum(right == left + 1 for left, right in zip(indices, indices[1:]))

    symbols_by_date = {}
    for trigger in pooled_triggers:
        trigger_date = trigger["date"].date().isoformat() if isinstance(trigger["date"], datetime) else str(trigger["date"])
        symbols_by_date.setdefault(trigger_date, set()).add(trigger["symbol"])

    leave_one_symbol_out = {}
    for excluded in sorted({result["symbol"] for result in per_symbol_results}):
        remaining = [trigger for trigger in pooled_triggers if trigger["symbol"] != excluded and trigger["direction"] == "oversold"]
        leave_one_symbol_out[excluded] = {
            "excluded_symbol": excluded,
            "count": len(remaining),
            "average_percent_change": sum(item["price_change_percent"] for item in remaining) / len(remaining) if remaining else None,
            "average_percent_change_from_baseline": (
                sum(item["price_change_percent"] for item in remaining) / len(remaining) - pooled_baseline
                if remaining and pooled_baseline is not None else None
            )
        }

    tested_dates = [
        result["tested_date_range"]
        for result in per_symbol_results if result.get("tested_date_range")
    ]
    date_range = (
        min(date_range[0] for date_range in tested_dates),
        max(date_range[1] for date_range in tested_dates)
    ) if tested_dates else (None, None)
    return {
        "oversold": pooled["oversold"],
        "overbought": pooled["overbought"],
        "baseline_average_percent_change": pooled_baseline,
        "baseline_days_tested": len(pooled_baseline_changes),
        "oversold_leave_one_symbol_out": leave_one_symbol_out,
        "all_triggers_one_market_regime": f"All triggers fall in one market regime; tested date range: {date_range[0]} to {date_range[1]}.",
        "consecutive_trading_day_trigger_pairs": consecutive_pairs,
        "market_wide_clustering_dates": sorted(
            date for date, symbols in symbols_by_date.items() if len(symbols) >= 3
        )
    }

@app.get("/backtest_all")
def get_backtest_all(db: Session = Depends(get_db)):
    per_symbol = []
    for symbol in SYMBOLS:
        stocks = db.query(Stock).filter(Stock.symbol == symbol).order_by(Stock.timestamp).all()
        if not stocks:
            continue
        result = backtest_alerts(
            [stock.price for stock in stocks],
            [stock.volume for stock in stocks]
        )
        prices = [stock.price for stock in stocks]
        tested_indices = range(20, min(len(prices), len(stocks)) - 3)
        tested_day_changes = [
            ((prices[index + 3] - prices[index]) / prices[index]) * 100
            for index in tested_indices
        ]
        result["tested_day_changes"] = tested_day_changes
        tested_dates = [stocks[index].timestamp.date().isoformat() for index in range(20, min(len(prices), len(stocks)) - 3)]
        result["tested_date_range"] = (min(tested_dates), max(tested_dates)) if tested_dates else None
        symbol_baseline = sum(tested_day_changes) / len(tested_day_changes) if tested_day_changes else None
        result["baseline_average_percent_change"] = symbol_baseline
        result["baseline_days_tested"] = len(tested_day_changes)
        for trigger in result["triggers"]:
            trigger["trading_day_index"] = trigger["index"]
            trigger["date"] = stocks[trigger.pop("index")].timestamp
        # Keep the trigger summaries while adding episode-level measures for each direction.
        for direction in ["oversold", "overbought"]:
            direction_triggers = sorted(
                (trigger for trigger in result["triggers"] if trigger["direction"] == direction),
                key=lambda trigger: trigger["trading_day_index"]
            )
            episodes = []
            for trigger in direction_triggers:
                if not episodes or trigger["trading_day_index"] != episodes[-1]["last_index"] + 1:
                    episodes.append({
                        "date": trigger["date"],
                        "price_change_percent": trigger["price_change_percent"],
                        "trigger_count": 1,
                        "last_index": trigger["trading_day_index"]
                    })
                else:
                    episodes[-1]["trigger_count"] += 1
                    episodes[-1]["last_index"] = trigger["trading_day_index"]
            for episode in episodes:
                episode.pop("last_index")
            episode_moves = sum(
                episode["price_change_percent"] > 0 if direction == "oversold"
                else episode["price_change_percent"] < 0
                for episode in episodes
            )
            episode_average = sum(episode["price_change_percent"] for episode in episodes) / len(episodes) if episodes else None
            result[direction].update({
                "episode_count": len(episodes),
                "episode_average_percent_change": episode_average,
                "episode_average_percent_change_from_baseline": episode_average - symbol_baseline if episode_average is not None and symbol_baseline is not None else None,
                "episode_directional_moves": episode_moves,
                "episode_directional_move_rate": episode_moves / len(episodes) * 100 if episodes else None,
                "episodes": episodes,
                "warning": "Sample too small to trust: fewer than 20 episodes" if len(episodes) < 20 else None
            })
            average_change = result[direction]["average_percent_change"]
            result[direction]["average_percent_change_from_baseline"] = average_change - symbol_baseline if average_change is not None and symbol_baseline is not None else None
        result["warning"] = (
            "Sample too small to trust: fewer than 20 episodes in at least one group"
            if any(result[direction]["episode_count"] < 20 for direction in ["oversold", "overbought"])
            else None
        )
        per_symbol.append({"symbol": symbol, **result})
    pooled = pool_backtest_results(per_symbol)
    for result in per_symbol:
        result.pop("tested_day_changes", None)
    # Keep the row index internal; clients already receive the corresponding trigger date.
    for result in per_symbol:
        for trigger in result["triggers"]:
            trigger.pop("trading_day_index", None)
    return {"per_symbol": per_symbol, "pooled": pooled}

@app.get("/rsi/{symbol}")
def get_rsi(symbol: str, db: Session = Depends(get_db)):
    stocks = db.query(Stock).filter(Stock.symbol == symbol).order_by(Stock.timestamp).all()
    prices = [stock.price for stock in stocks]
    
    if len(prices) < 15:
        return {"error": "Not enough data to calculate RSI (need at least 15 data points)"}
    
    rsi_value = calculate_rsi(prices)
    return {"symbol": symbol, "rsi": rsi_value, "data_points_used": len(prices)}

@app.get("/volume_check/{symbol}")
def get_volume_check(symbol: str, db: Session = Depends(get_db)):
    stocks = db.query(Stock).filter(Stock.symbol == symbol).order_by(Stock.timestamp).all()
    volumes = [stock.volume for stock in stocks]
    
    result = is_volume_unusual(volumes)
    return {"symbol": symbol, **result}

@app.get("/backtest/{symbol}")
def get_backtest(symbol: str, db: Session = Depends(get_db)):
    stocks = db.query(Stock).filter(Stock.symbol == symbol).order_by(Stock.timestamp).all()
    prices = [stock.price for stock in stocks]
    volumes = [stock.volume for stock in stocks]
    
    result = backtest_alerts(prices, volumes)
    # Map each recorded day index back to its stored date for the response.
    for trigger in result["triggers"]:
        trigger["date"] = stocks[trigger.pop("index")].timestamp
    return {"symbol": symbol, **result}

#combine both into one alert route
@app.get("/alert_check/{symbol}")
def get_alert_check(symbol: str, db: Session = Depends(get_db)):
    stocks = db.query(Stock).filter(Stock.symbol == symbol).order_by(Stock.timestamp).all()
    prices = [stock.price for stock in stocks]
    volumes = [stock.volume for stock in stocks]
    
    if len(prices) < 20:
        return {"error": "Not enough data"}
    
    rsi_value = calculate_rsi(prices)
    volume_result = is_volume_unusual(volumes)
    
    rsi_extreme = rsi_value > 70 or rsi_value < 30
    volume_confirmed = volume_result.get("is_unusual", False)
    
    alert_triggered = rsi_extreme and volume_confirmed
    
    return {
        "symbol": symbol,
        "rsi": rsi_value,
        "rsi_extreme": rsi_extreme,
        "volume_ratio": volume_result.get("ratio"),
        "volume_confirmed": volume_confirmed,
        "alert_triggered": alert_triggered
    }
