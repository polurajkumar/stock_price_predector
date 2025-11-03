import os
import pandas as pd
import yfinance as yf
import requests
from flask import Flask, request, render_template, jsonify, session
from datetime import datetime, timedelta
import logging


logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

app = Flask(__name__)

app.secret_key = os.getenv("SECRET_KEY", "supersecretkey123")


usd_to_inr_rate = None
last_rate_update = None


if not os.path.exists("static"):
    os.makedirs("static")

def load_data(symbol):
    try:
        logger.debug(f"Fetching data for symbol: {symbol}")
        stock = yf.Ticker(symbol).history(period="2d")
        if stock.empty:
            logger.error(f"No data returned for {symbol}")
            return None
        stock.index = pd.to_datetime(stock.index)
        stock.drop(columns=["Dividends", "Stock Splits"], inplace=True, errors='ignore')
        if len(stock) < 2:
            logger.error(f"Insufficient data points for {symbol}")
            return None
        logger.debug(f"Successfully loaded data for {symbol}")
        return stock
    except Exception as e:
        logger.error(f"Error loading {symbol} data: {e}")
        return None

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/select_stock")
def select_stock():
    stocks = [
        {"symbol": "AAPL", "name": "Apple Inc.", "website": "apple.com"},
        {"symbol": "GOOGL", "name": "Alphabet Inc. (Google)", "website": "google.com"},
        {"symbol": "MSFT", "name": "Microsoft Corporation", "website": "microsoft.com"},
        {"symbol": "AMZN", "name": "Amazon.com Inc.", "website": "amazon.com"},
        {"symbol": "TSLA", "name": "Tesla Inc.", "website": "tesla.com"},
        {"symbol": "NVDA", "name": "NVIDIA Corporation", "website": "nvidia.com"},
        {"symbol": "META", "name": "Meta Platforms Inc.", "website": "meta.com"},
        {"symbol": "JPM", "name": "JPMorgan Chase & Co.", "website": "jpmorganchase.com"},
        {"symbol": "WMT", "name": "Walmart Inc.", "website": "walmart.com"},
        {"symbol": "DIS", "name": "The Walt Disney Company", "website": "disney.com"},
        {"symbol": "NFLX", "name": "Netflix Inc.", "website": "netflix.com"},
        {"symbol": "BA", "name": "Boeing Co.", "website": "boeing.com"},
        {"symbol": "IBM", "name": "IBM Corp.", "website": "ibm.com"},
        {"symbol": "PFE", "name": "Pfizer Inc.", "website": "pfizer.com"},
        {"symbol": "KO", "name": "The Coca-Cola Company", "website": "coca-colacompany.com"}
    ]
    for stock in stocks:
        stock["logo_url"] = f"https://logo.clearbit.com/{stock['website']}"
    return render_template("select_stock.html", stocks=stocks)

@app.route("/predict", methods=["POST"])
def predict():
    stock_symbol = request.form.get("symbol")
    if not stock_symbol:
        logger.error("No stock symbol provided!")
        return jsonify({"error": "No stock symbol provided!"}), 400

    stock_data = load_data(stock_symbol)
    if stock_data is None or len(stock_data) < 2:
        logger.error(f"Invalid symbol or insufficient data for {stock_symbol}")
        return jsonify({"error": f"Invalid symbol or insufficient data for {stock_symbol}."}), 400

    current_price = stock_data["Close"].iloc[-1]
    prev_close = stock_data["Close"].iloc[-2]
    direction = "Up" if current_price > prev_close else "Down"

    session.update({
        "symbol": stock_symbol,
        "current_price": float(current_price),
        "prev_close": float(prev_close),
        "direction": direction
    })

    logger.debug(f"Prediction for {stock_symbol}: {direction}")
    return render_template("result.html", symbol=stock_symbol, prediction=direction)

def get_usd_to_inr():
    global usd_to_inr_rate, last_rate_update
    now = datetime.now()
    if not usd_to_inr_rate or not last_rate_update or (now - last_rate_update) > timedelta(hours=24):
        try:
            logger.debug("Fetching USD to INR exchange rate...")
            response = requests.get("https://api.exchangerate-api.com/v4/latest/USD")
            response.raise_for_status()
            data = response.json()
            usd_to_inr_rate = data["rates"].get("INR", 83)
            last_rate_update = now
            logger.debug(f"Updated USD to INR rate: {usd_to_inr_rate}")
        except Exception as e:
            logger.error(f"Error fetching exchange rate: {e}")
            usd_to_inr_rate = 83  # Fallback rate
    return usd_to_inr_rate

@app.route("/stock_info/<symbol>")
def stock_info(symbol):
    try:
        if session.get("symbol") == symbol:
            current_price = session.get("current_price")
            prev_close = session.get("prev_close")
        else:
            stock_data = load_data(symbol)
            if stock_data is None or len(stock_data) < 2:
                return render_template("stock_info.html", symbol=symbol, error="Insufficient data"), 400
            current_price = stock_data["Close"].iloc[-1]
            prev_close = stock_data["Close"].iloc[-2]

        stock = yf.Ticker(symbol)
        info = stock.info

        if not info:
            return render_template("stock_info.html", symbol=symbol, error="Unable to fetch stock info."), 500

        usd_to_inr = get_usd_to_inr()

        market_cap = info.get("marketCap")
        week_high = info.get("fiftyTwoWeekHigh")
        week_low = info.get("fiftyTwoWeekLow")
        website = info.get("website", "")

        market_cap_inr = round(market_cap * usd_to_inr, 2) if market_cap else "N/A"
        week_high_inr = round(week_high * usd_to_inr, 2) if week_high else "N/A"
        week_low_inr = round(week_low * usd_to_inr, 2) if week_low else "N/A"
        current_price_inr = round(current_price * usd_to_inr, 2)
        prev_close_inr = round(prev_close * usd_to_inr, 2)

        price_diff = round(current_price_inr - prev_close_inr, 2)
        percent_change = round((price_diff / prev_close_inr) * 100, 2) if prev_close_inr else 0

        change_indicator = (
            f"🔼 +₹{price_diff} (+{percent_change}%)" if price_diff > 0 else
            f"🔽 -₹{abs(price_diff)} ({percent_change}%)" if price_diff < 0 else
            "➖ No Change"
        )

        domain = website.replace("https://", "").replace("http://", "").replace("www.", "") if website else "default.com"
        logo_url = f"https://logo.clearbit.com/{domain}"

        session.clear()

        return render_template(
            "stock_info.html",
            symbol=symbol,
            info=info,
            logo_url=logo_url,
            market_cap_inr=market_cap_inr,
            fifty_two_week_high_inr=week_high_inr,
            fifty_two_week_low_inr=week_low_inr,
            current_price_inr=current_price_inr,
            prev_close_inr=prev_close_inr,
            change_indicator=change_indicator
        )
    except Exception as e:
        logger.error(f"Error in stock_info: {e}")
        return render_template("stock_info.html", symbol=symbol, error=f"Error: {e}"), 500


@app.route("/sp500_data")
def sp500_data():
    try:
        
        if not os.path.exists("sp500.csv"):
            logger.debug("Downloading S&P 500 historical data...")
            sp500 = yf.Ticker("^GSPC").history(period="max")
            sp500.to_csv("sp500.csv")
            logger.debug("sp500.csv generated successfully!")
        else:
            logger.debug("Loading existing S&P 500 data...")
            sp500 = pd.read_csv("sp500.csv", index_col=0, parse_dates=True)

        
        recent_data = sp500.tail(30)[["Close"]].to_dict()
        return jsonify(recent_data)
    except Exception as e:
        logger.error(f"Error fetching S&P 500 data: {e}")
        return jsonify({"error": f"Failed to load S&P 500 data: {e}"}), 500

if __name__ == "__main__":
    app.run(debug=True)  