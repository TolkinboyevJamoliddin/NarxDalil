"""Recompute catalogue coverage and price-range diagnostics."""
import json
from collections import Counter
from datetime import date,timedelta
from model import PRODUCTS,ROOT
from qidiruv import label
def audit():
    markets=Counter()
    labels=Counter()
    stable=0
    large_moves=[]
    for p in PRODUCTS:
        prices=p["history"]
        days=[date.fromisoformat(r["date"]) for r in prices]
        assert len(days)>=30 and len(set(days))==len(days), p["slug"]
        end=date.fromisoformat(p["date"])-timedelta(days=1)
        assert days[-30:]==[end-timedelta(days=i) for i in reversed(range(30))],p["slug"]
        assert all(isinstance(r["price"],int) and r["price"]>0 for r in prices)
        assert p["source"].startswith("https://")
        labels[label(p)]+=1
        markets.update(set(p["marketplaces"]))
        values=[r["price"] for r in prices[-30:]]
        stable+=len(set(values))==1
        if max(values)>2*min(values):large_moves.append(p["slug"])
    assert len({p["slug"] for p in PRODUCTS})==len(PRODUCTS)
    return dict(variants=len(PRODUCTS),history_rows=sum(len(p["history"]) for p in PRODUCTS),
                full_30_days=len(PRODUCTS),constant_last_30_days=stable,
                same_display_name_groups=sum(n>1 for n in labels.values()),
                variants_by_platform=dict(markets),review_range_over_2x=large_moves)
if __name__=="__main__":
    report=audit()
    (ROOT/"data/audit.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k!="review_range_over_2x"}))

