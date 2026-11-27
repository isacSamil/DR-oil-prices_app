import csv,io,json,urllib.request
from datetime import datetime,timezone
from pathlib import Path
url="https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILWTICO&cosd=2026-01-01"
with urllib.request.urlopen(url,timeout=30) as r: rows=csv.DictReader(io.StringIO(r.read().decode()))
data=[]
for row in rows:
 d=row.get("observation_date") or row.get("DATE"); v=row.get("DCOILWTICO")
 if d and d>="2026-01-01" and v not in ("", ".", None): data.append({"date":d,"price":float(v)})
out={"source":"FRED DCOILWTICO","updated_at":datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),"observations":data}
Path("data/oil.json").write_text(json.dumps(out,indent=2)+"\n")
print("Saved",len(data),"WTI observations")