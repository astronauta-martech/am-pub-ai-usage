# -*- coding: utf-8 -*-
"""Contas sem login: aparecem sozinhas pela organizacao, cada uma com os
proprios limites, e nada de credencial no codigo nem na pasta de dados."""
import json, os, re, sys, tempfile, types
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
import accounts, store as store_mod

falhas = []
def check(cond, label):
    print(("  PASS  " if cond else "  FALHA ") + label)
    if not cond: falhas.append(label)

tmp = tempfile.mkdtemp()
ctx = types.SimpleNamespace(id="principal", source=None)
am = accounts.AccountManager(tmp, ctx)
check([a["id"] for a in am.accounts] == ["principal", "codex"], "instalacao nova: principal + codex")

a = am.account_for({"org": "org-aaaaaaaa", "app": "Claude"})
check(a["id"] == "principal", "a primeira conta encontrada e' a principal")
b = am.account_for({"org": "org-bbbbbbbb", "app": "Claude (Trabalho)"})
check(b["id"] != "principal" and b["name"] == "Claude (Trabalho)", "outra organizacao vira conta nova com o nome do app")
check([x["id"] for x in am.accounts] == ["principal", b["id"], "codex"], "conta nova entra antes do ChatGPT")
check(am.account_for({"org": "org-bbbbbbbb", "email": "x@y.z", "plan": "pro"})["id"] == b["id"], "mesma organizacao, mesma conta")
am2 = accounts.AccountManager(tmp, ctx)
check(am2.get(b["id"])["email"] == "x@y.z" and am2.get(b["id"])["plan"] == "pro", "identidade sobrevive ao reinicio")
am2.remove(b["id"])
check(am2.account_for({"org": "org-bbbbbbbb"}) is None, "conta removida nao volta sozinha")
try: am2.remove("principal"); check(False, "principal nao sai")
except ValueError: check(True, "principal nao sai")

# contas criadas na versao com login: sem organizacao guardada
tmp2 = tempfile.mkdtemp()
json.dump({"onboarded": True, "accounts": [
    {"id": "principal", "provider": "claude", "name": "Eu", "app": "/Applications/Claude.app"},
    {"id": "c-1", "provider": "claude", "name": "Firma", "app": "/Applications/Claude (Firma).app"},
    {"id": "c-2", "provider": "claude", "name": "Sem app"},
    {"id": "codex", "provider": "codex", "name": "ChatGPT"}]}, open(os.path.join(tmp2, "accounts.json"), "w"))
am = accounts.AccountManager(tmp2, ctx)
check(am.account_for({"org": "org-firma-1", "app": "Claude (Firma)"})["id"] == "c-1", "conta antiga reconhecida pelo aplicativo")
check(am.account_for({"org": "org-nova-01", "app": "Outro"}) is None and len(am.claude_accounts()) == 3,
      "na duvida nao adivinha nem duplica: espera a pessoa escolher")
am.link("c-2", "org-nova-01")
check(am.account_for({"org": "org-nova-01"})["id"] == "c-2", "escolha da pessoa vale")
am.link("principal", "org-nova-01")
check(am.get("c-2")["org"] is None and am.get("principal")["org"] == "org-nova-01", "uma organizacao pertence a uma conta so'")
try: am.link("c-1", "../x"); check(False, "organizacao invalida recusada")
except ValueError: check(True, "organizacao invalida recusada")

st = store_mod.Store(os.path.join(tmp, "p.db"))
w = lambda u: {"windows": {"five_hour": {"utilization": u, "resets_at": None, "label": "x"}}}
st.insert_snapshot(w(10)); st.insert_snapshot(w(90), account="c-1")
check(st.latest_state()["windows"]["five_hour"]["utilization"] == 10
      and st.latest_state(account="c-1")["windows"]["five_hour"]["utilization"] == 90, "limites separados por conta")

# a promessa do produto, conferida no codigo
proibido = re.compile(r"oauth/usage|oauth/authorize|oauth/token|access_token|refresh_token|\.credentials\.json|wham/usage|Bearer |Keychain|find-generic-password")
ruins = [f for f in os.listdir(RAIZ) if f.endswith(".py") and proibido.search(open(os.path.join(RAIZ, f), encoding="utf-8").read())]
check(not ruins, f"nenhum arquivo do motor toca em credencial {ruins or ''}")
print("\n" + ("TUDO PASSOU" if not falhas else f"FALHAS: {falhas}"))
sys.exit(1 if falhas else 0)
