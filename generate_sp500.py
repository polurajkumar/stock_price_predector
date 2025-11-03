import yfinance as yf
import pandas as pd


print("Downloading S&P 500 historical data...")
sp500 = yf.Ticker("^GSPC").history(period="max")


sp500.to_csv("sp500.csv")
print("sp500.csv generated successfully!")
