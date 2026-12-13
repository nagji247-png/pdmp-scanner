#!/usr/bin/env python3
"""Build TRINETRA's free-data company universe snapshot.
The official NSE equity list and daily PR MCAP report are primary sources.
Yahoo Finance is a secondary fallback for missing market cap and other fundamentals.
"""
import csv, io, json, os, datetime as dt, zipfile
from urllib.parse import urlparse
import requests
import yfinance as yf
from stock_universe_filter import load_nse_activity_archive, build_stock_universe_filter, write_eligible_universe

OUT = os.environ.get("TRINETRA_OUT", "trinetra-data.json")
NSE_URLS = [
    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
]
HEADERS = {"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36","Accept":"text/csv,*/*","Referer":"https://www.nseindia.com/"}
SECTOR_MAP = {
"RELIANCE":"Energy & Power","NTPC":"Energy & Power","POWERGRID":"Energy & Power","COALINDIA":"Energy & Power","ONGC":"Energy & Power","TATAPOWER":"Energy & Power","ADANIGREEN":"Energy & Power","JSWENERGY":"Energy & Power",
"BEL":"Industrials & Defence","HAL":"Industrials & Defence","BHEL":"Industrials & Defence","LT":"Industrials & Defence","MAZDOCK":"Industrials & Defence","BDL":"Industrials & Defence","CUMMINSIND":"Industrials & Defence",
"SUNPHARMA":"Pharma & Healthcare","CIPLA":"Pharma & Healthcare","DRREDDY":"Pharma & Healthcare","APOLLOHOSP":"Pharma & Healthcare","DIVISLAB":"Pharma & Healthcare","LUPIN":"Pharma & Healthcare","ZYDUSLIFE":"Pharma & Healthcare",
"TCS":"Tech & Telecom","INFY":"Tech & Telecom","WIPRO":"Tech & Telecom","HCLTECH":"Tech & Telecom","TECHM":"Tech & Telecom","BHARTIARTL":"Tech & Telecom","INDUSTOWER":"Tech & Telecom",
"ADANIPORTS":"Services & Logistics","CONCOR":"Services & Logistics","DELHIVERY":"Services & Logistics","BLUEDART":"Services & Logistics","INDIGO":"Services & Logistics",
"TATAMOTORS":"Autos","M&M":"Autos","MARUTI":"Autos","EICHERMOT":"Autos","HEROMOTOCO":"Autos","BAJAJ-AUTO":"Autos","TVSMOTOR":"Autos","ASHOKLEY":"Autos",
"HINDALCO":"Materials","TATASTEEL":"Materials","JSWSTEEL":"Materials","ULTRACEMCO":"Materials","GRASIM":"Materials","AMBUJACEM":"Materials","VEDL":"Materials",
"ITC":"Consumer","HINDUNILVR":"Consumer","TITAN":"Consumer","ASIANPAINT":"Consumer","NESTLEIND":"Consumer","TRENT":"Consumer","VBL":"Consumer","DMART":"Consumer",
"HDFCBANK":"Banks & Property","ICICIBANK":"Banks & Property","SBIN":"Banks & Property","KOTAKBANK":"Banks & Property","AXISBANK":"Banks & Property","BAJFINANCE":"Banks & Property","DLF":"Banks & Property","LICI":"Banks & Property"
}
def num(v):
    try:
        x=float(v)
        return x if x == x and abs(x) != float("inf") else None
    except (TypeError, ValueError): return None

def get_universe():
    last=None
    for url in NSE_URLS:
        try:
            r=requests.get(url,headers=HEADERS,timeout=25)
            r.raise_for_status()
            rows=list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
            if rows and "SYMBOL" in rows[0] and "NAME OF COMPANY" in rows[0]:
                out=[]
                for row in rows:
                    sym=(row.get("SYMBOL") or "").strip()
                    if not sym: continue
                    out.append({"symbol":sym,"name":(row.get("NAME OF COMPANY") or "").strip() or None,
                                "isin":(row.get("ISIN NUMBER") or "").strip() or None,
                                "sector":SECTOR_MAP.get(sym)})
                if len(out) >= 100:
                    return out
                last="NSE CSV returned too few valid equity rows"
            else:
                last="NSE CSV headers were not recognized"
        except Exception as e: last=str(e)
    raise RuntimeError("NSE official equity list unavailable: "+str(last))

def get_nse_market_caps(today=None, lookback_days=14):
    """Read NSE's official daily PR-bundle MCAP report as the primary source."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    session = requests.Session()
    session.headers.update(HEADERS)
    last_error = None
    for offset in range(lookback_days):
        day = today - dt.timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        ddmmyy = day.strftime("%d%m%y")
        ddmmyyyy = day.strftime("%d%m%Y")
        mon = day.strftime("%b").upper()
        urls = [
            f"https://nsearchives.nseindia.com/archives/equities/bhavcopy/pr/PR{ddmmyy}.zip",
            f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{day.year}/{mon}/PR{ddmmyy}.zip",
            f"https://archives.nseindia.com/archives/equities/bhavcopy/pr/PR{ddmmyy}.zip",
            f"https://archives.nseindia.com/content/historical/EQUITIES/{day.year}/{mon}/PR{ddmmyy}.zip",
        ]
        for url in urls:
            try:
                response = session.get(url, timeout=30)
                response.raise_for_status()
                if not response.content.startswith(b"PK"):
                    last_error = (
                        f"{url}: response is not ZIP "
                        f"(HTTP {getattr(response, 'status_code', 'unknown')}, "
                        f"Content-Type {getattr(response, 'headers', {}).get('Content-Type', 'unknown')})"
                    )
                    continue
                with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                    member = next((name for name in archive.namelist()
                                   if name.rsplit("/", 1)[-1].lower() == f"mcap{ddmmyyyy}.csv".lower()), None)
                    if not member:
                        last_error = f"{url}: ZIP is valid but expected MCAP member mcap{ddmmyyyy}.csv is absent; members={archive.namelist()[:12]}"
                        continue
                    raw = archive.read(member).decode("utf-8-sig", errors="replace")
                caps = {}
                permitted_symbols = set()
                for row in csv.DictReader(io.StringIO(raw)):
                    normalized = {
                        "".join(ch.lower() for ch in str(key or "") if ch.isalnum()): value
                        for key, value in row.items()
                    }
                    symbol = str(normalized.get("symbol") or "").strip().upper()
                    # NSE MCAP includes valid listed securities in multiple series
                    # (not only EQ). Require explicit Series and Listed category so
                    # report footer rows such as TOTAL are never treated as securities.
                    series = str(normalized.get("series") or "").strip().upper()
                    category = str(normalized.get("category") or "").strip().upper()
                    raw_cap = normalized.get("marketcaprs") or normalized.get("marketcapitalisationrs") or normalized.get("marketcapitalizationrs")
                    cap = num(raw_cap)
                    if not symbol or not series or cap is None or cap <= 0:
                        continue
                    if category in ("LISTED", "L"):
                        caps[symbol] = cap
                    elif category in ("PERMITTED", "P"):
                        permitted_symbols.add(symbol)
                if caps:
                    print(f"NSE official MCAP report downloaded: date={day.isoformat()} url={url} member={member} listed_symbols={len(caps)} permitted_symbols={len(permitted_symbols)}", flush=True)
                    return {"market_caps": caps, "permitted_symbols": sorted(permitted_symbols), "as_of": day.isoformat(), "source": "NSE official PR MCAP report"}
                last_error = f"{url}: MCAP CSV parsed but no valid LISTED market-cap rows were found"
            except Exception as exc:
                last_error = str(exc)[:240]
    print("NSE official MCAP report unavailable:", last_error or "no recent report found", flush=True)
    return {"market_caps": {}, "permitted_symbols": [], "as_of": None, "source": None}


def fundamentals(symbol):
    result={"price":None,"market_cap":None,"pe":None,"eps":None,"roe":None,
            "week52_low":None,"week52_high":None,"rsi14":None,"revenue_growth":None,
            "profit_growth":None,"debt_to_equity":None,"dividend_yield":None,
            "operating_margin":None,"profit_margin":None,
            "held_pct_insiders":None,"held_pct_institutions":None,
            "sector":None,"industry":None,
            # Promoter/FII/DII are not inferred from Yahoo insider/institutional fields.
            "promoter_pct":None,"fii_pct":None,"dii_pct":None,
            "currency":None,"source":"Yahoo Finance (best-effort)","as_of":None}
    try:
        t=yf.Ticker(symbol+".NS")
        info=t.get_info()
        result.update({
          "price":num(info.get("currentPrice") or info.get("regularMarketPrice")),
          "market_cap":num(info.get("marketCap")),
          "pe":num(info.get("trailingPE")),
          "eps":num(info.get("trailingEps")),
          "roe":num(info.get("returnOnEquity")),
          "week52_low":num(info.get("fiftyTwoWeekLow")),
          "week52_high":num(info.get("fiftyTwoWeekHigh")),
          "revenue_growth":num(info.get("revenueGrowth")),
          "profit_growth":num(info.get("earningsGrowth")),
          "debt_to_equity":num(info.get("debtToEquity")),
          # yfinance 1.8.x supplies dividendYield in percentage points (e.g. 7.42 = 7.42%).
          "dividend_yield":num(info.get("dividendYield")),
          "sector":info.get("sector") or None,
          "industry":info.get("industry") or None,
          "operating_margin":num(info.get("operatingMargins")),
          "profit_margin":num(info.get("profitMargins")),
          "held_pct_insiders":(num(info.get("heldPercentInsiders"))*100 if num(info.get("heldPercentInsiders")) is not None else None),
          "held_pct_institutions":(num(info.get("heldPercentInstitutions"))*100 if num(info.get("heldPercentInstitutions")) is not None else None),
          "currency":info.get("currency"),
          "as_of":None
        })
        # Do not label the retrieval time as the exchange quote time.
        quote_time=info.get("regularMarketTime")
        if quote_time:
            try:
                result["as_of"]=dt.datetime.fromtimestamp(float(quote_time),dt.timezone.utc).isoformat(timespec="seconds")
            except (TypeError,ValueError,OverflowError):
                result["as_of"]=None
        try:
            hist=t.history(period="3mo", interval="1d", auto_adjust=False)
            close=hist["Close"].dropna()
            delta=close.diff()
            gains=delta.clip(lower=0).rolling(14).mean()
            losses=(-delta.clip(upper=0)).rolling(14).mean()
            if len(close)>=15:
                avg_gain=float(gains.iloc[-1]); avg_loss=float(losses.iloc[-1])
                result["rsi14"]=100.0 if avg_loss==0 and avg_gain>0 else (50.0 if avg_loss==0 and avg_gain==0 else (100-(100/(1+avg_gain/avg_loss)) if avg_loss>0 else None))
        except Exception:
            result["rsi14"]=None
    except Exception:
        result["error"]="Fundamental data unavailable from free source"
    return result

def main():
    companies=get_universe()
    previous={}
    try:
        with open(OUT,"r",encoding="utf-8") as f:
            previous=json.load(f)
    except (OSError,ValueError,TypeError):
        previous={}
    old_by_symbol={
        str(c.get("symbol","")).upper():c
        for c in previous.get("companies",[])
        if isinstance(c,dict) and c.get("symbol")
    }
    # Preserve last-known values and refresh a rotating batch each weekday.
    for c in companies:
        old=old_by_symbol.get(c["symbol"].upper(),{})
        c["fundamentals"]=old.get("fundamentals")
        if old.get("fundamentals_updated_at"):
            c["fundamentals_updated_at"]=old["fundamentals_updated_at"]
        if old.get("sector_source"):
            c["sector_source"]=old["sector_source"]
        if old.get("industry"):
            c["industry"]=old["industry"]
        if c.get("sector") and not c.get("sector_source"):
            c["sector_source"]="NSE curated mapping"

    # NSE's daily MCAP report is authoritative and updates every covered symbol,
    # independently of the rotating Yahoo fundamentals batch.
    nse_mcap = get_nse_market_caps()
    nse_caps = nse_mcap["market_caps"]
    for c in companies:
        f = c.get("fundamentals")
        if not isinstance(f, dict):
            f = {}
            c["fundamentals"] = f
        cap = nse_caps.get(c["symbol"].upper())
        if cap is not None:
            f["market_cap"] = cap
            f["market_cap_source"] = "NSE official PR MCAP report"
            f["market_cap_as_of"] = nse_mcap["as_of"]

    # One-time correction: older builds multiplied Yahoo dividendYield by 100.
    # Stored values are percentage points already; convert old records once.
    if previous.get("dividend_yield_scale_version") != 2:
        for c in companies:
            f=c.get("fundamentals")
            if isinstance(f,dict):
                old_yield=num(f.get("dividend_yield"))
                if old_yield is not None:
                    f["dividend_yield"]=round(old_yield/100,4)
        previous["dividend_yield_scale_version"]=2
    batch_size=40
    progress=previous.get("fundamentals_progress") or {}
    last_symbol=str(progress.get("last_symbol") or "").upper()
    start_index=0
    if last_symbol:
        for i,c in enumerate(companies):
            if c["symbol"].upper()==last_symbol:
                start_index=(i+1)%len(companies)
                break
    batch=[companies[(start_index+i)%len(companies)]
           for i in range(min(batch_size,len(companies)))]
    attempt_time=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for index,c in enumerate(batch,1):
        print(f"Fundamentals batch {index}/{len(batch)}: {c['symbol']}",flush=True)
        fresh=fundamentals(c["symbol"])
        old_f = c.get("fundamentals") if isinstance(c.get("fundamentals"), dict) else {}
        merged = dict(old_f)
        # Keep last-known non-null values when a secondary provider omits fields.
        for key, value in fresh.items():
            if value is not None:
                merged[key] = value
        # NSE MCAP always wins; Yahoo is a fallback only when NSE has no row.
        nse_cap = nse_caps.get(c["symbol"].upper())
        if nse_cap is not None:
            merged["market_cap"] = nse_cap
            merged["market_cap_source"] = "NSE official PR MCAP report"
            merged["market_cap_as_of"] = nse_mcap["as_of"]
        elif fresh.get("market_cap") is not None and not str(merged.get("market_cap_source") or "").startswith("NSE"):
            merged["market_cap_source"] = "Yahoo Finance (fallback only)"
            merged["market_cap_as_of"] = fresh.get("as_of")
        elif merged.get("market_cap") is not None and not merged.get("market_cap_source"):
            merged["market_cap_source"] = "Yahoo Finance (legacy fallback; source date unknown)"
        c["fundamentals"] = merged
        if not c.get("sector") and fresh.get("sector"):
            c["sector"]=fresh["sector"]
            c["sector_source"]="Yahoo Finance company profile"
        elif c.get("sector") and not c.get("sector_source"):
            c["sector_source"]="NSE curated mapping"
        if not c.get("industry") and fresh.get("industry"):
            c["industry"]=fresh["industry"]
        c["fundamentals_updated_at"]=attempt_time
    last_done=batch[-1]["symbol"] if batch else last_symbol
    previous_total=int(progress.get("total_attempts",0) or 0)
    total_attempts=previous_total+len(batch)
    generated_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    activity_archive=load_nse_activity_archive(os.environ.get("NSE_CM_ACTIVITY_ARCHIVE", "nse_cm_bhavcopy_archive.json"))
    stock_filter=build_stock_universe_filter(
        companies, activity_archive, market_cap_as_of=nse_mcap["as_of"],
        market_cap_permitted_symbols=nse_mcap.get("permitted_symbols", []),
    )
    data={"generated_at":generated_at,
          "dividend_yield_scale_version":2,
          "source":"NSE official listed equity CSV and daily PR MCAP report; Yahoo Finance fallback for missing market cap and secondary fundamentals",
          "market_cap_source":"NSE official PR MCAP report (primary); Yahoo Finance fallback only when NSE row is missing",
          "market_cap_as_of":nse_mcap["as_of"],
          "companies_count":len(companies),"companies":companies,
          "eligible_companies_count":len(stock_filter["eligible_symbols"]),
          "eligible_symbols":stock_filter["eligible_symbols"],
          "permitted_symbols":stock_filter.get("permitted_symbols", []),
          "permitted_companies":[c for c in companies if c.get("symbol","").strip().upper() in set(stock_filter.get("permitted_symbols", []))],
          "stock_filter":stock_filter["summary"],
          "fundamentals_progress":{
              "batch_size":batch_size,"last_symbol":last_done,
              "total_attempts":total_attempts,
              "estimated_batches":(len(companies)+batch_size-1)//batch_size,
              "coverage_note":"40 symbols are refreshed per scheduled run. Sector/industry are filled from Yahoo company profiles when a symbol is refreshed; remaining values are preserved from the last successful fetch. Unavailable fields remain null."
          },
          "disclaimer":"Sector comes from the NSE curated map or Yahoo Finance company profile; unclassified companies remain unclassified until a profile is fetched. Yahoo insider/institutional ownership is not promoter/FII/DII shareholding. Missing fundamentals/holdings are null, not zero. Business relationships are not inferred from sector."}
    with open(OUT,"w",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False,separators=(",",":"))
    eligible_out=os.environ.get("TRINETRA_ELIGIBLE_OUT","trinetra-eligible-data.json")
    eligible_payload=write_eligible_universe(eligible_out, companies, stock_filter, generated_at)
    print("Wrote",OUT,"with",len(companies),"source NSE equity records; wrote",
          eligible_out,"with",eligible_payload["companies_count"],
          "eligible records; refreshed",len(batch),"fundamentals records; cumulative attempts",
          total_attempts,flush=True)
    print("TRINETRA_STOCK_FILTER="+json.dumps(stock_filter["summary"],ensure_ascii=False,sort_keys=True),flush=True)
if __name__=="__main__": main()
