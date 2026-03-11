import asyncio
import aiohttp
import pandas as pd

import logging
import sys
import winsound
import json
import os
import datetime
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QTableWidget, QTableWidgetItem, 
                             QLabel, QHeaderView, QComboBox, QPushButton, 
                             QLineEdit, QFrame, QCheckBox, QSplitter, QProgressBar,
                             QAbstractItemView, QStyledItemDelegate, QGridLayout, QStyle)
from PyQt6.QtGui import QColor, QPalette, QIcon, QFont, QPainter, QBrush, QPen, QLinearGradient, QGradient, QPixmap
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QSize, QRect, QPoint, QPointF, QUrl, QPropertyAnimation, QEasingCurve, pyqtProperty
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from qasync import QEventLoop

# ==================== 核心逻辑层 (保持不变) ====================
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
            return None

# ==================== UI 设计层 (Neon Cyber Pro 全新重构) ====================

# ----------------- 主题配色定义 -----------------
THEME_CYBER = {
    "type": "dark", # 主题类型
    "bg_main": "#0D1117", # 主背景色
    "bg_panel": "#161B22", # 面板背景色
    "bg_hover": "#1F2428", # 悬停背景色
    "border": "#30363D", # 边框颜色
    "text_main": "#E6EDF3", # 主要文本颜色
    "text_dim": "#8B949E", # 次要文本颜色
    "primary": "#00F2FF", # 主色 (霓虹青)
    "secondary": "#7000FF", # 次色 (霓虹紫)
    "success": "#28A745", # 成功色
    "error": "#DC3545", # 错误色
    "warning": "#FFC107", # 警告色
}

THEME_OCEAN_BREEZE = {
    "type": "light", # 主题类型
    "bg_main": "#E0F2F7", # 浅蓝色背景
    "bg_panel": "#FFFFFF", # 白色面板
    "bg_hover": "#EBF8FF", # 浅蓝色悬停
    "border": "#B3E5FC", # 浅蓝色边框
    "text_main": "#263238", # 深灰色文本
    "text_dim": "#607D8B", # 灰色次要文本
    "primary": "#03A9F4", # 天蓝色主色
    "secondary": "#00BCD4", # 青色次色
    "success": "#4CAF50", # 绿色成功色
    "error": "#F44336", # 红色错误色
    "warning": "#FFC107", # 橙色警告色
}

THEME_DARK_FOREST = {
    "type": "dark", # 主题类型
    "bg_main": "#212121", # 深灰背景
    "bg_panel": "#2C2C2C", # 更深的面板
    "bg_hover": "#3A3A3A", # 悬停背景
    "border": "#424242", # 边框
    "text_main": "#E0E0E0", # 浅灰文本
    "text_dim": "#9E9E9E", # 暗灰次要文本
    "primary": "#4CAF50", # 森林绿主色
    "secondary": "#8BC34A", # 浅绿次色
    "success": "#66BB6A", # 成功色
    "error": "#EF5350", # 错误色
    "warning": "#FFEB3B", # 警告色
}

THEMES = {
    "Neon Cyber": THEME_CYBER,
    "Ocean Breeze": THEME_OCEAN_BREEZE,
    "Dark Forest": THEME_DARK_FOREST,
}

def get_global_styles(theme):
    return f"""
        QMainWindow {{
            background-color: {theme['bg_main']};
        }}
        QWidget {{
            color: {theme['text_main']};
            font-family: 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;
            font-size: 13px;
        }}
        QFrame#SidePanel {{
            background-color: {theme['bg_panel']};
            border-right: 1px solid {theme['border']};
        }}
        QFrame#TopPanel {{
            background-color: {theme['bg_panel']};
            border-bottom: 1px solid {theme['border']};
        }}
        QLabel#LogoLabel {{
            font-size: 24px;
            font-weight: 900;
            color: {theme['primary']};
            padding: 20px 10px;
            letter-spacing: 2px;
            border-bottom: 2px solid {theme['secondary']};
        }}
        QLabel#SectionTitle {{
            font-size: 10px;
            font-weight: bold;
            color: {theme['text_main'] if theme['type'] == 'light' else theme['secondary']};
            margin-top: 25px;
            margin-bottom: 10px;
            padding-left: 5px;
            text-transform: uppercase;
            letter-spacing: 1.5px;
        }}
        QPushButton {{
            background-color: transparent;
            border: 1px solid transparent;
            border-radius: 2px;
            padding: 12px 15px;
            color: {theme['text_dim']};
            text-align: left;
            font-weight: 500;
        }}
        QPushButton:hover {{
            background-color: {theme['bg_hover']};
            color: {theme['primary']};
            border-left: 2px solid {theme['primary']};
        }}
        QPushButton:checked {{
            background-color: rgba({int(theme['secondary'][1:3], 16)}, {int(theme['secondary'][3:5], 16)}, {int(theme['secondary'][5:7], 16)}, 0.1);
            color: {theme['primary']};
            border-left: 3px solid {theme['primary']};
            font-weight: bold;
        }}
        QPushButton#PrimaryBtn {{
            background-color: {theme['primary']};
            color: {theme['bg_main']};
            font-weight: 800;
            text-align: center;
            border-radius: 4px;
            text-transform: uppercase;
        }}
        QPushButton#PrimaryBtn:hover {{
            background-color: #FFFFFF;
            border: 1px solid {theme['primary']};
        }}
        QLineEdit, QComboBox {{
            background-color: {theme['bg_main']};
            border: 1px solid {theme['border']};
            border-radius: 0px;
            padding: 8px;
            color: {theme['primary']};
        }}
        QLineEdit:focus, QComboBox:focus {{
            border: 1px solid {theme['primary']};
        }}
        QTableWidget {{
            background-color: {theme['bg_main']};
            gridline-color: {theme['border']};
            border: none;
            alternate-background-color: {theme['bg_hover']};
        }}
        QHeaderView::section {{
            background-color: {theme['bg_panel']};
            color: {theme['text_dim']};
            padding: 12px;
            border: none;
            border-bottom: 2px solid {theme['secondary']};
            font-weight: bold;
            text-transform: uppercase;
        }}
        QTableWidget::item {{
            padding: 5px;
        }}
        QTableWidget {{
            icon-size: 24px;
            gridline-color: {theme['border']};
        }}
        QTableWidget::item:selected {{
            background-color: rgba({int(theme['primary'][1:3], 16)}, {int(theme['primary'][3:5], 16)}, {int(theme['primary'][5:7], 16)}, 0.1);
            color: {theme['primary']};
        }}
        QScrollBar:vertical {{
            border: none;
            background: {theme['bg_main']};
            width: 6px;
        }}
        QScrollBar::handle:vertical {{
            background: {theme['secondary']};
            min-height: 30px;
            border-radius: 3px;
        }}
        QCheckBox {{
            color: {theme['text_dim']};
            spacing: 10px;
        }}
        QCheckBox::indicator {{
            width: 16px;
            height: 16px;
            border: 1px solid {theme['border']};
            background: {theme['bg_main']};
        }}
        QCheckBox::indicator:checked {{
            background: {theme['primary']};
            border: 1px solid {theme['primary']};
        }}
    """

# ----------------- 自定义组件 -----------------

class CyberSwitch(QPushButton):
    """赛博风格滑动开关"""
    def __init__(self, theme, parent=None, checked=False):
        super().__init__(parent)
        self.theme = theme # 存储当前主题
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(46, 22)
        self._thumb_pos = 3 if not checked else 25
        self.animation = QPropertyAnimation(self, b"thumb_pos")
        self.animation.setDuration(200)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutQuad)

    @pyqtProperty(int)
    def thumb_pos(self):
        return self._thumb_pos

    @thumb_pos.setter
    def thumb_pos(self, pos):
        self._thumb_pos = pos
        self.update()

    def nextCheckState(self):
        super().nextCheckState()
        start = self._thumb_pos
        end = 25 if self.isChecked() else 3
        self.animation.setStartValue(start)
        self.animation.setEndValue(end)
        self.animation.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # 轨道
        if self.theme['type'] == 'light':
            bg_color = QColor(self.theme['primary']) if self.isChecked() else QColor(self.theme['border']).darker(110)
            if self.isChecked():
                bg_color.setAlpha(255) # 浅色主题下选中时轨道不透明
        else: # Dark theme
            bg_color = QColor(self.theme['primary']) if self.isChecked() else QColor(self.theme['border'])
            if self.isChecked():
                bg_color.setAlpha(100)
        
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg_color)
        painter.drawRoundedRect(self.rect(), 11, 11)
        
        # 按钮 (Thumb)
        if self.theme['type'] == 'light':
            thumb_color = QColor(self.theme['bg_panel']) if self.isChecked() else QColor(self.theme['text_dim'])
        else: # Dark theme
            thumb_color = QColor(self.theme['primary']) if self.isChecked() else QColor(self.theme['text_dim'])
        painter.setBrush(thumb_color)
        painter.drawEllipse(self._thumb_pos, 3, 16, 16)

    def update_theme(self, theme):
        self.theme = theme
        self.update() # 强制重绘以应用新主题颜色

class RSIDelegate(QStyledItemDelegate):
    """赛博风格 RSI 渲染器 - 分离数值与进度条"""
    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.theme = theme

    def paint(self, painter, option, index):
        if index.column() != 2:
            super().paint(painter, option, index)
            return

        try:
            val = float(index.data(Qt.ItemDataRole.DisplayRole))
        except (ValueError, TypeError):
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 绘制背景
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, option.palette.highlight())

        rect = option.rect
        
        # 1. 绘制数值文本 (左侧固定宽度)
        text_width = 45
        text_rect = QRect(rect.left() + 10, rect.top(), text_width, rect.height())
        
        # 根据 RSI 值选择颜色
        if val >= 70:
            text_color = QColor(self.theme['error'])
        elif val <= 30:
            text_color = QColor(self.theme['success'])
        else:
            text_color = QColor(self.theme['primary'])
        
        if self.theme['type'] == 'light':
            painter.setPen(text_color.darker(150)) # 浅色主题下文本颜色深一点
        else:
            painter.setPen(text_color)
        font = QFont("Consolas", 10, QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"{val:>4.1f}")
        
        # 2. 绘制进度条 (数值右侧)
        bar_margin_v = 18 # 增加垂直边距使条更细
        bar_left = text_rect.right() + 10
        bar_right = rect.right() - 15
        bar_width = bar_right - bar_left
        
        if bar_width > 20:
            bar_rect = QRect(bar_left, rect.top() + bar_margin_v, bar_width, rect.height() - (bar_margin_v * 2))
            
            # 轨道背景
            if self.theme['type'] == 'light':
                painter.setBrush(QColor(self.theme['border'])) # 浅色主题下轨道背景色
            else:
                painter.setBrush(QColor(self.theme['bg_panel']).darker(120)) # 轨道背景色
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(bar_rect, 3, 3)
            
            # 计算填充
            progress = max(0, min(100, val))
            fill_width = int((bar_rect.width() * progress) / 100)
            if fill_width > 0:
                fill_rect = QRect(bar_left, rect.top() + bar_margin_v, fill_width, rect.height() - (bar_margin_v * 2))
                
                gradient = QLinearGradient(QPointF(fill_rect.topLeft()), QPointF(fill_rect.topRight()))
                if self.theme['type'] == 'light':
                    gradient.setColorAt(0, text_color) # 浅色主题下不使用 lighter
                    gradient.setColorAt(1, text_color.darker(120)) # 浅色主题下使用 darker
                else:
                    gradient.setColorAt(0, text_color.lighter(150))
                    gradient.setColorAt(1, text_color)
                
                painter.setBrush(gradient)
                painter.drawRoundedRect(fill_rect, 3, 3)

        painter.restore()

class ModernCryptoTerminal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MEXC Quantum Terminal v2.1")
        self.resize(1280, 800)
        
        self.mexc_api = MexcAPI(proxy_url="http://127.0.0.1:7890")
        self.network_manager = QNetworkAccessManager()
        self.logo_cache = {} # 缓存已下载的 Logo
        
        self.watchlist_file = "my_watchlist.json"
        self.watchlist = self.load_watchlist()
        self.all_symbols = []
        self.is_scanning = False
        
        self.current_theme = THEME_CYBER # 默认主题
        self.setup_ui()
        self.apply_styles("Neon Cyber")
        
        # 定时器
        self.timer = QTimer()
        self.timer.timeout.connect(self.refresh_data)
        self.timer.start(5000) # 5秒刷新一次
        
        QTimer.singleShot(500, self.refresh_data)

    def load_watchlist(self):
        if os.path.exists(self.watchlist_file):
            try:
                with open(self.watchlist_file, 'r') as f: return json.load(f)
            except: return []
        return ["BTC_USDT", "ETH_USDT", "SOL_USDT"]

    def save_watchlist(self):
        with open(self.watchlist_file, 'w') as f: json.dump(self.watchlist, f)

    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        # === 左侧边栏 ===
        sidebar = QFrame()
        sidebar.setObjectName("SidePanel")
        sidebar.setFixedWidth(260)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(15, 20, 15, 20)
        sb_layout.setSpacing(15)

        # 1. Logo/Title
        logo = QLabel("QUANTUM\nTERMINAL")
        logo.setObjectName("LogoLabel")
        logo.setAlignment(Qt.AlignmentFlag.AlignLeft)
        sb_layout.addWidget(logo)

        # 2. 市场选择
        sb_layout.addWidget(QLabel("市场选择 (MARKET)", objectName="SectionTitle"))
        self.btn_all_market = QPushButton("🌐 全部市场")
        self.btn_all_market.setCheckable(True)
        self.btn_all_market.setChecked(True)
        self.btn_all_market.clicked.connect(lambda: self.switch_mode("ALL"))
        
        self.btn_watchlist = QPushButton("⭐ 我的自选")
        self.btn_watchlist.setCheckable(True)
        self.btn_watchlist.clicked.connect(lambda: self.switch_mode("FAV"))
        
        sb_layout.addWidget(self.btn_all_market)
        sb_layout.addWidget(self.btn_watchlist)

        # 3. 策略参数
        sb_layout.addWidget(QLabel("策略参数 (STRATEGY)", objectName="SectionTitle"))
        
        param_grid = QGridLayout()
        param_grid.setVerticalSpacing(10)
        
        param_grid.addWidget(QLabel("RSI 周期:"), 0, 0)
        self.combo_period = QComboBox()
        self.combo_period.addItems(["6", "14", "24"])
        self.combo_period.setCurrentText("6")
        param_grid.addWidget(self.combo_period, 0, 1)
        
        param_grid.addWidget(QLabel("时间周期:"), 1, 0)
        self.combo_interval = QComboBox()
        self.combo_interval.addItems(["1m", "5m", "15m", "1h", "4h", "1d"])
        self.interval_map = {"1m": "Min1", "5m": "Min5", "15m": "Min15", "1h": "Min60", "4h": "Hour4", "1d": "Day1"}
        param_grid.addWidget(self.combo_interval, 1, 1)

        # 一级阈值
        param_grid.addWidget(QLabel("一级超买:"), 2, 0)
        self.input_ob1 = QLineEdit("75")
        param_grid.addWidget(self.input_ob1, 2, 1)

        param_grid.addWidget(QLabel("一级超卖:"), 3, 0)
        self.input_os1 = QLineEdit("25")
        param_grid.addWidget(self.input_os1, 3, 1)

        # 二级阈值
        param_grid.addWidget(QLabel("二级超买:"), 4, 0)
        self.input_ob2 = QLineEdit("80")
        param_grid.addWidget(self.input_ob2, 4, 1)

        param_grid.addWidget(QLabel("二级超卖:"), 5, 0)
        self.input_os2 = QLineEdit("20")
        param_grid.addWidget(self.input_os2, 5, 1)

        sb_layout.addLayout(param_grid)

        # 4. 系统设置
        sb_layout.addWidget(QLabel("系统设置 (SYSTEM)", objectName="SectionTitle"))
        sb_layout.addWidget(QLabel("主题选择:", objectName="SectionTitle"))
        self.combo_theme = QComboBox()
        self.combo_theme.addItems(list(THEMES.keys()))
        self.combo_theme.setCurrentText("Neon Cyber")
        self.combo_theme.currentIndexChanged.connect(self.change_theme)
        sb_layout.addWidget(self.combo_theme)
        self.chk_sound = QCheckBox("🔊 启用声音警报")
        self.chk_sound.setChecked(True)
        self.chk_sound.setStyleSheet(f"color: {self.current_theme['text_dim']}; spacing: 8px;")
        sb_layout.addWidget(self.chk_sound)

        sb_layout.addStretch()
        
        # 底部状态
        self.lbl_status = QLabel("Ready")
        self.lbl_status.setStyleSheet(f"color: {THEME_CYBER['primary']}; font-size: 11px;")
        sb_layout.addWidget(self.lbl_status)

        main_layout.addWidget(sidebar)

        # === 右侧主内容区 ===
        content_area = QWidget()
        ca_layout = QVBoxLayout(content_area)
        ca_layout.setContentsMargins(0, 0, 0, 0)
        ca_layout.setSpacing(10)

        # 1. 顶部工具栏
        top_bar = QFrame()
        top_bar.setObjectName("TopPanel")
        top_bar.setFixedHeight(60)
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(15, 0, 15, 0)

        self.input_search = QLineEdit()
        self.input_search.setPlaceholderText("🔍 搜索币种 (例如: BTC)")
        self.input_search.setFixedWidth(250)
        self.input_search.textChanged.connect(self.filter_table)
        
        self.lbl_market_stats = QLabel("正在加载数据...")
        self.lbl_market_stats.setStyleSheet(f"color: {THEME_CYBER['secondary']}; font-weight: bold;")

        tb_layout.addWidget(self.input_search)
        tb_layout.addStretch()
        tb_layout.addWidget(self.lbl_market_stats)
        
        ca_layout.addWidget(top_bar)

        # 数据表格
        self.table = QTableWidget()
        # 列定义：标的，价格，RSI(美化)，信号(中文)，自选(美化)，趋势
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["标的 (Symbol)", "价格 (Price)", "RSI 强度 (RSI)", "交易信号", "自选", "趋势"])
        
        header = self.table.horizontalHeader()
        header.setSectionsMovable(False) # 禁止列移动

        # 设置各列的调整模式
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed) # 标的列固定宽度
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive) # 价格列可交互调整
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch) # RSI列自动拉伸
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive) # 交易信号列可交互调整
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive) # 自选列可交互调整
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive) # 趋势列可交互调整

        # 设置最小列宽，防止缩小过小
        header.setMinimumSectionSize(40) # 默认最小宽度

        # 初始宽度设置
        self.table.setColumnWidth(0, 180) # 标的 (固定宽度)
        self.table.setColumnWidth(1, 120) # 价格 (初始宽度)
        # RSI 列是 Stretch 模式，无需设置固定宽度
        self.table.setColumnWidth(3, 120) # 交易信号 (初始宽度)
        self.table.setColumnWidth(4, 60)  # 自选 (初始宽度)
        self.table.setColumnWidth(5, 50)  # 趋势 (初始宽度)
        
        # 表格配置
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(48) # 增加默认行高到 48px
        self.table.setShowGrid(True) # 显示网格线
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setItemDelegate(RSIDelegate(self.table)) # 应用自定义渲染
        # 移除 itemChanged 信号连接，因为没有独立声音开关了
        
        ca_layout.addWidget(self.table)
        
        main_layout.addWidget(content_area)

    def apply_styles(self, theme_name="Neon Cyber"):
        self.current_theme = THEMES.get(theme_name, THEME_CYBER) # 默认使用赛博主题
        self.setStyleSheet(get_global_styles(self.current_theme))
        # 更新委托的颜色
        self.table.setItemDelegateForColumn(2, RSIDelegate(self.current_theme))
        # 更新 CyberSwitch 的颜色
        # 遍历所有 CyberSwitch 实例并更新
        for child in self.findChildren(CyberSwitch):
            child.update_theme(self.current_theme)

    def change_theme(self, index):
        theme_name = self.combo_theme.currentText()
        self.apply_styles(theme_name)

    def get_logo(self, symbol):
        """异步获取币种 Logo"""
        coin = symbol.split('_')[0].upper()
        if coin in self.logo_cache:
            return self.logo_cache[coin]
        
        # 立即设为 None 防止重复请求
        self.logo_cache[coin] = None
        
        # MEXC 官方 Logo 地址模式
        url = f"https://www.mexc.com/static/coin/logo/{coin}.png"
        
        request = QNetworkRequest(QUrl(url))
        reply = self.network_manager.get(request)
        reply.finished.connect(lambda: self.on_logo_downloaded(reply, coin))
        
        # 返回占位图或 None
        return None

    def on_logo_downloaded(self, reply, coin):
        if reply.error() == QNetworkReply.NetworkError.NoError:
            data = reply.readAll()
            pixmap = QPixmap()
            if pixmap.loadFromData(data):
                # 缩放到合适大小并缓存
                self.logo_cache[coin] = QIcon(pixmap.scaled(24, 24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                # 重新触发刷新以显示图片（这里只更新表格中对应的项即可）
                self.update_logos_in_table(coin)
        reply.deleteLater()

    def update_logos_in_table(self, coin):
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and item.text().startswith(coin):
                item.setIcon(self.logo_cache[coin])

    def switch_mode(self, mode):
        if mode == "ALL":
            self.btn_all_market.setChecked(True)
            self.btn_watchlist.setChecked(False)
        else:
            self.btn_all_market.setChecked(False)
            self.btn_watchlist.setChecked(True)
        self.refresh_data()

    def filter_table(self):
        search_text = self.input_search.text().upper()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and search_text in item.text():
                self.table.setRowHidden(row, False)
            else:
                self.table.setRowHidden(row, True)

    def toggle_fav(self, symbol, is_fav):
        if is_fav and symbol not in self.watchlist:
            self.watchlist.append(symbol)
        elif not is_fav and symbol in self.watchlist:
            self.watchlist.remove(symbol)
        self.save_watchlist()
        
        if self.btn_watchlist.isChecked():
            self.refresh_data()




    def refresh_data(self):
        asyncio.create_task(self._async_refresh())

    async def _async_refresh(self):
        if self.is_scanning: return
        self.is_scanning = True
        self.lbl_status.setText("正在扫描市场数据...")
        
        try:
            # 1. 获取所有交易对 (如果是第一次)
            if not self.all_symbols:
                self.all_symbols = await self.mexc_api.get_symbols()
            
            # 2. 确定目标列表
            if self.btn_watchlist.isChecked():
                target_symbols = self.watchlist
            else:
                target_symbols = self.all_symbols
            
            # 3. 准备参数
            interval = self.interval_map.get(self.combo_interval.currentText(), "Min1")
            period = int(self.combo_period.currentText())
            try:
                thresholds = {
                    'ob1': float(self.input_ob1.text()),
                    'os1': float(self.input_os1.text()),
                    'ob2': float(self.input_ob2.text()),
                    'os2': float(self.input_os2.text())
                }
            except:
                self.thresholds = {'ob1': 75, 'os1': 25, 'ob2': 80, 'os2': 20}

            # 4. 限制并发请求
            scan_list = target_symbols

            semaphore = asyncio.Semaphore(20)
            tasks = [self.mexc_api.get_rsi_data(s, interval, period, semaphore) for s in scan_list]
            
            results = await asyncio.gather(*tasks)
            valid_results = [r for r in results if r]
            
            self.update_table(valid_results, thresholds)
            self.lbl_market_stats.setText(f"市场: {len(self.all_symbols)} | 扫描: {len(scan_list)} | 警报: {self.alert_count}")
            
        except Exception as e:
            logger.error(f"Refresh failed: {e}")
            self.lbl_status.setText("刷新失败")
        finally:
            self.is_scanning = False
            self.lbl_status.setText(f"最后更新: {datetime.datetime.now().strftime('%H:%M:%S')}")

    def update_table(self, data, thresholds):
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.alert_count = 0
        trigger_sound = False
        
        # 排序：根据 RSI 排序，便于观察极端情况
        data.sort(key=lambda x: x['rsi'], reverse=True)
        
        for row, item in enumerate(data):
            self.table.insertRow(row)
            symbol = item['symbol']
            price = item['price']
            change = item['change']
            rsi = item['rsi']
            
            # 信号逻辑
            signal = "-"
            color = THEME_CYBER['text_dim']
            
            if rsi >= thresholds['ob2']:
                signal = "二级超买"
                color = THEME_CYBER['error']
                self.alert_count += 1
                trigger_sound = True
            elif rsi >= thresholds['ob1']:
                signal = "一级超买"
                color = "#FF8C00" # 橙色
                self.alert_count += 1
                trigger_sound = True
            elif rsi <= thresholds['os2']:
                signal = "二级超卖"
                color = THEME_CYBER['success']
                self.alert_count += 1
                trigger_sound = True
            elif rsi <= thresholds['os1']:
                signal = "一级超卖"
                color = "#98FB98" # 淡绿色
                self.alert_count += 1
                trigger_sound = True

            # 0. Symbol
            sym_item = QTableWidgetItem(symbol.replace("_USDT", ""))
            sym_item.setFont(QFont("JetBrains Mono", 10, QFont.Weight.Bold))
            sym_item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            
            # 设置 Logo
            logo_icon = self.get_logo(symbol)
            if logo_icon:
                sym_item.setIcon(logo_icon)
                
            self.table.setItem(row, 0, sym_item)
            
            # 1. Price
            price_item = QTableWidgetItem(f"{price:.6f}".rstrip('0').rstrip('.'))
            price_item.setFont(QFont("Consolas", 10))
            self.table.setItem(row, 1, price_item)
            
            # 2. RSI (Delegate handles painting)
            rsi_item = QTableWidgetItem()
            rsi_item.setData(Qt.ItemDataRole.DisplayRole, rsi)
            self.table.setItem(row, 2, rsi_item)
            
            # 3. Signal
            sig_item = QTableWidgetItem(signal)
            sig_item.setForeground(QColor(color))
            sig_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            sig_item.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
            self.table.setItem(row, 3, sig_item)
            
            # 4. Action (Fav Switch)
            is_fav = symbol in self.watchlist
            switch = CyberSwitch(self.current_theme, checked=is_fav)
            switch.clicked.connect(lambda checked, s=symbol: self.toggle_fav(s, checked))
            
            container = QWidget()
            layout = QHBoxLayout(container)
            layout.addWidget(switch)
            layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.setContentsMargins(0, 0, 0, 0)
            self.table.setCellWidget(row, 4, container)

            # 5. Trend (Arrow)
            trend_item = QTableWidgetItem("↗" if change > 0 else "↘")
            trend_item.setForeground(QColor(THEME_CYBER['success'] if change > 0 else THEME_CYBER['error']))
            trend_item.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
            trend_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 5, trend_item)

        self.table.setSortingEnabled(True)
        self.filter_table() # Re-apply search filter
        
        if trigger_sound and self.chk_sound.isChecked():
            winsound.Beep(1000, 200)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    window = ModernCryptoTerminal()
    window.show()
    
    with loop:
        loop.run_forever()
