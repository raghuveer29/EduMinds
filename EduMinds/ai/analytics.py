import datetime as _datetime
from collections import Counter as _Counter

def _parse_ts(ts_str):
    if not ts_str:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d"):
        try:
            return _datetime.datetime.strptime(ts_str[:19], fmt).date()
        except ValueError:
            continue
    return None

def _linear_trend(values):
    n = len(values)
    if n < 2:
        return "stable"
    xs = list(range(n))
    x_mean = sum(xs)/n
    y_mean = sum(values)/n
    num = sum((x-x_mean)*(y-y_mean) for x,y in zip(xs,values))
    den = sum((x-x_mean)**2 for x in xs) or 1e-9
    slope = num/den
    if slope >= 0.3:
        return "increasing"
    if slope <= -0.3:
        return "decreasing"
    return "stable"

def _consecutive_low_days(mood_logs, threshold=4, run_needed=3):
    today = _datetime.date.today()
    week_ago = today - _datetime.timedelta(days=7)
    recent = [m for m in mood_logs if (_parse_ts(m.get("timestamp")) or today) >= week_ago]
    recent_sorted = sorted(recent, key=lambda m: m.get("timestamp",""))
    run = 0
    for entry in recent_sorted:
        if entry["mood"] < threshold:
            run += 1
            if run >= run_needed:
                return True
        else:
            run = 0
    return False

def analyze_mood_data(mood_logs):
    if not mood_logs:
        return {
            "dates":[], "values":[], "total_entries":0,
            "overall_avg":0.0, "week_avg":0.0,
            "trend":"stable", "risk_flag":False,
            "top_emotion":"neutral", "emotion_counts":{},
            "summary":"No mood data yet. Start logging your mood daily to see insights!",
        }
    logs = sorted(mood_logs, key=lambda m: m.get("timestamp",""))
    dates  = []
    values = []
    for entry in logs:
        d = _parse_ts(entry.get("timestamp"))
        dates.append(d.isoformat() if d else "unknown")
        values.append(int(entry["mood"]))
    today    = _datetime.date.today()
    week_ago = today - _datetime.timedelta(days=7)
    week_logs   = [m for m in logs if (_parse_ts(m.get("timestamp")) or today) >= week_ago]
    week_values = [m["mood"] for m in week_logs] if week_logs else values
    overall_avg = round(sum(values)/len(values), 1)
    week_avg    = round(sum(week_values)/len(week_values), 1)
    trend     = _linear_trend(week_values)
    risk_flag = _consecutive_low_days(logs)
    all_emotions   = [m.get("emotion_tag","") for m in logs if m.get("emotion_tag")]
    emotion_counts = dict(_Counter(all_emotions))
    top_emotion    = _Counter(all_emotions).most_common(1)[0][0] if all_emotions else "neutral"
    summary = _build_mood_summary(week_avg, overall_avg, len(values), trend, risk_flag, top_emotion)
    return {
        "dates":dates, "values":values, "total_entries":len(values),
        "overall_avg":overall_avg, "week_avg":week_avg,
        "trend":trend, "risk_flag":risk_flag,
        "top_emotion":top_emotion, "emotion_counts":emotion_counts,
        "summary":summary,
    }

def _build_mood_summary(week_avg, overall_avg, total, trend, risk_flag, top_emotion):
    lines = []
    if week_avg >= 7:
        lines.append(f"📈 Your 7-day mood average is {week_avg}/10 — you're doing well!")
    elif week_avg >= 5:
        lines.append(f"➡ Your 7-day mood average is {week_avg}/10 — holding steady.")
    else:
        lines.append(f"📉 Your 7-day mood average is {week_avg}/10 — lower than ideal.")
    trend_text = {
        "increasing": "Your mood has been improving over this period. Keep going! 🌱",
        "decreasing": "Your mood has been trending downward. Be kind to yourself.",
        "stable":     "Your mood has been fairly consistent day to day.",
    }
    lines.append(trend_text[trend])
    if risk_flag:
        lines.append(
            "⚠ Alert: Your mood has been below 4 for 3 or more consecutive days. "
            "This is worth talking about — please consider reaching out to a counselor."
        )
    _EMOTION_NOTES = {
        "sadness":  "You've been carrying a lot of sadness lately. That's valid — and support is available.",
        "anxiety":  "Anxiety has been the dominant pattern. Small grounding exercises can help day to day.",
        "anger":    "Frustration has been recurring. Identifying specific triggers can help manage it.",
        "joy":      "Joy has been your most frequent emotion — a good sign overall. 😊",
        "neutral":  "Your emotional tone has been mostly neutral.",
        "fear":     "Fear has been surfacing often. You don't have to face it alone.",
    }
    if top_emotion and top_emotion != "neutral":
        lines.append(
            f"Most frequent emotion: {top_emotion.capitalize()}. "
            + _EMOTION_NOTES.get(top_emotion, "")
        )
    lines.append(f"Overall average: {overall_avg}/10 across {total} total {'entry' if total==1 else 'entries'}.")
    return "\n".join(lines)

def analyze_mood_trend(mood_logs):
    return analyze_mood_data(mood_logs)["summary"]
