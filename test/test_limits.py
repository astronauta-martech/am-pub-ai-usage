# -*- coding: utf-8 -*-
"""O limite sem login: linha de status do Claude Code e historico do aplicativo."""
import json, os, sys, tempfile, time, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import limits as L

falhas = []
def check(cond, label):
    print(("  PASS  " if cond else "  FALHA ") + label)
    if not cond: falhas.append(label)

agora = time.time()
def pay(h, d, rh=2, rd=50):
    return {"session_id": "s", "cwd": "/segredo", "rate_limits": {
        "five_hour": {"used_percentage": h, "resets_at": agora + rh * 3600},
        "seven_day": {"used_percentage": d, "resets_at": agora + rd * 3600}}}
w = L.from_statusline(pay(23.5, 41.2))
check(w["five_hour"]["utilization"] == 23.5 and w["seven_day"]["resets_at"].endswith("Z"), "le as duas janelas")
check(L.statusline_text(w) == "5h 24% · 7d 41%", "texto do terminal")
for ruim in (None, [], {}, {"rate_limits": None}, {"rate_limits": {"five_hour": 3}},
             {"rate_limits": {"five_hour": {"used_percentage": "9", "resets_at": 1}}},
             {"rate_limits": {"five_hour": {"used_percentage": 9}}}):
    check(L.from_statusline(ruim) == {}, f"entrada estranha ignorada: {str(ruim)[:50]}")

def snap(w, ha=60): return {"ts": L._iso(agora - ha), "windows": w}
check(L.juntar(None, w, agora) is not None, "primeira leitura entra")
check(L.juntar(snap(w, 5), w, agora) is None, "leitura repetida logo depois nao grava de novo")
velha = L.from_statusline(pay(10, 41.2))
j = L.juntar(snap(w, 90), velha, agora)
check(j["five_hour"]["utilization"] == 23.5, "sessao antiga nao derruba o valor da mesma janela")
j = L.juntar(snap(L.from_statusline(pay(95, 41, rh=-0.1))), L.from_statusline(pay(2, 42, rh=4.9)), agora)
check(j["five_hour"]["utilization"] == 2, "janela renovada: o valor menor vale")
app = {"seven_day": L._janela("seven_day", 50.0)}
j = L.juntar(snap(w, 3600), app, agora)
check(j["seven_day"]["utilization"] == 50 and j["seven_day"]["resets_at"] == w["seven_day"]["resets_at"],
      "leitura do aplicativo aproveita o horario ja conhecido")
modelo = dict(w, **{"seven_day_model:x": {"utilization": 9, "resets_at": w["seven_day"]["resets_at"], "label": "X"}})
check("seven_day_model:x" not in L.juntar(snap(modelo), L.from_statusline(pay(30, 42)), agora), "janela por modelo antiga nao fica congelada")

check(L.expirada("five_hour", {"resets_at": None}, agora - 6 * 3600, agora), "sem horario, 5h vale por 5 horas")
check(not L.expirada("seven_day", {"resets_at": None}, agora - 6 * 3600, agora), "sem horario, 7d ainda vale depois de 6 horas")

raiz = tempfile.mkdtemp(); d = os.path.join(raiz, "Claude"); os.makedirs(os.path.join(d, "claude-code-sessions", "conta-1", "org-1"))
def grava(x): json.dump(x, open(os.path.join(d, "plan-usage-history.json"), "w"))
grava({"version": 2, "samples": [
    {"t": (agora - 900) * 1000, "org": "org-1", "u": {"fh": 5, "sd": 60, "xu": 0, "novo": 1}},
    {"t": (agora - 9000) * 1000, "org": "org-1", "u": {"fh": 1, "sd": 50}},
    {"t": (agora - 100) * 1000, "org": "org-2", "u": {"sd": 3}},
    {"t": "x", "org": "org-3", "u": {"sd": 3}}, 7, {"t": True, "org": "o", "u": {}}]})
a = L.from_apps([d, os.path.join(raiz, "nao-existe")])
check([x["org"] for x in a] == ["org-2", "org-1"], "uma leitura por organizacao, a mais nova")
check(a[1]["windows"]["seven_day"]["utilization"] == 60 and a[1]["acct"] == "conta-1" and a[1]["app"] == "Claude", "conta e aplicativo certos")
for x in ([], {"samples": 3}, {"samples": [{"t": 1, "org": "a", "u": {"fh": 1}}]}):
    grava(x); check(L.from_apps([d]) == [], "formato inesperado do aplicativo: ignora")
open(os.path.join(d, "plan-usage-history.json"), "w").write("{quebrado")
check(L.from_apps([d]) == [], "arquivo pela metade: ignora")

os.environ["CLAUDE_CONFIG_DIR"] = raiz
json.dump({"oauthAccount": {"organizationUuid": "org-1", "emailAddress": "a@b.c", "organizationType": "claude_max",
           "organizationRateLimitTier": "default_claude_max_20x"}}, open(os.path.join(raiz, ".claude.json"), "w"))
p = L.terminal_profile()
check(p["org"] == "org-1" and p["plan"] == "max_20x", "conta e plano do Claude Code")
check(L.plan_id("claude_pro", None) == "pro" and L.plan_id("claude_team", "default_claude_max_5x") == "team_premium" and L.plan_id(None, None) is None, "planos")

# --- do Claude Code ate' o /api/state, pelo servidor de verdade
import server, store as S, accounts as A, urllib.request, threading
from http.server import ThreadingHTTPServer
dados = tempfile.mkdtemp()
server.Ctx.cfg = dict(server.DEFAULTS); server.Ctx.data_dir = dados
server.Ctx.store = S.Store(os.path.join(dados, "p.db")); server.Ctx.accounts = A.AccountManager(dados, server.Ctx)
h = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler); threading.Thread(target=h.serve_forever, daemon=True).start()
porta = h.server_address[1]
def post(c):
    r = urllib.request.Request(f"http://127.0.0.1:{porta}/api/claude/limits", data=c, headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(r).read().decode()
check(server.build_state()["auth_connected"] is False, "sem leitura: nada conectado, sem erro")
check(post(b"nao e json") == "", "corpo quebrado: responde vazio para o terminal")
check(post(json.dumps(pay(68, 44)).encode()) == "5h 68% · 7d 44%", "resposta e' o rodape do terminal")
st = server.build_state()
check(st["auth_connected"] and st["limit_source"] == "terminal" and st["windows"]["five_hour"]["utilization"] == 68, "o painel mostra o limite")
check(st["accounts"][0]["email"] == "a@b.c" and st["accounts"][0]["plan"] == "max_20x", "a conta aparece sozinha com o plano")
blob = b"".join(open(os.path.join(dados, f), "rb").read() for f in os.listdir(dados))
check(b"/segredo" not in blob, "pasta de trabalho da pessoa nao e' guardada")
server.Ctx.store.insert_snapshot({"windows": {"five_hour": L._janela("five_hour", 90.0, L._iso(agora - 60))}}, when=time.time() + 1)
q = [x for x in server.build_state()["quotas"] if x["source_key"] == "five_hour"][0]
check(q["utilization"] is None and q["renewed"], "janela que renovou nao mostra o valor velho")

time.sleep(1.2)

# --- linha de status: liga, preserva a que existia, desliga
import statusline as SL, subprocess
cfgp = os.path.join(raiz, "settings.json")
SL.ligar(porta, dados, windows=False)
c = json.load(open(cfgp)); check(SL.status()["active"] and list(c) == ["statusLine"], "liga em instalacao sem settings.json")
out = subprocess.run(c["statusLine"]["command"], shell=True, input=json.dumps(pay(70, 45)).encode(), stdout=subprocess.PIPE).stdout.decode()
check(out == "5h 70% · 7d 45%", f"o comando gravado funciona de verdade: {out!r}")
SL.desligar(dados); check(json.load(open(cfgp)) == {}, "desliga sem deixar rastro")
minha = {"type": "command", "command": "python3 -c \"import sys,json; print('minha', json.load(sys.stdin)['session_id'])\"", "padding": 1}
json.dump({"theme": "dark", "statusLine": minha}, open(cfgp, "w"))
SL.ligar(porta, dados, windows=False); SL.ligar(porta, dados, windows=False)
c = json.load(open(cfgp))
check(c["theme"] == "dark" and c["statusLine"]["padding"] == 1, "o resto da configuracao fica igual")
p2 = pay(71, 46); out = subprocess.run(c["statusLine"]["command"], shell=True, input=json.dumps(p2).encode(), stdout=subprocess.PIPE).stdout.decode()
check(out == "minha s\n" and server.build_state()["windows"]["seven_day"]["utilization"] in (45, 46), f"linha da pessoa continua e o painel recebe: {out!r}")
SL.desligar(dados); check(json.load(open(cfgp))["statusLine"] == minha, "ao desligar, a linha da pessoa volta igual")
morta = subprocess.run(SL.comando(9), shell=True, input=b"{}", stdout=subprocess.PIPE)
check(morta.returncode == 0 and morta.stdout == b"", "painel fechado: o terminal nao mostra erro")
open(cfgp, "w").write("{ // comentario\n}")
try: SL.ligar(porta, dados, windows=False); check(False, "settings.json quebrado")
except ValueError: check(open(cfgp).read().startswith("{ //"), "settings.json quebrado: recusa e nao mexe")
os.remove(cfgp); SL.ligar(porta, dados, windows=True)
ps = open(os.path.join(dados, SL.SCRIPT_WIN)).read()
check(SL.status()["active"] and f":{porta}/api/claude/limits" in ps and "catch { }" in ps, "Windows: script criado")
print("\n" + ("TUDO PASSOU" if not falhas else f"FALHAS: {falhas}"))
sys.exit(1 if falhas else 0)
