"""
demo.py — abre o painel de verdade com dados inventados, para testar a tela e
tirar os prints do README sem encostar em conta nem em registro real.

    python3 docs/demo.py [porta]     padrao: 8098

Cria uma pasta pessoal de mentira (com registros do Claude Code, do aplicativo
do Claude e do Codex) e roda o servidor com HOME apontando para ela.
"""

import datetime as dt
import json
import os
import random
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGORA = time.time()


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def grava(path, linhas):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(x) for x in linhas))


def momentos(rnd, por_dia):
    """Horarios de trabalho dos ultimos 45 dias, mais a ultima hora e meia."""
    for d in range(45, -1, -1):
        dia = dt.datetime.fromtimestamp(AGORA) - dt.timedelta(days=d)
        fator = 0.25 if dia.weekday() >= 5 else 1
        for _ in range(int(por_dia * fator * rnd.uniform(.5, 1.5))):
            h = min(22, max(7, rnd.gauss(14.5, 3.4)))
            ts = dia.replace(hour=int(h), minute=rnd.randrange(60)).timestamp()
            if ts < AGORA:
                yield ts
    for i in range(12):
        yield AGORA - i * 420 - 60


def monta(home):
    rnd = random.Random(7)
    contas = [("conta-pessoal", "org-pessoal-0001", "Claude"), ("conta-trabalho", "org-trabalho-0002", "Claude (Trabalho)")]
    apps = os.path.join(home, "Library", "Application Support")
    pastas = [os.path.join(apps, "Claude"), os.path.join(apps, "Parall", "Claude (Trabalho)")]
    if os.name == "nt":
        pastas = [os.path.join(home, "Roaming", "Claude"), os.path.join(home, "Roaming", "Parall", "Claude (Trabalho)")]
    for n, ((conta, org, _), pasta) in enumerate(zip(contas, pastas)):
        sid = f"sessao-{n}"
        modelos = ["claude-opus-5", "claude-sonnet-5", "claude-sonnet-5", "claude-fable-5-1"] if n == 0 else ["claude-sonnet-5"]
        grava(os.path.join(home, ".claude", "projects", f"projeto-{n}", sid + ".jsonl"), [
            {"type": "assistant", "timestamp": iso(ts), "sessionId": sid, "message": {
                "id": f"m{n}-{i}", "model": rnd.choice(modelos), "usage": {
                    "input_tokens": rnd.randrange(200, 4000), "output_tokens": rnd.randrange(800, 9000),
                    "cache_read_input_tokens": rnd.randrange(60000, 420000),
                    "cache_creation_input_tokens": rnd.randrange(2000, 30000)}}}
            for i, ts in enumerate(sorted(momentos(rnd, 34 if n == 0 else 13)))])
        grava(os.path.join(pasta, "claude-code-sessions", conta, org, f"local_{n}.json"), [{"cliSessionId": sid}])
        amostras = []
        for k in range(46, -1, -1):
            ts = AGORA - k * 3600 - (300 if n == 0 else 2400)
            fase = (ts / 3600 + n * 2) % 5
            amostras.append({"t": ts * 1000, "org": org, "u": {
                "fh": round(fase / 5 * (74 if n == 0 else 40)) if k else (61 if n == 0 else 22),
                "sd": round((46 - k) * (.9 if n == 0 else .5) + (2 if n == 0 else 5))}})
        grava(os.path.join(pasta, "plan-usage-history.json"), [{"version": 2, "samples": amostras}])
    os.makedirs(os.path.join(home, "Library", "Mobile Documents", "com~apple~CloudDocs"), exist_ok=True)
    os.makedirs(os.path.join(home, "Dropbox"), exist_ok=True)
    grava(os.path.join(home, ".claude.json"), [{"oauthAccount": {
        "accountUuid": "conta-pessoal", "organizationUuid": "org-pessoal-0001", "emailAddress": "ana@exemplo.com",
        "organizationType": "claude_max", "organizationRateLimitTier": "default_claude_max_5x"}}])
    linhas = [{"type": "session_meta", "timestamp": iso(AGORA), "payload": {"id": "cx", "model_provider": "openai"}}]
    ts_todos = sorted(momentos(rnd, 16))
    for i, ts in enumerate(ts_todos):
        linhas.append({"type": "turn_context", "payload": {"model": rnd.choice(["gpt-5.5", "gpt-5.6-terra"])}})
        ent = rnd.randrange(60000, 210000)
        linhas.append({"type": "event_msg", "timestamp": iso(ts), "payload": {"type": "token_count",
            "info": {"last_token_usage": {"input_tokens": ent, "cached_input_tokens": int(ent * .85),
                                          "output_tokens": rnd.randrange(500, 6000), "reasoning_output_tokens": 300}},
            "rate_limits": {"limit_id": "codex", "limit_name": "Codex", "plan_type": "plus",
                "primary": {"used_percent": min(88, 6 + i % 40), "window_minutes": 300, "resets_at": ts + 9000},
                "secondary": {"used_percent": round(31 * (i + 1) / len(ts_todos)), "window_minutes": 10080,
                              "resets_at": AGORA + 3.4 * 86400}}}})
    grava(os.path.join(home, ".codex", "sessions", "2026", "demo.jsonl"), linhas)


if __name__ == "__main__":
    porta = int(sys.argv[1]) if len(sys.argv) > 1 else 8098
    home = tempfile.mkdtemp(prefix="ai-usage-demo-")
    monta(home)
    dados = os.path.join(home, "dados")
    os.makedirs(dados)
    with open(os.path.join(dados, "config.json"), "w") as f:
        json.dump({"port": porta, "open_browser": False, "machine_name": "MacBook da Ana"}, f)
    os.environ.update(HOME=home, USERPROFILE=home, APPDATA=os.path.join(home, "Roaming"), AI_USAGE_DATA_DIR=dados)
    for k in ("CLAUDE_CONFIG_DIR", "AI_USAGE_SYNC_DIR", "AI_USAGE_MACHINE", "OneDrive"):
        os.environ.pop(k, None)
    os.chdir(RAIZ)
    os.execv(sys.executable, [sys.executable, os.path.join(RAIZ, "main.py")])
