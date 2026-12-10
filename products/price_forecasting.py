"""پیش‌بینی آزمایشی قیمت ثبت‌شدهٔ کاتالوگ با آزمون زمانی مستقل."""

from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from math import ceil, exp, isfinite, log, sqrt
from statistics import fmean, pstdev


FEATURES = ("daily_log_return_1", "daily_log_return_3", "daily_log_return_7", "daily_volatility_7")
HORIZONS = (1, 7)
LAGS = 7
MIN_FIT = 20
MIN_DEVELOPMENT = 35
MIN_TEST = 12
INTERVAL_LEVEL = 0.8
METHODS = {"naive": None, "drift": None, "ridge_0.1": 0.1, "ridge_1": 1.0, "ridge_10": 10.0}


@dataclass(frozen=True)
class Price:
    day: date
    value: float


@dataclass(frozen=True)
class Example:
    origin: Price
    target: Price
    features: tuple[float, ...]


def features_at(prices, index):
    """ویژگی‌ها فقط از قیمت معلومِ روز مبنا و هفت مشاهدهٔ قبل ساخته می‌شوند."""
    history = prices[index - LAGS:index + 1]

    def daily_return(old, new):
        return (log(new.value) - log(old.value)) / (new.day - old.day).days

    volatility = pstdev(daily_return(old, new) for old, new in zip(history, history[1:]))
    return tuple(daily_return(history[-lag - 1], history[-1]) for lag in (1, 3, 7)) + (volatility,)


def make_examples(prices, horizon):
    """برچسب فقط قیمت واقعی همان روز هدف است و روز غایب با قیمت قبلی پر نمی‌شود."""
    by_day = {item.day: item for item in prices}
    offset = timedelta(days=horizon)
    examples = []
    for index in range(LAGS, len(prices)):
        origin = prices[index]
        target = by_day.get(origin.day + offset)
        if target is not None:
            examples.append(Example(origin, target, features_at(prices, index)))
    return examples


def split_examples(examples, test_from):
    """برچسب‌های هم‌پوشان با مرز آزمون از آموزش و آزمون حذف می‌شوند."""
    return (
        [row for row in examples if row.target.day < test_from],
        [row for row in examples if row.origin.day >= test_from],
    )


def expanding_folds(development, horizon):
    """سه پنجرهٔ جلو‌رونده می‌سازد و برچسب‌های آینده را از هر آموزش کنار می‌گذارد."""
    width = min(len(development) // 6, (len(development) - MIN_FIT - horizon) // 3)
    if width < 5:
        return []
    folds = []
    for start in range(len(development) - 3 * width, len(development), width):
        validation = development[start:start + width]
        train = [row for row in development[:start] if row.target.day < validation[0].origin.day]
        folds.append((train, validation))
    return folds


def _solve_positive_system(matrix, rhs):
    """دستگاه کوچک و مثبت Ridge را با حذف مستقیم حل می‌کند."""
    size = len(rhs)
    augmented = [list(row) + [value] for row, value in zip(matrix, rhs, strict=True)]
    for column in range(size):
        pivot = augmented[column][column]
        augmented[column] = [value / pivot for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            augmented[row] = [
                value - factor * pivot_value
                for value, pivot_value in zip(augmented[row], augmented[column], strict=True)
            ]
    return [row[-1] for row in augmented]


def fit(method, examples):
    """استانداردسازی و ضرایب فقط با ردیف‌های آموزش همان پنجره محاسبه می‌شوند."""
    if method == "naive":
        return {"method": method}

    targets = [log(row.target.value) - log(row.origin.value) for row in examples]
    bound = max(abs(value) for value in targets)
    if method == "drift":
        return {"method": method, "log_return_bound": bound}

    columns = list(zip(*(row.features for row in examples), strict=True))
    means = [fmean(values) for values in columns]
    scales = [pstdev(values) or 1.0 for values in columns]
    centered = [
        [(value - mean) / scale for value in values]
        for values, mean, scale in zip(columns, means, scales, strict=True)
    ]
    intercept = fmean(targets)
    centered_targets = [value - intercept for value in targets]
    alpha = METHODS[method]
    matrix = [
        [
            fmean(left * right for left, right in zip(column, other, strict=True))
            + (alpha if i == j else 0)
            for j, other in enumerate(centered)
        ]
        for i, column in enumerate(centered)
    ]
    rhs = [fmean(value * target for value, target in zip(column, centered_targets, strict=True)) for column in centered]
    return {
        "method": method,
        "alpha": alpha,
        "intercept": intercept,
        "coefficients": _solve_positive_system(matrix, rhs),
        "feature_means": means,
        "feature_scales": scales,
        "log_return_bound": bound,
    }


def predict(model, origin_price, features, horizon):
    """بازده لگاریتمی را به قیمت مثبت برمی‌گرداند."""
    method = model["method"]
    if method == "naive":
        return origin_price
    if method == "drift":
        log_return = features[2] * horizon
    else:
        log_return = model["intercept"] + sum(
            coefficient * (value - mean) / scale
            for coefficient, value, mean, scale in zip(
                model["coefficients"], features, model["feature_means"], model["feature_scales"], strict=True
            )
        )
    bound = model["log_return_bound"]
    return origin_price * exp(min(bound, max(-bound, log_return)))


def _forecast_examples(model, examples, horizon):
    return [predict(model, row.origin.value, row.features, horizon) for row in examples]


def _metrics(examples, predictions):
    errors = [abs(row.target.value - prediction) for row, prediction in zip(examples, predictions, strict=True)]
    return {
        "mae": fmean(errors),
        "rmse": sqrt(fmean(error**2 for error in errors)),
        "wape_percent": 100 * sum(errors) / sum(row.target.value for row in examples),
    }


def _interval_radius(examples, predictions):
    errors = sorted(abs(log(row.target.value) - log(pred)) for row, pred in zip(examples, predictions, strict=True))
    rank = min(len(errors), ceil((len(errors) + 1) * INTERVAL_LEVEL))
    return errors[rank - 1]


def _window(examples):
    if not examples:
        return {"samples": 0}
    return {
        "samples": len(examples),
        "first_origin": examples[0].origin.day.isoformat(),
        "last_origin": examples[-1].origin.day.isoformat(),
        "first_target": examples[0].target.day.isoformat(),
        "last_target": examples[-1].target.day.isoformat(),
    }


def evaluate_horizon(prices, horizon, as_of, test_from):
    """روش را روی اعتبارسنجی انتخاب می‌کند و پیش از انتشار با آزمون مستقل می‌سنجد."""
    examples = make_examples(prices, horizon)
    development, test = split_examples(examples, test_from)
    folds = expanding_folds(development, horizon)
    report = {
        "horizon_calendar_days": horizon,
        "development": _window(development),
        "test": _window(test),
        "purged_samples": len(examples) - len(development) - len(test),
        "forecast": None,
        "status": "insufficient_history",
    }
    if len(development) < MIN_DEVELOPMENT or len(test) < MIN_TEST or not folds:
        return report

    validation = [row for _, rows in folds for row in rows]
    predictions_by_method = {}
    for method in METHODS:
        predictions_by_method[method] = [
            prediction
            for train, rows in folds
            for prediction in _forecast_examples(fit(method, train), rows, horizon)
        ]
    scores = {method: _metrics(validation, predictions) for method, predictions in predictions_by_method.items()}
    chosen = min(METHODS, key=lambda method: scores[method]["mae"])
    chosen_model = fit(chosen, development)
    chosen_test = _forecast_examples(chosen_model, test, horizon)
    baseline_test = _forecast_examples({"method": "naive"}, test, horizon)
    chosen_metrics = _metrics(test, chosen_test)
    baseline_metrics = _metrics(test, baseline_test)
    accepted = chosen != "naive" and chosen_metrics["mae"] < baseline_metrics["mae"]
    operational = chosen if accepted else "naive"
    operational_model = chosen_model if accepted else {"method": "naive"}
    radius = _interval_radius(validation, predictions_by_method[operational])
    out_of_sample = chosen_test if accepted else baseline_test
    coverage = fmean(
        abs(log(row.target.value) - log(prediction)) <= radius
        for row, prediction in zip(test, out_of_sample, strict=True)
    )
    report.update({
        "validation_folds": [{"train": _window(train), "validation": _window(rows)} for train, rows in folds],
        "validation_metrics": scores,
        "selected_method": chosen,
        "accepted_candidate": accepted,
        "test_metrics": {"naive": baseline_metrics, "selected": chosen_metrics},
        "test_mae_improvement_percent": (
            100 * (baseline_metrics["mae"] - chosen_metrics["mae"]) / baseline_metrics["mae"]
            if baseline_metrics["mae"] else None
        ),
        "interval": {
            "method": operational,
            "nominal_coverage": INTERVAL_LEVEL,
            "held_out_coverage": coverage,
            "log_radius": radius,
        },
        "status": ("model" if accepted else "baseline"),
        "fitted_model": operational_model,
    })
    if prices[-1].day != as_of:
        report["status"] = "stale_history"
        return report

    origin = prices[-1]
    point = predict(operational_model, origin.value, features_at(prices, len(prices) - 1), horizon)
    report["forecast"] = {
        "date": (origin.day + timedelta(days=horizon)).isoformat(),
        "price_toman_per_kg": round(point, 2),
        "lower": round(point * exp(-radius), 2),
        "upper": round(point * exp(radius), 2),
    }
    return report


def forecast_series(prices, as_of, test_from=None):
    """نسخهٔ داده، مرز زمانی و نتیجهٔ مستقل هر افق را برمی‌گرداند."""
    prices = sorted((item for item in prices if item.day <= as_of), key=lambda item: item.day)
    for index, item in enumerate(prices):
        if not isfinite(item.value) or not 0 < item.value <= 1e12:
            raise ValueError("Invalid price in snapshot series.")
        if index and prices[index - 1].day == item.day:
            raise ValueError("Duplicate day in snapshot series.")
    if test_from is None:
        test_from = prices[len(prices) * 7 // 10].day if prices else as_of
    if test_from > as_of:
        raise ValueError("Test start cannot be after the as-of date.")
    fingerprint = sha256("".join(f"{row.day},{row.value:.17g}\n" for row in prices).encode()).hexdigest()
    return {
        "schema_version": 1,
        "as_of_tehran": as_of.isoformat(),
        "test_from": test_from.isoformat(),
        "dataset_sha256": fingerprint,
        "observations": len(prices),
        "first_observation": prices[0].day.isoformat() if prices else None,
        "latest_observation": prices[-1].day.isoformat() if prices else None,
        "history_is_stale": not prices or prices[-1].day != as_of,
        "minimum_samples": {"development": MIN_DEVELOPMENT, "test": MIN_TEST, "initial_fold_train": MIN_FIT},
        "latest_price_toman_per_kg": prices[-1].value if prices else None,
        "features": FEATURES,
        "horizons": [evaluate_horizon(prices, days, as_of, test_from) for days in HORIZONS],
    }
