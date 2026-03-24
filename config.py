import os
from dotenv import load_dotenv

load_dotenv()

# ==============================================
# EXCHANGE AYARLARI
# ==============================================
EXCHANGE = "binance"
API_KEY = os.getenv("BINANCE_API_KEY", "")
API_SECRET = os.getenv("BINANCE_API_SECRET", "")
TESTNET = True  # Gercek trade icin False yap — DIKKAT: gercek para kullanilir!
USE_MOCK = os.getenv("USE_MOCK", "True").lower() == "true"

# ==============================================
# SERMAYE & RİSK
# ==============================================
INITIAL_CAPITAL_TRY = 1000
INITIAL_CAPITAL_USDT = None  # Otomatik hesaplanır

RISK_PER_TRADE = 0.015       # İşlem başına max risk: %1.5
MAX_OPEN_POSITIONS = 3
MAX_DAILY_LOSS_PCT = 0.05    # Günlük max kayıp: %5
MAX_WEEKLY_LOSS_PCT = 0.10   # Haftalık max kayıp: %10
MAX_DRAWDOWN_PCT = 0.20      # Max drawdown: %20

LEVERAGE = 3

# ==============================================
# STRATEJİ PARAMETRELERİ
# ==============================================
PRIMARY_TIMEFRAME = "1h"
SECONDARY_TIMEFRAME = "4h"
ENTRY_TIMEFRAME = "15m"

TRADING_PAIRS = [
    "BTC/USDT",
    "ETH/USDT",
    "SOL/USDT",
]

# Ticker'da gosterilecek ek piyasa verileri (sadece izleme)
WATCH_PAIRS = [
    "BTC/USDT",
    "ETH/USDT",
    "SOL/USDT",
    "XAU/USD",
    "EUR/USD",
    "BNB/USDT",
    "DOGE/USDT",
    "AVAX/USDT",
]

# TRY/USDT kuru (yaklasik)
TRY_USDT_RATE = 35.0

# Strateji tipleri
STRATEGY_TYPES = ["SCALP", "SWING", "TREND", "GRID"]
ACTIVE_STRATEGY = "TREND"

# EMA
EMA_FAST = 9
EMA_SLOW = 21
EMA_TREND = 50

# RSI
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30

# ATR
ATR_PERIOD = 14
ATR_STOP_MULTIPLIER = 2.0    # Optimizer sonucu: 2.0 en iyi (BTC 5.5 ay backtest)
ATR_TP_MULTIPLIER = 3.0      # TP1=1R, TP2=2R, TP3=3R (degismiyor)

# MACD
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

# Bollinger Bands
BB_PERIOD = 20
BB_STD = 2.0

# ADX
ADX_PERIOD = 14

# Volume
VOLUME_MA_PERIOD = 20
VOLUME_THRESHOLD = 1.5

# ==============================================
# ÇALIŞMA ZAMANLARI
# ==============================================
AVOID_HOURS_UTC = [0, 1, 2, 3]
AVOID_NEWS = True

# ==============================================
# TELEGRAM
# ==============================================
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# ==============================================
# LOGLAMA
# ==============================================
LOG_DIR = "logs"
LOG_LEVEL = "INFO"
