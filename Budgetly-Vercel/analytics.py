"""Transparent forecasting and rolling-origin evaluation in integer paise."""
from statistics import mean

MODELS = ("Last month", "3-month average", "Linear trend")


def predict(model, values, steps=1):
    if not values:
        raise ValueError("Forecast needs history.")
    if model == "Last month":
        return values[-1]
    if model == "3-month average":
        return round(mean(values[-3:]))
    if model != "Linear trend":
        raise ValueError("Unknown model.")
    # Ordinary least squares, fitted to consecutive monthly observations.
    n = len(values)
    if n < 2:
        return values[-1]
    mx = (n - 1) / 2
    my = mean(values)
    slope = sum((i-mx)*(v-my) for i,v in enumerate(values))/sum((i-mx)**2 for i in range(n))
    return max(0, round(my + slope*(n-1+steps-mx)))


def forecast(history, target, horizon=1):
    """History must be consecutive completed months, latest last.

    Chronological expanding-window backtest with at least 3 training months.
    Same held-out observations are used by each candidate; MAE is descriptive.
    """
    values = [row["expenses"] for row in history]
    if len(values) < 2:
        return {"target": target, "estimate": None, "method": None, "history": history,
                "evaluation": [], "holdouts": 0, "horizon": horizon}
    scores = []
    for model in MODELS:
        errors = [abs(predict(model, values[:i])-values[i]) for i in range(3,len(values))]
        if errors:
            scores.append({"model": model, "mae": round(mean(errors)), "holdouts": len(errors)})
    # Require at least 3 evaluation months before using scores to select a model.
    method = min(scores, key=lambda row: (row["mae"], MODELS.index(row["model"])))["model"] if len(values) >= 6 else "3-month average"
    return {"target": target, "estimate": predict(method,values,horizon), "method": method,
            "history": history, "evaluation": scores, "holdouts": max(0,len(values)-3),
            "model_selected":len(values)>=6,"horizon":horizon}
