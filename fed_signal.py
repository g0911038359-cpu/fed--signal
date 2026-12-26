"""聯準會訊號儀表板：抓資料 → 算訊號 → 產生 index.html
安裝：pip install pandas yfinance    執行：python fed_signal.py"""
import json
import pandas as pd
import yfinance as yf

# ===== 可自行調整的參數 =====
BS_MONTHS, BS_PCT = 3, 1.0   # 資產 3 個月增減超過 1% 視為擴表/縮表
RATE_MONTHS = 6              # 與 6 個月前利率比較
MA_MONTHS = 10               # 趨勢濾網：10 個月均線
POSITION = {"買進": 1, "持有": 1, "觀望": 0, "減碼": 0.5, "放空": -1}

def fred(code):
    d = pd.read_csv(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}",
                    na_values=".")
    return pd.Series(d.iloc[:, 1].values, index=pd.to_datetime(d.iloc[:, 0])).dropna()

start = pd.Timestamp.today().normalize() - pd.DateOffset(years=31)
spx = yf.download("^GSPC", start=start, progress=False, auto_adjust=False)["Close"].squeeze()
rate = pd.concat([fred("DFEDTAR"), fred("DFEDTARU")]).sort_index()  # 2008/12 後取上限
bs = fred("WALCL") / 1e6  # 兆美元，2002/12 起

df = pd.DataFrame({k: v.resample("ME").last() for k, v in
                   {"spx": spx, "rate": rate, "bs": bs}.items()})
df = df[df.index >= start]
# 只用已結束的月份
df = df[df.index < pd.Timestamp.today().normalize()].dropna(subset=["spx", "rate"])

df["bs_chg"] = df.bs.pct_change(BS_MONTHS, fill_method=None) * 100
df["rate_chg"] = df.rate.diff(RATE_MONTHS)
df["ma"] = df.spx.rolling(MA_MONTHS).mean()

def judge(r):
    if pd.isna(r.ma) or pd.isna(r.rate_chg):
        return pd.Series(["", "", "觀望"])
    b = 0 if pd.isna(r.bs_chg) else (r.bs_chg > BS_PCT) * 1 - (r.bs_chg < -BS_PCT) * 1
    i = (r.rate_chg < 0) * 1 - (r.rate_chg > 0) * 1   # 降息 +1、升息 -1
    bs_txt = "無資料" if pd.isna(r.bs_chg) else {1: "擴表", 0: "持平", -1: "縮表"}[b]
    rate_txt = {1: "降息", 0: "不變", -1: "升息"}[i]
    score, up = b + i, r.spx > r.ma
    if score > 0:   sig = "買進" if up else "觀望"
    elif score < 0: sig = "減碼" if up else "放空"
    else:           sig = "持有" if up else "觀望"
    return pd.Series([bs_txt, rate_txt, sig])

df[["bs_txt", "rate_txt", "signal"]] = df.apply(judge, axis=1)

# 回測：本月底訊號，下個月才執行（避免偷看未來）
ret = df.spx.pct_change().fillna(0)
strat = ret * df.signal.map(POSITION).shift(1).fillna(0)

def stats(r):
    eq = (1 + r).cumprod()
    return {"cagr": (eq.iloc[-1] ** (12 / len(r)) - 1) * 100,
            "mdd": (eq / eq.cummax() - 1).min() * 100}

rows = [{"d": d.strftime("%Y-%m"), "spx": round(r.spx, 1), "rate": r.rate,
         "bs": None if pd.isna(r.bs) else round(r.bs, 3),
         "b": r.bs_txt, "i": r.rate_txt, "s": r.signal} for d, r in df.iterrows()]
data = {"rows": rows, "st": stats(strat), "bh": stats(ret)}

HTML = """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>聯準會訊號儀表板</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
body{font-family:"PingFang TC","Microsoft JhengHei",sans-serif;margin:0 auto;max-width:1000px;padding:16px;background:#fff;color:#182430}
h1{font-size:1.3rem}#now{font-size:2rem;font-weight:700}
table{width:100%;border-collapse:collapse;font-size:.85rem;font-variant-numeric:tabular-nums}
td,th{padding:7px 3px;border-bottom:1px solid #ddd;text-align:right}
select{font-size:1rem;padding:6px;margin:8px 8px 8px 0}
.買進{color:#087a4b;font-weight:700}.放空{color:#c22f2f;font-weight:700}.減碼{color:#b56a00}
</style></head><body>
<h1>聯準會訊號儀表板</h1><div id="now"></div><p id="bt"></p>
<div id="c" style="height:520px"></div>
<select id="y"></select><select id="m"><option value="m">每月</option><option value="y">每年</option></select>
<table id="t"></table>
<p>僅供研究參考，非投資建議。回測未含股息、手續費、稅、融券成本。</p>
<script>
const D=__DATA__,R=D.rows,L=R[R.length-1],x=R.map(r=>r.d+"-01");
now.innerHTML=`${L.d} 訊號：<span class="${L.s}">${L.s}</span>`;
bt.textContent=`回測年化／最大回撤：策略 ${D.st.cagr.toFixed(1)}%／${D.st.mdd.toFixed(1)}%，買進持有 ${D.bh.cagr.toFixed(1)}%／${D.bh.mdd.toFixed(1)}%`;
const mark=(s,c,sym)=>{const a=R.filter((r,i)=>r.s==s&&(!i||R[i-1].s!=s));
return{x:a.map(r=>r.d+"-01"),y:a.map(r=>r.spx),name:s+"點",mode:"markers",marker:{color:c,symbol:sym,size:10}}};
Plotly.newPlot("c",[
{x,y:R.map(r=>r.spx),name:"S&P 500",line:{color:"#e4553f"}},
mark("買進","#087a4b","triangle-up"),mark("放空","#111","triangle-down"),
{x,y:R.map(r=>r.bs),name:"總資產(兆美元)",yaxis:"y2",line:{color:"#2d9fd0"}},
{x,y:R.map(r=>r.rate),name:"目標利率%",yaxis:"y3",line:{color:"#e5a924",shape:"hv"}}],
{margin:{l:45,r:10,t:40,b:30},legend:{orientation:"h",y:-.08},hovermode:"x unified",dragmode:"pan",
xaxis:{rangeselector:{buttons:[1,5,10].map(n=>({count:n,step:"year",label:n+"年"})).concat({step:"all",label:"全部"})}},
yaxis:{domain:[.5,1]},yaxis2:{domain:[.25,.45]},yaxis3:{domain:[0,.2]}},{responsive:true,displayModeBar:false});
y.innerHTML='<option value="">全部年份</option>'+[...new Set(R.map(r=>r.d.slice(0,4)))].reverse().map(v=>`<option>${v}</option>`).join("");
function draw(){
let a=R;
if(m.value=="y")a=Object.values(Object.fromEntries(R.map(r=>[r.d.slice(0,4),r])));
a=a.filter(r=>r.d.startsWith(y.value)).slice().reverse();
t.innerHTML="<tr><th>時間</th><th>S&P</th><th>利率</th><th>資產</th><th>利率動向</th><th>資產表</th><th>訊號</th></tr>"+
a.map(r=>`<tr><td>${r.d}</td><td>${r.spx.toFixed(0)}</td><td>${r.rate}</td><td>${r.bs??"-"}</td><td>${r.i}</td><td>${r.b}</td><td class="${r.s}">${r.s}</td></tr>`).join("")}
y.onchange=m.onchange=draw;draw();
</script></body></html>"""

with open("index.html", "w", encoding="utf-8") as f:
    f.write(HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False)))
df.to_csv("history.csv", encoding="utf-8-sig")
print("完成：index.html、history.csv；最新訊號", rows[-1]["d"], rows[-1]["s"])
