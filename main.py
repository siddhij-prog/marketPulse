from datetime import datetime
from fastapi import FastAPI , Depends
from database import SessionLocal
from sqlalchemy.orm import Session
from models import Stock
import os 
import requests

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
    return data["Time Series (Daily)"]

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
    price = fetch_stock_price(symbol)
    new_stock = Stock(symbol=symbol, price=price, timestamp=datetime.now())
    db.add(new_stock)
    db.commit()
    db.refresh(new_stock)
    return new_stock

@app.post("/backfill/{symbol}")
def backfill_stock_history(symbol: str, db: Session = Depends(get_db)):
    history = fetch_daily_history(symbol)
    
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
    return {"message": f"Backfilled {inserted} days of data for {symbol}; skipped {skipped} existing rows"}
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