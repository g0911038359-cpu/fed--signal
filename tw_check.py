"""台股驗證頁。要先執行 fed_signal.py（會用到 history.csv），產生 tw.html"""
import pandas as pd
import yfinance as yf

h = pd.read_csv("history.csv", index_col=0, parse_dates=True, encoding="utf-8-sig")

def fred(code):
    d = pd.read_csv(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}",
                    na_values=".")
    return pd.Series(d.iloc[:, 1].values, index=pd.to_datetime(d.iloc[:, 0])).dropna()

def month(s):
    return s.dropna().resample("ME").last()

def yahoo(code):
    s = yf.download(code, start=str(h.index[0].date()), progress=False,
                    auto_adjust=True)["Close"].squeeze()
    return month(s)

twd = month(fred("DEXTAUS"))                     # 1 美元兌台幣
df = pd.DataFrame({"加權指數": yahoo("^TWII"), "台積電": yahoo("2330.TW"),
                   "黃金(台幣/台錢)": yahoo("GC=F") * twd / 31.1035 * 3.75,
                   "美元兌台幣": twd}).reindex(h.index)
assets = list(df.columns[:3])
ret = df.pct_change(fill_method=None) * 100

fx = ret["美元兌台幣"]
big_bull = (h.bs_txt == "擴表") & (h.rate_txt == "降息")
big_bear = (h.bs_txt == "縮表") & (h.rate_txt == "升息")

def table(title, conds, nxt):
    r = ret[assets].shift(-1) if nxt else ret[assets]
    out = f"<h2>{title}</h2><table><tr><th>情況</th>" + "".join(f"<th>{a}</th>" for a in assets) + "</tr>"
    for name, c in conds.items():
        out += f"<tr><th>{name}</th>"
        for a in assets:
            v = r.loc[c, a].dropna()
            out += "<td>-</td>" if v.empty else f"<td>上漲機率 {(v>0).mean():.0%}<br>平均 {v.mean():+.1f}%<br>{len(v)} 個月</td>"
        out += "</tr>"
    return out + "</table>"

fx_c = {"台幣升值超過0.5%": fx < -0.5, "台幣貶值超過0.5%": fx > 0.5,
        "全部月份(比較基準)": fx.notna()}
fed_c = {"擴表+降息": big_bull, "縮表+升息": big_bear,
         "其他": ~(big_bull | big_bear), "全部月份(比較基準)": h.spx.notna()}
tables = (table("台幣升貶：同一個月的表現", fx_c, False)
          + table("台幣升貶：下一個月的表現（能不能當訊號）", fx_c, True)
          + table("聯準會組合：下一個月的表現", fed_c, True))

x = [d.strftime("%Y-%m-01") for d in h.index]
traces = [{"x": x, "y": [None if pd.isna(v) else round(float(v), 2) for v in df[c]],
           "name": c, "yaxis": "y" if i == 0 else f"y{i+1}"} for i, c in enumerate(df.columns)]
shapes = [{"type": "rect", "xref": "x", "yref": "paper", "y0": 0, "y1": 1, "line": {"width": 0},
           "x0": d.strftime("%Y-%m-01"), "x1": (d + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
           "fillcolor": "green" if big_bull[d] else "red", "opacity": 0.12}
          for d in h.index if big_bull[d] or big_bear[d]]
layout = {"shapes": shapes, "hovermode": "x unified", "margin": {"l": 50, "r": 10, "t": 10},
          "legend": {"orientation": "h"}}
for i, d in enumerate([[.76, 1], [.51, .74], [.26, .49], [0, .24]]):
    layout["yaxis" if i == 0 else f"yaxis{i+1}"] = {"domain": d}

import json
last = h.index[-1]
combo = "擴表+降息" if big_bull[last] else "縮表+升息" if big_bear[last] else "其他"
move = "無資料" if pd.isna(fx[last]) else f"{'升值' if fx[last] < 0 else '貶值'} {abs(fx[last]):.1f}%"
page = f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>台股訊號驗證</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>body{{font-family:sans-serif;max-width:1000px;margin:auto;padding:12px}}
table{{width:100%;border-collapse:collapse;font-size:.85rem}}td,th{{border:1px solid #ddd;padding:6px}}</style></head><body>
<h1>台股訊號驗證</h1><p><b>{last:%Y-%m}：聯準會 {combo}，台幣{move}</b></p>
<p>綠底＝擴表+降息，紅底＝縮表+升息。美元兌台幣往上＝台幣貶值。</p>
<div id="c" style="height:760px"></div>{tables}
<p>過去統計不代表未來，非投資建議。</p>
<script>Plotly.newPlot("c",{json.dumps(traces, ensure_ascii=False)},{json.dumps(layout)},{{responsive:true}})</script>
</body></html>"""
open("tw.html", "w", encoding="utf-8").write(page)
print("完成：tw.html")
