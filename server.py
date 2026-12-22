"""
server.py — monta o estado do painel e serve o dashboard em localhost.
Tudo sai de arquivos deste computador: os registros de uso do Claude Code e do
Codex e o limite que os programas do Claude ja entregam (limits.py). O painel
nao tem login, nao le credencial e nao fala com os servidores das contas.
"""

import datetime as dt
import json
import math
import mimetypes
import os
import shutil
import threading
import time
import traceback
import urllib.request
from datetime import timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import accounts as accounts_mod
import claude_sessions
import codex_usage
import hwmon
import forecast
import limits
import machines
import store as store_mod
import statusline
import updates
import re

HERE = os.path.dirname(os.path.abspath(__file__))
WEB_DIST = os.path.join(HERE, "web", "dist")  # build do frontend React/Konsta

LEGACY_WINDOW_KEYS = limits.LEGACY_WINDOW_KEYS
WINDOW_LABELS = limits.WINDOW_LABELS
# Rotulos das cotas do Claude em quotas[] (mesmo padrao "produto · janela"
# das do Codex). Janelas por modelo usam o nome que o servidor manda.
QUOTA_LABELS = {"five_hour": "Sessão · 5 horas", "seven_day": "Semana · 7 dias",
                "seven_day_sonnet": "Sonnet · 7 dias", "seven_day_opus": "Opus · 7 dias"}
_CODEX_SHORT = re.compile(r"^gpt-[\d.]+-codex-(.+)$", re.IGNORECASE)


class Ctx:
    # Ctx tambem e' o estado de leitura da conta PRINCIPAL do Claude (mesmos
    # campos de accounts.Runtime); as outras contas tem um Runtime proprio.
    id = accounts_mod.PRINCIPAL
    source = None    # "terminal" | "app": de onde veio a ultima leitura
    accounts = None  # accounts.AccountManager
    hw = None        # hwmon.HardwareMonitor
    sessions = claude_sessions.SessionMap()
    store = None
    codex = None
    sync = None      # machines.MachineSync quando a soma de computadores esta ligada
    db_path = None   # onde o sqlite esta' de verdade (vai no log e no /api/health)
    data_dir = None
    cfg = None
    fx_rate = None   # cotacao USD->BRL (cache de 1h)
    fx_ts = 0.0


# Varias sessoes do Claude Code podem entregar o limite ao mesmo tempo, e a
# varredura do aplicativo roda em paralelo: uma gravacao por vez.
_limits_lock = threading.Lock()


FX_URL = "https://economia.awesomeapi.com.br/json/last/USD-BRL"


def refresh_fx(log=print):
    """Atualiza a cotacao USD->BRL se o cache tiver mais de 1h.
    `usd_brl` no config.json, quando definido, tem prioridade (fixo)."""
    if time.time() - Ctx.fx_ts < 3600:
        return
    try:
        with urllib.request.urlopen(FX_URL, timeout=6) as r:
            data = json.loads(r.read().decode("utf-8"))
        Ctx.fx_rate = float(data["USDBRL"]["bid"])
        Ctx.fx_ts = time.time()
    except Exception as e:
        Ctx.fx_ts = time.time() - 3000  # tenta de novo em ~10min
        log(f"[fx] cotacao indisponivel: {e}")


def _sem_nan(o):
    """Troca NaN/Infinity por null. JSON nao tem esses valores: o json.dumps do
    Python os emite e o JSON.parse do navegador recusa a resposta INTEIRA."""
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: _sem_nan(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_sem_nan(v) for v in o]
    return o


def _json(o) -> str:
    try:
        return json.dumps(o, ensure_ascii=False, allow_nan=False)
    except ValueError:
        return json.dumps(_sem_nan(o), ensure_ascii=False, allow_nan=False)


def _rejeita_constante(nome):
    raise ValueError(f"valor nao permitido em JSON: {nome}")


def json_loads_estrito(raw):
    """json.loads que recusa NaN/Infinity (entrada do /api/config)."""
    return json.loads(raw, parse_constant=_rejeita_constante)


PLANOS = ("pro", "max_5x", "max_20x", "team_standard", "team_premium", "enterprise")
# campo -> (minimo, maximo, aceita null). Horizonte do veredito entre 15 min e 24 h.
CONFIG_NUMEROS = {"intended_hours": (0.25, 24, False), "subscription_brl": (0, 1e6, True),
                  "chatgpt_subscription_brl": (0, 1e6, True), "chatgpt_extra_brl": (0, 1e6, True)}


def valida_config(body):
    """Devolve (mudancas, erro). Um valor invalido gravado no config.json
    derrubava /api/state ate alguem editar o arquivo a mao."""
    if not isinstance(body, dict):
        return None, "corpo precisa ser um objeto JSON"
    out = {}
    for k, (lo, hi, nulo) in CONFIG_NUMEROS.items():
        if k not in body:
            continue
        v = body[k]
        if v is None and nulo:
            out[k] = None
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
            return None, f"{k}: use um numero entre {lo:g} e {hi:g}"
        out[k] = float(v) if k == "intended_hours" else v
    if "layout" in body:
        v = body["layout"]
        if v is None:
            out["layout"] = None
        else:
            if not isinstance(v, dict):
                return None, "layout precisa ser um objeto"
            lay = {}
            for k in ("order", "hidden", "collapsed", "wide"):
                lst = v.get(k, [])
                if not isinstance(lst, list) or len(lst) > 40 or not all(
                        isinstance(i, str) and re.fullmatch(r"[a-z0-9_-]{1,30}", i) for i in lst):
                    return None, f"layout.{k}: lista de ids curtos"
                lay[k] = lst
            preset = v.get("preset")
            if preset is not None and not (isinstance(preset, str) and re.fullmatch(r"[a-z0-9_-]{1,30}", preset)):
                return None, "layout.preset invalido"
            lay["preset"] = preset
            out["layout"] = lay
    if "theme" in body:
        if body["theme"] not in ("auto", "claro", "escuro"):
            return None, "theme: use auto, claro ou escuro"
        out["theme"] = body["theme"]
    if "plan" in body:
        v = body["plan"]
        if v is not None and v not in PLANOS:
            return None, f"plan: use um destes valores ou null: {', '.join(PLANOS)}"
        out["plan"] = v
    return out, None


# --- montagem do estado ------------------------------------------------------

def fx_rate():
    """Cotacao USD->BRL em vigor: fixa no config.json (`usd_brl`) ou a
    automatica. UNICO ponto de conversao do backend — o resto so' consome."""
    return Ctx.cfg.get("usd_brl") or Ctx.fx_rate


def _brl(usd, fx):
    return None if usd is None or not fx else usd * fx


def _with_brl(summary: dict, fx) -> dict:
    """Acrescenta *_brl a um resumo de custo (que continua em USD): a UI nunca
    deve multiplicar por cambio por conta propria. Sem cotacao, vem null."""
    if not summary:
        return summary
    out = dict(summary)
    for k in ("total_cost", "cost_per_hour"):
        if k in out:
            out[k + "_brl"] = _brl(out.get(k), fx)
    if isinstance(out.get("by_model"), list):
        out["by_model"] = [dict(m, cost_brl=_brl(m.get("cost"), fx)) for m in out["by_model"]]
    if isinstance(out.get("by_source"), dict):
        out["by_source"] = {s: dict(d, cost_brl=_brl(d.get("cost"), fx))
                            for s, d in out["by_source"].items()}
    if isinstance(out.get("by_machine"), dict):
        out["by_machine"] = {m: dict(d, cost_brl=_brl(d.get("cost"), fx))
                             for m, d in out["by_machine"].items()}
    return out


def _kw(rt):
    """Argumento de conta para o store. A principal nao passa nada (mantem a
    assinatura antiga, que testes e chamadas legadas usam)."""
    return {} if rt is Ctx or rt is None else {"account": rt.id}


def _claude_states(latest, hourly_profile, rt=None) -> dict:
    """Projecao + semaforo de TODAS as janelas do ultimo snapshot, inclusive
    as por modelo (seven_day_model:*) e as sem dado (viram INDETERMINADO em
    vez de sumir)."""
    states = {}
    agora = time.time()
    ts = limits.parse_ts(latest["ts"]) if latest else None
    for key, wd in ((latest or {}).get("windows") or {}).items():
        hrs = limits.window_hours_for(key)
        # a janela renovou depois da leitura: o valor guardado ja nao vale, e
        # ninguem mediu o novo. Fica sem numero em vez de mostrar o velho.
        renovou = wd.get("utilization") is not None and limits.expirada(key, wd, ts, agora)
        util = None if renovou else wd.get("utilization")
        snap_rate = Ctx.store.snapshot_rate(key, **_kw(rt)) if util is not None else None
        st = forecast.smart_project_window(util, wd.get("resets_at"), hrs,
                                           hourly_profile, snap_rate=snap_rate)
        st["label"] = wd.get("label") or WINDOW_LABELS.get(key) or key
        st["window"] = key
        st["window_hours"] = hrs
        st["renewed"] = renovou
        states[key] = st
    return states


def _codex_short_name(limit) -> str:
    if limit.get("id") == "codex":
        return "Codex"
    name = limit.get("name") or limit.get("id") or "Codex"
    m = _CODEX_SHORT.match(name)
    return m.group(1) if m else name


def _hours_label(hours) -> str:
    return "7 dias" if round(hours) == 168 else f"{int(round(hours))} horas"


def _codex_states(cg) -> list:
    """Um estado por (limite x primary/secondary) do Codex, com projecao e
    semaforo pelo MESMO forecast das janelas do Claude. A taxa vem da serie
    de limit_history (reset detectado por queda, porque com 0% o resets_at
    do Codex e' rolante e muda a cada poll)."""
    if not cg:
        return []
    profile = cg.get("hour_of_day") or []
    history = cg.get("limit_history") or []
    out = []
    for limit in cg.get("limits") or []:
        short = _codex_short_name(limit)
        for wk in ("primary", "secondary"):
            w = limit.get(wk)
            if not w:
                continue
            hrs = ((w.get("window_minutes") or 0) / 60) or 168
            series = []
            for h in history:
                for l in h.get("limits") or []:
                    if l.get("id") != limit.get("id"):
                        continue
                    lw = l.get(wk)
                    if lw and lw.get("used_percent") is not None:
                        series.append((h.get("ts"), lw.get("used_percent")))
            rate = forecast.series_rate(series)
            renovou = w.get("used_percent") is not None and limits.expirada(
                "five_hour" if hrs <= 5 else "seven_day", w, limits.parse_ts(limit.get("snapshot_ts")), time.time())
            st = forecast.smart_project_window(None if renovou else w.get("used_percent"), w.get("resets_at"),
                                               hrs, profile, snap_rate=rate)
            st.update({
                "key": f"codex:{limit.get('id')}:{wk}",
                "label": f"{short} · {_hours_label(hrs)}",
                "product": limit.get("name"),
                "window_hours": hrs,
                "renewed": renovou,
                "snapshot_ts": limit.get("snapshot_ts"),
            })
            out.append(st)
    return out


def _quota_item(provider, key, source_key, label, product, window_hours, st, snapshot_ts):
    return {
        "provider": provider,
        "key": key,
        "source_key": source_key,
        "label": label,
        "product": product,
        "window_hours": window_hours,
        "utilization": st.get("utilization"),
        "resets_at": st.get("resets_at"),
        "hours_to_reset": st.get("hours_to_reset"),
        "projected": st.get("projected"),
        "projected_linear": st.get("projected_linear"),
        "status": st.get("status"),
        "rate": st.get("rate"),
        "eta_100": st.get("eta_100"),
        "smart": st.get("smart"),
        "renewed": bool(st.get("renewed")),
        "snapshot_ts": snapshot_ts,
    }


def _claude_order(key):
    # sessao, semana geral, janelas por modelo (alfabetico), demais legadas
    if key == "five_hour":
        return (0, key)
    if key == "seven_day":
        return (1, key)
    if key.startswith(limits.MODEL_WINDOW_PREFIX):
        return (2, key)
    return (3, key)


def _quotas(claude_states, codex_states, snapshot_ts) -> list:
    """Contrato unico Claude + Codex: mesma forma para os dois provedores."""
    items = []
    for key in sorted(claude_states, key=_claude_order):
        st = claude_states[key]
        if key.startswith(limits.MODEL_WINDOW_PREFIX):
            product = st.get("label")
            label = f"{product} · 7 dias"
        else:
            product = None
            label = QUOTA_LABELS.get(key) or st.get("label") or key
        items.append(_quota_item("claude", f"claude:{key}", key, label, product,
                                 st.get("window_hours"), st, snapshot_ts))
    for st in codex_states:
        items.append(_quota_item("codex", st["key"], st["key"].split(":", 1)[1],
                                 st["label"], st.get("product"), st.get("window_hours"),
                                 st, st.get("snapshot_ts")))
    return items


def _extra_usage(latest, states, fx, cfg, rt=None):
    """Creditos extras (alem da licenca) de uma conta do Claude."""
    extra = None
    if latest and latest.get("extra_usage"):
        eu = latest["extra_usage"]
        div = cfg.get("credits_divisor", 100) or 1
        extra = {
            "used": (eu["used_credits"] / div) if eu.get("used_credits") is not None else None,
            "limit": (eu["monthly_limit"] / div) if eu.get("monthly_limit") is not None else None,
            # Moeda dos creditos = a que a API informa (a conta pode ser
            # cobrada em BRL ou USD). Sem informacao, assume USD — nunca a
            # moeda de EXIBICAO do painel (cfg["currency"]), que foi o que
            # fazia o painel somar dolar com real.
            "currency": eu.get("currency") or "USD",
        }
        to_brl = (lambda v: v) if extra["currency"] == "BRL" else (lambda v: _brl(v, fx))
        extra["used_brl"] = to_brl(extra["used"])
        extra["limit_brl"] = to_brl(extra["limit"])
        # licenca x extras: mede pelo historico de used_credits dos snapshots
        try:
            series = Ctx.store.extra_credit_series(24, **_kw(rt))
        except Exception:
            series = []
        rate = spent_24h = None
        burning = False
        if len(series) >= 2:
            def _t(s):
                return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
            t_last = _t(series[-1][0])
            uc_last = series[-1][1]
            spent_24h = max(0.0, (uc_last - series[0][1]) / div)
            span_h = (t_last - _t(series[0][0])).total_seconds() / 3600
            if span_h >= 0.5:
                rate = max(0.0, (uc_last - series[0][1]) / div / span_h)
            # "queimando agora" = credito subiu entre os DOIS ultimos snapshots.
            # Comparar so o par mais recente faz a fonte voltar a "licenca" um
            # ciclo de poll apos o reset; o caso "estourado mas ocioso" e coberto
            # pelo cheque de utilizacao >= 100% logo abaixo.
            burning = uc_last - series[-2][1] > 0
        # janela estourada (>=100%) = qualquer requisicao nova ja sai dos extras
        if not burning:
            for st in states.values():
                if (st.get("utilization") or 0) >= 100:
                    burning = True
                    break
        extra.update({"rate_per_hour": rate, "spent_24h": spent_24h,
                      "rate_per_hour_brl": to_brl(rate),
                      "spent_24h_brl": to_brl(spent_24h),
                      "burning": burning})

    return extra


def build_state() -> dict:
    cfg = Ctx.cfg
    fx = fx_rate()
    latest = Ctx.store.latest_state()
    hourly_profile = Ctx.store.hour_of_day_avg()
    states = _claude_states(latest, hourly_profile)
    # /api/state.windows continua com a forma antiga (so chaves classicas com
    # valor numerico): e' o que Tauri e Stream Deck ja publicados esperam.
    windows_out = {k: st for k, st in states.items()
                   if k in LEGACY_WINDOW_KEYS and st.get("utilization") is not None}
    chatgpt = Ctx.codex.state() if Ctx.codex else None
    quotas = _quotas(states, _codex_states(chatgpt), latest["ts"] if latest else None)

    burn = Ctx.store.recent_tokph(2)
    burn_src = Ctx.store.recent_burn_by_source(2)
    dominant = max(burn, key=burn.get) if burn else None
    verdict = (forecast.switch_verdict(
        states, dominant, cfg.get("intended_hours", 2.0),
        target=cfg.get("switch_target"),
        candidates={k for k in (forecast._model_key(m) for m in burn) if k})
        if windows_out else None)

    extra = _extra_usage(latest, states, fx, cfg)

    history = {sc: _with_brl(Ctx.store.scope_summary(sc), fx)
               for sc in ("geral", "mes", "semana", "dia")}

    conta = Ctx.accounts.get(accounts_mod.PRINCIPAL) if Ctx.accounts else {}
    plan = {"selected": cfg.get("plan"), "detected": conta.get("plan"),
            "org_name": conta.get("org_name")}

    return {
        "generated_at": dt.datetime.now(timezone.utc).isoformat(),
        "snapshot_ts": latest["ts"] if latest else None,
        # nomes herdados das versoes com login: os clientes ja publicados (Stream
        # Deck, app nativo) leem estes campos. Hoje "conectada" quer dizer "ha
        # uma leitura do limite que ainda vale".
        "auth_connected": _tem_leitura(states),
        "rate_limited": False,
        "retry_in": 0,
        "last_error": None,
        "last_error_detail": None,
        "limit_source": _fonte(Ctx, latest),
        "statusline": statusline.status(),
        "windows": windows_out,
        "quotas": quotas,
        "switch": verdict,
        "burn_tokph": {k: round(v) for k, v in burn.items()},
        "burn_by_source": {m: {s: round(v) for s, v in d.items()}
                           for m, d in burn_src.items()},
        "dominant_model": dominant,
        "extra_usage": extra,
        "history": history,
        # maquinas que somam no historico (None = recurso desligado)
        "machines": Ctx.sync.info() if Ctx.sync else None,
        "chatgpt": chatgpt,
        "plan": plan,
        "accounts": _accounts_state(fx, chatgpt) if Ctx.accounts else None,
        "update": updates.state(),
        "config": {"refresh_seconds": SCAN_INTERVAL,
                   "intended_hours": cfg.get("intended_hours"),
                   "currency": cfg.get("currency"),
                   "usd_brl": fx,
                   "subscription_brl": cfg.get("subscription_brl"),
                   "chatgpt_subscription_brl": cfg.get("chatgpt_subscription_brl"),
                   "layout": cfg.get("layout"),
                   "theme": cfg.get("theme") or "auto",
                   "chatgpt_extra_brl": cfg.get("chatgpt_extra_brl") if cfg.get("chatgpt_extra_month") == dt.datetime.now().strftime("%Y-%m") else None},
    }


def _tem_leitura(states) -> bool:
    return any(st.get("utilization") is not None for st in states.values())


def _fonte(rt, latest):
    """De onde veio a ultima leitura. Depois de reiniciar, deduz: so' a linha de
    status traz o horario de renovacao."""
    if not latest:
        return None
    return rt.source or ("terminal" if any(w.get("resets_at") for w in latest["windows"].values()) else "app")


def _account_summary(acc, fx=None, chatgpt=None, full=True):
    """Uma conta no formato unico do painel, Stream Deck e app nativo."""
    out = {"id": acc["id"], "provider": acc["provider"], "name": acc["name"],
           "app": acc.get("app"),
           "price_brl": acc.get("price_brl"),
           "price_kind": acc.get("price_kind", "proprio"),
           "price_unknown": bool(acc.get("price_unknown")),
           "extra_brl": accounts_mod.extras_do_mes(acc),
           "app_name": os.path.basename(acc["app"])[:-4] if (acc.get("app") or "").endswith(".app")
           else (os.path.basename(acc["app"]) if acc.get("app") else None)}
    if acc["provider"] == "claude":
        rt = Ctx.accounts.runtime(acc["id"])
        latest = Ctx.store.latest_state(**_kw(rt))
        states = _claude_states(latest, Ctx.store.hour_of_day_avg(), rt) if full else {}
        lida = _tem_leitura(states) if full else bool(latest)
        out.update({
            "connected": lida,
            "has_token": lida,  # nome antigo, lido pelo Stream Deck e app nativo
            "rate_limited": False,
            "last_error": None,
            "org": acc.get("org"),
            "email": acc.get("email"),
            "org_name": acc.get("org_name"),
            "plan": acc.get("plan"),
            "limit_source": _fonte(rt, latest),
            "snapshot_ts": latest["ts"] if latest else None,
            "quotas": [],
        })
        if full:
            out["quotas"] = _quotas(states, [], out["snapshot_ts"])
            out["extra_usage"] = _extra_usage(latest, states, fx, Ctx.cfg, rt)
    else:
        cg = chatgpt if chatgpt is not None else (Ctx.codex.state() if (full and Ctx.codex) else None)
        limits_cg = (cg or {}).get("limits") or []
        out.update({
            "connected": bool(limits_cg),
            "has_token": bool(limits_cg),
            "rate_limited": False,
            "last_error": None,
            "email": None,
            "plan": (limits_cg[0].get("plan_type") if limits_cg else None),
            "snapshot_ts": (limits_cg[0].get("snapshot_ts") if limits_cg else None),
            "quotas": _quotas({}, _codex_states(cg), None) if (full and cg) else [],
        })
    return out


def _accounts_state(fx=None, chatgpt=None, full=True):
    return [_account_summary(a, fx, chatgpt, full) for a in Ctx.accounts.accounts]


# --- limites -----------------------------------------------------------------

def registra_limite(src, windows, ts, origem, log=print):
    """Grava uma leitura do limite na conta certa. Devolve a conta, ou None se
    ainda nao da para saber de quem e'."""
    if not windows:
        return None
    with _limits_lock:
        acc = Ctx.accounts.account_for(src)
        if acc is None:
            return None
        rt = Ctx.accounts.runtime(acc["id"])
        anterior = Ctx.store.latest_state(**_kw(rt))
        ant_ts = limits.parse_ts(anterior["ts"]) if anterior else None
        if ant_ts is not None and ts <= ant_ts:
            return acc  # ja temos coisa mais nova
        junto = limits.juntar(anterior, windows, ts)
        if junto:
            Ctx.store.insert_snapshot({"windows": junto}, when=ts, **_kw(rt))
            rt.source = origem
        return acc


_apps_vistos = {}


def le_aplicativos(log=print):
    """Le o historico de limite dos aplicativos do Claude deste computador."""
    achadas = limits.from_apps()
    perfil = limits.terminal_profile()
    for a in achadas:
        if perfil and perfil["org"] == a["org"]:
            a.update({k: v for k, v in perfil.items() if v})
        # reprocessa quando a leitura e' nova ou quando a conta acabou de ser escolhida
        dona = Ctx.accounts.by_org(a["org"])
        chave = (a["ts"], dona["id"] if dona else None, a.get("plan"))
        if _apps_vistos.get(a["org"]) == chave:
            continue
        # todas as guardadas, nao so' a ultima: o grafico de 48 horas ja nasce
        # preenchido, e nada se perde se o painel ficou fechado
        for ts, janelas in a["samples"]:
            acc = registra_limite(a, janelas, ts, "app", log)
            if acc is None:
                break
        _apps_vistos[a["org"]] = (a["ts"], acc["id"] if acc else None, a.get("plan"))
    return achadas


def fontes_encontradas():
    """Contas vistas neste computador, para a pessoa ligar a um nome."""
    out = {}
    for a in limits.from_apps():
        out[a["org"]] = {"org": a["org"], "app": a["app"], "email": None,
                         "week": (a["windows"].get("seven_day") or {}).get("utilization")}
    p = limits.terminal_profile()
    if p:
        out.setdefault(p["org"], {"org": p["org"], "app": "Terminal", "email": None})
        out[p["org"]]["email"] = p.get("email")
    for f in out.values():
        dona = Ctx.accounts.by_org(f["org"])
        f["account"] = dona["id"] if dona else None
        f["email"] = f["email"] or (dona or {}).get("email")
    return list(out.values())


def _logins_antigos():
    """Arquivos de login que versoes ate' a 5.x guardavam. Nao sao mais lidos;
    o painel oferece apagar."""
    if not Ctx.data_dir:
        return []
    import glob
    nomes = [os.path.join(Ctx.data_dir, "token.json"), os.path.join(HERE, "token.json")]
    nomes += glob.glob(os.path.join(Ctx.data_dir, "accounts", "*", "token.json"))
    return [n for n in nomes if os.path.isfile(n)]


SCAN_INTERVAL = 10  # scan incremental frequente para o total "quase em tempo real"


def scan_once(log=lambda *a: None):
    Ctx.store.scan(log=log)
    le_aplicativos(log)
    if Ctx.codex:
        Ctx.codex.scan()
        Ctx.codex.record_limits()
    if Ctx.sync:
        Ctx.sync.run_once()  # publica no maximo 1x/min; le as outras sempre


def scan_loop():
    while True:
        time.sleep(SCAN_INTERVAL)
        try:
            scan_once()
        except Exception as e:
            print(f"[scan_loop] {e}")


def rede_loop():
    """As duas unicas consultas de rede do painel, ambas publicas e sem dado da
    pessoa: cotacao do dolar e aviso de versao nova."""
    while True:
        try:
            refresh_fx()
            updates.check(log=print)
        except Exception as e:
            print(f"[rede_loop] {e}")
        time.sleep(300)


_sync_lock = threading.Lock()


def liga_soma(pasta, nome):
    pasta, nome = machines.prepara_pasta(pasta, nome)
    with _sync_lock:
        Ctx.cfg.update(sync_dir=pasta, machine_name=nome)
        save_config(Ctx.cfg)
        Ctx.sync = machines.MachineSync(Ctx.store, Ctx.codex, pasta, nome)
        Ctx.sync.run_once(force=True)


def desliga_soma():
    with _sync_lock:
        antiga, Ctx.sync = Ctx.sync, None
        Ctx.cfg["sync_dir"] = None
        save_config(Ctx.cfg)
        if antiga:
            antiga.desligar()


# --- HTTP handler ------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # --- quem pode falar com o painel ------------------------------------
    # O servidor so' escuta em 127.0.0.1, mas o NAVEGADOR da propria maquina
    # e' uma porta de entrada: uma pagina qualquer pode mandar POST para
    # localhost:8090 (CSRF) e, com DNS rebinding, ate' ler as respostas.
    # Host fora da lista = 403 em tudo; Origin de outro site = 403 no que
    # muda estado. Clientes sem Origin (Stream Deck, app nativo, curl) passam.

    def _hosts_permitidos(self):
        host, port = self.server.server_address[:2]
        ok = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
        if host not in ("127.0.0.1", "0.0.0.0", "::", "localhost"):
            ok.add(f"{host}:{port}")
        return ok

    def _recusa(self, escrita):
        """None se pode seguir; senao o motivo ('host' ou 'origin')."""
        permitidos = self._hosts_permitidos()
        if (self.headers.get("Host") or "").strip().lower() not in permitidos:
            return "host"
        origin = self.headers.get("Origin")
        if escrita and origin is not None:
            o = origin.strip().lower().rstrip("/")
            if not (o.startswith("http://") and o[len("http://"):] in permitidos):
                return "origin"
        return None

    def _guarda(self, escrita=False) -> bool:
        motivo = self._recusa(escrita)
        if motivo:
            self._send(403, _json({"error": "origem nao permitida", "motivo": motivo}))
            return False
        return True

    def _serve_dist(self, urlpath):
        """Serve o build do React (web/dist) com fallback SPA para index.html."""
        rel = urlpath.lstrip("/") or "index.html"
        full = os.path.normpath(os.path.join(WEB_DIST, rel))
        # protege contra path traversal: comparar prefixo sem separador deixava
        # passar qualquer pasta irma cujo nome comece com "dist"
        try:
            dentro = os.path.commonpath([WEB_DIST, full]) == os.path.normpath(WEB_DIST)
        except ValueError:
            dentro = False
        if not dentro:
            self._send(403, "forbidden", "text/plain")
            return
        if not os.path.isfile(full):
            full = os.path.join(WEB_DIST, "index.html")  # fallback SPA
        if not os.path.isfile(full):
            self._send(404, "Build nao encontrado. Rode: npm --prefix web run build",
                       "text/plain")
            return
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text") or "javascript" in ctype or "json" in ctype:
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)

    def do_GET(self):
        p = self.path.split("?")[0]
        if not self._guarda():
            return
        try:
            if p == "/api/health":
                self._send(200, _json({"app": "ai-usage", "protocol": 1,
                                       "version": updates.current_version(),
                                       "features": ["quotas", "brl", "label", "update", "machines", "no-login"],
                                       "db": Ctx.db_path}))
            elif p == "/api/state":
                self._send(200, _json(build_state()))
            elif p == "/api/total":
                self._send(200, _json(_with_brl(Ctx.store.total_summary(), fx_rate())))
            elif p == "/api/history":
                fx = fx_rate()
                out = {
                    "snapshots": Ctx.store.snapshot_history(48),
                    "daily": [dict(d, cost_brl=_brl(d.get("cost"), fx))
                              for d in Ctx.store.daily_series(Ctx.cfg.get("daily_days", 30))],
                    "hour_of_day": Ctx.store.hour_of_day_avg(),
                    "heatmap": [dict(c, avg_cost_brl=_brl(c.get("avg_cost"), fx))
                                for c in Ctx.store.heatmap_data()],
                }
                self._send(200, _json(out))
            elif p == "/auth/start":
                self._send(410, _json({"error": "esta versão não tem login: abra o painel"}))
            elif p == "/api/accounts":
                self._send(200, _json({
                    "accounts": _accounts_state(fx_rate()),
                    "apps": accounts_mod.list_apps(),
                    "onboarded": Ctx.accounts.onboarded,
                    "found": fontes_encontradas(),
                    "old_login": len(_logins_antigos()),
                }))
            elif p.startswith("/api/accounts/") and p.endswith("/icon"):
                acc = Ctx.accounts.get(p.split("/")[3])
                png = Ctx.hw.app_icon(acc["app"]) if acc and acc.get("app") and Ctx.hw else None
                if png:
                    self._send(200, png, "image/png")
                else:
                    self._send(404, _json({"error": "sem icone"}))
            elif p == "/api/returns":
                self._send(200, _json(returns_period(self._query())))
            elif p == "/api/usage":
                self._send(200, _json(usage_period(self._query())))
            elif p == "/api/machines":
                self._send(200, _json({
                    "sync": Ctx.sync.info() if Ctx.sync else None,
                    "name": Ctx.cfg.get("machine_name") or machines.default_machine_name(),
                    "suggestions": machines.pastas_sugeridas(),
                    "locked": bool(os.environ.get("AI_USAGE_SYNC_DIR"))}))
            elif p == "/api/hardware":
                self._send(200, _json(Ctx.hw.state() if Ctx.hw else {"available": False}))
            else:
                self._serve_dist(p)  # SPA React (web/dist)
        except Exception:
            # o traceback (caminhos, usuario) fica no log, nao na resposta
            print(f"[http] erro em GET {p}:\n{traceback.format_exc()}")
            self._send(500, _json({"error": "erro interno do painel; veja o log"}))

    def _query(self):
        import urllib.parse as up
        q = up.parse_qs(up.urlparse(self.path).query)
        return {k: v[0] for k, v in q.items() if v}

    CORPO_MAX = 64 * 1024

    def _corpo_json(self):
        """Le o corpo como JSON estrito. Devolve (body, erro)."""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype not in ("application/json", ""):
            return None, (415, "envie JSON (Content-Type: application/json)")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None, (400, "Content-Length invalido")
        if length < 0 or length > self.CORPO_MAX:
            return None, (413, "corpo grande demais")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json_loads_estrito(raw or b"{}"), None
        except ValueError as e:
            return None, (400, f"JSON invalido: {e}")

    def do_POST(self):
        p = self.path.split("?")[0]
        if not self._guarda(escrita=True):
            return
        try:
            self._post(p)
        except Exception:
            print(f"[http] erro em POST {p}:\n{traceback.format_exc()}")
            self._send(500, _json({"error": "erro interno do painel; veja o log"}))

    def _post(self, p):
        if p.startswith("/api/accounts") or p == "/api/onboarded":
            self._post_accounts(p)
            return
        if p == "/api/config":
            body, erro = self._corpo_json()
            if erro:
                self._send(erro[0], _json({"error": erro[1]}))
                return
            mudancas, erro = valida_config(body)
            if erro:
                self._send(400, _json({"error": erro}))
                return
            Ctx.cfg.update(mudancas)
            if "chatgpt_extra_brl" in mudancas:
                Ctx.cfg["chatgpt_extra_month"] = dt.datetime.now().strftime("%Y-%m")
            save_config(Ctx.cfg)
            self._send(200, _json({"ok": True, "config": Ctx.cfg}))
        elif p == "/api/refresh":
            _apps_vistos.clear()
            scan_once()
            self._send(200, _json({"ok": True}))
        elif p == statusline.ROTA:
            self._recebe_statusline()
        elif p in ("/api/statusline", "/api/machines", "/api/old-login/delete"):
            self._post_ligacoes(p)
        else:
            self._send(404, "not found", "text/plain")


    def _recebe_statusline(self):
        """O Claude Code entrega o JSON da linha de status; a resposta e' o que
        aparece no rodape do terminal. Nunca devolve erro para la'."""
        texto = ""
        body, erro = self._corpo_json()
        if not erro:
            janelas = limits.from_statusline(body)
            texto = limits.statusline_text(janelas)
            perfil = limits.terminal_profile()
            if janelas and perfil:
                registra_limite(dict(perfil, app="Terminal"), janelas, time.time(), "terminal")
        self._send(200, texto, "text/plain; charset=utf-8")

    def _post_ligacoes(self, p):
        """O que a pessoa liga e desliga em Configuracoes."""
        body, erro = self._corpo_json()
        if erro or not isinstance(body, dict):
            erro = erro or (400, "corpo precisa ser um objeto JSON")
            self._send(erro[0], _json({"error": erro[1]}))
            return
        try:
            if p == "/api/statusline":
                if body.get("on"):
                    statusline.ligar(self.server.server_address[1], Ctx.data_dir)
                else:
                    statusline.desligar(Ctx.data_dir)
                self._send(200, _json({"ok": True, "statusline": statusline.status()}))
            elif p == "/api/machines":
                if os.environ.get("AI_USAGE_SYNC_DIR"):
                    raise ValueError("a pasta está fixada por AI_USAGE_SYNC_DIR neste computador")
                if body.get("off"):
                    desliga_soma()
                else:
                    liga_soma(body.get("dir"), body.get("name"))
                self._send(200, _json({"ok": True, "sync": Ctx.sync.info() if Ctx.sync else None}))
            else:
                for arq in _logins_antigos():
                    os.remove(arq)
                self._send(200, _json({"ok": True}))
        except ValueError as e:
            self._send(400, _json({"error": str(e)}))
        except OSError as e:
            print(f"[http] {p}: {e}")
            self._send(400, _json({"error": "o computador não deixou gravar esse arquivo"}))

    def _post_accounts(self, p):
        body, erro = self._corpo_json()
        if erro:
            self._send(erro[0], _json({"error": erro[1]}))
            return
        if not isinstance(body, dict):
            self._send(400, _json({"error": "corpo precisa ser um objeto JSON"}))
            return
        am = Ctx.accounts
        partes = p.strip("/").split("/")  # api, accounts, <id>, <acao>
        try:
            if p == "/api/onboarded":
                am.onboarded = bool(body.get("done", True))
                am.save()
                self._send(200, _json({"ok": True}))
            elif p == "/api/accounts/terminal":
                aid = body.get("id")
                if not am.get(aid) or am.get(aid)["provider"] != "claude":
                    raise ValueError("escolha uma conta do Claude")
                am.terminal_account = aid
                am.save()
                self._send(200, _json({"ok": True}))
            elif p == "/api/accounts/reorder":
                ids = body.get("ids")
                if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                    raise ValueError("ids precisa ser uma lista")
                am.reorder(ids)
                self._send(200, _json({"ok": True}))
            elif len(partes) == 3:
                acc = am.update(partes[2], body)
                self._send(200, _json({"ok": True, "account": _account_summary(acc, full=False)}))
            elif len(partes) == 4:
                aid, acao = partes[2], partes[3]
                acc = am.get(aid)
                if not acc:
                    raise KeyError(aid)
                if acao == "source":
                    antes = acc.get("org")
                    am.link(aid, body.get("org"))
                    if antes and antes != body.get("org"):
                        Ctx.store.clear_snapshots(aid)  # eram de outra conta
                    _apps_vistos.clear()
                    le_aplicativos()
                    self._send(200, _json({"ok": True}))
                elif acao == "delete":
                    am.remove(aid)
                    self._send(200, _json({"ok": True}))
                elif acao == "open":
                    if not acc.get("app"):
                        raise ValueError("escolha no painel qual aplicativo abre esta conta")
                    accounts_mod.open_app(acc["app"])
                    self._send(200, _json({"ok": True}))
                else:
                    self._send(404, _json({"error": "acao desconhecida"}))
            else:
                self._send(404, _json({"error": "rota desconhecida"}))
        except KeyError:
            self._send(404, _json({"error": "conta nao encontrada"}))
        except ValueError as e:
            self._send(400, _json({"error": str(e)}))


PERIODOS = ("dia", "24h", "7d", "semana", "mes", "geral")


def returns_period(q):
    """Retorno de cada conta: o que o uso dela custaria na API x o que se paga.

    Claude: cada sessao vai para a conta cujo app a abriu (claude_sessions);
    sessoes do terminal e scripts contam para `terminal_account`. Science vai
    para a principal (usa o mesmo login). ChatGPT: todo o uso do Codex desta
    maquina e' da conta do Codex. So' esta maquina."""
    period = q.get("period") if q.get("period") in PERIODOS else "mes"
    fx = fx_rate()
    am = Ctx.accounts
    claude = am.claude_accounts()
    por_ids = {}
    for a in claude:
        if a.get("org"):
            por_ids[a["org"]] = a["id"]
    mapa = Ctx.sessions.get()
    terminal = am.terminal_account if am.get(am.terminal_account) else accounts_mod.PRINCIPAL
    soma = {a["id"]: {"tokens": 0, "cost_usd": 0.0, "sessions": set(), "from_terminal": 0}
            for a in am.accounts}
    sem_conta = {"tokens": 0, "cost_usd": 0.0}
    for row in Ctx.store.session_costs(period):
        if row["source"] == "science":
            dono = accounts_mod.PRINCIPAL
        else:
            ids = mapa.get(row["session"] or "")
            dono = por_ids.get(ids[1]) if ids else None
            if ids and not dono:
                # sessao de um app cuja conta nao esta no painel
                sem_conta["tokens"] += row["tokens"]; sem_conta["cost_usd"] += row["cost"]
                continue
            if not dono:
                dono = terminal
                soma[dono]["from_terminal"] += row["tokens"]
        s_ = soma[dono]
        s_["tokens"] += row["tokens"]; s_["cost_usd"] += row["cost"]
        if row["session"]:
            s_["sessions"].add(row["session"])
    cdx = Ctx.codex.period_summary(period, local_only=True) if Ctx.codex else None
    out = []
    for a in am.accounts:
        s_ = soma[a["id"]]
        if a["provider"] == "codex":
            tokens = (cdx or {}).get("total_tokens") or 0
            usd = (cdx or {}).get("equivalent_usd") or 0.0
            parcial = bool((cdx or {}).get("unpriced_tokens"))
            extra_api = None
        else:
            tokens, usd, parcial = s_["tokens"], s_["cost_usd"], False
            latest = Ctx.store.latest_state(**_kw(am.runtime(a["id"])))
            eu = _extra_usage(latest, {}, fx, Ctx.cfg, am.runtime(a["id"])) if latest else None
            extra_api = (eu or {}).get("used_brl")
        equiv = _brl(usd, fx)
        price = None if a.get("price_unknown") else a.get("price_brl")
        extras = None if a.get("price_unknown") else accounts_mod.extras_do_mes(a)
        pago = None if price is None else price + (extras or 0) + (extra_api or 0)
        out.append({"id": a["id"], "name": a["name"], "provider": a["provider"],
                    "tokens": tokens, "equivalent_usd": usd, "equivalent_brl": equiv,
                    "price_brl": price, "extras_brl": extras,
                    "price_kind": a.get("price_kind", "proprio"),
                    "price_unknown": bool(a.get("price_unknown")), "extra_credits_brl": extra_api,
                    "paid_brl": pago, "ratio": (equiv / pago) if equiv is not None and pago else None,
                    "partial": parcial, "sessions": len(s_["sessions"]),
                    "terminal_tokens": s_["from_terminal"]})
    precos = [r["paid_brl"] for r in out if r["paid_brl"] is not None]
    equivs = [r["equivalent_brl"] for r in out if r["equivalent_brl"] is not None]
    return {"period": period, "accounts": out, "terminal_account": terminal,
            "unknown": {"tokens": sem_conta["tokens"], "equivalent_brl": _brl(sem_conta["cost_usd"], fx)},
            "total_paid_brl": sum(precos) if precos else None,
            "total_equivalent_brl": sum(equivs) if equivs else None,
            "usd_brl": fx}


def usage_period(q):
    """Consumo de tokens num periodo. Por padrao so' desta maquina: o consumo
    e' medido nos registros locais; as janelas de limite e' que sao da conta."""
    period = q.get("period") if q.get("period") in PERIODOS else "dia"
    local = q.get("scope", "local") != "all"
    fx = fx_rate()
    claude = _with_brl(Ctx.store.scope_summary(period, local_only=local), fx)
    codex = None
    if Ctx.codex:
        codex = Ctx.codex.period_summary(period, local_only=local)
        codex["equivalent_brl"] = _brl(codex.get("equivalent_usd"), fx)
    total_tokens = (claude.get("total_tokens") or 0) + ((codex or {}).get("total_tokens") or 0)
    total_usd = (claude.get("total_cost") or 0) + ((codex or {}).get("equivalent_usd") or 0)
    return {"period": period, "scope": "local" if local else "all",
            "machine": (Ctx.sync.name if Ctx.sync else None) or _hostname(),
            "claude": claude, "codex": codex,
            "total_tokens": total_tokens, "total_usd": total_usd,
            "total_brl": _brl(total_usd, fx), "usd_brl": fx}


def _hostname():
    import socket
    return socket.gethostname().split(".")[0]


# --- config + run ------------------------------------------------------------

DATA_DIR = os.environ.get("AI_USAGE_DATA_DIR", HERE)
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")  # recalculado em run()
DEFAULTS = {"port": 8090, "currency": "BRL",
            "credits_divisor": 100, "intended_hours": 2.0, "daily_days": 30,
            "open_browser": True,
            "usd_brl": None,  # None = cotacao automatica (AwesomeAPI, cache 1h)
            "subscription_brl": None,  # valor mensal da licenca (R$), p/ balanço
            "chatgpt_subscription_brl": None,  # assinatura ChatGPT; comparacao por uso da cota
            "plan": None,  # id da licenca (pro, max_5x, ...); None = usar a detectada
            # pasta compartilhada entre as maquinas da conta (Syncthing etc.);
            # None = so' esta maquina. machine_name None = nome do computador
            "sync_dir": None, "machine_name": None,
            "theme": "auto"}  # claro, escuro ou o do sistema


def _local_dir():
    """Pasta de dados DESTA maquina (banco, token, contas e config)."""
    if os.environ.get("AI_USAGE_DATA_DIR"):
        return DATA_DIR
    base = (os.environ.get("LOCALAPPDATA")
            or os.path.join(os.path.expanduser("~"), ".local", "share"))
    return os.path.join(base, "claude-usage")


def _config_path():
    """A config fica na pasta local, nao no clone: o clone pode estar numa
    pasta sincronizada entre maquinas, e ai uma maquina passava a usar o nome
    e a pasta de sincronizacao da outra. Na primeira subida, copia a config
    antiga do clone, descartando sync_dir que nao existe nesta maquina."""
    if os.environ.get("AI_USAGE_DATA_DIR"):
        return os.path.join(DATA_DIR, "config.json")
    d = _local_dir()
    novo = os.path.join(d, "config.json")
    legado = os.path.join(HERE, "config.json")
    if not os.path.exists(novo) and os.path.exists(legado):
        try:
            os.makedirs(d, exist_ok=True)
            with open(legado, encoding="utf-8") as f:
                old = json.load(f)
            sd = old.get("sync_dir")
            if sd and not (os.path.isabs(sd) and os.path.isdir(sd)):
                old.pop("sync_dir", None)
                old.pop("machine_name", None)
            with open(novo, "w", encoding="utf-8") as f:
                json.dump(old, f, indent=2, ensure_ascii=False)
            print(f"[painel] config copiada de {legado} para {novo}")
        except (OSError, ValueError) as e:
            print(f"[painel] nao consegui copiar a config antiga: {e}")
    return novo


def load_config():
    global CONFIG_PATH
    CONFIG_PATH = _config_path()
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except OSError:
        pass


def _db_path():
    """O sqlite precisa de disco local: rodar o painel de dentro de um drive
    sincronizado (Google Drive etc.) deixa cada write segurando o lock por
    segundos e o /api/state estoura o timeout dos clientes (Stream Deck)."""
    if os.environ.get("AI_USAGE_DATA_DIR"):
        return os.path.join(DATA_DIR, "painel.db")
    base = (os.environ.get("LOCALAPPDATA")
            or os.path.join(os.path.expanduser("~"), ".local", "share"))
    d = os.path.join(base, "claude-usage")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        return os.path.join(HERE, "painel.db")
    path = os.path.join(d, "painel.db")
    legacy = os.path.join(HERE, "painel.db")
    if not os.path.exists(path) and os.path.exists(legacy):
        try:
            shutil.copy2(legacy, path)
        except OSError:
            pass
    return path


def _migra_precos():
    """Os valores antigos (uma mensalidade por provedor, na config) viram o
    preco da conta principal do Claude e da conta do ChatGPT."""
    am, cfg = Ctx.accounts, Ctx.cfg
    mudou = False
    for aid, chave in ((accounts_mod.PRINCIPAL, "subscription_brl"),
                       (accounts_mod.CODEX, "chatgpt_subscription_brl")):
        acc = am.get(aid)
        if acc and acc.get("price_brl") is None and cfg.get(chave) is not None:
            acc["price_brl"] = float(cfg[chave]); mudou = True
    cdx = am.get(accounts_mod.CODEX)
    if cdx and cdx.get("extra_brl") is None and cfg.get("chatgpt_extra_brl") is not None:
        cdx["extra_brl"] = float(cfg["chatgpt_extra_brl"])
        cdx["extra_month"] = cfg.get("chatgpt_extra_month"); mudou = True
    if mudou:
        am.save()


def run(desktop=False, port=None, collect=True):
    Ctx.cfg = load_config()
    if desktop:
        Ctx.cfg.update(host="127.0.0.1", port=port or 8090, open_browser=False)
    Ctx.db_path = _db_path()
    Ctx.store = store_mod.Store(Ctx.db_path)
    Ctx.codex = codex_usage.CodexUsage(Ctx.db_path)
    print(f"[painel] banco em {Ctx.db_path}")
    print(f"[painel] config em {CONFIG_PATH}")
    Ctx.data_dir = os.path.dirname(Ctx.db_path)
    Ctx.accounts = accounts_mod.AccountManager(Ctx.data_dir, Ctx)
    Ctx.hw = hwmon.HardwareMonitor(HERE)
    _migra_precos()
    sync_dir = os.environ.get("AI_USAGE_SYNC_DIR") or Ctx.cfg.get("sync_dir")
    if sync_dir:
        Ctx.sync = machines.MachineSync(
            Ctx.store, Ctx.codex, sync_dir,
            os.environ.get("AI_USAGE_MACHINE") or Ctx.cfg.get("machine_name"))

    def initialize():
        threading.Thread(target=Ctx.store.backfill_sessions, daemon=True).start()
        threading.Thread(target=rede_loop, daemon=True).start()
        try:
            scan_once()
            if Ctx.sync:
                Ctx.sync.run_once(force=True)
        except Exception as e:
            print(f"[painel] primeira leitura incompleta: {e}")
        threading.Thread(target=scan_loop, daemon=True).start()

    if collect:
        if desktop:
            threading.Thread(target=initialize, daemon=True).start()
        else:
            initialize()

    port = int(Ctx.cfg.get("port", 8090))
    host = Ctx.cfg.get("host", "127.0.0.1")
    httpd = ThreadingHTTPServer((host, port), Handler)
    url = f"http://localhost:{port}"
    print(f"[painel] rodando em {url}")
    # so' abre o navegador no primeiro uso (o primeiro acesso nao foi concluido);
    # reinicios do servico nunca devem abrir guia no meio do trabalho
    if Ctx.cfg.get("open_browser") and not (Ctx.accounts and Ctx.accounts.onboarded):
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass
    httpd.serve_forever()


if __name__ == "__main__":
    run()
