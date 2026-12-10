"""Read-only strategy catalog backed by the existing mathematical kernel."""
import hashlib
import inspect
from pathlib import Path
from strategies import signals

DEFINITIONS = {
    "donchian": ("Donchian Breakout", "Пробой ценового канала", ("entry", "exit", "atr_n", "atr_mult")),
    "ema_trend": ("EMA Trend", "Направление по двум EMA", ("fast", "slow", "atr_n", "atr_mult")),
    "pullback": ("Trend Pullback", "Возврат к тренду после коррекции", ("fast", "slow", "exit", "atr_n", "atr_mult")),
    "momentum": ("Time-Series Momentum", "Направление исторического импульса", ("lookback", "atr_n", "atr_mult")),
}
LABELS = {"fast":"Быстрая EMA","slow":"Медленная EMA","entry":"Канал входа","exit":"Канал выхода","lookback":"Период импульса","atr_n":"Период ATR","atr_mult":"Множитель ATR"}
def catalog():
    defaults = inspect.signature(signals).parameters
    source = Path(inspect.getfile(signals)).read_bytes()
    version = hashlib.sha256(source).hexdigest()
    return [{"id": key, "name": name, "description": desc, "category":"Трендовые",
             "directions":["LONG","SHORT"], "version": version,
             "parameters":[{"id": p, "label": LABELS[p], "default": defaults[p].default,
                           "type":"integer" if type(defaults[p].default) is int else "number"}
                          for p in params],
             "validation":"not_evaluated"} for key,(name,desc,params) in DEFINITIONS.items()]
