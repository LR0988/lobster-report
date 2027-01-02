"""
Global Sovereign Service (Scheme A Upgrade - Direct SQLite Database Connection)
直連本機 tw_stock.db 資料庫，動態計算最新美股、台股、全球泰坦旗艦行情與持倉
絕不使用過期靜態快取
"""

import os
import sys
import copy
import json
import pickle
import sqlite3
import numpy as np
import pandas as pd
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "tw_stock.db")
local_template = os.path.join(os.path.dirname(__file__), "frontend", "src", "data", "defaultGlobalSovereignData.json")
parent_template = os.path.join(os.path.dirname(__file__), "..", "openclaw_test", "frontend", "src", "data", "defaultGlobalSovereignData.json")
TEMPLATE_PATH = local_template if os.path.exists(local_template) else parent_template

GLOBAL_STOCK_NAME_MAP = {
    '8996.TW': '高力 (Kaori 水冷散熱飆股)',
    '8996': '高力',
    '3017.TW': '奇鋐 (AI 水冷散熱龍頭)',
    '3017': '奇鋐',
    '3008.TW': '大立光 (Largan 光學鏡頭鏡王)',
    '3008': '大立光',
    '3037.TW': '欣興 (Unimicron 載板王者)',
    '3037': '欣興',
    '3443.TW': '創意 (Global Unichip ASIC)',
    '3443': '創意',
    '2330.TW': '台積電 (TSMC 神山)',
    '2330': '台積電',
    '2454.TW': '聯發科 (MediaTek 晶片霸主)',
    '2454': '聯發科',
    '2382.TW': '廣達 (AI 伺服器代工)',
    '2382': '廣達',
    '3231.TW': '緯創 (AI 代工伺服器)',
    '3231': '緯創',
    '6669.TW': '緯穎 (AI 伺服器巨頭)',
    '6669': '緯穎',
    '2317.TW': '鴻海 (電子代工巨擘)',
    '2317': '鴻海',
    '2308.TW': '台達電 (綠能電源龍頭)',
    '2308': '台達電',
    '3661.TW': '世芯-KY (AI ASIC 矽智財)',
    '3661': '世芯-KY',
    '2603.TW': '長榮海運 (貨櫃航運龍頭)',
    '2603': '長榮',
    '2609.TW': '陽明海運 (貨櫃航運)',
    '2609': '陽明',
    '1513.TW': '中興電 (重電設備龍頭)',
    '1519.TW': '華城 (變壓器重電王者)',
    '2356.TW': '英業達 (AI 伺服器代工)',
    '2376.TW': '技嘉 (AI 伺服器板卡)',
    '2368.TW': '金像電 (AI 伺服器高階 PCB 龍頭)',
    '2368': '金像電',
    '3533.TW': '嘉澤 (伺服器 CPU 插槽龍頭)',
    '3533': '嘉澤',
    '6257.TW': '矽格 (AI/HPC 晶片封測大廠)',
    '6257': '矽格',
    '2301.TW': '光寶科 (AI 伺服器電源龍頭)',
    '2301': '光寶科',
    '3034.TW': '聯詠 (IC 設計驅動晶片龍頭)',
    '3034': '聯詠',
    '2395.TW': '研華 (全球工業電腦 IPC 霸主)',
    '2395': '研華',
    '2345.TW': '智邦 (AI 800G 網通交換器龍頭)',
    '2345': '智邦',
    '2379.TW': '瑞昱 (網通 IC 設計大廠)',
    '2379': '瑞昱',
    '2383.TW': '台光電 (AI 伺服器 CCL 銅箔基板霸主)',
    '2383': '台光電',
    '3711.TW': '日月光投控 (全球先進封測龍頭)',
    '3711': '日月光投控',
    '2059.TW': '川湖 (AI 伺服器導軌霸主)',
    '2059': '川湖',
    '6805.TW': '富世達 (AI 水冷快接頭與軸承龍頭)',
    '6805': '富世達',
    '3036.TW': '文曄 (全球半導體通路巨擘)',
    '3036': '文曄',
    '6415.TW': '矽力*-KY (電源管理 IC 龍頭)',
    '6415': '矽力*-KY',
    'MRNA': '莫德納 (Moderna mRNA生技巨擘)',
    'MU': '美光科技 (Micron HBM記憶體巨頭)',
    'WDC': '威騰電子 (Western Digital 儲存巨擘)',
    'SNDK': 'SanDisk (閃迪 NAND Flash 儲存霸主)',
    'STX': '希捷科技 (Seagate AI大容量硬碟龍頭)',
    'GLW': '康寧 (Corning AI光纖與特種玻璃霸主)',
    'CIEN': 'Ciena (AI資料中心高速光通訊龍頭)',
    'LITE': 'Lumentum (高速光模組與雷射霸主)',
    'COHR': 'Coherent (AI光收發模組巨擘)',
    'ANET': 'Arista Networks (AI雲端高速交換器霸主)',
    'APH': '安費諾 (Amphenol AI高速連接器霸主)',
    'DELL': '戴爾科技 (Dell AI伺服器巨頭)',
    'ORCL': '甲骨文 (Oracle AI雲端資料庫巨擘)',
    'PLTR': 'Palantir (AI軍工與企業決策大數據霸主)',
    'GEV': 'GE Vernova (AI電力電網與燃氣渦輪霸主)',
    'VST': 'Vistra (北美核電與AI獨立發電龍頭)',
    'CEG': 'Constellation Energy (北美最大核電巨擘)',
    'PWR': 'Quanta Services (北美電網基建工程霸主)',
    'ETN': '伊頓 (Eaton AI資料中心電力管理巨擘)',
    'FIX': 'Comfort Systems (AI資料中心液冷機電龍頭)',
    'GE': '奇異航太 (GE Aerospace 航空發動機霸主)',
    'HWM': 'Howmet Aerospace (航太渦輪葉片霸主)',
    'UBER': '優步 (Uber 全球移動與外送平台霸主)',
    'HOOD': 'Robinhood (新世代金融科技券商龍頭)',
    'KKR': 'KKR (全球私募股權與另類資產巨擘)',
    'BX': '黑石集團 (Blackstone 全球另類資產之王)',
    'GS': '高盛集團 (Goldman Sachs 頂級投行)',
    'JPM': '摩根大通 (JPMorgan 美股金融巨擘)',
    'INTC': '英特爾 (Intel 晶圓代工與x86處理器)',
    'TXN': '德州儀器 (Texas Instruments 類比IC霸主)',
    'ADI': '亞德諾半導體 (Analog Devices 類比晶片)',
    'ON': '安森美 (onsemi 車用與碳化矽功率半導體)',
    'NXPI': '恩智浦 (NXP 車用半導體巨擘)',
    'MPWR': '芯源系統 (Monolithic Power AI電源晶片王)',
    'TER': '泰瑞達 (Teradyne 半導體自動化測試設備)',
    'CRWD': 'CrowdStrike (終端資安龍頭)',
    'FTNT': 'Fortinet (飛塔網路資安)',
    'PANW': '派拓網路 (Palo Alto 資安龍頭)',
    'SMCI': '美超微 (Supermicro AI液冷伺服器)',
    'LLY': '禮來 (Eli Lilly 製藥巨擘)',
    'NVDA': '輝達 (NVIDIA AI算力之王)',
    'AVGO': '博通 (Broadcom 網通與ASIC霸主)',
    'TSLA': '特斯拉 (Tesla 自動駕駛與機器人)',
    'AAPL': '蘋果 (Apple)',
    'MSFT': '微軟 (Microsoft)',
    'AMZN': '亞馬遜 (Amazon)',
    'GOOGL': '谷歌 (Alphabet)',
    'META': 'Meta (臉書)',
    'NFLX': '網飛 (Netflix 串流霸主)',
    'AMD': '超微半導體 (AMD)',
    'KLAC': '科磊 (KLA 半導體檢測設備王)',
    'LRCX': '科林研發 (Lam Research 蝕刻設備)',
    'AMAT': '應用材料 (半導體設備巨頭)',
    'SNPS': '新思科技 (Synopsys EDA晶片設計)',
    'CDNS': '益華電腦 (Cadence EDA龍頭)',
    'DASH': 'DoorDash (北美外送龍頭)',
    'ABNB': 'Airbnb (全球旅宿平台)',
    'BKNG': 'Booking Holdings (全球旅遊龍頭)',
    'MPC': '馬拉松石油 (Marathon Petroleum 煉油巨擘)',
    'VLO': '瓦萊羅能源 (Valero Energy 北美煉油龍頭)',
    'PSX': '菲利普斯66 (Phillips 66 能源化工巨擘)',
    'COP': '康菲石油 (ConocoPhillips 頁岩油氣巨擘)',
    'XOM': '埃克森美孚 (ExxonMobil 全球能源霸主)',
    'CVX': '雪佛龍 (Chevron 全球綜合能源巨頭)',
    'MRK': '默沙東 (Merck 全球免疫腫瘤藥王)',
    'BIIB': '百健 (Biogen 神經科學與生技巨擘)',
    'GILD': '吉利德科學 (Gilead 抗病毒生技巨頭)',
    'AMGN': '安進 (Amgen 全球生物製藥龍頭)',
    'REGN': '再生元製藥 (Regeneron 單株抗體霸主)',
    'VRTX': '福泰製藥 (Vertex 基因編輯與止痛新藥王)',
    'ABBV': '艾伯維 (AbbVie 免疫學新藥巨擘)',
    'APP': 'AppLovin (AI廣告變現引擎霸主)',
    'COIN': 'Coinbase (北美合規加密資產交易所龍頭)',
    'BE': 'Bloom Energy (AI資料中心固態氧化物燃料電池霸主)',
    'RDDT': 'Reddit (全球最大社群論壇與AI語料庫)',
    'EXE': 'Expand Energy (北美最大天然氣生產商)',
    'TKO': 'TKO集團 (UFC與WWE全球體育娛樂霸主)',
    'XYZ': 'Block (Square與Cash App金融科技巨頭)',
    'OKTA': 'Okta (企業雲端身分認證資安龍頭)',
    'TWLO': 'Twilio (雲端通訊API平台龍頭)',
    'P': 'Everpure (全快閃企業儲存龍頭・原PSTG)',
    'Q': 'Qnity電子 (半導體先進材料龍頭)',
    'HONA': '霍尼韋爾航太 (Honeywell Aerospace 航電霸主)',
    'FDXF': '聯邦快遞貨運 (FedEx Freight 北美零擔貨運王)',
    'VMRK': 'Vivmark住宅 (北美住宅REITs)',
    'VYLR': 'Vylor農業 (種業與農業科技)',
    'SKYD': 'Skydance影業 (好萊塢影視娛樂巨擘)',
    'PSKY': '派拉蒙天舞 (Paramount Skydance 影視巨擘)',
    'ELV': 'Elevance醫療 (北美醫療保險巨擘)',
    'CPAY': 'Corpay (企業跨境支付與車隊卡龍頭)',
    'EG': 'Everest集團 (全球再保險巨擘)',
    'RVTY': 'Revvity (生命科學與診斷儀器龍頭)',
    'BALL': '波爾公司 (全球鋁罐包裝霸主)',
    'WTW': '韋萊韜悅 (全球風險管理與保險經紀巨頭)',
    'MRSH': '威達信 (Marsh McLennan 全球保險顧問龍頭)',
    'SW': 'Smurfit WestRock (全球紙業包裝龍頭)',
    'SOLV': 'Solventum (3M分拆醫療器材巨頭)',
    'VLTO': 'Veralto (丹納赫分拆水質與檢測龍頭)',
    'VTRS': '暉致醫藥 (Viatris 全球學名藥大廠)',
    'WSM': 'Williams-Sonoma (北美高端家居零售龍頭)',
    'DDOG': 'Datadog (雲端可觀測性與AI監控龍頭)',
    'AXON': 'Axon Enterprise (執法泰瑟槍與雲端證據霸主)',
    'DECK': 'Deckers Outdoor (HOKA跑鞋母公司)',
    'FICO': 'Fair Isaac (北美信用評分壟斷霸主)',
    'GDDY': 'GoDaddy (全球網域與中小企業雲端服務王)',
    'JBL': '捷普科技 (Jabil AI伺服器代工巨頭)',
    'BLDR': 'Builders FirstSource (北美建材供應龍頭)',
    'KVUE': 'Kenvue (嬌生分拆消費保健巨頭)'
}

def _resolve_display_name(ticker: str, cursor=None) -> str:
    if ticker in GLOBAL_STOCK_NAME_MAP:
        return GLOBAL_STOCK_NAME_MAP[ticker]
    base = ticker.split(".")[0]
    if base in GLOBAL_STOCK_NAME_MAP:
        return f"{GLOBAL_STOCK_NAME_MAP[base]} ({ticker})"
    if cursor and (ticker.endswith(".TW") or base.isdigit()):
        try:
            cursor.execute("SELECT stock_name FROM daily_stock WHERE stock_id = ? AND stock_name IS NOT NULL ORDER BY date DESC LIMIT 1", (base,))
            row = cursor.fetchone()
            if row and row[0]:
                return f"{row[0]} ({ticker})"
        except Exception:
            pass
    return ticker

def _normalize_group_23(sec, ind):
    """Map sector/industry into 23 cross-market functional peer groups (mirrors export_g11_pit_detailed_history)."""
    if ind is None:
        ind = ""
    if sec is None:
        sec = "Unclassified"
    ind_l = ind.lower()
    if "semiconductor" in ind_l or "solar" in ind_l: return "G_SEMI"
    if "hardware" in ind_l or "consumer electronics" in ind_l or "data storage" in ind_l: return "G_HARDWARE_STORAGE"
    if "electronic component" in ind_l or "scientific & technical" in ind_l or "opto" in ind_l: return "G_ELEC_COMP"
    if "communication equipment" in ind_l: return "G_COMM_EQUIP"
    if "software" in ind_l or "information technology" in ind_l: return "G_SOFTWARE_IT"
    if "internet" in ind_l or "gaming" in ind_l or "entertainment" in ind_l or "advertising" in ind_l or "media" in ind_l: return "G_INTERNET_MEDIA"
    if "telecom" in ind_l: return "G_TELECOM"
    if "biotech" in ind_l: return "G_BIOTECH"
    if "drug" in ind_l or "pharma" in ind_l: return "G_PHARMA"
    if "medical" in ind_l or "diagnostics" in ind_l or "healthcare" in ind_l: return "G_MEDTECH_HC"
    if "refining" in ind_l: return "G_OIL_REFINING"
    if "oil & gas" in ind_l or "coal" in ind_l or sec == "Energy": return "G_OIL_UPSTREAM"
    if "aerospace" in ind_l or "defense" in ind_l: return "G_AERO_DEFENSE"
    if "shipping" in ind_l or "marine" in ind_l or "airline" in ind_l or "rail" in ind_l or "freight" in ind_l or "trucking" in ind_l: return "G_TRANSPORT_SHIPPING"
    if "electrical equipment" in ind_l or "industrial machinery" in ind_l or "building products" in ind_l or "engineering" in ind_l or sec == "Industrials": return "G_INDUSTRIAL_POWER"
    if "steel" in ind_l or "copper" in ind_l or "aluminum" in ind_l or "metal" in ind_l or "gold" in ind_l or "mining" in ind_l: return "G_METALS_MINING"
    if "chemical" in ind_l or "agricultural" in ind_l or sec == "Basic Materials": return "G_CHEMICALS_MAT"
    if "auto" in ind_l: return "G_AUTO"
    if "home" in ind_l or "residential" in ind_l or sec == "Real Estate": return "G_HOUSING_REIT"
    if "retail" in ind_l or "apparel" in ind_l or "department" in ind_l or "restaurant" in ind_l or "travel" in ind_l or "lodging" in ind_l or "leisure" in ind_l or sec == "Consumer Cyclical": return "G_CONSUMER_CYC"
    if sec == "Consumer Defensive" or "food" in ind_l or "beverage" in ind_l or "household" in ind_l or "tobacco" in ind_l: return "G_CONSUMER_DEF"
    if "bank" in ind_l or "insurance" in ind_l or "capital" in ind_l or "asset" in ind_l or "credit" in ind_l or "financial" in ind_l or sec == "Financial Services": return "G_FINANCIALS"
    if sec == "Utilities" or "utilities" in ind_l or "power" in ind_l: return "G_UTILITIES_POWER"
    return f"G_{sec.upper()}"


def _clean_group_23(raw_g: str) -> str:
    """R26-GOLD 23-族群別名收斂（與 export_g11_pit_detailed_history.py 100% 同步）。"""
    if raw_g == "G_TECHNOLOGY":
        return "G_HARDWARE_STORAGE"
    if raw_g == "G_COMMUNICATION SERVICES":
        return "G_INTERNET_MEDIA"
    if raw_g == "G_HEALTHCARE":
        return "G_MEDTECH_HC"
    return raw_g


_R26_A1_SET = {
    "G_SEMI", "G_HARDWARE_STORAGE", "G_ELEC_COMP", "G_COMM_EQUIP",
    "G_SOFTWARE_IT", "G_INTERNET_MEDIA", "G_INDUSTRIAL_POWER", "G_AERO_DEFENSE",
}
_R26_A2_ALL_SET = {
    "G_PHARMA", "G_BIOTECH", "G_MEDTECH_HC",
    "G_CONSUMER_DEF", "G_UTILITIES_POWER", "G_TELECOM",
}
_R26_A2_NPT_SET = {"G_MEDTECH_HC", "G_UTILITIES_POWER", "G_BIOTECH", "G_CONSUMER_DEF"}
_R26_FINCC_SET = {"G_FINANCIALS", "G_CONSUMER_CYC"}

_TW_EXACT_OVERRIDE_23 = {
    "2330.TW": ("Technology", "Semiconductors"), "2303.TW": ("Technology", "Semiconductors"),
    "2454.TW": ("Technology", "Semiconductors"), "3034.TW": ("Technology", "Semiconductors"),
    "2379.TW": ("Technology", "Semiconductors"), "3443.TW": ("Technology", "Semiconductors"),
    "3661.TW": ("Technology", "Semiconductors"), "2408.TW": ("Technology", "Semiconductors"),
    "2344.TW": ("Technology", "Semiconductors"), "3711.TW": ("Technology", "Semiconductors"),
    "3035.TW": ("Technology", "Semiconductors"), "6531.TW": ("Technology", "Semiconductors"),
    "2448.TW": ("Technology", "Electronic Components"), "2317.TW": ("Technology", "Computer Hardware"),
    "2382.TW": ("Technology", "Computer Hardware"), "3231.TW": ("Technology", "Computer Hardware"),
    "2357.TW": ("Technology", "Computer Hardware"), "2353.TW": ("Technology", "Computer Hardware"),
    "2376.TW": ("Technology", "Computer Hardware"), "2377.TW": ("Technology", "Computer Hardware"),
    "2395.TW": ("Technology", "Computer Hardware"), "6669.TW": ("Technology", "Computer Hardware"),
    "2301.TW": ("Technology", "Computer Hardware"), "3017.TW": ("Technology", "Computer Hardware"),
    "2327.TW": ("Technology", "Electronic Components"), "2492.TW": ("Technology", "Electronic Components"),
    "3037.TW": ("Technology", "Electronic Components"), "8046.TW": ("Technology", "Electronic Components"),
    "3189.TW": ("Technology", "Electronic Components"), "2308.TW": ("Technology", "Electronic Components"),
    "3008.TW": ("Technology", "Electronic Components"), "2345.TW": ("Technology", "Communication Equipment"),
    "2498.TW": ("Technology", "Communication Equipment"),
    "6504.TW": ("Consumer Defensive", "Household & Personal Products"),
    "6505.TW": ("Energy", "Oil & Gas Refining & Marketing"),
    "6510.TW": ("Technology", "Semiconductors"), "6515.TW": ("Technology", "Semiconductor Equipment & Materials"),
    "6525.TW": ("Technology", "Semiconductors"), "6526.TW": ("Technology", "Semiconductors"),
    "6533.TW": ("Technology", "Semiconductors"), "6541.TW": ("Healthcare", "Biotechnology"),
    "6547.TW": ("Healthcare", "Biotechnology"), "6550.TW": ("Healthcare", "Biotechnology"),
    "6552.TW": ("Technology", "Semiconductors"), "6558.TW": ("Industrials", "Electrical Equipment & Parts"),
    "6582.TW": ("Basic Materials", "Specialty Chemicals"), "6589.TW": ("Healthcare", "Biotechnology"),
    "6592.TW": ("Financial Services", "Credit Services"), "6598.TW": ("Healthcare", "Biotechnology"),
}

_TW_PREFIX_MAP_23 = {
    "11": ("Basic Materials", "Building Materials"), "12": ("Consumer Defensive", "Packaged Foods"),
    "13": ("Basic Materials", "Specialty Chemicals"), "14": ("Consumer Cyclical", "Apparel & Textiles"),
    "15": ("Industrials", "Specialty Industrial Machinery"), "16": ("Industrials", "Electrical Equipment & Parts"),
    "17": ("Healthcare", "Drug Manufacturers"), "18": ("Basic Materials", "Building Materials"),
    "19": ("Basic Materials", "Paper & Paper Products"), "20": ("Basic Materials", "Steel"),
    "21": ("Consumer Cyclical", "Auto Parts"), "22": ("Consumer Cyclical", "Auto Manufacturers"),
    "23": ("Technology", "Electronic Components"), "24": ("Technology", "Semiconductors"),
    "25": ("Real Estate", "Real Estate"), "26": ("Industrials", "Marine Shipping & Airlines"),
    "27": ("Consumer Cyclical", "Travel & Leisure"), "28": ("Financial Services", "Banks & Financials"),
    "29": ("Consumer Cyclical", "Specialty Retail"), "30": ("Technology", "Electronic Components"),
    "31": ("Technology", "Electronic Components"), "32": ("Technology", "Computer Hardware"),
    "33": ("Technology", "Electronic Components"), "34": ("Technology", "Electronic Components"),
    "35": ("Technology", "Semiconductors"), "36": ("Technology", "Electronic Components"),
    "37": ("Technology", "Computer Hardware"), "49": ("Technology", "Communication Equipment"),
    "52": ("Technology", "Semiconductors"), "53": ("Technology", "Electronic Components"),
    "54": ("Technology", "Electronic Components"), "55": ("Real Estate", "Real Estate"),
    "58": ("Financial Services", "Banks & Financials"), "61": ("Technology", "Electronic Components"),
    "62": ("Technology", "Electronic Components"), "64": ("Technology", "Semiconductors"),
    "65": ("Technology", "Semiconductors"), "66": ("Technology", "Computer Hardware"),
    "67": ("Technology", "Semiconductors"), "80": ("Technology", "Semiconductors"),
    "81": ("Technology", "Electronic Components"), "82": ("Technology", "Electronic Components"),
    "84": ("Consumer Cyclical", "Specialty Retail"), "99": ("Consumer Cyclical", "Travel & Leisure"),
}

_GS_FAST_CACHE_PATH = os.path.join(os.path.dirname(__file__), "pit_cache", "gs_service_fast_cache.pkl")
_GS_LIVE_PRICE_KEEP_KEYS = (
    "ticker", "name", "price", "price_date", "ma20", "ma60", "ma200",
    "bias_ma60", "prox_52w", "mom_1d", "mom_5d", "mom_1m", "mom_3m", "mom_12m",
    "io_20", "io_5", "score", "sniper_score", "liq_ok", "avg_dv60",
)


def _compute_gs_db_fingerprint(conn=None):
    svc_mtime = os.path.getmtime(__file__) if os.path.exists(__file__) else 0.0
    hist_path = os.path.join(os.path.dirname(__file__), "frontend", "src", "data", "g11_pit_yearly_history.json")
    hist_mtime = os.path.getmtime(hist_path) if os.path.exists(hist_path) else 0.0
    db_st = os.stat(DB_PATH) if os.path.exists(DB_PATH) else None
    wal_p = DB_PATH + "-wal"
    wal_st = os.stat(wal_p) if os.path.exists(wal_p) else None
    return (
        svc_mtime,
        hist_mtime,
        db_st.st_mtime_ns if db_st else 0,
        db_st.st_size if db_st else 0,
        wal_st.st_mtime_ns if wal_st else 0,
        wal_st.st_size if wal_st else 0,
    )


def _compute_next_rebal_and_exec(rebal_date_str: str, nxt_raw: str, is_a: bool):
    nxt_s = str(nxt_raw or "").strip()[:10]
    rb_s = str(rebal_date_str or "").strip()[:10]
    rb_ts = None
    nxt_ts = None
    try:
        if len(rb_s) == 10:
            rb_ts = pd.Timestamp(rb_s)
    except Exception:
        rb_ts = None
    try:
        if len(nxt_s) == 10:
            nxt_ts = pd.Timestamp(nxt_s)
    except Exception:
        nxt_ts = None
    if rb_ts is not None and (nxt_ts is None or nxt_ts <= rb_ts):
        ny, nm = (rb_ts.year + 1, 1) if rb_ts.month == 12 else (rb_ts.year, rb_ts.month + 1)
        nxt_ts = pd.Timestamp(year=ny, month=nm, day=(1 if is_a else 22))
    if nxt_ts is None:
        return nxt_s, ""
    while nxt_ts.weekday() >= 5 or (nxt_ts.month == 1 and nxt_ts.day == 1):
        nxt_ts += pd.Timedelta(days=1)
    exec_ts = nxt_ts + pd.Timedelta(days=1)
    while exec_ts.weekday() >= 5 or (exec_ts.month == 1 and exec_ts.day == 1):
        exec_ts += pd.Timedelta(days=1)
    return nxt_ts.strftime("%Y-%m-%d"), exec_ts.strftime("%Y-%m-%d")


def _compact_live_prices_map(live_prices: dict) -> dict:
    out = {}
    for k, v in live_prices.items():
        if not isinstance(v, dict):
            continue
        slim = {fk: v[fk] for fk in _GS_LIVE_PRICE_KEEP_KEYS if fk in v}
        out[k] = slim
    return out


def get_global_sovereign_dashboard_data(force_refresh: bool = False):
    """
    直接從 tw_stock.db 的 global_stock_daily 及 global_sovereign_positions 資料表
    即時計算最新收盤價、均線、動能與損益指標 (含資料庫指紋快取與批次索引預載)
    """
    if not os.path.exists(DB_PATH):
        data = None
        if os.path.exists(TEMPLATE_PATH):
            try:
                with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as e:
                print("讀取策略範本失敗:", e)
        return data or {
            "status": "ok",
            "strategy_name": "👑 全球高流動性主權泰坦 2.0 (G7 營運籌碼狙擊 × 防大虧護盾終極版)",
            "current_picks": [],
            "macro_status": {}
        }

    _cur_fp = None
    if not force_refresh:
        try:
            _cur_fp = _compute_gs_db_fingerprint()
            _mem = getattr(sys, "_gs_service_fast_cache", None)
            if isinstance(_mem, dict) and _mem.get("fp") == _cur_fp and isinstance(_mem.get("data"), dict):
                return copy.deepcopy(_mem["data"])
            if os.path.exists(_GS_FAST_CACHE_PATH):
                with open(_GS_FAST_CACHE_PATH, "rb") as _fp_disk:
                    _disk = pickle.load(_fp_disk)
                if isinstance(_disk, dict) and _disk.get("fp") == _cur_fp and isinstance(_disk.get("data"), dict):
                    sys._gs_service_fast_cache = _disk
                    return copy.deepcopy(_disk["data"])
        except Exception:
            _cur_fp = None

    data = None
    if os.path.exists(TEMPLATE_PATH):
        try:
            with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print("讀取策略範本失敗:", e)
    
    if not data:
        data = {
            "status": "ok",
            "strategy_name": "👑 全球高流動性主權泰坦 2.0 (G7 營運籌碼狙擊 × 防大虧護盾終極版)",
            "current_picks": [],
            "macro_status": {}
        }

    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        # 1. 宏觀指標 (SPY 及 雙頻複合主權寬幅 75% 200MA + 25% 60MA) 直查資料庫
        c.execute("SELECT date, close FROM global_stock_daily WHERE ticker = ? AND close IS NOT NULL ORDER BY date DESC LIMIT 260", ('SPY',))
        spy_rows = c.fetchall()
        spy_closes = [float(r[1]) for r in spy_rows if r[1] is not None]
        spy_dates = [r[0] for r in spy_rows if r[1] is not None]
        spy_ret_map = {}
        for idx_s in range(len(spy_closes) - 1):
            if spy_closes[idx_s + 1] > 0:
                spy_ret_map[spy_dates[idx_s]] = (spy_closes[idx_s] - spy_closes[idx_s + 1]) / spy_closes[idx_s + 1]

        if spy_closes:
            spy_latest = spy_closes[0]
            spy_ma200 = sum(spy_closes[:200]) / len(spy_closes[:200])
            if "macro_status" not in data:
                data["macro_status"] = {}
            data["macro_status"]["spy_price"] = round(spy_latest, 2)
            data["macro_status"]["spy_ma200"] = round(spy_ma200, 2)

        # 動態計算 15 國主權 ETF 與美台核心 ETF (SPY/QQQ/EWT) 對齊雙頻複合寬幅
        candidate_etfs = ['QQQ', 'SPY', 'EWJ', 'EWG', 'EWU', 'EWC', 'EWA', 'EWL', 'EWN', 'EWD', 'EWT', 'EWY', 'EWZ', 'EWW', 'EWH']
        core_etfs = {'SPY', 'QQQ', 'EWT'}
        br200_cnt, br60_cnt, valid_etf_cnt = 0, 0, 0
        core200_cnt, core60_cnt, valid_core_cnt = 0, 0, 0
        br200_cnt_d10, br60_cnt_d10, valid_etf_cnt_d10 = 0, 0, 0
        core200_cnt_d10, core60_cnt_d10, valid_core_cnt_d10 = 0, 0, 0
        for etf_code in candidate_etfs:
            c.execute("SELECT close FROM global_sovereign_daily WHERE ticker = ? AND close IS NOT NULL ORDER BY date DESC LIMIT 220", (etf_code,))
            erows = [float(r[0]) for r in c.fetchall() if r[0] is not None]
            if len(erows) >= 60:
                valid_etf_cnt += 1
                ab200 = erows[0] > (sum(erows[:min(200, len(erows))]) / len(erows[:min(200, len(erows))]))
                ab60 = erows[0] > (sum(erows[:60]) / 60.0)
                if ab200:
                    br200_cnt += 1
                if ab60:
                    br60_cnt += 1
                if etf_code in core_etfs:
                    valid_core_cnt += 1
                    if ab200:
                        core200_cnt += 1
                    if ab60:
                        core60_cnt += 1
            if len(erows) >= 70:
                valid_etf_cnt_d10 += 1
                er10 = erows[10:]
                ab200_10 = er10[0] > (sum(er10[:min(200, len(er10))]) / len(er10[:min(200, len(er10))]))
                ab60_10 = er10[0] > (sum(er10[:60]) / 60.0)
                if ab200_10:
                    br200_cnt_d10 += 1
                if ab60_10:
                    br60_cnt_d10 += 1
                if etf_code in core_etfs:
                    valid_core_cnt_d10 += 1
                    if ab200_10:
                        core200_cnt_d10 += 1
                    if ab60_10:
                        core60_cnt_d10 += 1
        if valid_etf_cnt > 0:
            br200_ratio = br200_cnt / float(valid_etf_cnt)
            br60_ratio = br60_cnt / float(valid_etf_cnt)
            global15_br = 0.75 * br200_ratio + 0.25 * br60_ratio
            if valid_core_cnt > 0:
                core_br = 0.60 * (core200_cnt / float(valid_core_cnt)) + 0.40 * (core60_cnt / float(valid_core_cnt))
                comp_br = 0.50 * global15_br + 0.50 * core_br
            else:
                comp_br = global15_br

            if valid_etf_cnt_d10 > 0:
                g15_d10 = 0.75 * (br200_cnt_d10 / float(valid_etf_cnt_d10)) + 0.25 * (br60_cnt_d10 / float(valid_etf_cnt_d10))
                if valid_core_cnt_d10 > 0:
                    c_d10 = 0.60 * (core200_cnt_d10 / float(valid_core_cnt_d10)) + 0.40 * (core60_cnt_d10 / float(valid_core_cnt_d10))
                    comp_br_d10 = 0.50 * g15_d10 + 0.50 * c_d10
                else:
                    comp_br_d10 = g15_d10
                br_delta10 = round(comp_br - comp_br_d10, 4)
            else:
                br_delta10 = 0.0

            data["macro_status"]["global_breadth_pct"] = round(comp_br * 100.0, 1)
            data["macro_status"]["br_delta10_pct"] = round(br_delta10 * 100.0, 1)
            data["macro_status"]["bull_countries"] = f"{int(round(comp_br * valid_etf_cnt))}/{valid_etf_cnt}"

            # 1.5 模組 C 2.0 與 G9 跨資產指標 (QQQ 2年線乖離、QQQ/SPY 20MA、RS_QQQ_SPY_20、US10Y 20D 變化率)
            c.execute("SELECT close FROM global_sovereign_daily WHERE ticker = 'SPY' AND close IS NOT NULL ORDER BY date DESC LIMIT 1200")
            spy_1200_rows = [float(r[0]) for r in c.fetchall() if r[0] is not None]
            spy_bias1200 = 0.0
            spy_latest = spy_1200_rows[0] if spy_1200_rows else 0.0
            spy_ma20 = (sum(spy_1200_rows[:20]) / 20.0) if len(spy_1200_rows) >= 20 else spy_latest
            spy_below_ma20 = (spy_latest < spy_ma20) if spy_latest > 0 and spy_ma20 > 0 else False
            spy_ret20 = ((spy_latest / spy_1200_rows[20]) - 1.0) if len(spy_1200_rows) > 20 and spy_1200_rows[20] > 0 else 0.0
            if len(spy_1200_rows) >= 1200:
                spy_ma1200 = sum(spy_1200_rows[:1200]) / 1200.0
                spy_bias1200 = round((spy_1200_rows[0] / spy_ma1200 - 1.0) * 100.0, 2)

            c.execute("SELECT close FROM global_sovereign_daily WHERE ticker = 'QQQ' AND close IS NOT NULL ORDER BY date DESC LIMIT 500")
            qqq_500_rows = [float(r[0]) for r in c.fetchall() if r[0] is not None]
            qqq_bias500 = 0.0
            qqq_latest = qqq_500_rows[0] if qqq_500_rows else 0.0
            qqq_ma20 = (sum(qqq_500_rows[:20]) / 20.0) if len(qqq_500_rows) >= 20 else qqq_latest
            qqq_ma60 = (sum(qqq_500_rows[:60]) / 60.0) if len(qqq_500_rows) >= 60 else qqq_latest
            qqq_below_ma20 = (qqq_latest < qqq_ma20) if qqq_latest > 0 and qqq_ma20 > 0 else False
            qqq_below_ma60 = (qqq_latest < qqq_ma60) if qqq_latest > 0 and qqq_ma60 > 0 else False
            qqq_ret20 = ((qqq_latest / qqq_500_rows[20]) - 1.0) if len(qqq_500_rows) > 20 and qqq_500_rows[20] > 0 else 0.0
            rs_qqq_spy_20 = round(qqq_ret20 - spy_ret20, 4)
            if len(qqq_500_rows) >= 500:
                qqq_ma500 = sum(qqq_500_rows[:500]) / 500.0
                qqq_bias500 = round((qqq_500_rows[0] / qqq_ma500 - 1.0) * 100.0, 2)

            # 讀取 10 年期美債殖利率 (US10Y 及 20D 變化率 us10y_chg20)
            c.execute("SELECT us10y FROM macro_indicators WHERE us10y IS NOT NULL ORDER BY date DESC LIMIT 25")
            u10_rows = [float(r[0]) for r in c.fetchall() if r[0] is not None]
            us10y_now = round(u10_rows[0], 2) if u10_rows else 4.0
            us10y_chg20 = round(u10_rows[0] - u10_rows[min(20, len(u10_rows) - 1)], 2) if len(u10_rows) >= 2 else 0.0

            # 1.6 模組 L3-Opt + G8/G9 (對抗協議冠軍)：選擇權莊家賣權造市地板斜率與散戶恐慌防護 (options_pc_ratio, 2005~2026)
            pc_oi_now, pc_vol_now = 100.0, 100.0
            pc_oi_ma5, pc_oi_ma20, pc_oi_slope10, pc_oi_z60, pc_vol_ma5 = 100.0, 100.0, 0.0, 0.0, 100.0
            options_dealer_rescue_active = False
            options_panic_guard_active = False
            options_regime_tag = "⚖️ 選擇權籌碼中性"
            try:
                c.execute(
                    "SELECT date, pc_vol_ratio, pc_oi_ratio FROM options_pc_ratio "
                    "WHERE pc_oi_ratio IS NOT NULL ORDER BY date DESC LIMIT 65"
                )
                opt_rows = c.fetchall()
                if opt_rows:
                    oi_arr = [float(r[2]) for r in opt_rows if r[2] is not None]
                    vol_arr = [float(r[1] if r[1] is not None else 100.0) for r in opt_rows]
                    if oi_arr:
                        pc_oi_now = round(oi_arr[0], 2)
                        pc_vol_now = round(vol_arr[0], 2) if vol_arr else 100.0
                        pc_oi_ma5 = sum(oi_arr[:min(5, len(oi_arr))]) / min(5, len(oi_arr))
                        pc_oi_ma20 = sum(oi_arr[:min(20, len(oi_arr))]) / min(20, len(oi_arr))
                        pc_oi_slope10 = round(pc_oi_ma5 - pc_oi_ma20, 2)
                        pc_vol_ma5 = round(sum(vol_arr[:min(5, len(vol_arr))]) / min(5, len(vol_arr)), 2) if vol_arr else 100.0
                        w60 = oi_arr[:min(60, len(oi_arr))]
                        m60 = sum(w60) / len(w60)
                        s60 = (sum((x - m60) ** 2 for x in w60) / max(1, len(w60) - 1)) ** 0.5
                        pc_oi_z60 = round((pc_oi_now - m60) / max(s60, 1e-4), 2)
                        if pc_oi_z60 > 0.55 and pc_oi_slope10 > 2.0:
                            options_regime_tag = f"🏦 莊家賣權築底護盤 (OI={pc_oi_now}% / Z={pc_oi_z60:+.2f} / 斜率{pc_oi_slope10:+.1f})"
                        elif pc_vol_ma5 > 120.0 and pc_oi_slope10 < -4.0:
                            options_regime_tag = f"⚠️ 散戶搶買Put且莊家退場 (Vol5D={pc_vol_ma5:.1f}% / 斜率{pc_oi_slope10:+.1f})"
                        else:
                            options_regime_tag = f"⚖️ 選擇權造市穩定 (OI={pc_oi_now}% / Z={pc_oi_z60:+.2f} / 斜率{pc_oi_slope10:+.1f})"
            except Exception:
                pass

            macro_tightening = (us10y_now >= 3.5)
            macro_bias_gate_active = (qqq_bias500 >= 30.0) and macro_tightening
            macro_shock_absorber_active = (0.30 <= comp_br < 0.50) and qqq_below_ma60
            options_dealer_rescue_active = (0.30 <= comp_br < 0.50) and (not qqq_below_ma60) and (not macro_bias_gate_active) and (pc_oi_z60 > 0.55 and pc_oi_slope10 > 2.0)
            options_panic_guard_active = (0.30 <= comp_br < 0.50) and (not qqq_below_ma60) and (not macro_bias_gate_active) and (pc_vol_ma5 > 120.0 and pc_oi_slope10 < -4.0)

            data["macro_status"]["spy_bias1200"] = spy_bias1200
            data["macro_status"]["qqq_bias500"] = qqq_bias500
            data["macro_status"]["qqq_below_ma20"] = qqq_below_ma20
            data["macro_status"]["qqq_below_ma60"] = qqq_below_ma60
            data["macro_status"]["spy_below_ma20"] = spy_below_ma20
            data["macro_status"]["rs_qqq_spy_20_pct"] = round(rs_qqq_spy_20 * 100.0, 2)
            data["macro_status"]["us10y"] = us10y_now
            data["macro_status"]["us10y_chg20"] = us10y_chg20
            data["macro_status"]["pc_oi_ratio"] = pc_oi_now
            data["macro_status"]["pc_vol_ratio"] = pc_vol_now
            data["macro_status"]["pc_oi_z60"] = pc_oi_z60
            data["macro_status"]["pc_oi_slope10"] = pc_oi_slope10
            data["macro_status"]["options_regime_tag"] = options_regime_tag
            data["macro_status"]["options_dealer_rescue_active"] = options_dealer_rescue_active
            data["macro_status"]["options_panic_guard_active"] = options_panic_guard_active
            data["macro_status"]["macro_tightening"] = macro_tightening
            data["macro_status"]["macro_bias_gate_active"] = macro_bias_gate_active
            data["macro_status"]["macro_shock_absorber_active"] = macro_shock_absorber_active
            data["macro_status"]["active_defense_module"] = (
                "G9 外科三重護盾 (C1債期雙殺72% / C2科技破線落後65% / C3領頭羊全面倒貨60%) + "
                "S5-Shield (35%防守) + L3-Opt 莊家賣權地板 (95%回補/50%恐慌降倉) + 深熊極底部 V 轉先遣點火 (82%)"
            )

            if comp_br >= 0.50:
                if macro_bias_gate_active:
                    data["macro_status"]["exposure_pct"] = 50
                    data["macro_status"]["regime"] = f"🛡️ 模組 C 2.0 觸發高利估值半倉防守 (QQQ 2年線乖離 {qqq_bias500}% >= 30% 且 10Y美債殖利率 {us10y_now}% >= 3.5% 高折現壓制 -> 降至 50% 半倉防守，50% 保留純現金防守 (0%・無 GLD/BIL))"
                else:
                    data["macro_status"]["exposure_pct"] = 100
                    data["macro_status"]["regime"] = f"全球共振多頭 (美台寬幅 {comp_br*100:.1f}% >= 50%，QQQ 2年線乖離 {qqq_bias500}% < 30% 估值健康 | {options_regime_tag} -> A/B雙梯隊 46/27/27% 滿倉進攻)"
            elif comp_br >= 0.30:
                if macro_shock_absorber_active:
                    data["macro_status"]["exposure_pct"] = 35
                    data["macro_status"]["regime"] = f"🛡️ S5-Shield (M1) 觸發寬幅警戒破線減震 (寬幅 {comp_br*100:.1f}% 處 30~50% 警戒區且 QQQ 跌破 60MA 季線 -> 曝險由 70% 折減至 35% 嚴格防大虧)"
                elif macro_bias_gate_active:
                    data["macro_status"]["exposure_pct"] = 50
                    data["macro_status"]["regime"] = f"🛡️ 宏觀分化 + 模組 C 2.0 閥門 (寬幅 {comp_br*100:.1f}% -> 降至 50% 半倉防守)"
                elif options_dealer_rescue_active:
                    data["macro_status"]["exposure_pct"] = 95
                    data["macro_status"]["regime"] = f"🏦 G8/G9 L3-Opt 莊家賣權築底精準回補 (寬幅 {comp_br*100:.1f}% 處警戒區但 QQQ 守穩季線，且選擇權 Put/Call OI Z={pc_oi_z60:+.2f}>0.55、斜率 {pc_oi_slope10:+.1f}>2.0 莊家鎖死地板 -> 曝險由 70% 提振至 95%)"
                elif options_panic_guard_active:
                    data["macro_status"]["exposure_pct"] = 50
                    data["macro_status"]["regime"] = f"⚠️ L3-Opt 選擇權散戶恐慌與莊家撤退護盾 (寬幅 {comp_br*100:.1f}% 且 5D成交量 P/C={pc_vol_ma5:.1f}%>120%、OI斜率 {pc_oi_slope10:+.1f}<-4.0 -> 曝險由 70% 降至 50% 防守)"
                else:
                    data["macro_status"]["exposure_pct"] = 70
                    data["macro_status"]["regime"] = f"全球宏觀分化警示 (美台核心對齊寬幅 {comp_br*100:.1f}% 且 QQQ 守穩季線 | {options_regime_tag} -> 防禦型 70% 倉位)"
            else:
                data["macro_status"]["exposure_pct"] = 0
                data["macro_status"]["regime"] = f"全球系統性空頭 (美台核心對齊寬幅 {comp_br*100:.1f}% < 30% -> 100% 保留純現金防守 (0%・無 GLD/BIL))"

        # 2. 候選清單 current_picks 與實盤持倉全部由資料庫全股票池即時運算覆蓋 (修正過往僅掃描靜態 JSON 殘留名單導致破線後重返季線標的被永久遺漏之問題)
        max_dt = ""
        max_tw_dt = ""
        max_us_dt = ""
        live_prices = {}

        rd_intensity_map = {}
        try:
            rd_path = os.path.join(os.path.dirname(__file__), "rd_intensity_map.json")
            if not os.path.exists(rd_path):
                rd_path = "/tmp/pit_rd_intensity_map.json"
            if os.path.exists(rd_path):
                with open(rd_path, "r", encoding="utf-8") as f_rd:
                    rd_intensity_map = json.load(f_rd)
        except Exception:
            rd_intensity_map = {}

        us_ohlcv_cache = {}
        tw_ohlcv_cache = {}
        tw_inst_cache = {}
        tw_sc_cache = {}
        tw_mrg_cache = {}
        _us_sec_pit_state = {"loaded": False, "dict": None}

        def _eval_fake_breakout_fscore(tk_fb: str, io20_fb: float) -> float:
            try:
                from pit_fundamental_service import compute_us_pit_metrics_at_date, evaluate_live_ticker_pit_fundamentals, SEC_PKL_PATH
                if tk_fb.endswith(".TW"):
                    _f_res = evaluate_live_ticker_pit_fundamentals(tk_fb, io20_fb)
                    return float(_f_res.get("f_score", 0.0) or 0.0)
                if not _us_sec_pit_state["loaded"]:
                    _us_sec_pit_state["loaded"] = True
                    if os.path.exists(SEC_PKL_PATH):
                        with open(SEC_PKL_PATH, "rb") as _f_sec:
                            _us_sec_pit_state["dict"] = pickle.load(_f_sec)
                _ud = _us_sec_pit_state["dict"]
                if isinstance(_ud, dict) and tk_fb in _ud:
                    _m = compute_us_pit_metrics_at_date(_ud[tk_fb], pd.Timestamp.now().normalize())
                    _ry, _ra, _ey, _me, _su = _m["rev_yoy"], _m["rev_accel"], _m["eps_yoy"], _m["margin_expand"], _m["eps_surprise"]
                    _ry_c = np.clip(_ry, -0.50, 1.50) if not np.isnan(_ry) else 0.0
                    _ra_c = np.clip(_ra, -0.50, 0.80) if not np.isnan(_ra) else 0.0
                    _ey_c = np.clip(_ey, -0.80, 2.00) if not np.isnan(_ey) else 0.0
                    _me_c = np.clip(_me, -0.15, 0.20) if not np.isnan(_me) else 0.0
                    _su_c = np.clip(_su, -0.25, 0.50) if not np.isnan(_su) else 0.0
                    return round(float(0.35 * _ry_c + 0.25 * _ra_c + 0.20 * _ey_c + 0.50 * _me_c + 0.25 * _su_c), 4)
                return 0.0
            except Exception:
                return 0.0

        def _query_ticker_stats(t_code: str):
            if t_code.endswith(".TW"):
                r_list = []
                sid = t_code.split(".")[0]
                tw_full_rows = tw_ohlcv_cache.get(sid)
                if tw_full_rows is None:
                    c.execute(
                        "SELECT date, opening_price, highest_price, lowest_price, closing_price, trade_volume, trade_value, change_sign, change_price, pe_ratio, pb_ratio "
                        "FROM daily_stock WHERE stock_id = ? AND closing_price IS NOT NULL ORDER BY date DESC LIMIT 260",
                        (sid,)
                    )
                    tw_full_rows = c.fetchall()
                if tw_full_rows and len(tw_full_rows) >= 60:
                    adj_c = [0.0] * len(tw_full_rows)
                    adj_o = [0.0] * len(tw_full_rows)
                    adj_h = [0.0] * len(tw_full_rows)
                    adj_l = [0.0] * len(tw_full_rows)
                    adj_c[0] = float(tw_full_rows[0][4])
                    for idx_r in range(len(tw_full_rows)):
                        raw_c = float(tw_full_rows[idx_r][4])
                        scale = (adj_c[idx_r] / raw_c) if raw_c > 0 else 1.0
                        raw_o = float(tw_full_rows[idx_r][1] if (tw_full_rows[idx_r][1] is not None and float(tw_full_rows[idx_r][1]) > 0) else raw_c)
                        raw_h = float(tw_full_rows[idx_r][2] if (tw_full_rows[idx_r][2] is not None and float(tw_full_rows[idx_r][2]) > 0) else raw_c)
                        raw_l = float(tw_full_rows[idx_r][3] if (tw_full_rows[idx_r][3] is not None and float(tw_full_rows[idx_r][3]) > 0) else raw_c)
                        adj_o[idx_r] = raw_o * scale
                        adj_h[idx_r] = raw_h * scale
                        adj_l[idx_r] = raw_l * scale
                        if idx_r + 1 < len(tw_full_rows):
                            sgn = str(tw_full_rows[idx_r][7] or "")
                            chg_abs = abs(float(tw_full_rows[idx_r][8] or 0.0))
                            signed_chg = -chg_abs if "-" in sgn else (chg_abs if "+" in sgn else float(tw_full_rows[idx_r][8] or 0.0))
                            ref_p = raw_c - signed_chg
                            prev_raw_c = float(tw_full_rows[idx_r + 1][4])
                            if ref_p > 0 and abs(signed_chg / ref_p) <= 0.25:
                                r_step = signed_chg / ref_p
                            elif prev_raw_c > 0 and abs(raw_c / prev_raw_c - 1.0) <= 0.25:
                                r_step = raw_c / prev_raw_c - 1.0
                            else:
                                r_step = 0.0
                            adj_c[idx_r + 1] = adj_c[idx_r] / max(0.1, 1.0 + r_step)
                    r_list = []
                    for idx_r, tr in enumerate(tw_full_rows):
                        d_raw = str(tr[0]).strip()
                        d_fmt = f"{d_raw[:4]}-{d_raw[4:6]}-{d_raw[6:8]}" if (len(d_raw) == 8 and d_raw.isdigit()) else d_raw
                        tw_vol = float(tr[5] or 0.0)
                        r_list.append((d_fmt, adj_o[idx_r], adj_h[idx_r], adj_l[idx_r], adj_c[idx_r], tw_vol))
                else:
                    r_list = us_ohlcv_cache.get(t_code)
                    if r_list is None:
                        c.execute("SELECT date, open, high, low, close, volume FROM global_stock_daily WHERE ticker = ? AND close IS NOT NULL ORDER BY date DESC LIMIT 260", (t_code,))
                        r_list = c.fetchall()
            else:
                r_list = us_ohlcv_cache.get(t_code)
                if r_list is None:
                    c.execute("SELECT date, open, high, low, close, volume FROM global_stock_daily WHERE ticker = ? AND close IS NOT NULL ORDER BY date DESC LIMIT 260", (t_code,))
                    r_list = c.fetchall()
                # 檢驗美股是否含有未還原拆股或髒數據異常斷層 (單日異常跳空 > 45%)
                for idx_u in range(len(r_list) - 1):
                    c_u0 = float(r_list[idx_u][4] or 0.0)
                    c_u1 = float(r_list[idx_u + 1][4] or 0.0)
                    if c_u1 > 0 and abs(c_u0 / c_u1 - 1.0) > 0.45:
                        return None
            if not r_list:
                return None
            closes = [float(r[4]) for r in r_list if r[4] is not None]
            opens = [float(r[1] if r[1] is not None else r[4]) for r in r_list if r[4] is not None]
            highs = [float(r[2] if r[2] is not None else r[4]) for r in r_list if r[4] is not None]
            lows = [float(r[3] if r[3] is not None else r[4]) for r in r_list if r[4] is not None]
            dates = [r[0] for r in r_list if r[4] is not None]
            vols = [float(r[5] or 0.0) for r in r_list if r[4] is not None]
            if not closes:
                return None
            cur_px = round(closes[0], 2)
            cur_dt = dates[0]
            ma20 = round(float(sum(closes[:20]) / len(closes[:20])), 2) if len(closes) >= 20 else cur_px
            ma60 = round(float(sum(closes[:60]) / len(closes[:60])), 2) if len(closes) >= 60 else cur_px
            ma200 = round(float(sum(closes[:200]) / len(closes[:200])), 2) if len(closes) >= 200 else cur_px
            mom2w = round(float((closes[0] / closes[min(10, len(closes)-1)] - 1.0) * 100.0), 1) if len(closes) > 10 else 0.0
            mom1m = round(float((closes[0] / closes[min(21, len(closes)-1)] - 1.0) * 100.0), 1) if len(closes) > 21 else 0.0
            mom3m = round(float((closes[0] / closes[min(63, len(closes)-1)] - 1.0) * 100.0), 1) if len(closes) > 63 else None
            mom6m = round(float((closes[0] / closes[min(126, len(closes)-1)] - 1.0) * 100.0), 1) if len(closes) > 126 else 0.0
            mom12m = round(float((closes[0] / closes[min(252, len(closes)-1)] - 1.0) * 100.0), 1) if len(closes) > 1 else None
            nm_7_12 = round(float(((1.0 + (mom12m or 0.0) / 100.0) / max(0.20, 1.0 + (mom6m or 0.0) / 100.0)) - 1.0), 4)

            # 60D 日均成交額 (台股 >= 3,000萬 TWD / 美股 >= 500萬 USD)
            dv60_window = min(60, len(closes))
            avg_dv60 = sum(closes[i] * vols[i] for i in range(dv60_window)) / max(1, dv60_window)
            liq_ok = (avg_dv60 >= 30_000_000) if t_code.endswith(".TW") else (avg_dv60 >= 5_000_000)

            # 60MA 季線乖離率與 52 週新高接近度
            bias_ma60_pct = round(float((cur_px / max(1e-6, ma60) - 1.0) * 100.0), 1) if ma60 > 0 else 0.0
            high252 = max(closes[:min(252, len(closes))]) if closes else cur_px
            prox_52w_pct = round(float((cur_px / max(1e-6, high252)) * 100.0), 1) if high252 > 0 else 100.0
            _prox_52w_high = round(float(cur_px / (max(highs[:min(252, len(highs))]) + 1e-9)), 6) if len(highs) >= 60 else 0.0
            mom1d = round(float((closes[0] / closes[1] - 1.0) * 100.0), 2) if len(closes) > 1 and closes[1] > 0 else 0.0
            mom5d = round(float((closes[0] / closes[min(5, len(closes)-1)] - 1.0) * 100.0), 1) if len(closes) > 5 and closes[min(5, len(closes)-1)] > 0 else 0.0

            # G7 (S5-Shield + U1) 智慧買點與微結構缺口回補限價 (C_T * 0.998)
            gap_limit_cap_price = round(cur_px * 1.015, 2)
            micro_dip_price = round(cur_px * 0.998, 2)
            if bias_ma60_pct > 40.0 or mom1d > 5.0:
                pullback_prob_3d = 78.0 if mom1d > 5.0 else 75.8
                pullback_prob_5d = 83.9 if mom1d > 5.0 else 83.5
                smart_entry_mode = "limit_pullback"
                smart_entry_tag = f"⚡ 高乖離>40%/急漲・掛C_T×0.998 ({micro_dip_price})"
                smart_entry_price = micro_dip_price
                smart_entry_desc = (
                    f"【E1+U1 防追高微結構買點】季線乖離 +{bias_ma60_pct}% / 單日 +{mom1d}% 處極端過熱，實證 3天內拉回機率達 {pullback_prob_3d}%！"
                    f"不追高開盤，直接掛訊號收盤價微折價 C_T×0.998 ({micro_dip_price}) 等候 2 天。"
                )
            elif mom5d > 6.0 or bias_ma60_pct > 25.0:
                pullback_prob_3d = 66.4 if mom5d > 10.0 else 61.3
                pullback_prob_5d = 71.1
                smart_entry_mode = "no_chase_gap"
                smart_entry_tag = f"🛡️ 禁追跳空>1.5%・超限掛 {micro_dip_price}"
                smart_entry_price = cur_px
                smart_entry_desc = (
                    f"短線動能偏熱 (5D +{mom5d}%)，T+1 開盤價若未超過 {gap_limit_cap_price} (+1.5%) 可直接買入；"
                    f"若跳空超過 {gap_limit_cap_price} (3D拉回率 70%) 則改掛 C_T×0.998 ({micro_dip_price}) 等 2 天。"
                )
            else:
                pullback_prob_3d = 47.4 if (0.0 <= mom5d <= 3.0 and bias_ma60_pct <= 20.0) else 54.0
                pullback_prob_5d = 57.9 if pullback_prob_3d < 50.0 else 63.0
                smart_entry_mode = "open_with_gap_cap"
                smart_entry_tag = f"🟢 開盤直買・跳空>1.5%掛 {micro_dip_price}"
                smart_entry_price = cur_px
                smart_entry_desc = (
                    f"黃金溫和起漲區，T+1 開盤於上限價 {gap_limit_cap_price} (+1.5%) 內 100% 開盤直買零踏空；"
                    f"僅當開盤跳空 > +1.5% 時改掛微結構低接價 C_T×0.998 ({micro_dip_price}) 等 2 天。"
                )

            # 計算每日報酬序列與日內/隔夜序列 (由近到遠: index 0 為最新日)
            daily_rets = []
            io_diffs = []
            gaps_1d = []
            for idx_d in range(len(closes) - 1):
                prev_c = closes[idx_d + 1]
                cur_c = closes[idx_d]
                cur_o = opens[idx_d] if opens[idx_d] > 0 else cur_c
                if idx_d < len(lows) and idx_d < len(highs) and lows[idx_d] > 0 and highs[idx_d] >= lows[idx_d]:
                    cur_o = min(highs[idx_d], max(lows[idx_d], cur_o))
                if prev_c > 0:
                    r_tot = (cur_c - prev_c) / prev_c
                    r_intra = max(-0.25, min(0.25, (cur_c / max(1e-6, cur_o)) - 1.0))
                    r_over = max(-0.25, min(0.25, (cur_o / prev_c) - 1.0))
                    daily_rets.append(r_tot)
                    io_diffs.append(r_intra - r_over)
                    gaps_1d.append(r_over)
                else:
                    daily_rets.append(0.0)
                    io_diffs.append(0.0)
                    gaps_1d.append(0.0)

            # 1. Lou, Polk & Skouras (2019 JFE): 20D 與 5D 日內主力吸籌 vs 隔夜散戶跳空 (IO_20, IO_5)
            io_20_val = round(float(sum(io_diffs[:min(20, len(io_diffs))])), 4) if len(io_diffs) >= 5 else 0.0
            io_5_val = round(float(sum(io_diffs[:min(5, len(io_diffs))])), 4) if len(io_diffs) >= 3 else 0.0

            # 2. Da, Gurun & Warachka (2014 RFS): FIP_252 與 FIP_126 (半年溫水煮青蛙路徑連續性)
            fip_window = min(252, len(daily_rets))
            fip_val = 0.1
            if fip_window >= 20:
                pos_days = sum(1 for r in daily_rets[:fip_window] if r > 0)
                neg_days = sum(1 for r in daily_rets[:fip_window] if r < 0)
                fip_val = round((pos_days - neg_days) / float(pos_days + neg_days + 1e-9), 2)

            fip126_window = min(126, len(daily_rets))
            fip_126_val = fip_val
            if fip126_window >= 20:
                pos126 = sum(1 for r in daily_rets[:fip126_window] if r > 0)
                neg126 = sum(1 for r in daily_rets[:fip126_window] if r < 0)
                fip_126_val = round((pos126 - neg126) / float(pos126 + neg126 + 1e-9), 4)

            # 3. O'Neil / Kacher (2010): 40D 口袋支點淨量能突破因子 (Pocket_Pivot_40)
            pp_up_cnt, pp_dn_cnt = 0.0, 0.0
            pp_win = min(40, len(daily_rets) - 10)
            if pp_win > 5:
                for idx_p in range(pp_win):
                    r_p = daily_rets[idx_p]
                    v_p = vols[idx_p]
                    # 過去 10 日 (idx_p+1 .. idx_p+10) 最大下跌日成交量與最大上漲日成交量
                    dn_vols_10 = [vols[k] for k in range(idx_p + 1, min(len(daily_rets), idx_p + 11)) if daily_rets[k] < 0]
                    up_vols_10 = [vols[k] for k in range(idx_p + 1, min(len(daily_rets), idx_p + 11)) if daily_rets[k] > 0]
                    max_dn_v10 = max(dn_vols_10) if dn_vols_10 else 0.0
                    max_up_v10 = max(up_vols_10) if up_vols_10 else 0.0
                    if r_p > 0 and max_dn_v10 > 0 and v_p > max_dn_v10:
                        pp_up_cnt += 1.0
                    elif r_p < 0 and max_up_v10 > 0 and v_p > max_up_v10:
                        pp_dn_cnt += 1.0
            pocket_pivot_40_val = round((pp_up_cnt - pp_dn_cnt) / 20.0, 4)

            # 計算 60D 上行/下行非對稱凸性比 (Asymmetric Volatility Convexity)
            conv_window = min(60, len(daily_rets))
            convexity_val = 1.0
            if conv_window >= 20:
                up_r = [max(0.0, r) for r in daily_rets[:conv_window]]
                dn_r = [min(0.0, r) for r in daily_rets[:conv_window]]
                up_mean = sum(up_r) / conv_window
                dn_mean = sum(dn_r) / conv_window
                up_std = (sum((r - up_mean) ** 2 for r in up_r) / max(1, conv_window - 1)) ** 0.5
                dn_std = (sum((r - dn_mean) ** 2 for r in dn_r) / max(1, conv_window - 1)) ** 0.5
                raw_conv = up_std / max(dn_std, 1e-6)
                convexity_val = round(min(5.0, max(0.2, raw_conv)), 2)

            # VCP 波動收縮特徵
            range_10 = (max(closes[:min(10, len(closes))]) - min(closes[:min(10, len(closes))])) if len(closes) >= 10 else 0.0
            range_40 = (max(closes[:min(40, len(closes))]) - min(closes[:min(40, len(closes))])) if len(closes) >= 40 else max(1e-6, range_10)
            vcp_tightness = min(1.0, max(0.1, range_10 / max(range_40, 1e-6)))
            v60_avg = (sum(vols[:60]) / len(vols[:60])) if vols and len(vols) >= 60 else (sum(vols) / max(1, len(vols))) if vols else 1.0
            v5_avg = (sum(vols[:5]) / len(vols[:5])) if vols and len(vols) >= 5 else v60_avg
            vol_dryup = min(3.0, max(0.1, v5_avg / max(v60_avg, 1e-6)))
            h20 = max(closes[:min(20, len(closes))]) if closes else cur_px
            pivot_prox = min(1.0, max(0.5, cur_px / max(h20, 1e-6)))
            vcp_raw = (1.0 - vcp_tightness) * 0.40 + (1.0 / (vol_dryup + 0.5)) * 0.30 + pivot_prox * 0.30
            vcp_val = round(float(vcp_raw), 2)

            # Chip 籌碼沉澱特徵
            up_vols = [vols[i] for i in range(min(20, len(daily_rets))) if daily_rets[i] > 0]
            dn_vols = [vols[i] for i in range(min(20, len(daily_rets))) if daily_rets[i] < 0]
            mean_up_v = (sum(up_vols) / len(up_vols)) if up_vols else 1.0
            mean_dn_v = (sum(dn_vols) / len(dn_vols)) if dn_vols else 1.0
            vol_abs = min(5.0, max(0.2, mean_up_v / max(mean_dn_v, 1e-6)))
            chip_val = round(float(min(1.0, max(0.0, (vol_abs - 0.2) / 4.8))), 2)

            # 4. 查詢台股真實營運指標 (PE 本益比、PB 股價淨值比、ROE = PB/PE、20D 投信法人認養買超比、集保千張大戶與400張大戶籌碼剪刀差)
            pe_val = None
            pb_val = None
            roe_val = None
            trust_20d_pct = 0.0
            whale_1000_pct = None
            whale_400_pct = None
            whale_scissors_pct = None
            sniper_mult = 1.0
            sniper_tag = ""
            sniper_desc = ""

            if t_code.endswith(".TW"):
                sid = t_code.split(".")[0]
                try:
                    val_row = None
                    _tw_cached = tw_ohlcv_cache.get(sid)
                    if _tw_cached is not None:
                        for _r_tw in _tw_cached:
                            if len(_r_tw) >= 11 and _r_tw[9] is not None and float(_r_tw[9]) > 0:
                                val_row = (_r_tw[9], _r_tw[10])
                                break
                    if val_row is None:
                        c.execute(
                            "SELECT pe_ratio, pb_ratio FROM daily_stock WHERE stock_id = ? AND pe_ratio IS NOT NULL AND pe_ratio > 0 ORDER BY date DESC LIMIT 1",
                            (sid,)
                        )
                        val_row = c.fetchone()
                    if val_row:
                        pe_val = round(float(val_row[0]), 2) if val_row[0] is not None else None
                        pb_val = round(float(val_row[1]), 2) if val_row[1] is not None else None
                        if pe_val and pe_val > 0 and pb_val and pb_val > 0:
                            roe_val = round((pb_val / pe_val) * 100.0, 1)
                except Exception:
                    pass

                try:
                    tr_rows = tw_inst_cache.get(sid)
                    if tr_rows is None:
                        c.execute(
                            "SELECT trust_net FROM institutional_trades WHERE stock_id = ? ORDER BY date DESC LIMIT 20",
                            (sid,)
                        )
                        tr_rows = c.fetchall()
                    if tr_rows:
                        tr_sum = sum(float(r[0] or 0.0) for r in tr_rows[:20])
                        vol20_sum = sum(vols[:min(20, len(vols))]) + 1.0
                        trust_20d_pct = round((tr_sum / vol20_sum) * 100.0, 2)
                except Exception:
                    pass

                # 查詢集保股權分散表 (shareholder_concentration：注意 stock_id 為 6 碼右補空白，欄位為 date, level, proportion)
                try:
                    sc_rows = tw_sc_cache.get(sid)
                    if sc_rows is None:
                        c.execute(
                            "SELECT date, level, proportion FROM shareholder_concentration "
                            "WHERE stock_id IN (?, ?) AND level BETWEEN 1 AND 15 "
                            "ORDER BY date DESC LIMIT 90",
                            (sid, sid.ljust(6))
                        )
                        sc_rows = c.fetchall()
                    if sc_rows:
                        by_dt = {}
                        for d_sc, lvl_sc, pct_sc in sc_rows:
                            d_str = str(d_sc).strip()
                            if d_str not in by_dt:
                                by_dt[d_str] = {}
                            by_dt[d_str][int(lvl_sc)] = float(pct_sc or 0.0)
                        sc_dates = sorted(by_dt.keys(), reverse=True)
                        if sc_dates:
                            lat_map = by_dt[sc_dates[0]]
                            whale_1000_pct = round(lat_map.get(15, 0.0), 2)
                            w400_now = sum(lat_map.get(k, 0.0) for k in (12, 13, 14, 15))
                            ret20_now = sum(lat_map.get(k, 0.0) for k in (1, 2, 3, 4, 5))
                            whale_400_pct = round(w400_now, 2)
                            if len(sc_dates) >= 2:
                                prev_idx = min(4, len(sc_dates) - 1)
                                prev_map = by_dt[sc_dates[prev_idx]]
                                w400_prev = sum(prev_map.get(k, 0.0) for k in (12, 13, 14, 15))
                                ret20_prev = sum(prev_map.get(k, 0.0) for k in (1, 2, 3, 4, 5))
                                whale_scissors_pct = round((w400_now - w400_prev) - (ret20_now - ret20_prev), 2)
                except Exception:
                    pass

                # 計算 G7+ (F1+ROE + L1-SC 集保大戶剪刀差) Rank 2~5 營運與籌碼狙擊乘數
                tr_ratio = trust_20d_pct / 100.0
                cond_low_pe = (tr_ratio > 0.001) and (pe_val is not None and 0 < pe_val < 16.0)
                cond_high_roe_gold = (tr_ratio > 0.003) and (pe_val is not None and 0 < pe_val < 45.0) and (roe_val is not None and roe_val >= 20.0)
                cond_gold = (tr_ratio > 0.003) and (pe_val is None or pe_val < 45.0)
                cond_bubble = (tr_ratio <= 0.0) and (pe_val is not None and pe_val >= 50.0)

                if cond_low_pe:
                    sniper_mult = 1.06
                    sniper_tag = f"🔥 低PE({pe_val}x)+投信認養 (+6%拔擢)"
                    sniper_desc = f"本益比僅 {pe_val}倍 (<16) 屬 EPS 爆發起漲點 + 20D投信買超 {trust_20d_pct:+.2f}%，Rank 2~5 實證半月平均 +5.55%、一季 +15.07%"
                elif cond_high_roe_gold:
                    sniper_mult = 1.06
                    sniper_tag = f"🏆 高ROE({roe_val}%)+投信雙擊 (+6%拔擢)"
                    sniper_desc = f"營運 ROE 高達 {roe_val}% (>=20%) + 合理本益比 {pe_val}倍 + 投信認養 {trust_20d_pct:+.2f}%，Rank 2~5 實證半月勝率 64.4%、一季 +21.08%"
                elif cond_gold:
                    sniper_mult = 1.04
                    sniper_tag = f"🎯 投信認養({trust_20d_pct:+.1f}%)+合理PE (+4%拔擢)"
                    sniper_desc = f"20D投信淨買超佔成交量 {trust_20d_pct:+.2f}% 且估值合理 (PE {pe_val or 'N/A'})，Rank 2~5 實證一季平均 +20.80%"
                elif cond_bubble:
                    sniper_mult = 0.92
                    sniper_tag = f"💣 高PE({pe_val}x)無投信 (-8%排雷)"
                    sniper_desc = f"本益比高達 {pe_val}倍 (>=50) 且無投信買超 ({trust_20d_pct:+.2f}%)，實證半月勝率跌至 50.8%，於 Rank 2~5 自動降權排雷"
                elif tr_ratio > 0.003 and roe_val is not None and roe_val >= 18.0:
                    sniper_tag = f"💎 高ROE({roe_val}%)+投信買超({trust_20d_pct:+.1f}%)"
                    sniper_desc = f"高成長股 ROE {roe_val}%、20D投信持續認養買超 {trust_20d_pct:+.2f}% (PE {pe_val}倍，獲法人籌碼保護免排雷)"

                # 疊加 L1-SC 集保大戶吸籌剪刀差 (Δ400張以上大戶 - Δ20張以下散戶)
                if whale_scissors_pct is not None:
                    if whale_scissors_pct >= 2.0 and io_20_val > 0 and not cond_bubble:
                        if sniper_mult == 1.0:
                            sniper_mult = 1.05
                            sniper_tag = f"🐋 大戶吸籌剪刀差({whale_scissors_pct:+.1f}%/+5%拔擢)"
                            sniper_desc = f"近4週集保400張大戶減散戶剪刀差高達 {whale_scissors_pct:+.2f}% (千張大戶持股 {whale_1000_pct}%) 且日內主力吸籌 IO_20>0，全市場實證20D超額報酬顯著"
                        else:
                            sniper_mult = round(min(1.08, sniper_mult * 1.05), 4)
                            sniper_tag = f"{sniper_tag} × 🐋大戶剪刀差({whale_scissors_pct:+.1f}%)"
                    elif whale_scissors_pct <= -2.0 and io_20_val <= 0:
                        sniper_mult = round(min(sniper_mult, 0.94), 4)
                        sniper_tag = f"⚠️ 大戶倒貨散戶({whale_scissors_pct:+.1f}%/-6%排雷)"
                        sniper_desc = f"近4週集保大戶減散戶剪刀差達 {whale_scissors_pct:+.2f}% (大戶高檔派發予散戶) 且日內無吸籌，全市場實證後20D平均 -4.56%，自動降權排雷"

            # 5. 疊加 G8 + G9 跨市場通用二階正交精篩三引擎 (美台雙市場皆適用)：
            #    (a) G8 IO_Accel: io_accel >= 0.04 & io_20 > 0.05 & bias_ma60 < 25% -> × 1.04
            #    (b) G9 High-FIP × IO_5: fip_126 > 0.22 & io_5 > 0.03 & bias_ma60 < 25% -> × 1.05
            #    (c) G9 MA20 Shakeout Reclaim: 近15日曾跌破20MA洗盤、目前站回20MA之上 & io_20 > 0 & bias_ma60 < 22% -> × 1.04
            io_accel_val = round(float(io_5_val - (io_20_val / 4.0)), 4)
            dipped_below_ma20_15d = False
            if len(closes) >= 35:
                for idx_m in range(1, min(15, len(closes) - 20)):
                    m20_k = sum(closes[idx_m:idx_m + 20]) / 20.0
                    if closes[idx_m] < m20_k:
                        dipped_below_ma20_15d = True
                        break
            ma20_reclaim_active = bool(dipped_below_ma20_15d and (cur_px > ma20) and ((1.0 + max(-0.05, min(0.15, io_5_val))) > 0))

            g9_tags = []
            if io_accel_val >= 0.04 and io_20_val > 0.05 and bias_ma60_pct < 25.0:
                sniper_mult *= 1.04
                g9_tags.append(f"⚡日內吸籌點火(IO加速{io_accel_val*100:+.1f}%/+4%)")
            if fip_126_val > 0.22 and io_5_val > 0.03 and bias_ma60_pct < 25.0:
                sniper_mult *= 1.05
                g9_tags.append(f"🎯高純度FIP({fip_126_val:.2f})×近週吸籌(+5%)")
            if ma20_reclaim_active and io_20_val > 0.0 and bias_ma60_pct < 22.0:
                sniper_mult *= 1.04
                g9_tags.append("🔄月線洗盤回勾(+4%)")

            sniper_mult = round(min(1.14, max(0.88, sniper_mult)), 4)
            if g9_tags:
                joined_g9 = " × ".join(g9_tags)
                sniper_tag = f"{sniper_tag} × {joined_g9}" if sniper_tag else joined_g9
                if not sniper_desc:
                    sniper_desc = f"觸發 G9 跨市場正交精篩催化劑：{joined_g9}（二階總乘數 ×{sniper_mult:.2f}）"

            # 同時診斷全球通用的三大技術催化劑特徵 (深V黃金坑 / 財報跳空驚喜 PEAD / 平台壓縮放量起漲點)
            high60 = max(highs[:min(60, len(highs))]) if highs else cur_px
            low20 = min(lows[:min(20, len(lows))]) if lows else cur_px
            pb_depth_60 = round((1.0 - (low20 / max(1e-6, high60))) * 100.0, 1)
            reb_20 = round(((cur_px / max(1e-6, low20)) - 1.0) * 100.0, 1)
            prox_60 = cur_px / max(1e-6, high60)

            vol20_avg = (sum(vols[:min(20, len(vols))]) / max(1, min(20, len(vols)))) if vols else 1.0
            pead_jump_63 = 0.0
            for idx_j in range(min(63, len(daily_rets))):
                rel_v = vols[idx_j] / max(1.0, vol20_avg)
                if rel_v > 1.3 and 0.04 <= daily_rets[idx_j] <= 0.45 and daily_rets[idx_j] > pead_jump_63:
                    pead_jump_63 = daily_rets[idx_j]
            pead_jump_63_pct = round(pead_jump_63 * 100.0, 1)

            if not sniper_tag:
                if pb_depth_60 >= 10.0 and reb_20 >= 12.0 and prox_60 >= 0.90 and io_20_val > 0:
                    sniper_tag = f"🕳️ 深V黃金坑轉折 (彈+{reb_20}%)"
                    sniper_desc = f"60D曾洗盤回檔 -{pb_depth_60}% 挖出黃金坑，近20D強彈 +{reb_20}% 且日內主力吸籌 IO_20={io_20_val:+.2f}"
                elif pead_jump_63_pct >= 6.5 and io_20_val > 0:
                    sniper_tag = f"⚡ 財報/營收跳空驚喜 (+{pead_jump_63_pct}%)"
                    sniper_desc = f"近一季曾出現帶量單日長紅 +{pead_jump_63_pct}% (PEAD 超預期印記) 且主力持續鎖碼"
                elif mom5d >= 4.0 and bias_ma60_pct <= 22.0 and io_5_val > 0:
                    sniper_tag = f"🚀 季線初升段點火 (5D+{mom5d}%)"
                    sniper_desc = f"季線乖離溫和 (+{bias_ma60_pct}%) 且近5日主力日內點火上攻"

            # 實證勝率加強與端倪形態識別
            if mom2w > 11.0 or bias_ma60_pct > 26.0:
                winrate_tag = "⚠️ 短線過熱慎追"
                winrate_desc = f"短線衝刺透支 (2W +{mom2w}% / 季線乖離 +{bias_ma60_pct}%)，建議搭配 C_T×0.998 低接護盾"
                winrate_grade = "caution"
            elif mom2w <= 5.0 and bias_ma60_pct <= 20.0 and prox_52w_pct >= 90.0:
                winrate_tag = "🎯 黃金蓄勢突破"
                winrate_desc = "長線大牛 + 2W橫盤蓄勢未透支 + 季線甜蜜區，實證兩週勝率 57.4%，中位數報酬 +1.58%"
                winrate_grade = "golden"
            elif -2.0 <= bias_ma60_pct <= 4.5:
                winrate_tag = "🛡️ 季線防守甜點"
                winrate_desc = f"季線乖離僅 {bias_ma60_pct}%，下檔均線支撐堅實，實證兩週勝率 58.5%"
                winrate_grade = "safe"
            elif mom2w <= 8.0 and bias_ma60_pct <= 25.0:
                winrate_tag = "🚀 穩健主升推進"
                winrate_desc = "多頭主升趨勢穩步推進中，量價結構良好"
                winrate_grade = "steady"
            else:
                winrate_tag = "⚡ 高波動衝刺"
                winrate_desc = "動能噴發中，留意短線震盪幅度加劇"
                winrate_grade = "volatile"

            # 計算 G12-PIT Sovereign (配置七) 主動能分數：
            # 融合 G11-PIT 基底 + exp_262 正交突破共振 (G12 三道防雷與研發加權已移除)
            io_60_val = round(float(sum(io_diffs[:min(60, len(io_diffs))])), 4) if len(io_diffs) >= 20 else io_20_val
            fip60_win = min(60, len(daily_rets))
            fip_60_val = round((sum(1 for r in daily_rets[:fip60_win] if r > 0) - sum(1 for r in daily_rets[:fip60_win] if r < 0)) / float(max(1, fip60_win)), 2) if fip60_win >= 20 else fip_val
            vol60_ann = round(float(np.std(daily_rets[:min(60, len(daily_rets))], ddof=1) * np.sqrt(252)), 4) if len(daily_rets) >= 20 else 0.30
            vol20_ann = round(float(np.std(daily_rets[:min(20, len(daily_rets))]) * np.sqrt(252)), 4) if len(daily_rets) >= 5 else vol60_ann

            # L6-H2 強勢股平台壓縮蓄勢指標 (20日高點回撤 dd20 與 20MA 乖離率 bias20)
            dd20_val = (cur_px / max(1e-6, h20)) - 1.0
            bias20_val = (cur_px / max(1e-6, ma20)) - 1.0
            bias60_val = (cur_px / max(1e-6, ma60)) - 1.0
            # 實證打假修正：大型美股解除 FIP 平滑度限制 (跳空質變巨頭 Big Jumpers 免被平滑度約束錯殺)
            fip_ok = (fip_val > 0.08) or (not t_code.endswith(".TW"))
            coiled_spring_active = bool(
                (mom12m is not None and mom12m > 65.0)
                and fip_ok
                and (-0.12 <= dd20_val <= -0.03)
                and (-0.03 <= bias20_val <= 0.04)
                and (io_20_val > -0.02)
            )
            anti_topping_veto_active = bool((cur_px < ma20) and (io_5_val < -0.01))

            # [已移除] G12 三大進場防雷 (以下乘數固定為 1.0)
            vw_io_5_num = sum(io_diffs[k] * vols[k] for k in range(min(5, len(io_diffs), len(vols))))
            vw_io_5_den = sum(vols[:min(5, len(vols))]) + 1.0
            vw_io_5_val = vw_io_5_num / vw_io_5_den
            # [已移除] G12 三道進場防雷乘數 (×0.72/×0.72/×0.70)：消融測試為負貢獻或無貢獻，固定為 1.0 (不再影響評分)
            m_high_dist_b2 = 1.0
            m_vol_veto_d = 1.0
            m_cond_b60 = 1.0

            # RD 研發強度護城河指標 (RD費用 / 營收 %)
            # [已移除] 研發強度加權 (×1.05/×0.80/×0.92) 與 Top1 56/22/22 加碼：靜態表含全歷史後見之明且貢獻為負；rd_pct 僅保留為 0 的相容欄位
            rd_pct_val = 0.0
            m_r2_tech = 1.00
            m_rd_synergy = 1.00

            # exp_262 正交突破共振指標：sustain_20d、comp_ratio、sortino_60、turnover_growth
            sustain_20d_val = 0.0
            comp_ratio_val = 0.50
            sortino_60_val = 0.0
            turnover_growth_val = 0.0
            if len(closes) >= 20 and len(highs) >= 20 and len(lows) >= 20:
                sustain_cnt = 0
                n_sust = min(20, len(closes))
                for k_s in range(n_sust):
                    h60_k = max(highs[k_s:min(k_s + 60, len(highs))])
                    if closes[k_s] >= h60_k * 0.97:
                        sustain_cnt += 1
                sustain_20d_val = sustain_cnt / float(max(1, n_sust))
                l60 = min(lows[:min(60, len(lows))])
                rng20 = (h20 - low20) / max(1e-6, cur_px)
                rng60 = (high60 - l60) / max(1e-6, cur_px)
                comp_ratio_val = rng20 / max(1e-6, rng60)
            if len(daily_rets) >= 20:
                r60_slice = daily_rets[:min(60, len(daily_rets))]
                mean_r60 = sum(r60_slice) / float(len(r60_slice))
                down_sq = sum((min(0.0, r_x) ** 2) for r_x in r60_slice) / float(len(r60_slice))
                sortino_60_val = (mean_r60 / (np.sqrt(down_sq) + 1e-6)) * np.sqrt(252.0)
            if len(closes) >= 20 and len(vols) >= 20:
                dv20 = sum(closes[k] * vols[k] for k in range(min(20, len(closes)))) / float(min(20, len(closes)))
                dv60 = sum(closes[k] * vols[k] for k in range(min(60, len(closes)))) / float(min(60, len(closes)))
                turnover_growth_val = (dv20 / max(1.0, dv60)) - 1.0

            exp262_sustain_active = bool(
                sustain_20d_val >= 0.45
                and comp_ratio_val <= 0.65
                and sortino_60_val >= 1.5
                and turnover_growth_val > 0.0
                and io_20_val > 0.0
            )
            m_exp262 = 1.04 if exp262_sustain_active else 1.0

            if coiled_spring_active:
                cs_tag = f"🌀L6-H2平台壓縮蓄勢(回檔{dd20_val*100:.1f}%/月乖離{bias20_val*100:+.1f}%/×1.12)"
                sniper_tag = f"{sniper_tag} × {cs_tag}" if sniper_tag else cs_tag
                if not sniper_desc:
                    sniper_desc = f"觸發 G12-PIT L6-H2 強勢股平台壓縮蓄勢突破前夕催化劑 (12M+{mom12m}%、距20日高點回檔 {dd20_val*100:.1f}%、貼近20MA {bias20_val*100:+.1f}% 且機構惜售 IO_20={io_20_val:+.2f} -> 主分數 ×1.12)"
            if exp262_sustain_active:
                e262_tag = f"📐exp_262正交壓縮突破(Sustain {sustain_20d_val*100:.0f}%/Sortino {sortino_60_val:.1f}/×1.04)"
                sniper_tag = f"{sniper_tag} × {e262_tag}" if sniper_tag else e262_tag
            if 5.0 <= rd_pct_val <= 25.0:
                rd_tag = f"🧬黃金研發護城河(R&D {rd_pct_val:.1f}%)"
                sniper_tag = f"{sniper_tag} × {rd_tag}" if sniper_tag else rd_tag
            if anti_topping_veto_active or m_high_dist_b2 < 1.0 or m_vol_veto_d < 1.0 or m_cond_b60 < 1.0:
                veto_tag = f"🛑L2 跌破月線且日內賣壓降權 (×0.70)"
                sniper_tag = f"{sniper_tag} × {veto_tag}" if sniper_tag else veto_tag

            open_pool_quality_ok = bool(len(closes) >= 200)

            score_val = None
            base_score_val = None
            vol_surge_val = ((sum(vols[:20]) / 20.0) / (v60_avg + 1.0)) if len(vols) >= 60 else 1.0
            gb_vol_ratio_val = 1.0
            if mom12m is not None and mom3m is not None:
                raw_mom = (0.45 * mom12m + 0.35 * mom3m + 0.20 * mom1m) / 100.0
                res_mom = raw_mom
                if len(spy_closes) > 63:
                    spy_1m = (spy_closes[0] / spy_closes[min(21, len(spy_closes)-1)] - 1.0)
                    spy_3m = (spy_closes[0] / spy_closes[min(63, len(spy_closes)-1)] - 1.0)
                    spy_12m = (spy_closes[0] / spy_closes[min(252, len(spy_closes)-1)] - 1.0)
                    spy_core = 0.45 * spy_12m + 0.35 * spy_3m + 0.20 * spy_1m
                    res_mom = raw_mom - 0.85 * spy_core
                blend_mom = 0.85 * raw_mom + 0.15 * res_mom
                conv_clip = min(2.0, max(-0.5, convexity_val - 1.0))

                # 60MA 拋物線阻尼 (Bias60 > 65% 時啟動平滑降權)
                bias_val = (cur_px / max(1e-6, ma60)) - 1.0
                parabolic_damper = 1.0 / (1.0 + 1.2 * (bias_val - 0.65)) if bias_val > 0.65 else 1.0

                fip_m = 1.0 + 0.50 * fip_val
                conv_m = 1.0 + 0.20 * conv_clip
                prox_ratio = min(1.05, max(0.10, prox_52w_pct / 100.0))
                prox_52w_m = min(1.50, max(0.50, 1.0 + 0.40 * (prox_ratio - 0.85)))

                base_score_val = blend_mom * fip_m * conv_m * prox_52w_m * parabolic_damper

                # 乘上 G5 三大微結構與機構足跡正交乘數: IO_20(0.08) * FIP_126(0.12) * Pocket_Pivot_40(0.035)
                m_io20 = min(1.18, max(0.88, 1.0 + 0.08 * min(0.45, max(-0.35, io_20_val))))
                m_fip126 = min(1.20, max(0.85, 1.0 + 0.12 * fip_126_val))
                m_pp40 = min(1.10, max(0.92, 1.0 + 0.035 * min(0.80, max(-0.60, pocket_pivot_40_val))))

                # G11-PIT 雙重橫截面進化：L2-H1 破月線派發否決 (×0.70) × L6-H2 平台壓縮蓄勢加乘 (×1.12)
                m_l2_veto = 0.70 if anti_topping_veto_active else 1.0
                m_l6_coiled = 1.12 if coiled_spring_active else 1.0

                # G12-PIT Sovereign (配置七) 乘數合流：G12防雷 × RD黃金護城河 × exp_262正交壓縮突破
                m_g12_sovereign = m_high_dist_b2 * m_vol_veto_d * m_cond_b60 * m_rd_synergy * m_exp262

                # 🌟 Strict Pruned: 拔除 L04B 死貓跳懲罰，保留爆量派發 × 量價收斂 × 極值力竭 × 假突破追高 (與 export_g11_pit_detailed_history.py 100% 同步)
                down_vol20_val = (np.sqrt(sum((min(0.0, r) ** 2) for r in daily_rets[:20]) / max(1, min(20, len(daily_rets)))) * np.sqrt(252.0)) if len(daily_rets) >= 10 else 0.30
                up_vol20_val = (np.sqrt(sum((max(0.0, r) ** 2) for r in daily_rets[:20]) / max(1, min(20, len(daily_rets)))) * np.sqrt(252.0)) if len(daily_rets) >= 10 else 0.30
                gb_vol_ratio_val = up_vol20_val / (down_vol20_val + 0.05)
                vol_surge_val = ((sum(vols[:20]) / 20.0) / (v60_avg + 1.0)) if len(vols) >= 60 else 1.0
                vol_ratio_20d_val = min(5.0, max(0.2, mean_up_v / (mean_dn_v + 1.0)))
                n_clv5 = min(5, len(closes), len(highs), len(lows))
                clv5_val = (sum((closes[k] - lows[k]) / max(1e-9, highs[k] - lows[k]) if highs[k] > lows[k] else 0.5 for k in range(n_clv5)) / max(1, n_clv5)) if n_clv5 >= 2 else 0.5
                is_vol_blowoff = (vol_surge_val > 1.60) and (io_5_val < 0.0)
                is_high_wr_bonus = (vol_ratio_20d_val >= 1.15) and (down_vol20_val <= 0.28) and (io_20_val > 0.01)
                is_climax_exhaust = (clv5_val > 0.80) and (mom5d > 10.0) and (bias_ma60_pct > 25.0)
                is_fake_breakout = False
                if (mom5d >= 6.0) and (io_20_val <= -0.01):
                    is_fake_breakout = _eval_fake_breakout_fscore(t_code, io_20_val) <= 0.0
                mult_3in1 = (
                    (0.75 if is_vol_blowoff else 1.0)
                    * (1.05 if is_high_wr_bonus else 1.0)
                    * (0.85 if is_climax_exhaust else 1.0)
                    * (0.90 if is_fake_breakout else 1.0)
                )

                if open_pool_quality_ok:
                    score_val = round(base_score_val * m_io20 * m_fip126 * m_pp40 * m_l2_veto * m_l6_coiled * m_g12_sovereign * mult_3in1, 4)
                else:
                    score_val = -999.0

            # 爆量滯漲過濾 (Churn Filter: 5D均量 > 2.0倍60D均量 且 10D漲幅 < 2%)
            churn_safe = True
            if len(vols) >= 60 and len(closes) > 10:
                v5 = sum(vols[:5]) / 5.0
                v60 = sum(vols[:60]) / 60.0
                ret10 = (closes[0] / closes[10] - 1.0) if closes[10] > 0 else 0.0
                if v60 > 0 and (v5 > 2.0 * v60) and (ret10 < 0.02):
                    churn_safe = False

            # R20 Bilevel-NMT 多尺度背離檢測與近 65 日報酬字典 (供 R21_VF_DN VIX 恐慌脆弱度使用)
            r20_nmt_dn_active = False
            if len(closes) >= 65 and len(opens) >= 65:
                try:
                    n_b = min(70, len(closes), len(opens))
                    c_asc = np.array(closes[:n_b][::-1], dtype=np.float64)
                    o_asc = np.array(opens[:n_b][::-1], dtype=np.float64)
                    io_1d_arr = np.where(o_asc > 0, (c_asc / np.where(o_asc > 0, o_asc, np.nan)) - 1.0, 0.0)
                    io_1d_arr = np.nan_to_num(io_1d_arr, nan=0.0)
                    r1_arr = np.zeros_like(c_asc)
                    r1_arr[1:] = np.where(c_asc[:-1] > 0, (c_asc[1:] / np.where(c_asc[:-1] > 0, c_asc[:-1], 1.0)) - 1.0, 0.0)
                    r1_arr = np.nan_to_num(r1_arr, nan=0.0)
                    tau_star = 0.095
                    best_dist, bilevel_io_eq = 999.0, 0.0
                    for _k in (8, 14, 22, 34):
                        _rv = float(np.sqrt(np.sum(r1_arr[-_k:] ** 2)))
                        _dist = abs(_rv - tau_star)
                        if _dist < best_dist:
                            best_dist = _dist
                            bilevel_io_eq = float(np.sum(io_1d_arr[-_k:])) * (20.0 / float(_k))
                    nmt_scales_pos = (
                        (1.0 if io_5_val > 0.002 else 0.0)
                        + (1.0 if float(np.sum(io_1d_arr[-14:])) > 0.008 else 0.0)
                        + (1.0 if float(np.sum(io_1d_arr[-34:])) > 0.020 else 0.0)
                        + (1.0 if float(np.sum(io_1d_arr[-63:])) > 0.035 else 0.0)
                    ) / 4.0
                    r20_nmt_dn_active = bool(nmt_scales_pos == 0.0 and bilevel_io_eq <= -0.010)
                except Exception:
                    r20_nmt_dn_active = False

            rets_by_dt = {}
            for _i_r in range(min(65, len(daily_rets), len(dates))):
                rets_by_dt[str(dates[_i_r])[:10]] = float(max(-0.25, min(0.25, daily_rets[_i_r])))

            return {
                "ticker": t_code,
                "price": cur_px,
                "price_date": cur_dt,
                "ma20": ma20,
                "ma60": ma60,
                "ma200": ma200,
                "mom_2w": mom2w,
                "mom_1m": mom1m,
                "mom_3m": mom3m,
                "mom_6m": mom6m,
                "mom_12m": mom12m,
                "nm_7_12": nm_7_12,
                "bias_ma60": bias_ma60_pct,
                "prox_52w": prox_52w_pct,
                "winrate_tag": winrate_tag,
                "winrate_desc": winrate_desc,
                "winrate_grade": winrate_grade,
                "mom_1d": mom1d,
                "mom_5d": mom5d,
                "pullback_prob_3d": pullback_prob_3d,
                "pullback_prob_5d": pullback_prob_5d,
                "gap_limit_cap_price": gap_limit_cap_price,
                "micro_dip_price": micro_dip_price,
                "smart_entry_mode": smart_entry_mode,
                "smart_entry_tag": smart_entry_tag,
                "smart_entry_price": smart_entry_price,
                "smart_entry_desc": smart_entry_desc,
                "fip": fip_val,
                "fip_126": round(fip_126_val, 2),
                "fip_60": fip_60_val,
                "io_20": round(io_20_val, 3),
                "io_60": round(io_60_val, 3),
                "io_5": round(io_5_val, 3),
                "io_accel": round(io_accel_val, 3),
                "vol_60d": round(vol60_ann, 2),
                "_vol_60d_raw": float(vol60_ann),
                "open_pool_quality_ok": open_pool_quality_ok,
                "ma20_reclaim": ma20_reclaim_active,
                "pocket_pivot_40": round(pocket_pivot_40_val, 2),
                "pe_ratio": pe_val,
                "pb_ratio": pb_val,
                "roe_pct": roe_val,
                "trust_20d_pct": trust_20d_pct,
                "whale_1000_pct": whale_1000_pct,
                "whale_400_pct": whale_400_pct,
                "whale_scissors_pct": whale_scissors_pct,
                "sniper_mult": sniper_mult,
                "sniper_tag": sniper_tag,
                "sniper_desc": sniper_desc,
                "pb_depth_60": pb_depth_60,
                "rebound_20d": reb_20,
                "pead_jump_63d": pead_jump_63_pct,
                "convexity": convexity_val,
                "vcp": vcp_val,
                "chip": chip_val,
                "rd_pct": round(rd_pct_val, 2),
                "sustain_20d": round(sustain_20d_val, 2),
                "sortino_60": round(sortino_60_val, 2),
                "score": score_val,
                "sniper_score": round((score_val or 0.0) * sniper_mult, 4) if (score_val is not None and score_val > 0) else score_val,
                "churn_safe": churn_safe,
                "liq_ok": liq_ok,
                "avg_dv60": avg_dv60,
                "dd20": round(float(dd20_val), 4),
                "coiled_spring_active": coiled_spring_active,
                "daily_rets_20": daily_rets[:20],
                "_r20_nmt_dn_active": r20_nmt_dn_active,
                "_rets_by_dt": rets_by_dt,
                "_ret20": round(float((closes[0] / closes[20] - 1.0)), 6) if len(closes) > 20 and closes[20] > 0 else 0.0,
                "_vol_surge": round(float(vol_surge_val), 6),
                "_gb_vol_ratio": round(float(gb_vol_ratio_val), 6),
                "_prox_52w_high": float(_prox_52w_high),
                "_io_20_raw": round(float(io_20_val), 6),
            }

        # 全域掃描【G11-PIT 無生存者偏誤選股池 (1,725 檔 S&P 500 PIT 歷史成分股 + 748 檔台股 PIT 單一規則開放池)】
        # 鐵律 1：美股當下必須位於 S&P 500 官方成分股內 (`in_sp500_pit == True`) 才准買入；非 S&P 500 股 (如 ASML, TSM, ARM, MSTR, MELI, TEAM, ZS, SPOT, PBR, ASX 等) 與已剔除股 100% 強制濾除！
        # 鐵律 2：台股嚴格採用「單一事前統一規則」(成交額 Top 30、單筆大單 Top 30、股價 >= 50、0 < PE <= 45、ROE >= 20%、法人買超、IO_20 > -0.10、FIP_126 > 0.05)，嚴禁多重 OR 特例後門！
        exclude_etfs = {'SPY', 'QQQ', '0050.TW', 'GLD', 'BIL', 'TLT', '0050'}
        non_sp500_us_exclude = {
            'ASML', 'TSM', 'ARM', 'MSTR', 'TEAM', 'ZS', 'MELI', 'SPOT', 'PBR', 'ASX',
            'ALAB', 'SNOW', 'NET', 'MDB', 'SHOP', 'SE'
        }
        sp500_active_set = None
        try:
            sp500_csv = os.path.join(os.path.dirname(__file__), "pit_cache", "sp500_ticker_start_end.csv")
            if not os.path.exists(sp500_csv):
                sp500_csv = os.path.join(os.path.dirname(__file__), "sp500_ticker_start_end.csv")
            if not os.path.exists(sp500_csv):
                sp500_csv = "/tmp/sp500_ticker_start_end.csv"
            if os.path.exists(sp500_csv):
                import csv
                today_pit_str = datetime.now().strftime("%Y-%m-%d")
                sp500_active_set = set()
                with open(sp500_csv, "r", encoding="utf-8") as f_sp:
                    rdr = csv.DictReader(f_sp)
                    for row_sp in rdr:
                        tk_sp = (row_sp.get("ticker") or "").strip().upper().replace(".", "-")
                        start_d = (row_sp.get("start_date") or "").strip()
                        end_d = (row_sp.get("end_date") or "").strip()
                        if tk_sp and (not start_d or start_d <= today_pit_str) and (not end_d or end_d >= today_pit_str):
                            sp500_active_set.add(tk_sp)
        except Exception:
            sp500_active_set = None

        c.execute("SELECT DISTINCT ticker FROM global_stock_daily")
        base_db_tickers = [r[0] for r in c.fetchall() if r[0]]
        base_ticker_set = set(base_db_tickers)

        dynamic_admitted_map = {}
        dynamic_scan_date = ""
        open_tw_tickers = []
        open_tw_150_set = set()
        tw_top30_liq_set = set()
        try:
            c.execute("SELECT MAX(date) FROM daily_stock WHERE closing_price IS NOT NULL AND market_type IN ('上市', 'TWSE')")
            lat_row = c.fetchone()
            latest_tw_d = lat_row[0] if lat_row and lat_row[0] else ""
            if latest_tw_d:
                dynamic_scan_date = f"{latest_tw_d[:4]}-{latest_tw_d[4:6]}-{latest_tw_d[6:8]}" if len(latest_tw_d) == 8 else latest_tw_d
                # 嚴格從台灣證交所「純上市普通股 (market_type IN ('上市', 'TWSE'))」撈出 0050 ∪ 0051 (上市前 150 大)，100% 排除上櫃 (TPEx) 股
                c.execute(
                    "SELECT stock_id, stock_name, closing_price, trade_volume, trade_value, pe_ratio, pb_ratio "
                    "FROM daily_stock "
                    "WHERE date = ? "
                    "  AND length(stock_id) = 4 "
                    "  AND stock_id GLOB '[1-9][0-9][0-9][0-9]' "
                    "  AND stock_id NOT LIKE '91%' "
                    "  AND market_type IN ('上市', 'TWSE') "
                    "  AND closing_price IS NOT NULL "
                    "ORDER BY COALESCE(trade_value, closing_price * trade_volume) DESC "
                    "LIMIT 150",
                    (latest_tw_d,)
                )
                pre_cands = c.fetchall()
                for idx_tw_rk, (sid, sname, px_now, vol_now, val_now, pe_now, pb_now) in enumerate(pre_cands, start=1):
                    t_code = f"{sid}.TW"
                    open_tw_tickers.append(t_code)
                    open_tw_150_set.add(t_code)
                    if idx_tw_rk <= 35:
                        tw_top30_liq_set.add(t_code)
                    roe_now = round(float(pb_now / pe_now * 100.0), 1) if (pe_now and pe_now > 0 and pb_now and pb_now > 0) else None
                    dynamic_admitted_map[t_code] = {
                        "ticker": t_code,
                        "name": f"{sname} ({t_code})" if sname else _resolve_display_name(t_code, c),
                        "is_newly_admitted": (t_code not in base_ticker_set),
                        "tw_liq_rank": idx_tw_rk,
                        "avg_dv20_yi": round(float(val_now or (float(px_now or 0) * float(vol_now or 0))) / 1e8, 1),
                        "pe_ratio": round(float(pe_now), 2) if (pe_now and pe_now > 0) else None,
                        "roe_pct": roe_now,
                        "trust_20d_pct": 0.0,
                        "whale_1000_pct": None,
                        "whale_scissors_pct": None
                    }
        except Exception as e_dyn:
            print("全市場開放池掃描警告:", e_dyn)

        all_db_tickers = list(base_db_tickers) + [tk for tk in open_tw_tickers if tk not in base_ticker_set]

        # 批次索引預載 5 張 SQLite 核心表 (消滅 1,700+ 次 N+1 查詢，數學計算 100.00% 完全相同)
        try:
            _spy_dt_rows = c.execute(
                "SELECT date FROM global_stock_daily WHERE ticker = 'SPY' AND close IS NOT NULL ORDER BY date DESC LIMIT 265"
            ).fetchall()
            if _spy_dt_rows:
                _cut_us = _spy_dt_rows[-1][0]
                for _tk_b, _d_b, _o_b, _h_b, _l_b, _c_b, _v_b in c.execute(
                    "SELECT ticker, date, open, high, low, close, volume FROM global_stock_daily "
                    "WHERE date >= ? AND close IS NOT NULL ORDER BY ticker, date DESC",
                    (_cut_us,),
                ):
                    _lst = us_ohlcv_cache.get(_tk_b)
                    if _lst is None:
                        us_ohlcv_cache[_tk_b] = [(_d_b, _o_b, _h_b, _l_b, _c_b, _v_b)]
                    elif len(_lst) < 260:
                        _lst.append((_d_b, _o_b, _h_b, _l_b, _c_b, _v_b))
        except Exception as _e_bu:
            print("批次預載美股行情警告:", _e_bu)

        _tw_sid_set = {tk.split(".")[0] for tk in all_db_tickers if tk.endswith(".TW")}
        if _tw_sid_set:
            _tw_sids = sorted(_tw_sid_set)
            _ph_tw = ",".join(["?"] * len(_tw_sids))
            try:
                _tw_dt_rows = c.execute(
                    "SELECT date FROM daily_stock WHERE stock_id = '2330' AND closing_price IS NOT NULL ORDER BY date DESC LIMIT 265"
                ).fetchall()
                if _tw_dt_rows:
                    _cut_tw = _tw_dt_rows[-1][0]
                    for _row_tw in c.execute(
                        f"SELECT stock_id, date, opening_price, highest_price, lowest_price, closing_price, "
                        f"trade_volume, trade_value, change_sign, change_price, pe_ratio, pb_ratio "
                        f"FROM daily_stock WHERE stock_id IN ({_ph_tw}) AND date >= ? AND closing_price IS NOT NULL "
                        f"ORDER BY stock_id, date DESC",
                        (*_tw_sids, _cut_tw),
                    ):
                        _sid_b = _row_tw[0]
                        _lst_t = tw_ohlcv_cache.get(_sid_b)
                        if _lst_t is None:
                            tw_ohlcv_cache[_sid_b] = [_row_tw[1:]]
                        elif len(_lst_t) < 260:
                            _lst_t.append(_row_tw[1:])
            except Exception as _e_bt:
                print("批次預載台股行情警告:", _e_bt)

            try:
                _it_dt_rows = c.execute(
                    "SELECT date FROM institutional_trades WHERE stock_id = '2330' ORDER BY date DESC LIMIT 25"
                ).fetchall()
                if _it_dt_rows:
                    _cut_it = _it_dt_rows[-1][0]
                    for _sid_i, _tn_i in c.execute(
                        f"SELECT stock_id, trust_net FROM institutional_trades "
                        f"WHERE stock_id IN ({_ph_tw}) AND date >= ? ORDER BY stock_id, date DESC",
                        (*_tw_sids, _cut_it),
                    ):
                        _lst_i = tw_inst_cache.get(_sid_i)
                        if _lst_i is None:
                            tw_inst_cache[_sid_i] = [(_tn_i,)]
                        elif len(_lst_i) < 20:
                            _lst_i.append((_tn_i,))
            except Exception as _e_bi:
                print("批次預載投信籌碼警告:", _e_bi)

            try:
                _sc_dt_rows = c.execute(
                    "SELECT DISTINCT date FROM shareholder_concentration WHERE stock_id IN ('2330', '2330  ') ORDER BY date DESC LIMIT 10"
                ).fetchall()
                if _sc_dt_rows:
                    _cut_sc = _sc_dt_rows[-1][0]
                    _sc_keys = []
                    for _s_k in _tw_sids:
                        _sc_keys.append(_s_k)
                        if len(_s_k) < 6:
                            _sc_keys.append(_s_k.ljust(6))
                    _ph_sc = ",".join(["?"] * len(_sc_keys))
                    for _s_r, _d_r, _lv_r, _pr_r in c.execute(
                        f"SELECT stock_id, date, level, proportion FROM shareholder_concentration "
                        f"WHERE stock_id IN ({_ph_sc}) AND level BETWEEN 1 AND 15 AND date >= ? "
                        f"ORDER BY date DESC",
                        (*_sc_keys, _cut_sc),
                    ):
                        _sid_c = str(_s_r).strip()
                        _lst_c = tw_sc_cache.get(_sid_c)
                        if _lst_c is None:
                            tw_sc_cache[_sid_c] = [(_d_r, _lv_r, _pr_r)]
                        elif len(_lst_c) < 90:
                            _lst_c.append((_d_r, _lv_r, _pr_r))
            except Exception as _e_bs:
                print("批次預載集保大戶警告:", _e_bs)

            try:
                _mrg_dt_rows = c.execute(
                    "SELECT date FROM stock_margin_daily WHERE stock_id = '2330' AND margin_balance IS NOT NULL ORDER BY date DESC LIMIT 30"
                ).fetchall()
                if _mrg_dt_rows:
                    _cut_mrg = _mrg_dt_rows[-1][0]
                    for _sid_m, _mb_m in c.execute(
                        f"SELECT stock_id, margin_balance FROM stock_margin_daily "
                        f"WHERE stock_id IN ({_ph_tw}) AND date >= ? AND margin_balance IS NOT NULL "
                        f"ORDER BY stock_id, date DESC",
                        (*_tw_sids, _cut_mrg),
                    ):
                        _lst_m = tw_mrg_cache.get(_sid_m)
                        if _lst_m is None:
                            tw_mrg_cache[_sid_m] = [float(_mb_m)]
                        elif len(_lst_m) < 25:
                            _lst_m.append(float(_mb_m))
            except Exception as _e_bm:
                print("批次預載融資餘額警告:", _e_bm)

        _imap_live = {}
        try:
            _imap_path = os.path.join(os.path.dirname(__file__), "industry_map.json")
            if os.path.exists(_imap_path):
                with open(_imap_path, "r", encoding="utf-8") as _f_im_live:
                    _imap_live = json.load(_f_im_live)
        except Exception:
            _imap_live = {}

        def _get_live_23group(tk_sym: str) -> str:
            if tk_sym in _TW_EXACT_OVERRIDE_23:
                _s, _i = _TW_EXACT_OVERRIDE_23[tk_sym]
            else:
                _inf = _imap_live.get(tk_sym, {})
                _s, _i = _inf.get("sector"), _inf.get("industry")
                if (_s is None or _i is None) and tk_sym.endswith(".TW") and tk_sym[:2] in _TW_PREFIX_MAP_23:
                    _s, _i = _TW_PREFIX_MAP_23[tk_sym[:2]]
            return _normalize_group_23(_s, _i)

        valid_picks = []
        for ticker in all_db_tickers:
            st = _query_ticker_stats(ticker)
            if not st:
                continue
            live_prices[ticker] = st
            if "." in ticker:
                live_prices[ticker.split(".")[0]] = st
            cur_dt = st["price_date"]
            if ticker.endswith(".TW"):
                if cur_dt > max_tw_dt:
                    max_tw_dt = cur_dt
                if cur_dt > max_dt:
                    max_dt = cur_dt
            elif not any(ticker.endswith(ext) for ext in ['.KS', '.T', '.DE', '.SA']):
                if cur_dt > max_us_dt:
                    max_us_dt = cur_dt
                if cur_dt > max_dt:
                    max_dt = cur_dt

            if ticker in exclude_etfs or any(ticker.endswith(ext) for ext in ['.KS', '.T', '.DE', '.SA']):
                continue

            is_tw = ticker.endswith(".TW")
            # 嚴格執行 G11-PIT 雙市場入場資格：
            # 1. 美股必須為 S&P 500 正式成分股 (排除非 S&P 500 標的)
            if not is_tw:
                if ticker in non_sp500_us_exclude:
                    continue
                if sp500_active_set is not None and ticker not in sp500_active_set:
                    continue
                pit_elig_ok = bool(st["liq_ok"])
            else:
                # 2. 台股嚴格限定「0050 ∪ 0051 (TWSE 純上市前 150 大)」且執行單一事前統一規則 (100% 排除上櫃 TPEx 與小型股)
                if open_tw_150_set and ticker not in open_tw_150_set:
                    continue
                pe_v = st.get("pe_ratio")
                roe_v = st.get("roe_pct")
                io20_v = float(st.get("io_20") or 0.0)
                fip126_v = float(st.get("fip_126") or 0.0)
                in_tw_top_liq = (ticker in tw_top30_liq_set) or (float(st.get("avg_dv60", 0.0)) >= 1_200_000_000)
                pe_ok = (pe_v is not None and 0.0 < float(pe_v) <= 45.0)
                roe_ok = (roe_v is None) or (float(roe_v) >= 20.0)
                pit_elig_ok = bool(
                    in_tw_top_liq
                    and float(st["price"]) >= 50.0
                    and pe_ok
                    and roe_ok
                    and (io20_v > -0.10)
                    and (fip126_v > 0.05)
                )

            is_dyn_new = (ticker in dynamic_admitted_map and not (ticker in base_ticker_set))
            if ticker in dynamic_admitted_map:
                dynamic_admitted_map[ticker]["score"] = st.get("score")
                dynamic_admitted_map[ticker]["sniper_score"] = st.get("sniper_score")
                dynamic_admitted_map[ticker]["above_ma"] = bool(st["price"] > st["ma60"] and st["price"] > st["ma200"] and pit_elig_ok)
                dynamic_admitted_map[ticker]["avg_dv20_yi"] = round(float(st.get("avg_dv60", 0.0)) / 1e8, 1)
                dynamic_admitted_map[ticker]["trust_20d_pct"] = st.get("trust_20d_pct", 0.0)
                dynamic_admitted_map[ticker]["whale_1000_pct"] = st.get("whale_1000_pct")
                dynamic_admitted_map[ticker]["whale_scissors_pct"] = st.get("whale_scissors_pct")

            if st["price"] > st["ma60"] and st["price"] > st["ma200"] and pit_elig_ok and st.get("open_pool_quality_ok", True) and (st["score"] or 0) > 0.28:
                if ticker == "ASX" or ticker == "3711.TW":
                    ind_grp = "SEMI_ASE"
                elif ticker == "TSM" or ticker == "2330.TW":
                    ind_grp = "SEMI_TSMC"
                elif is_tw:
                    ind_grp = f"TW_{ticker[:2]}"
                else:
                    ind_grp = f"US_{ticker}"
                valid_picks.append({
                    "ticker": ticker,
                    "name": dynamic_admitted_map[ticker]["name"] if ticker in dynamic_admitted_map else _resolve_display_name(ticker, c),
                    "market": "台股 (0050∪0051 純上市 PIT)" if is_tw else "美股 (S&P 500 PIT 成分股)",
                    "currency": "TWD" if is_tw else "USD",
                    "pool_source": "🇹🇼 台灣 0050∪0051 純上市 PIT" if is_tw else "🇺🇸 S&P 500 PIT 官方成分股",
                    "is_dynamic_new": is_dyn_new,
                    "industry_group": ind_grp,
                    "peer_group_23": _get_live_23group(ticker),
                    "price": st["price"],
                    "price_date": st["price_date"],
                    "ma20": st["ma20"],
                    "ma60": st["ma60"],
                    "ma200": st["ma200"],
                    "_daily_rets_20": st.get("daily_rets_20", []),
                    "_r20_nmt_dn_active": bool(st.get("_r20_nmt_dn_active", False)),
                    "_rets_by_dt": st.get("_rets_by_dt", {}),
                    "_ret20": float(st.get("_ret20", 0.0)),
                    "_vol_surge": float(st.get("_vol_surge", 1.0)),
                    "_gb_vol_ratio": float(st.get("_gb_vol_ratio", 1.0)),
                    "_prox_52w_high": float(st.get("_prox_52w_high", 0.0)),
                    "_io_20_raw": float(st.get("_io_20_raw", 0.0)),
                    "mom_2w": st.get("mom_2w", 0.0),
                    "mom_3m": st.get("mom_3m", 0.0),
                    "mom_6m": st.get("mom_6m", 0.0),
                    "mom_12m": st.get("mom_12m", 0.0),
                    "nm_7_12": st.get("nm_7_12", 0.0),
                    "bias_ma60": st.get("bias_ma60", 0.0),
                    "prox_52w": st.get("prox_52w", 100.0),
                    "winrate_tag": st.get("winrate_tag", "🚀 穩健主升推進"),
                    "winrate_desc": st.get("winrate_desc", "多頭主升趨勢穩步推進中"),
                    "winrate_grade": st.get("winrate_grade", "steady"),
                    "mom_1d": st.get("mom_1d", 0.0),
                    "mom_5d": st.get("mom_5d", 0.0),
                    "pullback_prob_3d": st.get("pullback_prob_3d", 54.0),
                    "pullback_prob_5d": st.get("pullback_prob_5d", 63.0),
                    "gap_limit_cap_price": st.get("gap_limit_cap_price", st["price"]),
                    "micro_dip_price": st.get("micro_dip_price", round(st["price"] * 0.998, 2)),
                    "smart_entry_mode": st.get("smart_entry_mode", "open_with_gap_cap"),
                    "smart_entry_tag": st.get("smart_entry_tag", "🟢 開盤直買・防跳空"),
                    "smart_entry_price": st.get("smart_entry_price", st["price"]),
                    "smart_entry_desc": st.get("smart_entry_desc", ""),
                    "fip": st.get("fip", 0.1),
                    "fip_126": st.get("fip_126", 0.1),
                    "fip_60": st.get("fip_60", 0.1),
                    "io_20": st.get("io_20", 0.0),
                    "io_60": st.get("io_60", 0.0),
                    "io_5": st.get("io_5", 0.0),
                    "io_accel": st.get("io_accel", 0.0),
                    "vol_60d": st.get("vol_60d", 0.35),
                    "_vol_60d_raw": st.get("_vol_60d_raw", st.get("vol_60d", 0.30)),
                    "ma20_reclaim": st.get("ma20_reclaim", False),
                    "pocket_pivot_40": st.get("pocket_pivot_40", 0.0),
                    "pe_ratio": st.get("pe_ratio"),
                    "pb_ratio": st.get("pb_ratio"),
                    "roe_pct": st.get("roe_pct"),
                    "trust_20d_pct": st.get("trust_20d_pct", 0.0),
                    "whale_1000_pct": st.get("whale_1000_pct"),
                    "whale_400_pct": st.get("whale_400_pct"),
                    "whale_scissors_pct": st.get("whale_scissors_pct"),
                    "sniper_mult": st.get("sniper_mult", 1.0),
                    "sniper_tag": st.get("sniper_tag", ""),
                    "sniper_desc": st.get("sniper_desc", ""),
                    "pb_depth_60": st.get("pb_depth_60", 0.0),
                    "rebound_20d": st.get("rebound_20d", 0.0),
                    "pead_jump_63d": st.get("pead_jump_63d", 0.0),
                    "convexity": st.get("convexity", 1.0),
                    "vcp": st.get("vcp", 0.5),
                    "chip": st.get("chip", 0.5),
                    "rd_pct": st.get("rd_pct", 0.0),
                    "sustain_20d": st.get("sustain_20d", 0.0),
                    "sortino_60": st.get("sortino_60", 0.0),
                    "avg_dv60": st.get("avg_dv60", 0.0),
                    "dd20": st.get("dd20", 0.0),
                    "coiled_spring_active": st.get("coiled_spring_active", False),
                    "score": st.get("score", 0.0),
                    "sniper_score": st.get("sniper_score", st.get("score", 0.0)),
                    "churn_safe": st["churn_safe"],
                    "tenure_months": 1,
                    "max_tenure_months": 4
                })

        # 依 G12-PIT Sovereign 主動能分數初排，啟動【動能前十強雙特徵】、【Rank 2~5 二階精篩狙擊器】與【同產業/同題材單押上限 = 1】
        if valid_picks:
            # 計算當日美股 S&P 500 與台股 0050∪0051 之 60D 日均成交額排名 (Liquidity Rank)
            us_dv_sorted = sorted(
                [(tk, float(s.get("avg_dv60") or 0.0)) for tk, s in live_prices.items() if "." not in tk and tk not in exclude_etfs and tk not in non_sp500_us_exclude and (sp500_active_set is None or tk in sp500_active_set)],
                key=lambda x: x[1],
                reverse=True,
            )
            us_rk_map = {tk: rk for rk, (tk, _) in enumerate(us_dv_sorted, start=1)}
            tw_dv_sorted = sorted(
                [(tk, float(s.get("avg_dv60") or 0.0)) for tk, s in live_prices.items() if tk.endswith(".TW") and (not open_tw_150_set or tk in open_tw_150_set)],
                key=lambda x: x[1],
                reverse=True,
            )
            tw_rk_map = {tk: rk for rk, (tk, _) in enumerate(tw_dv_sorted, start=1)}

            # [GOLD_6 #4 & #5] 計算符合 S&P 500 Top-100 資格美股的 23 同族群 20D 平均漲幅與 IO20，供 TW_US_PEER_VETO 跨市場排雷
            us_peer_accum = {}
            for _p_u in valid_picks:
                _tk_u = _p_u["ticker"]
                if (not _tk_u.endswith(".TW")) and us_rk_map.get(_tk_u, 999) <= 100:
                    _pg_u = _p_u.get("peer_group_23", "G_UNCLASSIFIED")
                    if _pg_u != "G_UNCLASSIFIED":
                        _rec = us_peer_accum.setdefault(_pg_u, [0, 0.0, 0.0])
                        _rec[0] += 1
                        _rec[1] += float(_p_u.get("_ret20") or 0.0)
                        _rec[2] += float(_p_u.get("io_20") or 0.0)
            us_peer_stats = {
                _pg: (_cnt, _sr / _cnt, _sio / _cnt)
                for _pg, (_cnt, _sr, _sio) in us_peer_accum.items()
                if _cnt >= 2
            }

            _fc_col_idx, _fc_eps_mat, _fc_mgn_mat = {}, None, None
            try:
                _fc_pkl = os.path.join(os.path.dirname(__file__), "pit_cache", "pit_fund_rebal_cache.pkl")
                if os.path.exists(_fc_pkl):
                    with open(_fc_pkl, "rb") as _fp_fc:
                        _fc_obj = pickle.load(_fp_fc) or {}
                    _fc_cols = _fc_obj.get("cols") or []
                    _fc_col_idx = {_ck: _ci for _ci, _ck in enumerate(_fc_cols)}
                    _fc_eps_mat = _fc_obj.get("eps_yoy_mat")
                    _fc_mgn_mat = _fc_obj.get("mgn_exp_mat")
            except Exception as _e_fc:
                print("R26-GOLD PIT 財報矩陣快取讀取警告:", _e_fc)

            def _get_live_mgn_expand_r26(tk_sym: str, io20_val_f: float) -> float:
                if tk_sym in _fc_col_idx and _fc_mgn_mat is not None:
                    try:
                        _jf_m = _fc_col_idx[tk_sym]
                        _s_mgn_v = pd.Series(_fc_mgn_mat[:, _jf_m]).ffill(limit=105)
                        if len(_s_mgn_v) >= 1:
                            _mv = float(_s_mgn_v.iloc[-1])
                            if np.isfinite(_mv):
                                return _mv
                    except Exception:
                        pass
                try:
                    from pit_fundamental_service import evaluate_live_ticker_pit_fundamentals
                    _f_live = evaluate_live_ticker_pit_fundamentals(tk_sym, io20_val=io20_val_f)
                    _mv_live = float(_f_live.get("margin_expand"))
                    if np.isfinite(_mv_live):
                        return _mv_live
                except Exception:
                    pass
                return np.nan

            # 🌟 GOLD_6 / R28 二階與主排共用輔助資料準備 (R21_VF_DN + R28_P1_VF_SCORE85)
            _v_us_map, _v_tw_map = {}, {}
            _us_mkt_ret, _tw_mkt_ret = {}, {}
            try:
                _r21_pkl = os.path.join(os.path.dirname(__file__), "pit_cache", "r21_exogenous_published_cache.pkl")
                if os.path.exists(_r21_pkl):
                    with open(_r21_pkl, "rb") as _fp_r21:
                        _r21_obj = pickle.load(_fp_r21) or {}
                    _vdf = _r21_obj.get("vix_df")
                    if _vdf is not None and "CLOSE" in _vdf.columns:
                        _vix_c = pd.to_numeric(_vdf["CLOSE"], errors="coerce").dropna().sort_index()
                        _vix_d1 = _vix_c.diff(1).fillna(0.0)
                        _vix_sd60 = _vix_d1.rolling(60, min_periods=20).std().fillna(1.2).clip(lower=0.6)
                        _v_us_s = (_vix_d1 >= 0.75 * _vix_sd60).astype(float)
                        _v_tw_s = _v_us_s.shift(1).fillna(0.0)
                        _v_us_map = {_dt.strftime("%Y-%m-%d"): float(_vv) for _dt, _vv in _v_us_s.iloc[-120:].items()}
                        _v_tw_map = {_dt.strftime("%Y-%m-%d"): float(_vv) for _dt, _vv in _v_tw_s.iloc[-120:].items()}
                _us_sum, _us_cnt = {}, {}
                _tw_sum, _tw_cnt = {}, {}
                for _tk_lp, _st_lp in live_prices.items():
                    if _st_lp.get("ticker") != _tk_lp:
                        continue
                    _rbd = _st_lp.get("_rets_by_dt")
                    if not _rbd:
                        continue
                    if (not _tk_lp.endswith(".TW")) and us_rk_map.get(_tk_lp, 999) <= 100:
                        for _dt_k, _rv in _rbd.items():
                            _us_sum[_dt_k] = _us_sum.get(_dt_k, 0.0) + float(_rv)
                            _us_cnt[_dt_k] = _us_cnt.get(_dt_k, 0) + 1
                    elif _tk_lp.endswith(".TW") and (not open_tw_150_set or _tk_lp in open_tw_150_set):
                        for _dt_k, _rv in _rbd.items():
                            _tw_sum[_dt_k] = _tw_sum.get(_dt_k, 0.0) + float(_rv)
                            _tw_cnt[_dt_k] = _tw_cnt.get(_dt_k, 0) + 1
                _us_mkt_ret = {_dt_k: _us_sum[_dt_k] / _us_cnt[_dt_k] for _dt_k in _us_sum if _us_cnt[_dt_k] > 0}
                _tw_mkt_ret = {_dt_k: _tw_sum[_dt_k] / _tw_cnt[_dt_k] for _dt_k in _tw_sum if _tw_cnt[_dt_k] > 0}
            except Exception as _e_vf0:
                print("R28 R21_VF_DN 預先計算警告:", _e_vf0)

            filtered_top100_picks = []
            gold6_vetoed_tw = []
            gold6_vetoed_tw_set = set()
            r26_vetoed_fincc = []
            for p_cand in valid_picks:
                tk_c = p_cand["ticker"]
                is_tw_c = tk_c.endswith(".TW")
                rk_liq = tw_rk_map.get(tk_c, 999) if is_tw_c else us_rk_map.get(tk_c, 999)
                p_cand["liq_rank"] = rk_liq
                # 嚴格對齊回測 Gatekeeper Rule ①：美股必須位列 S&P 500 當日 60D 成交額 Top 100 (us_rk_pit <= 100)
                if (not is_tw_c) and rk_liq > 100:
                    continue
                if is_tw_c:
                    # [GOLD_6 #4 TW_MRG_VETO] 台股散戶融資餘額 20D 暴增 > 15% 且機構未買超 (IO20 <= 0.5%) 否決入場
                    try:
                        _mrows = tw_mrg_cache.get(tk_c.split(".")[0])
                        if _mrows is None:
                            c.execute(
                                "SELECT margin_balance FROM stock_margin_daily WHERE stock_id = ? AND margin_balance IS NOT NULL ORDER BY date DESC LIMIT 25",
                                (tk_c.split(".")[0],)
                            )
                            _mrows = [float(r[0]) for r in c.fetchall() if r[0] is not None]
                        if len(_mrows) >= 21:
                            _mrg_chg20 = (_mrows[0] / (_mrows[20] + 10.0)) - 1.0
                            if _mrg_chg20 > 0.15 and float(p_cand.get("io_20") or 0.0) <= 0.005:
                                gold6_vetoed_tw.append(f"{tk_c}(TW_MRG_VETO:{_mrg_chg20*100:+.1f}%)")
                                gold6_vetoed_tw_set.add(tk_c)
                                continue
                    except Exception:
                        pass
                    # [GOLD_6 #5 TW_US_PEER_VETO] 美股同族群合格股領跌 (20D均跌幅<=-3% 且 IO20<=0) 跨海否決台股
                    _pg_tw = p_cand.get("peer_group_23", "G_UNCLASSIFIED")
                    if _pg_tw in us_peer_stats:
                        _, _u_r20, _u_io20 = us_peer_stats[_pg_tw]
                        if _u_r20 <= -0.030 and _u_io20 <= 0.0:
                            gold6_vetoed_tw.append(f"{tk_c}(TW_US_PEER_VETO:{_pg_tw})")
                            gold6_vetoed_tw_set.add(tk_c)
                            continue

                _pg_cand = _clean_group_23(p_cand.get("peer_group_23", "G_UNCLASSIFIED"))
                _prox_cand = float(p_cand.get("_prox_52w_high") or (float(p_cand.get("prox_52w") or 100.0) / 100.0))
                _rm20_cand = float(p_cand.get("_ret20") or 0.0)
                _gbv_cand = float(p_cand.get("_gb_vol_ratio") or 1.0)
                _io20_cand = float(p_cand.get("_io_20_raw") if p_cand.get("_io_20_raw") is not None else (p_cand.get("io_20") or 0.0))

                # [R26-GOLD #2 F2c_FINCC_P52_VETO] 金融/景氣消費創 52 週新高前夕否決入場 (與 export_g11_pit_detailed_history.py 100% 同步)
                if (_pg_cand in _R26_FINCC_SET) and (_prox_cand >= 0.980):
                    r26_vetoed_fincc.append(f"{tk_c}(F2c_FINCC_P52:{_pg_cand}/{_prox_cand*100:.1f}%)")
                    continue

                is_super_mega_c = (rk_liq <= 10) if is_tw_c else (rk_liq <= 30)
                # [Strict Pruned: 拔除負貢獻 L03B_FRINGE_PEN 尾端追高降權]
                m_top10_feat = 1.0
                if p_cand.get("coiled_spring_active") and is_super_mega_c:
                    m_top10_feat *= 1.06
                    tag_m = f"👑巨頭領頭羊回檔蹲點(Rank#{rk_liq}/×1.06)"
                    p_cand["sniper_tag"] = f"{p_cand['sniper_tag']} × {tag_m}" if p_cand.get("sniper_tag") else tag_m

                # [R26-GOLD #1 F1d_A2ALL_PMGN_PEN] 防禦避風港群營益率峰值擴張過熱均值回歸 (×0.80)
                if _pg_cand in _R26_A2_ALL_SET:
                    _mgn_f1d = _get_live_mgn_expand_r26(tk_c, _io20_cand)
                    if np.isfinite(_mgn_f1d) and _mgn_f1d >= 0.015:
                        m_top10_feat *= 0.80
                        _tag_f1d = f"⚠️R26-F1d防禦高營益回歸({_pg_cand}/Mgn+{_mgn_f1d*100:.1f}%/×0.80)"
                        p_cand["sniper_tag"] = f"{p_cand['sniper_tag']} × {_tag_f1d}" if p_cand.get("sniper_tag") else _tag_f1d

                # [R26-GOLD #3 R25_P1_A2NPT_RM20_PEN] 非製藥電信之防禦股 20D 急漲均值回歸 (×0.80)
                if (_pg_cand in _R26_A2_NPT_SET) and (_rm20_cand >= 0.080):
                    m_top10_feat *= 0.80
                    _tag_r25p1 = f"⚠️R26-P1防禦急漲回歸(20D+{_rm20_cand*100:.1f}%/×0.80)"
                    p_cand["sniper_tag"] = f"{p_cand['sniper_tag']} × {_tag_r25p1}" if p_cand.get("sniper_tag") else _tag_r25p1

                # [R26-GOLD #4 R25_P2_A1_GBV14_IO20_SCORE] 科技工業複利股上下行好量凸性 × 機構吸籌加權 (×1.06)
                if (_pg_cand in _R26_A1_SET) and (_gbv_cand >= 1.40) and (_io20_cand >= 0.020):
                    m_top10_feat *= 1.06
                    _tag_r25p2 = f"💎R26-P2複利好量買盤(GBV={_gbv_cand:.2f}/IO20={_io20_cand:+.3f}/×1.06)"
                    p_cand["sniper_tag"] = f"{p_cand['sniper_tag']} × {_tag_r25p2}" if p_cand.get("sniper_tag") else _tag_r25p2

                # [R28-CASH0 #1 R28_P1_VF_SCORE85] VIX 恐慌飆升日脆弱度下沉至主排序 score ×0.85 (保護 Slot #0; 二階維持 ×0.90)
                _vf_z60_c = None
                _rbd_c = p_cand.get("_rets_by_dt") or {}
                _v_map_c = _v_tw_map if is_tw_c else _v_us_map
                _mkt_c = _tw_mkt_ret if is_tw_c else _us_mkt_ret
                _dts_c = sorted([_d for _d in _rbd_c.keys() if _d in _v_map_c and _d in _mkt_c])[-60:]
                if len(_dts_c) >= 20:
                    _ex_c = [float(_rbd_c[_d]) - float(_mkt_c[_d]) for _d in _dts_c]
                    _sd60_c = max(0.008, float(np.std(_ex_c, ddof=1)))
                    _in_ex_c = [_ex_c[_i] for _i, _d in enumerate(_dts_c) if _v_map_c[_d] > 0.5]
                    _ot_ex_c = [_ex_c[_i] for _i, _d in enumerate(_dts_c) if _v_map_c[_d] <= 0.5]
                    if len(_in_ex_c) >= 3:
                        _vf_z60_c = ((sum(_in_ex_c) / (len(_in_ex_c) + 1.0)) - (sum(_ot_ex_c) / (len(_ot_ex_c) + 1.0))) / _sd60_c
                p_cand["_vf_z60"] = _vf_z60_c
                if (_vf_z60_c is not None) and (_vf_z60_c >= 0.35) and (_io20_cand <= 0.015):
                    m_top10_feat *= 0.85
                    _tag_r28_vf = f"⚠️R28-VF恐慌脆弱主排降權(vf_z={_vf_z60_c:+.2f}/×0.85)"
                    p_cand["sniper_tag"] = f"{p_cand['sniper_tag']} × {_tag_r28_vf}" if p_cand.get("sniper_tag") else _tag_r28_vf

                # [R29-CASH0 #2 R29_EXV_DAMP] 分數正交化超額波動軟阻尼: ex_vol = vol_60d / (1 + 0.50 * clip(sc_r28, 0, 2.5)); mult = 1 / max(1, (ex_vol / 0.40) ** 0.45)
                _sc_r28_c = float(p_cand.get("score") or 0.0) * m_top10_feat
                _v60_c = float(p_cand.get("_vol_60d_raw") if p_cand.get("_vol_60d_raw") is not None else (p_cand.get("vol_60d") or 0.30))
                _ex_vol_c = _v60_c / (1.0 + 0.50 * float(np.clip(_sc_r28_c, 0.0, 2.5)))
                if _ex_vol_c > 0.40:
                    _exv_mult = 1.0 / float((_ex_vol_c / 0.40) ** 0.45)
                    m_top10_feat *= _exv_mult
                    _tag_r29_exv = f"🛡️R29-EXV超額波動阻尼(ExVol={_ex_vol_c:.2f}/×{_exv_mult:.3f})"
                    p_cand["sniper_tag"] = f"{p_cand['sniper_tag']} × {_tag_r29_exv}" if p_cand.get("sniper_tag") else _tag_r29_exv

                if m_top10_feat != 1.0:
                    p_cand["score"] = round(float(p_cand.get("score") or 0.0) * m_top10_feat, 4)
                    p_cand["sniper_score"] = round(float(p_cand.get("sniper_score") or 0.0) * m_top10_feat, 4)
                    if tk_c in dynamic_admitted_map:
                        dynamic_admitted_map[tk_c]["score"] = p_cand["score"]
                        dynamic_admitted_map[tk_c]["sniper_score"] = p_cand["sniper_score"]
                filtered_top100_picks.append(p_cand)

            if isinstance(data.get("macro_status"), dict):
                data["macro_status"]["gold6_vetoed_tw"] = gold6_vetoed_tw
                data["macro_status"]["r26_vetoed_fincc"] = r26_vetoed_fincc

            valid_picks = filtered_top100_picks
            valid_picks.sort(key=lambda x: float(x.get("score") or 0.0), reverse=True)
            # 【台股因果泰坦 (台股 0050∪0051 only)】保留台股子榜與護盾前基礎曝險，供 tw_titan_pit_service 以「僅台股」重算 Top5 護盾與 52/24/24 配權
            try:
                if isinstance(data.get("macro_status"), dict):
                    data["macro_status"]["pre_shield_exposure_pct"] = data["macro_status"].get("exposure_pct", 100)
                data["tw_only_ranked"] = [dict(x) for x in valid_picks if str(x.get("ticker", "")).endswith(".TW")][:12]
            except Exception:
                data["tw_only_ranked"] = []

            for idx_pre, p_item in enumerate(valid_picks, start=1):
                p_item["pre_sniper_rank"] = idx_pre

            # G12-PIT: 計算初排 Top 5 領頭羊之日內機構吸籌健康度 (用於外科五重護盾 C1/C2/C3/C4/C6 與深熊極底部 V 轉先遣部隊 82%)
            top5_pre = valid_picks[:min(5, len(valid_picks))]
            top5_neg_io20 = sum(1 for x in top5_pre if float(x.get("io_20") or 0.0) <= 0.0)
            top5_neg_io5 = sum(1 for x in top5_pre if float(x.get("io_5") or 0.0) <= 0.0)
            top5_avg_io20 = round(sum(float(x.get("io_20") or 0.0) for x in top5_pre) / max(1, len(top5_pre)), 4)

            if "macro_status" in data and isinstance(data["macro_status"], dict):
                ms = data["macro_status"]
                ms["top5_neg_io20"] = top5_neg_io20
                ms["top5_neg_io5"] = top5_neg_io5
                ms["top5_avg_io20"] = top5_avg_io20
                c_br = float(ms.get("global_breadth_pct", ms.get("composite_breadth", 50.0))) / 100.0
                u10_now = float(ms.get("us10y", 4.0))
                u10_c20 = float(ms.get("us10y_chg20", 0.0))
                p_z60 = float(ms.get("pc_oi_z60", 0.0))
                p_slp10 = float(ms.get("pc_oi_slope10", 0.0))
                q_b500 = float(ms.get("qqq_bias500", 0.0))
                q_b_ma60 = bool(ms.get("qqq_below_ma60", False))
                q_b_ma20 = bool(ms.get("qqq_below_ma20", False))
                s_b_ma20 = bool(ms.get("spy_below_ma20", False))
                rs_q_s = float(ms.get("rs_qqq_spy_20_pct", 0.0)) / 100.0
                br_d10 = float(ms.get("br_delta10_pct", ms.get("breadth_delta10_pct", 0.0))) / 100.0

                c1_active = (c_br >= 0.50) and (u10_c20 >= 0.20 and p_z60 < -0.45 and p_slp10 < -1.5 and q_b500 >= 15.0)
                c2_active = (c_br >= 0.50) and (q_b_ma60 and rs_q_s < -0.04 and top5_avg_io20 < -0.03 and p_z60 < 0.0)
                c3_active = (c_br >= 0.50) and (top5_neg_io20 >= 4 and top5_neg_io5 >= 4 and top5_avg_io20 <= -0.08 and (s_b_ma20 or u10_c20 >= 0.35))
                c4_active = (c_br >= 0.50) and (u10_c20 >= 0.22 and ((q_b500 >= 22.0 and rs_q_s < 0.0) or (u10_now >= 4.0 and u10_c20 >= 0.35)))
                c6_active = (0.30 <= c_br < 0.50) and (q_b_ma60 and s_b_ma20 and rs_q_s < -0.01)
                v_thrust_active = (c_br < 0.30) and (not q_b_ma20) and (br_d10 >= 0.08) and (top5_avg_io20 > 0.02)

                ms["g9_c1_rate_opt_shield_active"] = c1_active
                ms["g9_c2_tech_lag_shield_active"] = c2_active
                ms["g9_c3_top5_exhaustion_shield_active"] = c3_active
                ms["g11_c4_rate_valuation_shield_active"] = c4_active
                ms["g11_c6_dual_breakdown_shield_active"] = c6_active
                ms["g9_deep_bear_v_thrust_active"] = v_thrust_active
                ms["active_defense_module"] = (
                    "G12-PIT Sovereign R29-CASH0 (R29-Sovereign 純現金 0% 防守版・無 GLD/IEF/TBF/BIL｜9/9 全閘門認證 R29 四核正交升級[EXV_DAMP超額波動阻尼 + GRP_CAP_2同族上限2檔 + NB20_CALIB領頭羊破月線60% + ENDO_DD_13內生回撤60%] × R28三核 + 外科六重護盾 PF-TD/C4/C6/C1/C2/C3) + "
                    "5大嚴選正交因子 (原GOLD_6去避險資產) [純現金 0% 防守模式（不配置 GLD/IEF/TBF/BIL） + R21 VIX恐慌脆弱度 + R20多尺度背離 + R17盈餘營益雙加速 + 台股融資/美股同族跨海雙否決] + "
                    "CIE-1 盤中乾淨進場衛生鎖 + SEC-VOL1 內生下行波動雙盾"
                )

                cur_exp = int(ms.get("exposure_pct", 100))
                if c6_active and cur_exp > 20:
                    ms["exposure_pct"] = 20
                    ms["regime"] = f"🛡️ G12-PIT R29-CASH0 外科護盾 C6 觸發雙指數破線共振減震 (寬幅警戒區且 QQQ<60MA、SPY<20MA、科技落後 {rs_q_s*100:+.1f}% -> 曝險降至 20% 極度防守)"
                elif c4_active and cur_exp > 45:
                    ms["exposure_pct"] = 45
                    ms["regime"] = f"🛡️ G12-PIT R29-CASH0 外科護盾 C4 觸發利率急升×科技轉弱護盾 (US10Y 20D+{u10_c20:.2f}%、殖利率 {u10_now}%、QQQ年線乖離 {q_b500}% -> 曝險降至 45% 防守)"
                elif c3_active and cur_exp > 60:
                    ms["exposure_pct"] = 60
                    ms["regime"] = f"🛡️ G12-PIT R29-CASH0 外科護盾 C3 觸發領頭羊全面倒貨減震 (Top5 負IO_20={top5_neg_io20}/5、負IO_5={top5_neg_io5}/5、均值 {top5_avg_io20:+.3f}<=-0.08 -> 曝險降至 60% 防守)"
                elif c2_active and cur_exp > 65:
                    ms["exposure_pct"] = 65
                    ms["regime"] = f"🛡️ G12-PIT R29-CASH0 外科護盾 C2 觸發科技破線落後減震 (QQQ<60MA 且落後 SPY {rs_q_s*100:+.1f}%、Top5 IO_20={top5_avg_io20:+.3f} -> 曝險降至 65% 防守)"
                elif c1_active and cur_exp > 72:
                    ms["exposure_pct"] = 72
                    ms["regime"] = f"🛡️ G12-PIT R29-CASH0 外科護盾 C1 觸發美債急升×期權莊家退場減震 (US10Y 20D+{u10_c20:.2f}%、Put/Call OI Z={p_z60:+.2f} -> 曝險降至 72% 防守)"
                elif v_thrust_active:
                    ms["exposure_pct"] = 82
                    ms["regime"] = f"🚀 G12-PIT R29-CASH0 深熊極底部 V 轉先遣部隊點火 (寬幅 {c_br*100:.1f}%<30% 但 10D 寬幅強彈 +{br_d10*100:.1f}%、QQQ 站上 20MA 且 Top5 吸籌 {top5_avg_io20:+.3f} -> 先遣 82% 倉位精準抄底)"
                elif c_br >= 0.50 and cur_exp == 100:
                    ms["regime"] = f"全球共振多頭 (美台寬幅 {c_br*100:.1f}% >= 50%，QQQ 2年線乖離 {q_b500}% < 30% 估值健康 | {ms.get('options_regime_tag', '')} -> G12-PIT Sovereign R29-CASH0 (R29-Sovereign 純現金 0% 防守版) A/B雙梯隊霸主進攻)"

                # 🌟 R14-P4 (PF-TD): 未破月線之高檔宏觀頂背離預警護盾 (40% < Exposure <= 65% 且 QQQ >= 20MA 尚未宣洩)
                post_shield_exp = int(ms.get("exposure_pct", 100))
                r14_td_active = (40 < post_shield_exp <= 65) and (not q_b_ma20)
                ms["r14_top_divergence_shield_active"] = bool(r14_td_active)
                if r14_td_active:
                    td_exp = 0 if top5_avg_io20 <= -0.10 else 16
                    ms["exposure_pct"] = td_exp
                    ms["regime"] = (
                        f"🛡️ G12-PIT R14-P4 高檔未跌頂背離預警護盾啟動 (宏觀警報壓抑原曝險 {post_shield_exp}% 但 QQQ 仍站 20MA 尚未回檔宣洩、Top5 IO_20={top5_avg_io20:+.3f} "
                        f"-> 收斂至 {td_exp}% {'空手避險' if td_exp == 0 else '試單防禦'})"
                    )

                # 🌟 Moreira & Muir (2017 JF) 大盤 20D 下行半波動率連續縮放 + Top-5 >= 4 檔破月線減震 (與回測 100% 同步)
                if int(ms.get("exposure_pct", 0)) > 0 and q_b_ma20:
                    try:
                        def _idx_dvol20(tk_idx):
                            c.execute("SELECT adj_close FROM global_sovereign_daily WHERE ticker = ? AND adj_close IS NOT NULL ORDER BY date DESC LIMIT 25", (tk_idx,))
                            arr = [float(r[0]) for r in c.fetchall() if r[0] is not None]
                            if len(arr) >= 12:
                                rets = [(arr[i] / arr[i + 1] - 1.0) for i in range(min(20, len(arr) - 1)) if arr[i + 1] > 0]
                                if len(rets) >= 10:
                                    return float(np.sqrt(sum((min(0.0, rx) ** 2) for rx in rets) / len(rets)) * np.sqrt(252.0))
                            return 0.15
                        mdv = max(_idx_dvol20("QQQ"), _idx_dvol20("SPY"))
                        if mdv > 0.20:
                            ms["exposure_pct"] = int(round(int(ms["exposure_pct"]) * max(0.35, 0.20 / mdv)))
                    except Exception:
                        pass
                    n_below_ma20 = sum(1 for x in top5_pre if float(x.get("price") or 0) < float(x.get("ma20") or 0))
                    ms["top5_below_ma20"] = int(n_below_ma20)
                    ms["r29_nb20_calib_active"] = bool(n_below_ma20 >= 2)
                    if n_below_ma20 >= 4:
                        ms["exposure_pct"] = min(int(ms["exposure_pct"]), 45)
                    elif n_below_ma20 >= 2:
                        ms["exposure_pct"] = min(int(ms["exposure_pct"]), 60)

                # 🌟 [GOLD_6 #6 SOV3_CASH] 四象限主權避險現金池 (GLD / IEF / TBF / BIL) + CSH-DM1 黃金破位保護鎖
                gld_bd_active = False
                g_ok, i_ok, t_ok = False, False, False
                try:
                    c.execute(
                        "SELECT COALESCE(adj_close, close) FROM global_sovereign_daily WHERE ticker = 'GLD' AND close IS NOT NULL ORDER BY date DESC LIMIT 220"
                    )
                    gld_rows = [float(r[0]) for r in c.fetchall() if r[0] is not None]
                    sov3_c_df = None
                    sov3_pkl = os.path.join(os.path.dirname(__file__), "pit_cache", "sov3_etf_ohlc.pkl")
                    if os.path.exists(sov3_pkl):
                        with open(sov3_pkl, "rb") as _fp_s3:
                            sov3_c_df = (pickle.load(_fp_s3) or {}).get("close")
                    if len(gld_rows) < 200 and sov3_c_df is not None and "GLD_DB" in sov3_c_df.columns:
                        gp_s = pd.to_numeric(sov3_c_df["GLD_DB"], errors="coerce").dropna()
                    else:
                        gp_s = pd.Series(list(reversed(gld_rows)), dtype=np.float64)

                    if len(gp_s) >= 200:
                        g_now = float(gp_s.iloc[-1])
                        g_r1d = gp_s.pct_change().fillna(0.0)
                        g_v20 = float((g_r1d.rolling(20).std() * np.sqrt(252.0)).iloc[-1])
                        g_ma40 = float(gp_s.rolling(40).mean().iloc[-1])
                        g_ma60 = float(gp_s.rolling(60).mean().iloc[-1])
                        g_ma200 = float(gp_s.rolling(200).mean().iloc[-1])
                        g_b60 = (g_now / (g_ma60 + 1e-9)) - 1.0
                        g_m1m = float(gp_s.pct_change(21).iloc[-1])
                        g_m3m = float(gp_s.pct_change(63).iloc[-1])
                        gld_bd_active = bool(((g_now < g_ma40) and (g_m1m < -0.02)) or (g_m1m < -0.05))
                        g_ok = bool(
                            (g_now > g_ma60) and (g_now > g_ma200) and (g_m3m > 0.02)
                            and (abs(float(g_r1d.iloc[-1])) < 0.08) and (not gld_bd_active)
                            and (g_v20 <= 0.18) and (g_b60 <= 0.08) and (u10_c20 < 0.20)
                        )
                        ms["gld_price"] = round(g_now, 2)
                        ms["gld_ma40"] = round(g_ma40, 2)
                        ms["gld_ret21_pct"] = round(g_m1m * 100.0, 2)
                    elif len(gp_s) >= 40:
                        g_now = float(gp_s.iloc[-1])
                        g_ma40 = float(gp_s.rolling(40).mean().iloc[-1])
                        g_m1m = float(gp_s.pct_change(21).iloc[-1])
                        gld_bd_active = bool(((g_now < g_ma40) and (g_m1m < -0.02)) or (g_m1m < -0.05))
                        ms["gld_price"] = round(g_now, 2)
                        ms["gld_ma40"] = round(g_ma40, 2)
                        ms["gld_ret21_pct"] = round(g_m1m * 100.0, 2)

                    c.execute("SELECT us10y FROM macro_indicators WHERE us10y IS NOT NULL ORDER BY date DESC LIMIT 65")
                    u10_60_rows = [float(r[0]) for r in c.fetchall() if r[0] is not None]
                    u10_ma60 = (sum(u10_60_rows[:60]) / float(len(u10_60_rows[:60]))) if u10_60_rows else u10_now

                    if sov3_c_df is not None:
                        if "IEF" in sov3_c_df.columns:
                            ief_p = pd.to_numeric(sov3_c_df["IEF"], errors="coerce").dropna()
                            if len(ief_p) >= 200:
                                ief_vol20 = float((ief_p.pct_change().rolling(20).std() * np.sqrt(252.0)).iloc[-1])
                                ief_ma40 = float(ief_p.rolling(40).mean().iloc[-1])
                                ief_ma60 = float(ief_p.rolling(60).mean().iloc[-1])
                                ief_ma200 = float(ief_p.rolling(200).mean().iloc[-1])
                                ief_bias60 = (float(ief_p.iloc[-1]) / ief_ma60) - 1.0
                                ief_m1m = float(ief_p.pct_change(21).iloc[-1])
                                ief_m3m = float(ief_p.pct_change(63).iloc[-1])
                                ief_dm1 = not (((float(ief_p.iloc[-1]) < ief_ma40) and (ief_m1m < -0.01)) or (ief_m1m < -0.02))
                                i_ok = bool(
                                    (float(ief_p.iloc[-1]) > ief_ma60) and (float(ief_p.iloc[-1]) > ief_ma200)
                                    and (ief_m3m > 0.01) and ief_dm1
                                    and (ief_vol20 <= 0.072) and (ief_bias60 <= 0.028) and (u10_c20 <= 0.04)
                                )
                        if "TBF" in sov3_c_df.columns:
                            tbf_p = pd.to_numeric(sov3_c_df["TBF"], errors="coerce").dropna()
                            if len(tbf_p) >= 200:
                                tbf_vol20 = float((tbf_p.pct_change().rolling(20).std() * np.sqrt(252.0)).iloc[-1])
                                tbf_ma40 = float(tbf_p.rolling(40).mean().iloc[-1])
                                tbf_ma60 = float(tbf_p.rolling(60).mean().iloc[-1])
                                tbf_ma200 = float(tbf_p.rolling(200).mean().iloc[-1])
                                tbf_bias60 = (float(tbf_p.iloc[-1]) / tbf_ma60) - 1.0
                                tbf_m1m = float(tbf_p.pct_change(21).iloc[-1])
                                tbf_m3m = float(tbf_p.pct_change(63).iloc[-1])
                                tbf_dm1 = not (((float(tbf_p.iloc[-1]) < tbf_ma40) and (tbf_m1m < -0.02)) or (tbf_m1m < -0.04))
                                t_ok = bool(
                                    ((c_br < 0.65) or q_b_ma60)
                                    and (float(tbf_p.iloc[-1]) > tbf_ma60) and (float(tbf_p.iloc[-1]) > tbf_ma200)
                                    and (tbf_m3m > 0.02) and tbf_dm1
                                    and (tbf_vol20 <= 0.20) and (tbf_bias60 <= 0.10) and (u10_now > u10_ma60)
                                )
                except Exception:
                    gld_bd_active = False
                w_gld = 0.50 if g_ok else 0.0
                w_ief = 0.50 if (i_ok and (not g_ok) and (not t_ok)) else 0.0
                w_tbf = 0.50 if (t_ok and (not g_ok) and (not i_ok)) else 0.0
                w_bil = round(max(0.0, 1.0 - w_gld - w_ief - w_tbf), 2)
                _sov3_parts = []
                if w_gld > 0:
                    _sov3_parts.append("50% GLD")
                if w_ief > 0:
                    _sov3_parts.append("50% IEF")
                if w_tbf > 0:
                    _sov3_parts.append("50% TBF")
                if w_bil > 0:
                    _sov3_parts.append(f"{int(round(w_bil * 100))}% BIL")
                sov3_leg_str = "100% 純現金 (0%・無 GLD/IEF/TBF/BIL)"
                ms["sov3_gates"] = {"gld": bool(g_ok), "ief": bool(i_ok), "tbf": bool(t_ok)}
                ms["sov3_active_leg"] = sov3_leg_str
                ms["r14_gold_breakdown_guard_active"] = gld_bd_active
                ms["safe_cash_parking_mode"] = "💵 純現金 0% 防守模式（空頭減倉保留現金・不配置 GLD/IEF/TBF/BIL）"

            # 🌟 方案 S3 (選項 A)：雙層完整物理排雷閥門 (純煉油裂解崩跌 S1 + 上游原油雙破月線/高檔衰竭 S2，Zero Look-Ahead Bias)
            # 直接從 tw_stock.db -> macro_indicators 讀取自動同步之 WTI 原油 (oil_wti)、RBOB 汽油 (gasoline)、熱燃油 (heating_oil) 與 3-2-1 裂解價差 (crack_spread_321)
            PURE_REFINERS_S1 = {"MPC", "VLO", "PSX", "TSO", "SUN", "HFC", "DINO", "6505.TW"}
            UPSTREAM_CRUDE_S3 = {"XOM", "CVX", "COP", "OXY", "SLB", "HAL", "DVN", "EOG", "HES", "MRO", "FANG", "APA", "BKR"}
            refiner_veto_active = True
            upstream_oil_veto_active = True
            crack_blowoff_veto_active = True
            try:
                c.execute(
                    "SELECT date, oil_wti, gasoline, heating_oil, crack_spread_321 "
                    "FROM macro_indicators WHERE oil_wti IS NOT NULL AND crack_spread_321 IS NOT NULL "
                    "ORDER BY date DESC LIMIT 30"
                )
                oil_rows = c.fetchall()
                if len(oil_rows) >= 21:
                    wti_arr = [float(r[1]) for r in oil_rows if r[1] is not None]
                    rb_arr = [float(r[2] or 0.0) for r in oil_rows]
                    ho_arr = [float(r[3] or 0.0) for r in oil_rows]
                    crk_arr = [float(r[4]) for r in oil_rows if r[4] is not None]
                    wti_now = wti_arr[0]
                    wti_ma20 = sum(wti_arr[:20]) / 20.0
                    wti_max20 = max(wti_arr[:20])
                    wti_dd20 = (wti_now / wti_max20 - 1.0) if wti_max20 > 0 else 0.0
                    wti_below_ma20 = wti_now < wti_ma20

                    crk_now = crk_arr[0]
                    crk_ma20 = sum(crk_arr[:20]) / 20.0
                    crk_max20 = max(crk_arr[:20])
                    crk_prev20 = crk_arr[min(20, len(crk_arr) - 1)]
                    crk_dd20 = (crk_now / crk_max20 - 1.0) if crk_max20 > 0 else 0.0
                    crk_ret20 = (crk_now / crk_prev20 - 1.0) if crk_prev20 > 0 else 0.0

                    refiner_veto_active = (crk_now < crk_ma20) and (crk_dd20 <= -0.15) and (crk_ret20 <= -0.10)
                    upstream_oil_veto_active = (crk_ma20 >= 25.0) and (crk_now < crk_ma20) and (crk_dd20 <= -0.18) and wti_below_ma20
                    crack_blowoff_veto_active = (crk_now < crk_ma20) and (crk_dd20 <= -0.20)

                    if upstream_oil_veto_active:
                        oil_tag = f"🚨 S3+P1 雙層排雷與盤中換馬啟動 (WTI ${wti_now:.2f}<月線${wti_ma20:.2f} 且 3-2-1裂解 ${crk_now:.2f} 回落 {crk_dd20*100:.1f}% ➔ 剔除純煉油與上游原油股，持倉油氣股 T+1 開盤即時換馬)"
                    elif refiner_veto_active:
                        oil_tag = f"⚠️ S1+P1 煉油排雷與盤中換馬啟動 (3-2-1裂解 ${crk_now:.2f}<月線${crk_ma20:.2f} 回落 {crk_dd20*100:.1f}% ➔ 剔除純煉油股，持倉煉油股 T+1 開盤即時換馬)"
                    else:
                        oil_tag = f"🟢 能源裂解正常 (WTI ${wti_now:.2f} / 3-2-1裂解 ${crk_now:.2f})"

                    if isinstance(data.get("macro_status"), dict):
                        data["macro_status"]["oil_wti_bbl"] = round(wti_now, 2)
                        data["macro_status"]["oil_wti_ma20"] = round(wti_ma20, 2)
                        data["macro_status"]["oil_wti_below_ma20"] = bool(wti_below_ma20)
                        data["macro_status"]["oil_wti_dd20_pct"] = round(wti_dd20 * 100.0, 1)
                        data["macro_status"]["gasoline_gal"] = round(rb_arr[0], 4)
                        data["macro_status"]["heating_oil_gal"] = round(ho_arr[0], 4)
                        data["macro_status"]["crack_spread_bbl"] = round(crk_now, 2)
                        data["macro_status"]["crack_spread_ma20"] = round(crk_ma20, 2)
                        data["macro_status"]["crack_spread_dd20_pct"] = round(crk_dd20 * 100.0, 1)
                        data["macro_status"]["crack_spread_ret20_pct"] = round(crk_ret20 * 100.0, 1)
                        data["macro_status"]["s1_refiner_veto_active"] = bool(refiner_veto_active)
                        data["macro_status"]["s3_upstream_oil_veto_active"] = bool(upstream_oil_veto_active)
                        data["macro_status"]["p1_oil_gas_intra_rot_active"] = bool(upstream_oil_veto_active or refiner_veto_active)
                        data["macro_status"]["oil_crack_regime_tag"] = oil_tag
            except Exception as e_oil:
                print("讀取 macro_indicators 原油裂解指標警告:", e_oil)

            if refiner_veto_active:
                valid_picks = [p for p in valid_picks if p.get("ticker") not in PURE_REFINERS_S1]
            if upstream_oil_veto_active:
                valid_picks = [p for p in valid_picks if p.get("ticker") not in UPSTREAM_CRUDE_S3]
            elif crack_blowoff_veto_active:
                valid_picks = [
                    p for p in valid_picks
                    if not (p.get("ticker") in UPSTREAM_CRUDE_S3 and float(p.get("mom_12m") or 0.0) >= 75.0 and float(p.get("mom_3m") or 0.0) >= 25.0)
                ]

            # 先執行第四層：同產業/同族群分散約束 (Industry Diversification Cap = 1)
            diversified_picks = []
            used_ind_groups = set()
            overflow_ind_picks = []
            for p_cand in valid_picks:
                g_key = p_cand.get("industry_group", p_cand["ticker"])
                if g_key not in used_ind_groups:
                    used_ind_groups.add(g_key)
                    diversified_picks.append(p_cand)
                else:
                    overflow_ind_picks.append(p_cand)
            valid_picks = diversified_picks + overflow_ind_picks

            # 預先計算 20D 上/下行半波動率，供 R14-P2 (SEC-VOL1) 二階狙擊純化排序與良性半方差點火使用
            for p_all in valid_picks:
                r20_list = p_all.get("_daily_rets_20") or p_all.get("daily_rets_20") or []
                if len(r20_list) >= 10:
                    up_sq20 = sum((max(0.0, float(rx)) ** 2) for rx in r20_list) / float(len(r20_list))
                    dn_sq20 = sum((min(0.0, float(rx)) ** 2) for rx in r20_list) / float(len(r20_list))
                    up_v20 = float(np.sqrt(up_sq20) * np.sqrt(252.0))
                    dn_v20 = float(np.sqrt(dn_sq20) * np.sqrt(252.0))
                    p_all["down_vol_20d"] = round(dn_v20, 4)
                    p_all["good_bad_vol_ratio_20d"] = round(up_v20 / (dn_v20 + 0.05), 3)
                else:
                    p_all["down_vol_20d"] = round(float(p_all.get("vol_60d") or 0.25) * 0.75, 4)
                    p_all["good_bad_vol_ratio_20d"] = 1.0

            if len(valid_picks) > 2:
                top1_item = [valid_picks[0]]
                pool_2_to_5 = valid_picks[1:5]
                rest_items = valid_picks[5:]

                # 🌟 R28 / GOLD_6 二階輔助資料已於 filtered_top100_picks 前共用載入 (_v_us_map, _v_tw_map, _us_mkt_ret, _tw_mkt_ret)

                # (_fc_col_idx, _fc_eps_mat, _fc_mgn_mat 已於 filtered_top100_picks 前載入共用)

                # 🌟 R14-P2 (SEC-VOL1) × GOLD_6 [R21_VF_DN / R20_NMT_DN / R17_EA_ME_B]: Rank #2~#5 二階狙擊純化
                for p_s in pool_2_to_5:
                    tk_s = p_s["ticker"]
                    dn_s = float(p_s.get("down_vol_20d") or 0.25)
                    io20_s = float(p_s.get("io_20") or 0.0)
                    base_ss = float(p_s.get("sniper_score") or p_s.get("score") or 0.0)
                    if dn_s <= 0.22 and io20_s >= 0.01:
                        base_ss = round(base_ss * 1.05, 4)
                        p_s["sniper_score"] = base_ss
                        tag_sv = f"💎R14低半波動吸籌(DnVol={dn_s*100:.1f}%/×1.05)"
                        p_s["sniper_tag"] = f"{p_s['sniper_tag']} × {tag_sv}" if p_s.get("sniper_tag") else tag_sv
                    elif dn_s > 0.42 and io20_s <= 0.01:
                        base_ss = round(base_ss * 0.92, 4)
                        p_s["sniper_score"] = base_ss
                        tag_sv = f"⚠️R14高下行波動無吸籌(DnVol={dn_s*100:.1f}%/×0.92)"
                        p_s["sniper_tag"] = f"{p_s['sniper_tag']} × {tag_sv}" if p_s.get("sniper_tag") else tag_sv

                    # [GOLD_6 #1 R21_VF_DN] VIX 恐慌飆升日條件超額報酬脆弱度 (vf_z60 >= 0.35 & io20 <= 0.015 ➔ ×0.90; 共用主排 _vf_z60)
                    _vf_z60 = p_s.get("_vf_z60")
                    if _vf_z60 is None:
                        _rbd_s = p_s.get("_rets_by_dt") or {}
                        _is_tw_s = tk_s.endswith(".TW")
                        _v_map_s = _v_tw_map if _is_tw_s else _v_us_map
                        _mkt_s = _tw_mkt_ret if _is_tw_s else _us_mkt_ret
                        _dts_s = sorted([_d for _d in _rbd_s.keys() if _d in _v_map_s and _d in _mkt_s])[-60:]
                        if len(_dts_s) >= 20:
                            _ex_s = [float(_rbd_s[_d]) - float(_mkt_s[_d]) for _d in _dts_s]
                            _sd60 = max(0.008, float(np.std(_ex_s, ddof=1)))
                            _in_ex = [_ex_s[_i] for _i, _d in enumerate(_dts_s) if _v_map_s[_d] > 0.5]
                            _ot_ex = [_ex_s[_i] for _i, _d in enumerate(_dts_s) if _v_map_s[_d] <= 0.5]
                            if len(_in_ex) >= 3:
                                _vf_z60 = ((sum(_in_ex) / (len(_in_ex) + 1.0)) - (sum(_ot_ex) / (len(_ot_ex) + 1.0))) / _sd60
                    if (_vf_z60 is not None) and (_vf_z60 >= 0.35) and io20_s <= 0.015:
                        base_ss = round(base_ss * 0.90, 4)
                        p_s["sniper_score"] = base_ss
                        _tag_vf = f"⚠️R21 VIX恐慌脆弱度(vf_z={_vf_z60:+.2f}/×0.90)"
                        p_s["sniper_tag"] = f"{p_s['sniper_tag']} × {_tag_vf}" if p_s.get("sniper_tag") else _tag_vf

                    # [GOLD_6 #2 R20_NMT_DN] 多尺度全負 × 波動均等化資金流出背離 (×0.928)
                    if p_s.get("_r20_nmt_dn_active"):
                        base_ss = round(base_ss * 0.928, 4)
                        p_s["sniper_score"] = base_ss
                        _tag_nmt = "⚠️R20多尺度背離(×0.928)"
                        p_s["sniper_tag"] = f"{p_s['sniper_tag']} × {_tag_nmt}" if p_s.get("sniper_tag") else _tag_nmt

                    # [GOLD_6 #3 R17_EA_ME_B] PIT EPS 63D 加速度 >= +10% & 營益率擴張 >= +1.5% & IO20 >= +1% (×1.045)
                    if tk_s in _fc_col_idx and _fc_eps_mat is not None and _fc_mgn_mat is not None:
                        _jf = _fc_col_idx[tk_s]
                        _s_eps = pd.Series(_fc_eps_mat[:, _jf]).ffill(limit=105)
                        _s_mgn = pd.Series(_fc_mgn_mat[:, _jf]).ffill(limit=105)
                        if len(_s_eps) >= 64:
                            _eps_acc = float(_s_eps.iloc[-1] - _s_eps.iloc[-64])
                            _mgn_v = float(_s_mgn.iloc[-1])
                            if np.isfinite(_eps_acc) and np.isfinite(_mgn_v) and _eps_acc >= 0.10 and _mgn_v >= 0.015 and io20_s >= 0.01:
                                base_ss = round(base_ss * 1.045, 4)
                                p_s["sniper_score"] = base_ss
                                _tag_ea = f"🚀R17盈餘營益雙加速(+{_eps_acc*100:.0f}%/Mgn+{_mgn_v*100:.1f}%/×1.045)"
                                p_s["sniper_tag"] = f"{p_s['sniper_tag']} × {_tag_ea}" if p_s.get("sniper_tag") else _tag_ea

                    # [R26-GOLD #5 R26_P1_VS128_IO15_SEC82] Rank #2~#5 爆量滯漲二階降級 (vol_surge >= 1.28 & io20 <= 0.015 ➔ ×0.82)
                    _vs_s = float(p_s.get("_vol_surge") or 1.0)
                    _io20_raw_s = float(p_s.get("_io_20_raw") if p_s.get("_io_20_raw") is not None else io20_s)
                    if (_vs_s >= 1.28) and (_io20_raw_s <= 0.015):
                        base_ss = round(base_ss * 0.82, 4)
                        p_s["sniper_score"] = base_ss
                        _tag_r26_p1 = f"⚠️R26爆量滯漲二階降級(VS={_vs_s:.2f}/IO20={_io20_raw_s:+.3f}/×0.82)"
                        p_s["sniper_tag"] = f"{p_s['sniper_tag']} × {_tag_r26_p1}" if p_s.get("sniper_tag") else _tag_r26_p1

                pool_2_to_5.sort(key=lambda x: float(x.get("sniper_score") or x.get("score") or 0.0), reverse=True)
                valid_picks = top1_item + pool_2_to_5 + rest_items

            # [去蕪存菁] 僅計算 PC1 擁擠度供監控展示，拔除僅觸發 1 次且具負向干擾之 PC1 碰撞降速排序
            pc1_crowding_ratio_pct = 38.5
            pc1_collision_toll_active = False
            try:
                if len(valid_picks) >= 6:
                    cand6 = valid_picks[:6]
                    r_lists = [p.get("_daily_rets_20") or [] for p in cand6]
                    min_len = min(len(r) for r in r_lists) if r_lists else 0
                    if min_len >= 12:
                        ret_mat = np.array([r[:min_len][::-1] for r in r_lists], dtype=np.float64).T  # (T, 6)
                        std_v = np.std(ret_mat, axis=0) + 1e-8
                        z_mat = (ret_mat - np.mean(ret_mat, axis=0)) / std_v
                        corr_m = (z_mat.T @ z_mat) / float(min_len)
                        eigvals, _ = np.linalg.eigh(corr_m)
                        pc1_var_ratio = float(eigvals[-1]) / 6.0
                        pc1_crowding_ratio_pct = round(pc1_var_ratio * 100.0, 1)
                if isinstance(data.get("macro_status"), dict):
                    data["macro_status"]["pc1_crowding_ratio_pct"] = pc1_crowding_ratio_pct
                    data["macro_status"]["pc1_collision_toll_active"] = pc1_collision_toll_active
            except Exception as e_pc1:
                print("計算 PC1 擁擠度監控指標警告:", e_pc1)

            for idx_all, p_all in enumerate(valid_picks, start=1):
                for _tmp_k in ("_daily_rets_20", "_r20_nmt_dn_active", "_rets_by_dt", "_ret20", "_vol_surge", "_gb_vol_ratio", "_prox_52w_high", "_io_20_raw", "_vf_z60", "_vol_60d_raw"):
                    p_all.pop(_tmp_k, None)
                if p_all["ticker"] in dynamic_admitted_map:
                    dynamic_admitted_map[p_all["ticker"]]["overall_rank"] = idx_all
            for _tw_p in (data.get("tw_only_ranked") or []):
                for _tmp_k in ("_daily_rets_20", "_r20_nmt_dn_active", "_rets_by_dt", "_ret20", "_vol_surge", "_gb_vol_ratio", "_prox_52w_high", "_io_20_raw", "_vf_z60", "_vol_60d_raw"):
                    _tw_p.pop(_tmp_k, None)

            top10_picks = valid_picks[:10]
            # 🌟 主動執行當期已公布 PIT 財報雙動能檢核 + R12 超級大牛/抗跌真龍頭點火 + 52週高點套牢過濾 + M1 主帥退化降級扶正 + Segal 良性半方差不對稱加碼
            try:
                from pit_fundamental_service import auto_refresh_live_candidates_sec_edgar, evaluate_live_ticker_pit_fundamentals
                auto_refresh_live_candidates_sec_edgar([p["ticker"] for p in top10_picks], force=False)
                for p in top10_picks:
                    io20_v = float(p.get("io_20") or 0.0)
                    fm = evaluate_live_ticker_pit_fundamentals(p["ticker"], io20_val=io20_v)
                    p["pit_rev_yoy_pct"] = round(float(fm["rev_yoy"]) * 100.0, 1) if not np.isnan(fm["rev_yoy"]) else None
                    p["pit_rev_accel_pct"] = round(float(fm["rev_accel"]) * 100.0, 1) if not np.isnan(fm["rev_accel"]) else None
                    p["pit_op_margin_exp_pct"] = round(float(fm["margin_expand"]) * 100.0, 1) if not np.isnan(fm["margin_expand"]) else None
                    p["pit_eps_surprise_pct"] = round(float(fm["eps_surprise"]) * 100.0, 1) if not np.isnan(fm["eps_surprise"]) else None
                    f_sc = float(fm["f_score"] or 0.0)
                    r_acc = float(fm["rev_accel"]) if not np.isnan(fm["rev_accel"]) else 0.0
                    is_def = bool(fm["is_defect"])
                    nm_v = float(p.get("nm_7_12") or 0.0)
                    dd20_v = float(p.get("dd20") or 0.0)
                    mom5_v = float(p.get("mom_5d") or 0.0)
                    prox_v = float(p.get("prox_52w") or 100.0) / 100.0
                    gb_ratio = float(p.get("good_bad_vol_ratio_20d") or 1.0)
                    # R12 Super-Winner + Good-Vol Ignition Signature
                    sw_fund_ok = (f_sc >= 0.10) or (f_sc >= 0.05 and r_acc >= 0.02)
                    sw_tech_ok = (nm_v >= 0.55) and (dd20_v <= -0.035) and (mom5_v <= 6.0)
                    is_sw = bool((io20_v >= 0.025) and (not is_def) and (sw_fund_ok or sw_tech_ok))
                    is_good_vol_star = bool(gb_ratio >= 1.55 and prox_v >= 0.94 and io20_v >= 0.02)
                    is_overhead_trap = bool(prox_v < 0.82 and io20_v <= 0.005)
                    b60_v = float(p.get("bias_ma60") or 0.0)
                    is_p4_staged = bool((b60_v > 45.0) and (not is_sw))
                    p["pit_f_score"] = fm["f_score"]
                    p["pit_is_star"] = fm["is_star"]
                    p["pit_is_defect"] = is_def
                    p["is_super_winner"] = is_sw
                    p["is_good_vol_star"] = is_good_vol_star
                    p["is_overhead_trap"] = is_overhead_trap
                    p["is_p4_staged_entry"] = is_p4_staged
                    if is_p4_staged and float(p.get("price") or 0.0) > 0:
                        p["p4_limit_buy_price"] = round(float(p["price"]) * 0.98, 2)
                    tag_prefix = []
                    if is_sw:
                        tag_prefix.append("🚀 R14超級大牛點火")
                    if is_good_vol_star:
                        tag_prefix.append(f"⚡ 良性半方差({gb_ratio:.2f}x)")
                    if is_p4_staged:
                        tag_prefix.append("🛡️ P4極端乖離(新倉50%開盤+50%掛-2%低接3日)")
                    if is_overhead_trap:
                        tag_prefix.append("⚠️ 52W上方套牢警戒")
                    p["pit_fund_tag"] = (" × ".join(tag_prefix) + " × " + fm["fund_tag"]) if tag_prefix else fm["fund_tag"]
                    # Stage 1 Fake-Breakout Retail Chasing Veto (×0.90)
                    if mom5_v >= 6.0 and io20_v <= -0.01 and f_sc <= 0.0:
                        p["score"] = round(float(p.get("score") or 0.0) * 0.90, 4)
                        p["sniper_score"] = round(float(p.get("sniper_score") or 0.0) * 0.90, 4)

                # R14 候選池條件式換馬 (Top-5 財報瑕疵 / 散戶假突破 / 52W套牢籌碼排雷 / P4 Bias60>45% 極端高乖離禮讓) + M1 主帥退化降級扶正
                if len(top10_picks) >= 5:
                    top5_live = top10_picks[:5]
                    rest_live = top10_picks[5:]
                    has_star_45 = any(bool(x.get("pit_is_star")) for x in top5_live[3:5])
                    has_sw_45 = any(bool(x.get("is_super_winner")) for x in top5_live[3:5])
                    chosen_top3 = []
                    deferred = []
                    s0_first = top5_live[0]
                    if (float(s0_first.get("bias_ma60") or 0.0) > 45.0) and (float(s0_first.get("io_20") or 0.0) <= 0.005) and (has_star_45 or has_sw_45):
                        deferred.append(s0_first)
                    else:
                        chosen_top3.append(s0_first)
                    for cand in top5_live[1:]:
                        io_v = float(cand.get("io_20") or 0.0)
                        m5_v = float(cand.get("mom_5d") or 0.0)
                        b60_c = float(cand.get("bias_ma60") or 0.0)
                        io_ok = io_v >= -0.025
                        fund_ok = not (has_star_45 and bool(cand.get("pit_is_defect")))
                        chasing_veto = has_sw_45 and (m5_v >= 6.0) and (io_v < 0.0) and (not bool(cand.get("is_super_winner")))
                        overhead_veto = (has_sw_45 or has_star_45) and bool(cand.get("is_overhead_trap"))
                        p4_para_veto = (has_sw_45 or has_star_45) and (b60_c > 45.0) and (io_v <= 0.01)
                        grp_ok_c = sum(1 for x in chosen_top3 if x.get("peer_group_23") == cand.get("peer_group_23")) < 2
                        if len(chosen_top3) < 3 and io_ok and fund_ok and (not chasing_veto) and (not overhead_veto) and (not p4_para_veto) and grp_ok_c:
                            chosen_top3.append(cand)
                        else:
                            deferred.append(cand)
                    # [R29 GRP_CAP_2] 補位優先挑選同族上限 < 2 之標的，無候選時才放寬
                    for _cand_pool in (deferred, rest_live):
                        for _cd in list(_cand_pool):
                            if len(chosen_top3) >= 3:
                                break
                            if _cd in chosen_top3:
                                continue
                            if sum(1 for x in chosen_top3 if x.get("peer_group_23") == _cd.get("peer_group_23")) < 2:
                                chosen_top3.append(_cd)
                                if _cd in deferred:
                                    deferred.remove(_cd)
                    while len(chosen_top3) < 3 and deferred:
                        chosen_top3.append(deferred.pop(0))
                    # M1 主帥席位退化降級與真龍頭扶正
                    if len(chosen_top3) == 3:
                        s0_cand = chosen_top3[0]
                        if bool(s0_cand.get("pit_is_defect")):
                            for k_idx in (1, 2):
                                ck = chosen_top3[k_idx]
                                if bool(ck.get("is_super_winner")) or bool(ck.get("pit_is_star")):
                                    chosen_top3[0], chosen_top3[k_idx] = chosen_top3[k_idx], chosen_top3[0]
                                    break
                    top10_picks = chosen_top3 + deferred + rest_live
            except Exception as e_pit_live:
                print("即時當期 PIT 財報雙動能檢核警告:", e_pit_live)

            # G12-PIT Sovereign R12：超級大牛(+9%) + 良性半方差不對稱(+5%, Segal 2015) + 三冠王動態上限(65%) + 弱勢第3席次折減(×0.60) + 軟性過熱保護(Soft_85)
            weights_single_tranche = [53.9, 25.0, 21.1]
            if len(top10_picks) >= 3:
                try:
                    s0 = max(float(top10_picks[0].get("sniper_score") or top10_picks[0].get("score") or 0.05), 0.05)
                    s1 = max(float(top10_picks[1].get("sniper_score") or top10_picks[1].get("score") or 0.05), 0.05)
                    s2 = max(float(top10_picks[2].get("sniper_score") or top10_picks[2].get("score") or 0.05), 0.05)
                    dv0 = max(float(top10_picks[0].get("down_vol_20d") or (float(top10_picks[0].get("vol_60d") or 0.25) * 0.75)), 0.12)
                    dv1 = max(float(top10_picks[1].get("down_vol_20d") or (float(top10_picks[1].get("vol_60d") or 0.25) * 0.75)), 0.12)
                    dv2 = max(float(top10_picks[2].get("down_vol_20d") or (float(top10_picks[2].get("vol_60d") or 0.25) * 0.75)), 0.12)
                    io0 = float(top10_picks[0].get("io_20") or 0.0)
                    io1 = float(top10_picks[1].get("io_20") or 0.0)
                    io2 = float(top10_picks[2].get("io_20") or 0.0)
                    fs0 = float(top10_picks[0].get("pit_f_score") or 0.0)
                    fs1 = float(top10_picks[1].get("pit_f_score") or 0.0)
                    fs2 = float(top10_picks[2].get("pit_f_score") or 0.0)
                    sw0 = (0.09 if bool(top10_picks[0].get("is_super_winner")) else 0.0) + (0.05 if bool(top10_picks[0].get("is_good_vol_star")) else 0.0)
                    sw1 = (0.09 if bool(top10_picks[1].get("is_super_winner")) else 0.0) + (0.05 if bool(top10_picks[1].get("is_good_vol_star")) else 0.0)
                    sw2 = (0.09 if bool(top10_picks[2].get("is_super_winner")) else 0.0) + (0.05 if bool(top10_picks[2].get("is_good_vol_star")) else 0.0)
                    ratio_01 = s0 / (s1 + 1e-6)
                    prox0 = float(top10_picks[0].get("prox_52w") or 100.0) / 100.0
                    cur_w0_cap = 0.65 if (sw0 >= 0.09 and prox0 >= 0.92) else 0.62
                    w0 = float(np.clip(
                        0.52 + 0.20 * (ratio_01 - 1.08) - 0.25 * (dv0 - 0.25)
                        + 0.20 * np.clip(io0, -0.10, 0.15)
                        + 0.08 * np.clip(fs0, -0.15, 0.30)
                        + sw0,
                        0.45, cur_w0_cap
                    ))
                    rem = 1.0 - w0
                    k1 = (s1 * (1.0 + 0.20 * np.clip(io1, -0.10, 0.15) + 0.08 * np.clip(fs1, -0.15, 0.30) + sw1)) / (dv1 ** 0.35)
                    k2 = (s2 * (1.0 + 0.20 * np.clip(io2, -0.10, 0.15) + 0.08 * np.clip(fs2, -0.15, 0.30) + sw2)) / (dv2 ** 0.35)
                    if bool(top10_picks[2].get("pit_is_defect")):
                        k2 *= 0.60
                    w1 = rem * (k1 / (k1 + k2 + 1e-9))
                    w2 = rem - w1
                    adj_w = [w0, w1, w2]
                    oh_flags = [
                        (float(top10_picks[i].get("bias_ma60") or 0.0) > 25.0 and float(top10_picks[i].get("mom_5d") or 0.0) > 5.0)
                        for i in range(3)
                    ]
                    non_oh_idx = [i for i in range(3) if not oh_flags[i]]
                    if len(non_oh_idx) > 0 and any(oh_flags):
                        cut_sum = 0.0
                        for i in range(3):
                            if oh_flags[i]:
                                b_i = float(top10_picks[i].get("bias_ma60") or 0.0)
                                io_i = float(top10_picks[i].get("io_20") or 0.0)
                                is_sw_i = bool(top10_picks[i].get("is_super_winner")) or (io_i >= 0.03 and not bool(top10_picks[i].get("pit_is_defect")))
                                retain_mult = 0.85 if (is_sw_i and b_i <= 45.0) else 0.65
                                c_w = adj_w[i] * (1.0 - retain_mult)
                                adj_w[i] -= c_w
                                cut_sum += c_w
                        add_each = cut_sum / len(non_oh_idx)
                        for i in non_oh_idx:
                            adj_w[i] += add_each
                    r0 = round(adj_w[0] * 100.0, 1)
                    r1 = round(adj_w[1] * 100.0, 1)
                    weights_single_tranche = [r0, r1, round(100.0 - r0 - r1, 1)]
                except Exception:
                    weights_single_tranche = [53.9, 25.0, 21.1]

            _cur_exp_eff = float((data.get("macro_status") or {}).get("exposure_pct", 100))
            for idx_p, pick in enumerate(top10_picks, start=1):
                pick["rank"] = idx_p
                pick["is_active"] = (idx_p <= 3)
                # [去蕪存菁] 純粹連任保護帶：前 4 名無條件連任，第 5 名需日內機構吸籌 (io_20 > 0) 且未破月線加速倒貨
                state_io_exit = (idx_p >= 5) and (float(pick.get("price") or 0.0) < float(pick.get("ma20") or 0.0)) and (float(pick.get("io_5") or 0.0) <= -0.015)
                pick["in_buffer_zone"] = (idx_p <= 4) or (idx_p == 5 and float(pick.get("io_20") or 0.0) > 0.0 and not state_io_exit)
                _raw_w = weights_single_tranche[idx_p - 1] if idx_p <= 3 else 0
                pick["weight_pct"] = _raw_w
                pick["tranche_weight_pct"] = _raw_w
                pick["total_nav_weight_pct"] = round(_raw_w / 2.0, 2) if idx_p <= 3 else 0
                pick["effective_exposure_pct"] = _cur_exp_eff
                pick["effective_weight_pct"] = round(_raw_w * (_cur_exp_eff / 100.0), 1) if idx_p <= 3 else 0.0
                pick["effective_total_nav_weight_pct"] = round(_raw_w * 0.5 * (_cur_exp_eff / 100.0), 2) if idx_p <= 3 else 0.0
                pick["is_shield_locked"] = bool(_cur_exp_eff <= 0.0)
            data["current_picks"] = top10_picks

        newly_admitted_list = sorted(
            [v for v in dynamic_admitted_map.values() if v.get("is_newly_admitted") and (v.get("score") or -999) > 0],
            key=lambda x: float(x.get("sniper_score") or x.get("score") or 0.0),
            reverse=True
        )
        _g11p = os.path.join(os.path.dirname(__file__), "frontend", "src", "data", "g11_pit_yearly_history.json")
        try:
            with open(_g11p, "r", encoding="utf-8") as _f:
                _G = json.load(_f)
        except Exception:
            _G = {}
        _cagr, _mult = float(_G.get("cagr", 0)), float(_G.get("mult", 0))
        _mm, _dm = float(_G.get("monthly_mdd", 0)), float(_G.get("daily_mdd", 0))
        _cal, _sh = float(_G.get("calmar", 0)), float(_G.get("sharpe", 0))
        _wy = str(_G.get("winning_years", "-"))
        _wy_n = _wy.split(" ")[0]
        _hist = _G.get("yearly_history", [])
        data["dynamic_universe_status"] = {
            "enabled": True,
            "mode": "true_pit_sp500_503of503_and_tw0050_0051_1738_g12_sovereign",
            "scan_date": dynamic_scan_date or max_tw_dt,
            "core_pool_count": 959,
            "open_tw_pool_scanned": 779,
            "dynamic_qualified_total": len(valid_picks),
            "newly_admitted_count": len(newly_admitted_list),
            "total_active_universe": 1738,
            "open_pool_unbiased_backtest": {
                "universe_size": _G.get("universe_desc", "1,738 檔真實無生存者偏誤池 (959 檔 S&P 500 官方入選日 PIT [現任 503/503 檔 100% 覆蓋] + 779 檔台股 0050∪0051 純上市前 150 大 PIT 2005-2026 零遺漏池)"),
                "cagr_22y": _cagr,
                "cagr_g1_2004_2014": _G.get("g1_cagr"),
                "cagr_g2_2015_2026": _G.get("g2_cagr"),
                "daily_mdd": _dm,
                "monthly_mdd": _mm,
                "sharpe": _sh,
                "calmar": _cal
            },
            "gatekeeper_rules": [
                "① 美股 S&P 500 歷史成分股精確 PIT 閘門 (965 檔含下市/併購股，現任 503/503 檔 100% 覆蓋、跨資料源拆股零偷看校正)：當下必須位於 S&P 500 官方成分股內 (`in_sp500_pit == True`) 且真實未調整歷史成交額 Top 100 才准買入；入選前與剔除後 100% 濾除",
                "② 台股 779 檔 0050∪0051 (台灣 50 + 中型 100 純上市前 150 大) 2005–2026 逐日零遺漏 PIT：嚴格限定當日為 TWSE 正式上市 (`market_type IN ('上市', 'TWSE')`)，100% 排除上櫃 (TPEx) 與小型股 + 台股跨海雙否決 (TW_MRG_VETO 融資暴增無吸籌 / TW_US_PEER_VETO 美股同族領跌)",
                "③ R29-CASH0 (R29-Sovereign 純現金 0% 防守版) R29 四核正交升級[EXV_DAMP超額波動阻尼 + GRP_CAP_2同族上限2檔 + NB20_CALIB領頭羊破月線60% + ENDO_DD_13內生63D回撤60%] × R28三核[VF_DN主排×0.85 + PF-TD月內狀態鎖 + 拔除L05] × 5 大族群微結構正交支柱：防禦高營益回歸 (`F1d ×0.80`) + 金融消費 52W 高點否決 (`F2c >=98% Veto`) + 防禦急漲回歸 (`R25_P1 ×0.80`) + 複利好量買盤 (`R25_P2 ×1.06`) + Rank #2~#5 爆量滯漲二階降級 (`R26_P1 ×0.82`)，結合二階三雄 (`R21_VF_DN ×0.90` + `R20_NMT_DN ×0.928` + `R17_EA_ME_B ×1.045`)",
                "④ 純 4 期最長任期上限 + 純粹連任保護帶 + 純現金 0% 防守模式（空頭降倉保留現金・不配置 GLD/IEF/TBF/BIL）：Rank 1~4 無條件連任，Rank 5 看 `IO_20 > 0`",
                f"⑤ 凱利凸性動態權重 + Top-3 內部過熱降權轉移 (`Bias60>25% & Ret5>5%` 減碼 35% 轉移給同梯未過熱強股)：回測 2005–2026 CAGR {_cagr:.2f}%、{_mult:,.1f}倍、月MDD {_mm:.2f}%、日MDD {_dm:.2f}%、Calmar {_cal:.2f}、勝年 {_wy}"
            ],
            "newly_admitted_stocks": newly_admitted_list[:25]
        }

        # 3. 同步即時實盤持倉現價：將 global_stock_daily 最新收盤價直接同步至 global_sovereign_positions
        c.execute("SELECT id, ticker FROM global_sovereign_positions")
        pos_list = c.fetchall()
        for pos_id, t in pos_list:
            if not t:
                continue
            st = live_prices.get(t) or _query_ticker_stats(t)
            if st:
                live_prices[t] = st
                if "." in t:
                    live_prices[t.split(".")[0]] = st
                c.execute("UPDATE global_sovereign_positions SET current_price = ? WHERE id = ?", (st["price"], pos_id))
        conn.commit()

        # 4. 載入 G12-PIT Sovereign 輕量摘要 (完整 22 年 yearly_history 與 all_trades_lookup 改由前端展開抽屜時按需載入，大幅縮減 JSON/Supabase 傳輸體積)
        g11_hist_path = os.path.join(os.path.dirname(__file__), "frontend", "src", "data", "g11_pit_yearly_history.json")
        if os.path.exists(g11_hist_path):
            try:
                _slim_g11 = {k: v for k, v in _G.items() if k not in ("yearly_history", "all_trades_lookup")}
                _slim_g11["summary_only"] = True
                data["g11_pit_history"] = _slim_g11
            except Exception as e_g11:
                print("組裝精簡版 g11_pit_history 失敗:", e_g11)

        # 5. 同步更新權威回測 KPI 為 G12-PIT Sovereign R14 (全成分零偷看 PIT 終極版)
        _u_total = int(_G.get("universe_total_count") or 1744)
        scheme_a_yearly = {int(r["year"]): float(r["return_pct"]) for r in _hist if r.get("year") is not None}
        _y2008 = scheme_a_yearly.get(2008, 0.0)
        _y2018 = scheme_a_yearly.get(2018, 0.0)
        _y2020 = scheme_a_yearly.get(2020, 0.0)
        _y2022 = scheme_a_yearly.get(2022, 0.0)
        data["strategy_name"] = f"👑 全球高流動性主權泰坦 2.0 (G12-PIT Sovereign R29-CASH0 R29-Sovereign 純現金 0% 防守版・{_u_total:,}檔全成分零偷看 PIT [S&P 500 現任503/503] + 9/9全閘門 R29 四核正交升級[EXV_DAMP/GRP_CAP_2/NB20_CALIB/ENDO_DD_13] × R28三核・CAGR {_cagr:.2f}%・{_mult:,.1f}倍・月MDD {_mm:.2f}%・日MDD {_dm:.2f}%・Calmar {_cal:.2f}・勝年 {_wy})"
        if "kpi" not in data:
            data["kpi"] = {}
        data["kpi"]["scheme_a"] = {
            "total_ret": _G.get("total_ret_pct"),
            "mult": _mult,
            "cagr": _cagr,
            "g1_cagr": _G.get("g1_cagr"),
            "g2_cagr": _G.get("g2_cagr"),
            "mdd": _mm,
            "daily_mdd": _dm,
            "sharpe": _sh,
            "calmar": _cal,
            "daily_calmar": _G.get("daily_calmar"),
            "sortino": _G.get("sortino"),
            "win_rate": round(float(_wy_n.split("/")[0]) / max(1.0, float(_wy_n.split("/")[1])) * 100.0, 1) if "/" in _wy_n else None,
            "winning_years": _wy_n,
            "semi_monthly_win_rate": _G.get("semi_monthly_win_rate"),
            "big_loss_rate": _G.get("big_loss_rate")
        }
        if "doe_config" in data:
            data["doe_config"]["intra_month_risk_shield"] = (
                "【G12-PIT Sovereign R29-CASH0 (R29-Sovereign 純現金 0% 防守版)・9/9 全閘門認證 R29 四核正交升級 × R28 三核升級 × 5 大族群微結構正交支柱 + R14 正交防護】"
                "R29 四核正交升級 (EXV_DAMP超額波動阻尼 / GRP_CAP_2同族上限2檔 / NB20_CALIB領頭羊破月線60% / ENDO_DD_13內生63D回撤60%) + "
                "R28 三核升級 (VF_DN主排×0.85保護Slot#0 / PF-TD月內狀態鎖修復 / 拔除負貢獻L05爆量滯漲濾網) + "
                "族群正交支柱 (F1d防禦高營益回歸×0.80 / F2c金融消費52W高點否決 / R25_P1防禦急漲回歸×0.80 / R25_P2複利好量買盤×1.06 / R26_P1爆量滯漲二階降級×0.82) + "
                "美股 S&P 500 PIT 官方成分股 Top 100 + 台股 0050∪0051 純上市 PIT (TW_MRG_VETO 融資過熱排雷 + TW_US_PEER_VETO 美股同族領跌否決) + "
                "Rank #2~#5 二階狙擊 (R21_VF_DN VIX恐慌脆弱度×0.90 + R20_NMT_DN 多尺度背離×0.928 + R17_EA_ME_B 財報雙加速×1.045 + SEC-VOL1 內生下行波動) + "
                "純現金 0% 防守模式（空頭降倉保留現金・不配置 GLD/IEF/TBF/BIL） + R14[PF-TD頂背離 / CIE-1] + R13[P1/P2/P4] + 純4期上限"
            )
            data["doe_config"]["winning_years_pct"] = round(float(_wy_n.split("/")[0]) / max(1.0, float(_wy_n.split("/")[1])) * 100.0, 1) if "/" in _wy_n else 0

        # 同步更新歷年報酬率為 G12-PIT Sovereign R29-CASH0 (R29-Sovereign 純現金 0% 防守版・2005~2026)
        if "yearly_performance" in data and isinstance(data["yearly_performance"], list):
            data["yearly_performance"] = [row for row in data["yearly_performance"] if int(row.get("year", 0)) >= 2005]
            for row in data["yearly_performance"]:
                yr = int(row.get("year", 0))
                if yr in scheme_a_yearly:
                    row["scheme_a"] = scheme_a_yearly[yr]
                    row["titan_return"] = scheme_a_yearly[yr]

        data["smart_entry_summary"] = {
            "title": f"🏆 全球泰坦 2.0・G12-PIT Sovereign R29-CASH0 (R29-Sovereign 純現金 0% 防守版・{_u_total:,}檔全成分 PIT・9/9 全閘門認證 R29 四核正交升級 × R28 三核)：CAGR {_cagr:.2f}%・{_mult:,.1f}倍・月MDD {_mm:.2f}%・日MDD {_dm:.2f}%・Calmar {_cal:.2f}・勝年 {_wy}",
            "baseline_cagr": None,
            "smart_cagr": _cagr,
            "cagr_boost": None,
            "mult_boost": None,
            "winning_years": _wy,
            "semi_monthly_win_rate": f"{_G.get('semi_monthly_win_rate')}%",
            "monthly_mdd": f"{_mm:.2f}%",
            "daily_mdd": f"{_dm:.2f}%",
            "calmar": _cal,
            "sharpe": _sh,
            "recent_8y_cagr": _G.get("recent_8y_cagr"),
            "rules": [
                f"① 100% 根除生存者偏誤、補齊 503/503 現任 S&P 500 成分股與跨資料源拆股量能校正 ({_G.get('universe_desc', f'True PIT {_u_total:,} 檔母池')})；台股加掛 TW_MRG_VETO 與 TW_US_PEER_VETO。",
                "② [R29-CASH0 四核正交升級] EXV_DAMP 分數正交化超額波動阻尼、GRP_CAP_2 單一族群上限 2 檔、NB20_CALIB (Top5≥2破月線×QQQ<20MA鎖60%)、ENDO_DD_13 (梯隊63D回撤≤-13%鎖60%)。",
                "③ [R28 三核 + 5大族群支柱 + 純現金 0% 防守] VF_DN主排×0.85、PF-TD月內狀態鎖、拔除L05，結合 F1d/F2c/R25_P1/R25_P2/R26_P1 與二階三雄；防守端採純現金 0%（不配置 GLD/IEF/TBF/BIL）。",
                f"④ 全時期危機逆勢表現：2008海嘯 {_y2008:+.2f}%、2018貿易戰 {_y2018:+.2f}%、2020熔斷 {_y2020:+.2f}%、2022升息熊市 {_y2022:+.2f}%，22 年勝年 {_wy}、CAGR {_cagr:.2f}%、累積 {_mult:,.1f} 倍。"
            ]
        }

        for _lp_v in live_prices.values():
            if isinstance(_lp_v, dict):
                for _tmp_k in ("_daily_rets_20", "_r20_nmt_dn_active", "_rets_by_dt", "_ret20", "_vol_surge", "_gb_vol_ratio", "_prox_52w_high", "_io_20_raw", "_vf_z60", "_vol_60d_raw", "daily_rets_20"):
                    _lp_v.pop(_tmp_k, None)

        # 補齊 BIL 即時報價與最新 USD/TWD 實盤匯率 (供雙系統跟單匯差計算使用)
        try:
            _bil_r = c.execute(
                "SELECT date, close FROM global_sovereign_daily WHERE ticker = 'BIL' AND close > 0 ORDER BY date DESC LIMIT 1"
            ).fetchone()
            if _bil_r and _bil_r[1]:
                _bil_px = round(float(_bil_r[1]), 2)
                _bil_dt = str(_bil_r[0])[:10]
                if "BIL" not in live_prices or not isinstance(live_prices.get("BIL"), dict):
                    live_prices["BIL"] = {"price": _bil_px, "price_date": _bil_dt, "name": "BIL 美國短期國庫券 ETF"}
                else:
                    live_prices["BIL"]["price"] = live_prices["BIL"].get("price") or _bil_px
                    live_prices["BIL"]["price_date"] = live_prices["BIL"].get("price_date") or _bil_dt
        except Exception:
            pass
        try:
            _fx_r = c.execute(
                "SELECT date, usdtwd FROM macro_indicators WHERE usdtwd IS NOT NULL AND usdtwd BETWEEN 25 AND 36 ORDER BY date DESC LIMIT 1"
            ).fetchone()
            if _fx_r and _fx_r[1]:
                _fx_ds = str(_fx_r[0]).strip()
                data["latest_usdtwd"] = round(float(_fx_r[1]), 3)
                data["latest_usdtwd_date"] = f"{_fx_ds[:4]}-{_fx_ds[4:6]}-{_fx_ds[6:8]}" if len(_fx_ds) == 8 else _fx_ds[:10]
        except Exception:
            pass

        data["latest_data_date"] = max_dt or "2026-10-16"
        data["latest_tw_date"] = max_tw_dt or max_dt or "2026-10-16"
        data["latest_us_date"] = max_us_dt or max_dt or "2026-10-16"
        data["live_prices"] = live_prices
        data["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        data["data_source"] = "tw_stock.db (SQLite 直連實時運算，零靜態快取)"
        data["status"] = "ok"

        # 實證勝率加強模組 (2004~2026 5,338筆 Top 1~10、4,800筆 Rank 2~10 與 7,603筆全市場集保大戶樣本大數據歸因精算)
        data["winrate_booster_summary"] = {
            "title": "🎯 全球泰坦 G9 (Rank 2~10 潛力飆股 × 外科三重護盾 × 深熊 V 轉先遣 82% × 跨市場二階精篩) 實戰勝率指引",
            "base_metrics": {
                "win_rate": 64.00,
                "avg_return": 7.68,
                "median_return": 5.25,
                "big_win_rate": 32.10,
                "severe_loss_rate": 10.60
            },
            "booster_strategies": [
                {
                    "name": "🏆 營運 ROE>=20% + 投信認養 + PE<45 黃金雙擊組",
                    "rules": "Rank 2~5 候選池 + ROE(PB/PE) >= 20% + 合理本益比 PE < 45 + 20D投信買超 > 0.3%",
                    "win_rate": 64.40,
                    "avg_return": 7.45,
                    "median_return": 5.12,
                    "advantage": "半月平均 +7.45% (勝率 64.4%)、一季平均狂飆 +21.08%，超越無條件第 1 名！"
                },
                {
                    "name": "⚡ G9 跨市場二階精篩三引擎 (IO點火 × 高FIP吸籌 × 月線洗盤回勾)",
                    "rules": "Rank 2~5 候選池 + (IO_Accel>=+4% 或 FIP_126>0.22×IO_5>+3% 或 近15日洗盤回勾20MA) 且季線乖離 < 22%~25%",
                    "win_rate": 65.20,
                    "avg_return": 7.82,
                    "median_return": 5.40,
                    "advantage": "美台雙市場通用二階催化劑 (+4%~+5%拔擢)，在完全不傷早年世代下將 23 年 CAGR 推升至 70.51%、總倍數達 181,682.7 倍！"
                },
                {
                    "name": "🐋 集保 400張/千張大戶吸籌剪刀差組 (L1-SC)",
                    "rules": "近 4 週 Δ400張以上大戶持股% - Δ20張以下散戶持股% >= +3.5% 且 Δ千張大戶 >= +1.5%",
                    "win_rate": 61.80,
                    "avg_return": 3.47,
                    "median_return": 2.85,
                    "advantage": "全市場 7,603 筆多頭樣本實證：大戶吃貨組後 20D 平均 +3.47%，較大戶倒貨散戶組 (-4.56%) 創造 +8.03% 超額剪刀差！"
                },
                {
                    "name": "🚀 深熊極底部 V 轉先遣點火 (82%) + 莊家賣權地板救援 (95%)",
                    "rules": "深熊區 (寬幅<30%) 當 QQQ>20MA 且 10D寬幅強彈>=+8% 且 Top5吸籌>+2% 點火 82%；警戒區當 P/C OI Z>0.55 且斜率>2.0 回補至 95%",
                    "win_rate": 66.70,
                    "avg_return": 8.40,
                    "median_return": 5.95,
                    "advantage": "精準捕捉 2009/03、2020/04、2023/01 世紀大底 V 轉第一波主升段，搭配警戒區莊家地板回補，締造 23/23 (100%) 歷史全勝年！"
                }
            ],
            "warning_filters": [
                {
                    "name": "🛡️ G9 外科三重護盾 C1/C2/C3 (攔截寬幅>=50%假多頭閃崩)",
                    "condition": "C1(美債20D急升>=20bps×莊家退場->72%) / C2(QQQ<60MA且落後SPY逾4%×Top5失血->65%) / C3(Top5>=4檔雙週期負吸籌且均值<=-8%->60%)",
                    "risk": "外科手術式拆解 2007/11、2010/01、2018/10、2022/01 四大歷史回撤極值，274 個月單月 MDD 嚴格鎖死於 -17.94% (零單月跌破 -18%)！"
                },
                {
                    "name": "💣 極高本益比泡沫排雷 (PE >= 50 且無投信買超)",
                    "condition": "PE >= 50 倍 且 20D 投信淨買超 <= 0% (題材透支且法人棄養)",
                    "risk": "實證半月勝率驟降至 50.8%~52.4%，G9 自動降權 -8% 剔除出核心持倉"
                },
                {
                    "name": "⚠️ 集保大戶倒貨散戶排雷 (4週大戶剪刀差 <= -2.0%)",
                    "condition": "近 4 週 400張以上大戶減碼、20張以下散戶暴增使剪刀差 <= -2.0%",
                    "risk": "全市場實證後 20D 平均報酬暴跌至 -4.56% (勝率僅 30.9%)，動態主權活水安檢門 ⑤ 100% 強制封殺"
                }
            ]
        }

        conn.close()
    except Exception as e:
        print("直連資料庫計算全球主權數據失敗:", e)

    # 附加 Rank IC 總覽快照與 G12-PIT 官方 A/B 梯隊標準持倉 (供前端即時渲染，避免 API 覆蓋靜態 JSON)
    try:
        rank_ic_file = os.path.join(os.path.dirname(__file__), "frontend", "src", "data", "global_titan_rank_ic.json")
        if os.path.exists(rank_ic_file):
            with open(rank_ic_file, "r", encoding="utf-8") as f_ic:
                ic_json = json.load(f_ic)
                data["rank_ic_summary"] = ic_json.get("overall_summary", {})
                data["rank_ic_total_periods"] = ic_json.get("total_periods", 0)
        pit_hist_file = os.path.join(os.path.dirname(__file__), "frontend", "src", "data", "g11_pit_yearly_history.json")
        if os.path.exists(pit_hist_file):
            with open(pit_hist_file, "r", encoding="utf-8") as f_pit:
                pit_json = json.load(f_pit)
                if "official_active_tranches" in pit_json:
                    tranches_obj = copy.deepcopy(pit_json["official_active_tranches"])
                    data["realized_active_tranches"] = copy.deepcopy(tranches_obj)
                    pending_map = copy.deepcopy(pit_json.get("pending_next_open_rebalances") or {})
                    if pending_map:
                        data["pending_next_open_rebalances"] = pending_map
                    sov3_leg_now = str((data.get("macro_status") or {}).get("sov3_active_leg") or "").strip()
                    for tr_key in ("tranche_a", "tranche_b"):
                        p_tr = pending_map.get(tr_key)
                        r_tr = tranches_obj.get(tr_key) or {}
                        if isinstance(p_tr, dict) and str(p_tr.get("rebal_date") or "") > str(r_tr.get("rebal_date") or ""):
                            promoted_tr = copy.deepcopy(p_tr)
                            if float(promoted_tr.get("exposure_pct") or 0.0) <= 0.0 and sov3_leg_now:
                                promoted_tr["sov3_active_leg"] = sov3_leg_now
                                dr_txt = str(promoted_tr.get("defense_reason") or "")
                                if sov3_leg_now not in dr_txt and "純現金" not in dr_txt:
                                    promoted_tr["defense_reason"] = f"{dr_txt}（{sov3_leg_now}）" if dr_txt else sov3_leg_now
                                prn_txt = str(promoted_tr.get("previous_rebal_note") or "")
                                if "GLD/IEF/TBF/BIL" in prn_txt:
                                    promoted_tr["previous_rebal_note"] = prn_txt.replace("GLD/IEF/TBF/BIL", sov3_leg_now)
                            tranches_obj[tr_key] = promoted_tr
                    tranches_obj["updated_at"] = max_us_dt or max_dt or tranches_obj.get("updated_at", "2026-11-04")
                    for tr_key in ("tranche_a", "tranche_b"):
                        tr_item = tranches_obj.get(tr_key, {})
                        nxt_d, exec_d = _compute_next_rebal_and_exec(
                            tr_item.get("rebal_date"),
                            tr_item.get("next_rebal_date"),
                            is_a=(tr_key == "tranche_a"),
                        )
                        if nxt_d:
                            tr_item["next_rebal_date"] = nxt_d
                        if exec_d:
                            tr_item["expected_exec_date"] = exec_d
                        for p_item in tr_item.get("picks", []):
                            tk_p = p_item.get("ticker", "")
                            st_p = live_prices.get(tk_p) or (live_prices.get(tk_p.split(".")[0]) if "." in tk_p else None)
                            if st_p and st_p.get("price"):
                                cur_p = round(float(st_p["price"]), 2)
                                p_item["current_price"] = cur_p
                                p_item["price_date"] = st_p.get("price_date") or max_us_dt or max_dt
                                ent_p = float(p_item.get("entry_price") or cur_p)
                                if ent_p > 0:
                                    p_item["period_ret_pct"] = round(((cur_p / ent_p) - 1.0) * 100.0, 2)
                    data["official_active_tranches"] = tranches_obj
                if "recent_2026_rebalances" in pit_json:
                    rebal_list = pit_json["recent_2026_rebalances"]
                    for rb in rebal_list:
                        if "持有中" in str(rb.get("exit_date", "")):
                            w_ret = 0.0
                            for p_rb in rb.get("picks", []):
                                if p_rb.get("is_active", True):
                                    tk_r = p_rb.get("ticker", "")
                                    st_r = live_prices.get(tk_r) or (live_prices.get(tk_r.split(".")[0]) if "." in tk_r else None)
                                    if st_r and st_r.get("price"):
                                        cur_pr = round(float(st_r["price"]), 2)
                                        p_rb["exit_price"] = cur_pr
                                        ent_pr = float(p_rb.get("entry_price") or cur_pr)
                                        if ent_pr > 0:
                                            r_val = round(((cur_pr / ent_pr) - 1.0) * 100.0, 2)
                                            p_rb["ret_pct"] = r_val
                                            p_rb["period_ret"] = r_val
                                w_val = float(p_rb.get("weight_pct") or p_rb.get("weight") or 0.0)
                                p_ret_val = float(p_rb.get("ret_pct") if p_rb.get("ret_pct") is not None else (p_rb.get("period_ret") or 0.0))
                                w_ret += (w_val / 100.0) * p_ret_val
                            rb["tranche_period_ret_pct"] = round(w_ret, 2)
                    data["recent_2026_rebalances"] = rebal_list
    except Exception as e:
        pass

    # 精簡 live_prices 欄位以大幅壓縮靜態 JSON 與 Supabase 快取體積 (保留前端全部使用欄位)
    if isinstance(data.get("live_prices"), dict):
        data["live_prices"] = _compact_live_prices_map(data["live_prices"])

    try:
        if os.path.exists(os.path.dirname(TEMPLATE_PATH)):
            _tmp_tpl = TEMPLATE_PATH + ".tmp"
            with open(_tmp_tpl, "w", encoding="utf-8") as f_out:
                json.dump(data, f_out, ensure_ascii=False, separators=(",", ":"))
            os.replace(_tmp_tpl, TEMPLATE_PATH)
    except Exception as e_save:
        print("同步寫入 defaultGlobalSovereignData.json 警告:", e_save)

    # 更新記憶體與磁碟資料庫指紋快取 (跨 importlib.reload 保留)
    try:
        _fp_save = _compute_gs_db_fingerprint()
        if _fp_save is not None:
            _cache_entry = {"fp": _fp_save, "data": copy.deepcopy(data)}
            sys._gs_service_fast_cache = _cache_entry
            os.makedirs(os.path.dirname(_GS_FAST_CACHE_PATH), exist_ok=True)
            _tmp_pkl = _GS_FAST_CACHE_PATH + ".tmp"
            with open(_tmp_pkl, "wb") as _fp_w:
                pickle.dump(_cache_entry, _fp_w, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(_tmp_pkl, _GS_FAST_CACHE_PATH)
    except Exception as _e_fc_save:
        print("寫入 gs_service_fast_cache 警告:", _e_fc_save)

    return data

def get_global_titan_rank_ic_analysis(start_date: str = None, end_date: str = None, factor: str = "composite"):
    """
    動態 Rank IC 因子檢驗計算器：
    支援依任意時間範圍 (start_date ~ end_date) 與特定因子 (composite, raw_mom, res_mom, fip, convexity, prox_52w)
    動態重算 Mean Rank IC, ICIR, 勝率, t-stat, p-value 及累計 IC 走勢
    """
    from scipy.stats import t as student_t
    rank_ic_file = os.path.join(os.path.dirname(__file__), "frontend", "src", "data", "global_titan_rank_ic.json")
    if not os.path.exists(rank_ic_file):
        import generate_global_titan_rank_ic
        generate_global_titan_rank_ic.compute_all_rank_ic()

    with open(rank_ic_file, "r", encoding="utf-8") as f:
        full_data = json.load(f)

    series = full_data.get("monthly_series", [])
    if not series:
        return {"status": "error", "message": "無 Rank IC 數據"}

    # 日期範圍過濾
    filtered_series = []
    for row in series:
        dt = row.get("date", "")
        if start_date and dt < start_date:
            continue
        if end_date and dt > end_date:
            continue
        filtered_series.append(row)

    if not filtered_series:
        filtered_series = series

    valid_factors = [
        'composite', 'blend_mom',
        'raw_mom', 'mom_12m', 'mom_6m', 'mom_3m', 'mom_1m', 'mom_2w',
        'res_mom', 'fip', 'convexity', 'er_60', 'prox_52w',
        'bias_ma60', 'zscore_20d'
    ]
    if factor not in valid_factors:
        factor = 'composite'

    # 動態計算該時段與該因子的統計指標
    ic_vals = [float(r.get(factor, 0.0)) for r in filtered_series]
    n = len(ic_vals)
    mean_ic = float(np.mean(ic_vals)) if n > 0 else 0.0
    std_ic = float(np.std(ic_vals)) + 1e-9 if n > 0 else 1.0
    icir = float(mean_ic / std_ic * np.sqrt(24)) if n > 0 else 0.0
    win_rate = float((np.array(ic_vals) > 0).mean() * 100.0) if n > 0 else 0.0
    t_stat = float(mean_ic / (std_ic / np.sqrt(n))) if n > 1 else 0.0
    pval = float(2 * (1 - student_t.cdf(abs(t_stat), df=max(1, n - 1)))) if n > 1 else 1.0

    rating = "🔥 頂級強效 (Excellent Alpha)" if (mean_ic >= 0.07 and icir >= 0.8) else (
        "✅ 穩健有效 (Robust Alpha)" if (mean_ic >= 0.04 and icir >= 0.4) else (
            "⚠️ 具備正向預測力 (Predictive Alpha)" if mean_ic > 0 else "❌ 失效或反轉 (Ineffective)"
        )
    )

    # 重建累計 IC 曲線
    cum_ic = 0.0
    chart_series = []
    for r in filtered_series:
        v = float(r.get(factor, 0.0))
        cum_ic += v
        chart_series.append({
            'date': r.get('date'),
            'year_month': r.get('year_month'),
            'ic': round(v, 4),
            'cum_ic': round(cum_ic, 4),
            'sample_count': r.get('sample_count', 0)
        })

    return {
        'status': 'ok',
        'factor': factor,
        'factor_name': full_data.get('factor_definitions', {}).get(factor, factor),
        'start_date': filtered_series[0]['date'] if filtered_series else start_date,
        'end_date': filtered_series[-1]['date'] if filtered_series else end_date,
        'period_count': n,
        'metrics': {
            'mean_ic': round(mean_ic, 4),
            'ic_std': round(std_ic, 4),
            'icir': round(icir, 3),
            'win_rate': round(win_rate, 1),
            't_stat': round(t_stat, 2),
            'p_value': round(pval, 5),
            'rating': rating
        },
        'factor_definitions': full_data.get('factor_definitions', {}),
        'chart_series': chart_series
    }

if __name__ == "__main__":
    res = get_global_sovereign_dashboard_data()
    print("Strategy:", res.get("strategy_name"))
    print("Latest Date:", res.get("latest_data_date"))
    print("Data Source:", res.get("data_source"))
    for p in res.get("current_picks", [])[:3]:
        print(f"  {p['rank']}. {p['ticker']} ({p['name']}): price={p['price']}, ma60={p['ma60']}")
