"""Leitura local do consumo da assinatura ChatGPT usado pelo Codex.

Nao usa a API paga da OpenAI. Os tokens e os snapshots de limite vem dos
eventos ``token_count`` gravados pelo Codex Desktop/CLI em ~/.codex/sessions.
Sessoes importadas do Claude sao reconhecidas pelo registro de importacao; o
contador sintetico criado na importacao e ignorado, mas uso novo ao retomar uma
dessas sessoes no Codex continua sendo contado.
"""

import datetime as dt
import glob
import json
import os
import threading
import sqlite3


HOME = os.path.expanduser("~")
SESSIONS_GLOB = os.path.join(HOME, ".codex", "sessions", "**", "*.jsonl")
IMPORTS_PATH = os.path.join(HOME, ".codex", "external_agent_session_imports.json")
# Standard text API equivalence, verified 2026-09-05. No tool fees or Fast premium.
API_PRICES = {
    "gpt-6-astra": (10, 1, 50),
    "gpt-5.5": (5, .5, 30),
    "gpt-5.6-sol": (4, .4, 20),
    "gpt-5.6-terra": (2, .2, 12),
    "gpt-5.6-luna": (.2, .02, 1.2),
}


def equivalent_usd(event):
    prices = API_PRICES.get(event["model"])
    if prices is None:
        return None
    i, cache, o = prices
    if event["input_tokens"] > 272000:
        i *= 2
        cache *= 2
        o *= 1.5
    cached = min(event["input_tokens"], event["cached_input_tokens"])
    # Reasoning is already included in output_tokens.
    return ((event["input_tokens"] - cached) * i + cached * cache
            + event["output_tokens"] * o) / 1e6



def _parse_iso(value):
    try:
        return dt.datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _reset_iso(epoch):
    if not epoch:
        return None
    try:
        return dt.datetime.fromtimestamp(float(epoch), dt.timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return None


class CodexUsage:
    def __init__(self, snapshot_path=None):
        self._lock = threading.RLock()
        self._files = {}
        self._imported_ids = set()
        self._imports_mtime = None
        self._last_limit_ts = None
        self._snapshot_path = snapshot_path
        # eventos das OUTRAS maquinas (machines.py): entram no historico,
        # nunca na queima nem no perfil por hora (que alimentam projecoes)
        self.remote_events = []
        self.local_machine = None
        if snapshot_path:
            with sqlite3.connect(snapshot_path) as db:
                db.execute("CREATE TABLE IF NOT EXISTS codex_limits (ts TEXT PRIMARY KEY, payload TEXT)")

    def _load_imports(self):
        try:
            mtime = os.path.getmtime(IMPORTS_PATH)
        except OSError:
            self._imported_ids = set()
            self._imports_mtime = None
            return
        if mtime == self._imports_mtime:
            return
        try:
            with open(IMPORTS_PATH, encoding="utf-8") as f:
                data = json.load(f)
            self._imported_ids = {
                r.get("imported_thread_id") for r in data.get("records", [])
                if r.get("imported_thread_id")
            }
            self._imports_mtime = mtime
        except (OSError, ValueError):
            pass

    @staticmethod
    def _parse_file(path):
        session_id = None
        model_provider = None
        current_model = None
        events = []
        limits = []
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    try:
                        row = json.loads(line)
                    except (TypeError, ValueError):
                        continue
                    kind = row.get("type")
                    payload = row.get("payload") or {}
                    if kind == "session_meta":
                        session_id = payload.get("session_id") or payload.get("id")
                        model_provider = payload.get("model_provider")
                    elif kind == "turn_context":
                        current_model = payload.get("model") or current_model
                    elif kind == "event_msg" and payload.get("type") == "token_count":
                        info = payload.get("info") or {}
                        usage = info.get("last_token_usage") or {}
                        input_tokens = int(usage.get("input_tokens") or 0)
                        output_tokens = int(usage.get("output_tokens") or 0)
                        cached = int(usage.get("cached_input_tokens") or 0)
                        reasoning = int(usage.get("reasoning_output_tokens") or 0)
                        # O contador inicial de uma sessao importada traz apenas
                        # total_tokens; os componentes zerados denunciam que nao
                        # houve uma chamada OpenAI naquele evento.
                        if input_tokens or output_tokens:
                            events.append({
                                "timestamp": row.get("timestamp"),
                                "model": current_model or "codex",
                                "input_tokens": input_tokens,
                                "cached_input_tokens": cached,
                                "output_tokens": output_tokens,
                                "reasoning_output_tokens": reasoning,
                                "total_tokens": input_tokens + output_tokens,
                            })
                        rate = payload.get("rate_limits")
                        if isinstance(rate, dict) and rate.get("limit_id"):
                            limits.append((row.get("timestamp"), rate))
        except OSError:
            pass
        return {
            "session_id": session_id,
            "model_provider": model_provider,
            "events": events,
            "limits": limits,
        }

    def scan(self):
        with self._lock:
            self._load_imports()
            paths = set(glob.glob(SESSIONS_GLOB, recursive=True))
            for path in paths:
                try:
                    mtime = os.path.getmtime(path)
                except OSError:
                    continue
                old = self._files.get(path)
                if old and old[0] == mtime:
                    continue
                self._files[path] = (mtime, self._parse_file(path))
            for path in set(self._files) - paths:
                del self._files[path]

    def _limits_dos_registros(self):
        """Ultimo limite que o proprio Codex anotou nos registros locais.
        Chamar com o lock."""
        ultimos = {}
        for _, record in self._files.values():
            if record.get("model_provider") != "openai":
                continue
            for timestamp, rate in record["limits"]:
                key = rate.get("limit_id")
                previous = ultimos.get(key)
                if not previous or (timestamp or "") > (previous[0] or ""):
                    ultimos[key] = (timestamp, rate)

        return [self._limite(t, r) for t, r in
                sorted(ultimos.values(), key=lambda p: p[0] or "", reverse=True)]

    @staticmethod
    def _limite(timestamp, rate):
        def window(data):
            if not data:
                return None
            return {"used_percent": data.get("used_percent"),
                    "window_minutes": data.get("window_minutes"),
                    "resets_at": _reset_iso(data.get("resets_at"))}
        return {"id": rate.get("limit_id"), "name": rate.get("limit_name"),
                "plan_type": rate.get("plan_type"),
                "primary": window(rate.get("primary")),
                "secondary": window(rate.get("secondary")),
                "credits": rate.get("credits"), "snapshot_ts": timestamp}

    def _limites_antigos(self, horas, passo_s=900):
        """O que o Codex anotou nas ultimas horas, uma leitura a cada 15 min por
        limite: na primeira vez, o grafico ja nasce preenchido."""
        corte = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=horas)
        with self._lock:
            pares = sorted(((t, r) for _, rec in self._files.values()
                            if rec.get("model_provider") == "openai" for t, r in rec["limits"] if t),
                           key=lambda p: p[0])
        ultimo, out = {}, {}
        for t, r in pares:
            quando, lid = _parse_iso(t), r.get("limit_id")
            if not quando or quando < corte or (lid in ultimo and (quando - ultimo[lid]).total_seconds() < passo_s):
                continue
            ultimo[lid] = quando
            out.setdefault(t, []).append(self._limite(t, r))
        return [(t, json.dumps(ls)) for t, ls in out.items()]

    def record_limits(self):
        """Guarda no banco o limite novo que apareceu nos registros, para o
        grafico e a projecao. Nenhuma credencial e' lida e nada sai da maquina."""
        with self._lock:
            limits = self._limits_dos_registros()
        if not limits or not self._snapshot_path:
            return
        stamp = max(l["snapshot_ts"] or "" for l in limits)
        if not stamp or stamp == self._last_limit_ts:
            return
        primeira = self._last_limit_ts is None
        self._last_limit_ts = stamp
        corte = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=90)).isoformat()
        with sqlite3.connect(self._snapshot_path) as db:
            if primeira and not db.execute("SELECT 1 FROM codex_limits LIMIT 1").fetchone():
                db.executemany("INSERT OR REPLACE INTO codex_limits VALUES (?, ?)", self._limites_antigos(48))
            db.execute("INSERT OR REPLACE INTO codex_limits VALUES (?, ?)", (stamp, json.dumps(limits)))
            db.execute("DELETE FROM codex_limits WHERE ts < ?", (corte,))

    @staticmethod
    def _scope_start(scope):
        now = dt.datetime.now().astimezone()
        if scope == "dia":
            return now.replace(hour=0, minute=0, second=0, microsecond=0)
        if scope == "semana":
            return (now - dt.timedelta(days=now.weekday())).replace(
                hour=0, minute=0, second=0, microsecond=0)
        if scope == "mes":
            return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if scope == "24h":
            return now - dt.timedelta(hours=24)
        if scope == "7d":
            return now - dt.timedelta(days=7)
        return None

    def period_summary(self, scope, local_only=False):
        """Resumo de um periodo (dia, 24h, 7d, semana, mes, geral). local_only
        deixa de fora o que veio das outras maquinas."""
        with self._lock:
            events = []
            for _, record in self._files.values():
                if record.get("model_provider") == "openai" and record["events"]:
                    events.extend(record["events"])
            if not local_only:
                events = events + self.remote_events
            return self._summarize(events, self._scope_start(scope), self.local_machine)

    @staticmethod
    def _summarize(events, start=None, local_machine=None):
        selected = []
        for event in events:
            when = _parse_iso(event.get("timestamp"))
            if not when or (start and when < start):
                continue
            selected.append(event)
        by_model = {}
        out = {
            "total_tokens": 0,
            "input_tokens": 0,
            "cached_input_tokens": 0,
            "output_tokens": 0,
            "reasoning_output_tokens": 0,
            "calls": len(selected),
            "by_model": [],
            "equivalent_usd": 0.0,
            "unpriced_tokens": 0,
            "first_event": min((e["timestamp"] for e in selected), default=None),
            "by_machine": {},
        }
        for event in selected:
            for key in ("total_tokens", "input_tokens", "cached_input_tokens",
                        "output_tokens", "reasoning_output_tokens"):
                out[key] += event[key]
            mk = event.get("machine") or local_machine or "local"
            bmach = out["by_machine"].setdefault(mk, {"tokens": 0, "calls": 0, "equivalent_usd": 0.0,
                                                       "local": not event.get("machine")})
            bmach["tokens"] += event["total_tokens"]
            bmach["calls"] += 1
            model = event["model"]
            m = by_model.setdefault(model, {"model": model, "tokens": 0, "equivalent_usd": 0.0, "unpriced_tokens": 0})
            m["tokens"] += event["total_tokens"]
            cost = equivalent_usd(event)
            if cost is None:
                out["unpriced_tokens"] += event["total_tokens"]
                m["unpriced_tokens"] += event["total_tokens"]
            else:
                out["equivalent_usd"] += cost
                m["equivalent_usd"] += cost
                bmach["equivalent_usd"] += cost
        out["by_model"] = sorted(by_model.values(), key=lambda m: m["tokens"], reverse=True)
        return out

    @staticmethod
    def _hour_of_day(events):
        """Media de tokens por hora-do-dia (local) — perfil para a projecao
        ponderada, no mesmo formato de store.hour_of_day_avg()."""
        tokens, days = {}, {}
        for event in events:
            when = _parse_iso(event.get("timestamp"))
            if not when:
                continue
            local = when.astimezone()
            tokens[local.hour] = tokens.get(local.hour, 0) + event["total_tokens"]
            days.setdefault(local.hour, set()).add(local.date())
        return [{"hour": h, "avg_tokens": tokens[h] / len(days[h])} for h in sorted(tokens)]

    @staticmethod
    def _daily_series(events, days=30):
        totals = {}
        for event in events:
            when = _parse_iso(event.get("timestamp"))
            if not when:
                continue
            day = when.astimezone().strftime("%Y-%m-%d")
            if when.astimezone().date() < dt.datetime.now().astimezone().date() - dt.timedelta(days=days-1):
                continue
            totals[day] = totals.get(day, 0) + event["total_tokens"]
        return [{"day": day, "tokens": totals[day]} for day in sorted(totals)[-days:]]

    @staticmethod
    def _heatmap(events):
        cells = {}
        active_days = {}
        costs = {}
        models = {}
        unpriced = set()
        for event in events:
            when = _parse_iso(event.get("timestamp"))
            if not when:
                continue
            local = when.astimezone()
            # Python: segunda=0; o frontend usa domingo=0.
            dow = (local.weekday() + 1) % 7
            key = (dow, local.hour)
            cells[key] = cells.get(key, 0) + event["total_tokens"]
            models.setdefault(key, set()).add(event["model"])
            cost = equivalent_usd(event)
            if cost is None:
                unpriced.add(key)
            else:
                costs[key] = costs.get(key, 0) + cost
            active_days.setdefault(key, set()).add(local.date())
        return [
            {"dow": dow, "hour": hour,
             "avg_tokens": tokens / len(active_days[(dow, hour)]),
             "models": sorted(models[(dow, hour)]),
             "avg_cost_usd": costs.get((dow,hour), 0) / len(active_days[(dow,hour)]),
             "partial": (dow,hour) in unpriced}
            for (dow, hour), tokens in sorted(cells.items())
        ]

    def limit_history(self):
        if not self._snapshot_path:
            return []
        with sqlite3.connect(self._snapshot_path) as db:
            rows = db.execute("SELECT ts, payload FROM codex_limits WHERE ts >= ? ORDER BY ts", ((dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=48)).isoformat(),)).fetchall()
        return [{"ts": ts, "limits": json.loads(payload)} for ts, payload in rows]

    def local_events(self):
        """Eventos OpenAI lidos dos logs desta maquina — o que ela publica
        para as outras (machines.py). Vai evento a evento, sem agregar: o
        preco dobra acima de 272 mil tokens de entrada por chamada."""
        with self._lock:
            return [e for _, record in self._files.values()
                    if record.get("model_provider") == "openai"
                    for e in record["events"]]

    def state(self):
        with self._lock:
            records = [entry[1] for entry in self._files.values()]
            events = []
            native_sessions = set()
            resumed_imports = set()
            for record in records:
                if record.get("model_provider") != "openai":
                    continue
                sid = record.get("session_id")
                if record["events"]:
                    events.extend(record["events"])
                    if sid in self._imported_ids:
                        resumed_imports.add(sid)
                    elif sid:
                        native_sessions.add(sid)

            limits = self._limits_dos_registros()
            now = dt.datetime.now(dt.timezone.utc)
            recent = self._summarize(events, now - dt.timedelta(hours=2))
            local_events = events
            events = events + self.remote_events
            lm = self.local_machine
            return {
                "available": bool(records),
                "generated_at": now.isoformat(),
                "limits": limits,
                "history": {
                    "dia": self._summarize(events, self._scope_start("dia"), lm),
                    "semana": self._summarize(events, self._scope_start("semana"), lm),
                    "mes": self._summarize(events, self._scope_start("mes"), lm),
                    "geral": self._summarize(events, local_machine=lm),
                },
                "burn_tokph": recent["total_tokens"] / 2,
                "burn_by_model": {m["model"]: m["tokens"] / 2 for m in recent["by_model"]},
                "pricing": {"verified_at": "2026-09-05", "basis": "standard text API; no tool fees or Fast premium", "models": API_PRICES},
                "limit_history": self.limit_history(),
                "hour_of_day": self._hour_of_day(local_events),
                "daily": self._daily_series(events),
                "heatmap": self._heatmap(events),
                "native_sessions": len(native_sessions),
                "resumed_imported_sessions": len(resumed_imports),
                "ignored_imported_sessions": max(0, len(self._imported_ids) - len(resumed_imports)),
                "limits_source": "logs",
                "limits_error": None,
                "limits_error_detail": None,
            }
