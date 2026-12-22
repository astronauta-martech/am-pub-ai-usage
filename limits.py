"""
limits.py — o limite do Claude, sem login e sem credencial.

O painel nunca pede login, nunca abre credencial e nunca pergunta nada aos
servidores da Anthropic. Ele so' le o que os programas do Claude ja entregam
neste computador:

1. "terminal": o Claude Code manda o uso do limite para a linha de status dele
   (campo `rate_limits`, documentado em code.claude.com/docs/en/statusline).
   Com a linha ligada (statusline.py), cada resposta do Claude atualiza o
   painel. Traz o horario de renovacao.
2. "app": o aplicativo do Claude guarda num arquivo proprio
   (plan-usage-history.json) as porcentagens que ele mesmo consultou. Nao traz
   o horario de renovacao e so' muda quando o aplicativo consulta.

O arquivo do aplicativo e' interno dele e pode mudar de forma: tudo aqui e'
validado, e o que nao for reconhecido e' ignorado.
"""

import datetime as dt
import glob
import json
import math
import os

from claude_sessions import app_dirs

# Janelas "classicas": as unicas que entram em /api/state.windows, porque os
# clientes ja publicados (Stream Deck) so' conhecem estas.
LEGACY_WINDOW_KEYS = ("five_hour", "seven_day", "seven_day_sonnet", "seven_day_opus")
WINDOW_LABELS = {
    "five_hour": "Sessão (5h)",
    "seven_day": "Semana (7d)",
    "seven_day_sonnet": "Sonnet (7d)",
    "seven_day_opus": "Opus (7d)",
}
# Janelas por modelo gravadas por versoes antigas do painel no banco.
MODEL_WINDOW_PREFIX = "seven_day_model:"
APP_KEYS = {"fh": "five_hour", "sd": "seven_day"}
ARQUIVO_MAX = 4 * 1024 * 1024
MESMA_JANELA_S = 300  # resets_at varia alguns segundos entre leituras


def window_hours_for(key: str) -> int:
    """Duracao da janela em horas, pelo nome da chave."""
    return 5 if key.startswith("five_hour") else 7 * 24


def _pct(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return float(v) if 0 <= v <= 1000 else None


def _iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(s):
    """ISO -> segundos desde 1970 (None se nao der)."""
    try:
        d = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)).timestamp()


def _janela(key, util, resets_at=None):
    return {"utilization": util, "resets_at": resets_at, "label": WINDOW_LABELS[key],
            "window_hours": window_hours_for(key)}


# --- fonte 1: linha de status do Claude Code ---------------------------------

def from_statusline(payload) -> dict:
    """Janelas do JSON que o Claude Code entrega a' linha de status. So' o campo
    rate_limits e' lido; pasta, conversa e custo da sessao sao descartados."""
    out = {}
    rl = payload.get("rate_limits") if isinstance(payload, dict) else None
    for key in ("five_hour", "seven_day"):
        w = rl.get(key) if isinstance(rl, dict) else None
        if not isinstance(w, dict):
            continue
        util, reset = _pct(w.get("used_percentage")), _pct_reset(w.get("resets_at"))
        if util is not None and reset is not None:
            out[key] = _janela(key, util, _iso(reset))
    return out


def _pct_reset(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return float(v) if 1.6e9 < v < 4.1e9 else None


def statusline_text(windows) -> str:
    """O que aparece no rodape do terminal: '5h 68% · 7d 44%'."""
    nomes = (("five_hour", "5h"), ("seven_day", "7d"))
    return " · ".join(f"{n} {round(windows[k]['utilization'])}%" for k, n in nomes if k in windows)


# --- fonte 2: historico do aplicativo do Claude ------------------------------

def _le_json(path):
    if os.path.getsize(path) > ARQUIVO_MAX:
        raise ValueError("arquivo grande demais")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def app_name(pasta) -> str:
    return os.path.basename(pasta.rstrip("/\\")) or "Claude"


def from_apps(dirs=None) -> list:
    """Ultima leitura de cada organizacao em cada aplicativo do Claude:
    [{"org", "acct", "app", "ts", "windows", "samples"}], da mais nova para a mais
    velha. `samples` traz todas as leituras guardadas, em ordem de tempo."""
    por_org, todas = {}, {}
    for d in (app_dirs() if dirs is None else dirs):
        try:
            data = _le_json(os.path.join(d, "plan-usage-history.json"))
        except (OSError, ValueError):
            continue
        amostras = data.get("samples") if isinstance(data, dict) else None
        for s in amostras if isinstance(amostras, list) else []:
            if not isinstance(s, dict) or not isinstance(s.get("u"), dict):
                continue
            t, org = s.get("t"), s.get("org")
            if isinstance(t, bool) or not isinstance(t, (int, float)) or not isinstance(org, str) or not org:
                continue
            ts = t / 1000
            if not 1.6e9 < ts < 4.1e9:
                continue
            w = {k: _janela(k, _pct(s["u"].get(c))) for c, k in APP_KEYS.items()
                 if _pct(s["u"].get(c)) is not None}
            if w:
                todas.setdefault(org, []).append((ts, w))
            if w and (org not in por_org or ts > por_org[org]["ts"]):
                por_org[org] = {"org": org, "acct": _conta_da_org(d, org), "app": app_name(d),
                                "ts": ts, "windows": w}
    for org, a in por_org.items():
        a["samples"] = sorted(todas[org], key=lambda x: x[0])
    return sorted(por_org.values(), key=lambda x: -x["ts"])


def _conta_da_org(app_dir, org):
    """<app>/claude-code-sessions/<conta>/<org>: a pasta diz de qual conta e'."""
    achados = glob.glob(os.path.join(app_dir, "claude-code-sessions", "*", glob.escape(org)))
    return os.path.basename(os.path.dirname(achados[0])) if achados else None


# --- quem esta usando o Claude Code ------------------------------------------

def claude_dir() -> str:
    return os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude")


def terminal_profile():
    """Conta em uso no Claude Code (nome, e-mail e plano), lida do arquivo de
    preferencias dele. Nao ha credencial nesse arquivo nem ela e' procurada."""
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    path = (os.path.join(os.path.expanduser(base), ".claude.json") if base
            else os.path.expanduser("~/.claude.json"))
    try:
        with open(path, encoding="utf-8") as f:
            o = json.load(f).get("oauthAccount")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(o, dict) or not isinstance(o.get("organizationUuid"), str):
        return None
    txt = lambda k: o.get(k) if isinstance(o.get(k), str) else None
    return {"org": o["organizationUuid"], "acct": txt("accountUuid"), "email": txt("emailAddress"),
            "org_name": txt("organizationName"),
            "plan": plan_id(txt("organizationType"), txt("organizationRateLimitTier"))}


def plan_id(tipo, tier):
    """(organizationType, organizationRateLimitTier) -> id de licenca do painel."""
    tipo, tier = (tipo or "").lower(), (tier or "").lower()
    if "enterprise" in tipo:
        return "enterprise"
    if "team" in tipo:
        # assento com limites estilo Max = premium (Claude Code incluso)
        return "team_premium" if "max" in tier else "team_standard"
    if "max" in tipo or "max" in tier:
        return "max_20x" if "20x" in tier else "max_5x"
    if "pro" in tipo or "pro" in tier:
        return "pro"
    return None


# --- juntar leituras ---------------------------------------------------------

def expirada(key, w, ts, agora) -> bool:
    """A janela ja renovou depois desta leitura? Com horario de renovacao, e'
    so' comparar; sem ele, vale a duracao da janela."""
    reset = parse_ts(w.get("resets_at")) if w.get("resets_at") else None
    if reset is not None:
        return reset <= agora
    return ts is None or agora - ts > window_hours_for(key) * 3600


def juntar(anterior, novas, ts):
    """Combina uma leitura nova com a ultima guardada. Devolve as janelas a
    gravar, ou None quando a leitura nao acrescenta nada.

    - Sessao antiga aberta repete o valor velho: dentro da mesma janela o uso so'
      sobe, entao valor menor e' leitura atrasada.
    - Leitura do aplicativo nao traz o horario de renovacao: aproveita o que a
      linha de status ja informou, se a janela ainda for a mesma."""
    ant = (anterior or {}).get("windows") or {}
    ant_ts = parse_ts(anterior["ts"]) if anterior else None
    out, mudou = {}, False
    for key in set(ant) | set(novas):
        velha, nova = ant.get(key), novas.get(key)
        viva = bool(velha) and velha.get("utilization") is not None and not expirada(key, velha, ant_ts, ts)
        if nova is None:
            # janela por modelo de versao antiga nao tem mais quem a atualize
            if viva and velha.get("resets_at") and key in ("five_hour", "seven_day"):
                out[key] = dict(velha)
            continue
        if viva:
            r_v, r_n = parse_ts(velha.get("resets_at") or ""), parse_ts(nova.get("resets_at") or "")
            if r_v and r_n and r_n < r_v - MESMA_JANELA_S:
                out[key] = dict(velha)  # leitura de uma janela que ja passou
                continue
            mesma = not (r_v and r_n) or abs(r_n - r_v) <= MESMA_JANELA_S
            if mesma and r_v and nova["utilization"] < velha["utilization"]:
                out[key] = dict(velha)
                continue
            if r_n is None and r_v:
                nova = dict(nova, resets_at=velha["resets_at"])
        out[key] = nova
        if not viva or nova["utilization"] != velha["utilization"] \
                or (nova.get("resets_at") and not velha.get("resets_at")):
            mudou = True
    return out if out and (mudou or ant_ts is None or ts - ant_ts >= 60) else None
