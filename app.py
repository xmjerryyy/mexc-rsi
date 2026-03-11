import asyncio
import aiohttp
import pandas as pd
from flask import Flask, request, jsonify
import logging

# ==================== 核心逻辑层 (从 rsi.py 提取并保持不变) ====================
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MexcAPI:
    def __init__(self, proxy_url=None):
        self.proxy_url = proxy_url
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        self._session = None

    async def get_session(self):
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers=self.headers, 
                connector=aiohttp.TCPConnector(ssl=False)
            )
        return self._session

    def _calculate_custom_rsi(self, series, period):
        delta = series.diff(1)
        gain = delta.clip(lower=0).fillna(0)
        loss = -delta.clip(upper=0).fillna(0)

        avg_gain = gain.ewm(com=period - 1, adjust=False).mean()
        avg_loss = loss.ewm(com=period - 1, adjust=False).mean()

        rs = avg_gain / avg_loss.replace(0, 1e-9)

        rsi = 100 - (100 / (1 + rs))
        return rsi

    async def close(self):
        if self._session:
            await self._session.close()

    async def _safe_request(self, url, timeout=10):
        try:
            session = await self.get_session()
            async with session.get(url, proxy=self.proxy_url, timeout=timeout) as resp:
                if resp.status == 403:
                    logger.error(f"403 Forbidden: {url}")
                    return None
                content_type = resp.headers.get('Content-Type', '')
                if 'application/json' not in content_type:
                    return None
                return await resp.json()
        except Exception as e:
            logger.error(f"Request Error [{url}]: {e}")
            return None

    async def get_symbols(self):
        url = "https://contract.mexc.com/api/v1/contract/detail"
        data = await self._safe_request(url)
        if data and data.get('success'):
            return [i['symbol'] for i in data['data'] if i['symbol'].endswith('_USDT')]
        return []

    async def get_kline_data(self, symbol, interval="Min1", timeout=5):
        url = f"https://contract.mexc.com/api/v1/contract/kline/{symbol}?interval={interval}"
        res = await self._safe_request(url, timeout=timeout)
        if res and res.get('success') and res.get('data'):
            return res['data']
        return None

    async def get_rsi_data(self, symbol, interval="Min1", rsi_period=6, semaphore=None):
        if semaphore:
            async with semaphore:
                return await self._calculate_rsi(symbol, interval, rsi_period)
        return await self._calculate_rsi(symbol, interval, rsi_period)

    async def _calculate_rsi(self, symbol, interval, rsi_period):
        kline_data = await self.get_kline_data(symbol, interval)
        if not kline_data: return None
        
        closes = kline_data.get('close', [])
        if len(closes) < rsi_period + 1: return None
        
        try:
            rsi_series = self._calculate_custom_rsi(pd.Series(closes), rsi_period)
            if rsi_series is None or rsi_series.empty: return None
            rsi_val = rsi_series.iloc[-1]
            if pd.isna(rsi_val): return None
            
            # 计算简单的涨跌幅 (最后两根K线收盘价变化)
            price = closes[-1]
            prev_price = closes[-2]
            change = ((price - prev_price) / prev_price) * 100 if prev_price else 0

            return {
                'symbol': symbol,
                'price': price,
                'change': change,
                'rsi': rsi_val
            }
        except Exception as e:
            logger.error(f"Error calculating RSI for {symbol}: {e}")
            return None

# ==================== Flask Web 应用 ====================
app = Flask(__name__)

@app.route('/')
async def home():
    return "Welcome to the Mexc RSI API! Use /rsi endpoint to get RSI data."

@app.route('/rsi', methods=['GET'])
async def get_rsi():
    symbol = request.args.get('symbol')
    interval = request.args.get('interval', 'Min1')
    rsi_period = request.args.get('rsi_period', type=int, default=6)

    if not symbol:
        return jsonify({"error": "Missing 'symbol' parameter"}), 400

    mexc_api = MexcAPI()
    try:
        rsi_data = await mexc_api.get_rsi_data(symbol, interval, rsi_period)
        if rsi_data:
            return jsonify(rsi_data)
        else:
            return jsonify({"error": "Could not retrieve or calculate RSI data"}), 500
    finally:
        await mexc_api.close()

if __name__ == '__main__':
    # Railway 会自动设置 PORT 环境变量
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
