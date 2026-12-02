"""NarxDalil: model fitting, held-out evaluation and price evidence."""
import json
import math
import random
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parent
PRODUCTS = json.loads((ROOT / "data/market.json").read_text(encoding="utf-8-sig"))

def features(prices, anchor, offer):
    usual = median(prices[:-3])
    return [math.log(anchor / usual), math.log(offer / usual),
            math.log(median(prices[-3:]) / usual), math.log(anchor / min(prices))]

def score(weights, x):
    value = weights[0] + sum(w*v for w, v in zip(weights[1:], x))
    return 1 / (1 + math.exp(-max(-40, min(40, value))))

def scenarios(products, seed):
    rng = random.Random(seed)
    cases = []
    for product in products:
        series = [r["price"] for r in product["history"]]
        for i in range(80):
            end = rng.randint(30, len(series))
            prices = series[end-30:end]
            anchor = min(prices) * rng.uniform(.99, 1.05)
            fake = i % 2
            if fake:
                anchor *= rng.uniform(1.04, 1.55)
                days = rng.randint(0, 4)
                if days:
                    prices[-days:] = [round(anchor)] * days
            offer = anchor * rng.uniform(.65, .95)
            cases.append((features(prices, anchor, offer), fake))
    rng.shuffle(cases)
    return cases

def forecast(series, horizon, method):
    recent = series[-30:]
    if method == "last":
        return recent[-1]
    if method == "median":
        return median(recent[-7:])
    slope = median((b-a)/(j-i) for i,a in enumerate(recent)
                   for j,b in enumerate(recent) if j>i)
    intercept = median(v-i*slope for i,v in enumerate(recent))
    return max(1, round(intercept+slope*(len(recent)-1+horizon)))

def fit_forecast(series, horizon):
    start = len(series)-7
    def error(t, method):
        past = series[:t-horizon+1]
        return abs(forecast(past,horizon,method)-series[t])
    valid = range(8+horizon, start-horizon+1)
    method = min(("last","median","trend"),key=lambda m:sum(error(t,m) for t in valid))
    test = [error(t,method) for t in range(start,len(series))]
    point = round(forecast(series,horizon,method))
    margin = max(round(point*.03),sorted(test)[5])
    return dict(price=point,low=max(1,point-margin),high=point+margin,method=method,
                mae=mean(test),baseline_mae=mean(error(t,"last") for t in range(start,len(series))))

def train():
    pool = sorted(PRODUCTS,key=lambda p:p["slug"])
    random.Random(17).shuffle(pool)
    split = int(len(pool)*.8)
    training = scenarios(pool[:split], 18)
    test = scenarios(pool[split:], 19)
    weights = [0.0]*5
    for epoch in range(45):
        rate = .06/(1+epoch*.03)
        for x,y in training:
            delta = score(weights,x)-y
            weights[0] -= rate*delta
            for j,v in enumerate(x,1):
                weights[j] -= rate*(delta*v+.00015*weights[j])
    result = {"tp":0,"tn":0,"fp":0,"fn":0}
    for x,y in test:
        predicted = score(weights,x)>=.5
        result[("tp" if y else "fp") if predicted else ("fn" if y else "tn")]+=1
    forecasts={}
    for p in pool:
        series=[r["price"] for r in p["history"]]
        forecasts[p["slug"]]={str(h):fit_forecast(series,h) for h in (1,7)}
    output=dict(weights=weights,forecasts=forecasts)
    report=dict(label_source="simulated promotions on published market histories",
                train_skus=split,test_skus=len(pool)-split,train_cases=len(training),test_cases=len(test),
                confusion=result,forecast_test_per_horizon=7*len(pool),
                forecast={h:{k:round(mean(m[h][k] for m in forecasts.values())) for k in ("mae","baseline_mae")} for h in ("1","7")})
    for name,data in [("trained.json",output),("test-results.json",report)]:
        (ROOT/name).write_text(json.dumps(data,indent=2),encoding="utf8")
    print(json.dumps(report))

def market_value(product, price):
    """Compare a quote with the selected variant's observed market history."""
    if not math.isfinite(price) or not 1 <= price <= 10**12:
        raise ValueError("Narxni tekshiring.")
    values = [row["price"] for row in product["history"][-30:]]
    reference = median(values)
    deviation = median(abs(v-reference) for v in values)
    gap = price-reference
    # Floors keep unchanged or rounded listings from producing false alarms.
    normal = max(.05*reference, 1.5*deviation)
    extreme = max(.30*reference, 3*deviation)
    direction = "arzonroq" if gap<0 else "qimmatroq"
    if abs(gap) >= extreme:
        verdict = "Shubhali farq · "+direction
    elif abs(gap) > normal:
        verdict = direction.capitalize()
    else:
        verdict = "Odatdagi narxga yaqin"
    return dict(reference=reference, gap=gap, percent=100*gap/reference,
                extreme=extreme, suspicious=abs(gap)>=extreme, verdict=verdict)

def analyze(p, anchor, pct, model):
    if not math.isfinite(anchor) or not math.isfinite(pct) or not 1<=anchor<=10**12 or not 0<=pct<100:
        raise ValueError("Narx va chegirma qiymatini tekshiring.")
    offer=round(anchor*(1-pct/100))
    if offer<1:raise ValueError("Yakuniy narx kamida 1 so‘m bo‘lsin.")
    prices=[r["price"] for r in p["history"][-30:]]
    risk=score(model["weights"],features(prices,anchor,offer))
    f=model["forecasts"][p["slug"]]
    advice="Narx haftalik prognoz oralig‘ida. Shoshilmasdan tanlang."
    if offer>f["7"]["high"]:advice="Kutish yoki boshqa takliflarni solishtirish ma’qul. Taklif haftalik oraliqdan yuqori."
    if offer<f["7"]["low"]:advice="Hozir olish qulay bo‘lishi mumkin. Taklif haftalik oraliqdan past."
    return dict(offer=offer,average=mean(prices),minimum=min(prices),risk=risk,
                flagged=pct>0 and risk>=.5,advice=advice,forecast=f)
if __name__=="__main__":
    train()
