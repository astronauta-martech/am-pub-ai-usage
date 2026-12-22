"""
accounts.py — varias contas no mesmo painel, sem login.

As contas do Claude aparecem sozinhas: cada aplicativo do Claude (o oficial e
as copias por conta) e o Claude Code do terminal dizem, em arquivos locais, de
qual organizacao e' o uso (limits.py). O painel so' guarda o que a pessoa
escolheu: nome, valor da assinatura e aplicativo que abre a conta. O consumo de
tokens continua sendo da MAQUINA.

A conta "principal" usa o objeto Ctx do server.py como estado, entao Stream
Deck, app nativo e testes antigos seguem funcionando sem mudar nada.
"""

import json
import math
import os
import re
import secrets
import subprocess
import sys
import threading
import time

PRINCIPAL = "principal"
# quem paga a assinatura: o retorno e' calculado sobre o valor informado,
# seja ele o preco cheio, a parte subsidiada ou o que a empresa paga
PRICE_KINDS = ("proprio", "subsidiado", "empresa")
CODEX = "codex"
# de quem e' a conta, aprendido dos arquivos locais (nunca digitado)
IDENTIDADE = ("org", "acct", "email", "org_name", "plan")
NOME_MAX = 40


class Runtime:
    """Estado de leitura de uma conta Claude (mesmos campos do Ctx)."""

    def __init__(self, aid=None):
        self.id = aid
        self.source = None   # "terminal" | "app": de onde veio a ultima leitura


def _valor(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) and 0 <= v <= 1e6 else None


def extras_do_mes(acc):
    """Extras informados valem so' no mes em que foram digitados."""
    return acc.get("extra_brl") if acc.get("extra_month") == time.strftime("%Y-%m") else None


def _limpa_nome(nome, padrao):
    nome = re.sub(r"\s+", " ", str(nome or "")).strip()[:NOME_MAX]
    return nome or padrao


class AccountManager:
    def __init__(self, data_dir, principal_runtime):
        self.data_dir = data_dir
        self.path = os.path.join(data_dir, "accounts.json")
        self._lock = threading.RLock()
        self.principal_runtime = principal_runtime
        self.runtimes = {}
        self.accounts = []
        self._load()

    # --- persistencia -------------------------------------------------------

    def _defaults(self):
        return [
            {"id": PRINCIPAL, "provider": "claude", "name": "Claude 1", "app": None},
            {"id": CODEX, "provider": "codex", "name": "ChatGPT", "app": None},
        ]

    def _load(self):
        data = None
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            pass
        accs = (data or {}).get("accounts") if isinstance(data, dict) else None
        if not isinstance(accs, list) or not accs:
            accs = self._defaults()
        limpos, vistos = [], set()
        for a in accs:
            if not isinstance(a, dict) or a.get("provider") not in ("claude", "codex"):
                continue
            aid = str(a.get("id") or "")
            if not re.fullmatch(r"[a-z0-9-]{2,40}", aid) or aid in vistos:
                continue
            vistos.add(aid)
            limpos.append({"id": aid, "provider": a["provider"],
                           "name": _limpa_nome(a.get("name"), aid),
                           "app": a.get("app") if isinstance(a.get("app"), str) else None,
                           "created_at": a.get("created_at"),
                           "price_brl": _valor(a.get("price_brl")),
                           "extra_brl": _valor(a.get("extra_brl")),
                           "extra_month": a.get("extra_month"),
                           "price_kind": a.get("price_kind") if a.get("price_kind") in PRICE_KINDS else "proprio",
                           "price_unknown": bool(a.get("price_unknown")),
                           **{k: a.get(k) if isinstance(a.get(k), str) else None for k in IDENTIDADE}})
        # a principal e o Codex local sempre existem (podem so' ser renomeados)
        if PRINCIPAL not in vistos:
            limpos.insert(0, self._defaults()[0])
        if CODEX not in vistos:
            limpos.append(self._defaults()[1])
        self.accounts = limpos
        for a in self.accounts:
            self._runtime_for(a)
        self.onboarded = bool((data or {}).get("onboarded")) if isinstance(data, dict) else False
        ta = (data or {}).get("terminal_account") if isinstance(data, dict) else None
        self.terminal_account = ta if isinstance(ta, str) else PRINCIPAL
        ig = (data or {}).get("ignored_orgs") if isinstance(data, dict) else None
        self.ignored_orgs = [o for o in ig if isinstance(o, str)] if isinstance(ig, list) else []

    def save(self):
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"accounts": self.accounts, "onboarded": self.onboarded,
                           "terminal_account": self.terminal_account,
                           "ignored_orgs": self.ignored_orgs},
                          f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)

    def _runtime_for(self, acc):
        if acc["provider"] != "claude":
            return None
        if acc["id"] == PRINCIPAL:
            self.runtimes[PRINCIPAL] = self.principal_runtime
            return self.principal_runtime
        if acc["id"] not in self.runtimes:
            self.runtimes[acc["id"]] = Runtime(acc["id"])
        return self.runtimes[acc["id"]]

    # --- consultas ----------------------------------------------------------

    def get(self, aid):
        for a in self.accounts:
            if a["id"] == aid:
                return a
        return None

    def claude_accounts(self):
        return [a for a in self.accounts if a["provider"] == "claude"]

    def runtime(self, aid):
        return self.runtimes.get(aid)

    # --- mudancas -----------------------------------------------------------

    def create(self, name=None):
        with self._lock:
            n = len(self.claude_accounts()) + 1
            acc = {"id": "c-" + secrets.token_hex(3), "provider": "claude",
                   "name": _limpa_nome(name, f"Claude {n}"), "app": None,
                   "created_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
            # entra antes do Codex, depois das outras do Claude
            pos = max((i for i, a in enumerate(self.accounts) if a["provider"] == "claude"),
                      default=-1) + 1
            self.accounts.insert(pos, acc)
            self._runtime_for(acc)
            self.save()
            return acc

    def by_org(self, org):
        return next((a for a in self.claude_accounts() if a.get("org") == org), None)

    def account_for(self, src):
        """Conta do painel para uma leitura {"org", "acct", "email", "app"...}.
        A primeira que aparece e' a principal; outra organizacao vira conta nova.
        Contas criadas em versoes com login ainda nao tem organizacao: a que
        aponta para o mesmo aplicativo e' a dona; se nao der para saber, a
        leitura espera a pessoa escolher em Configuracoes (devolve None)."""
        with self._lock:
            org = src.get("org")
            if not org or org in self.ignored_orgs:
                return None
            acc = self.by_org(org)
            if acc is None:
                livres = [a for a in self.claude_accounts() if not a.get("org")]
                nome_app = lambda a: os.path.splitext(os.path.basename(a.get("app") or ""))[0]
                acc = next((a for a in livres if src.get("app") and nome_app(a) == src["app"]), None)
                if acc is None and len(self.claude_accounts()) == 1 and livres:
                    acc = livres[0]
                if acc is None:
                    if livres:
                        return None
                    acc = self.create(src.get("org_name") or src.get("app"))
            novo = {k: src[k] for k in IDENTIDADE if src.get(k) and src[k] != acc.get(k)}
            if novo:
                acc.update(novo)
                self.save()
            return acc

    def link(self, aid, org):
        """A pessoa diz de qual conta encontrada vem o limite."""
        with self._lock:
            acc = self.get(aid)
            if not acc or acc["provider"] != "claude":
                raise KeyError(aid)
            if org is not None and (not isinstance(org, str) or not re.fullmatch(r"[\w-]{8,64}", org)):
                raise ValueError("conta encontrada invalida")
            dona = self.by_org(org) if org else None
            if dona and dona is not acc:
                for k in IDENTIDADE:
                    dona[k] = None
            for k in IDENTIDADE:
                acc[k] = None
            acc["org"] = org
            if org in self.ignored_orgs:
                self.ignored_orgs.remove(org)
            self.save()
            return acc

    def update(self, aid, changes):
        with self._lock:
            acc = self.get(aid)
            if not acc:
                raise KeyError(aid)
            if "name" in changes:
                acc["name"] = _limpa_nome(changes["name"], acc["name"])
            for k in ("price_brl", "extra_brl"):
                if k in changes:
                    v = changes[k]
                    if v is not None and _valor(v) is None:
                        raise ValueError("use um valor em reais entre 0 e 1.000.000")
                    acc[k] = _valor(v)
                    if k == "extra_brl":
                        acc["extra_month"] = time.strftime("%Y-%m")
            if "price_kind" in changes:
                if changes["price_kind"] not in PRICE_KINDS:
                    raise ValueError("tipo de valor invalido")
                acc["price_kind"] = changes["price_kind"]
            if "price_unknown" in changes:
                acc["price_unknown"] = bool(changes["price_unknown"])
            if "app" in changes:
                app = changes["app"]
                if app is not None and not (isinstance(app, str) and app_valido(app)):
                    raise ValueError("app precisa ser um aplicativo instalado")
                acc["app"] = app
            self.save()
            return acc

    def remove(self, aid):
        with self._lock:
            if aid in (PRINCIPAL, CODEX):
                raise ValueError("essa conta nao pode ser removida")
            acc = self.get(aid)
            if not acc:
                raise KeyError(aid)
            self.accounts.remove(acc)
            self.runtimes.pop(aid, None)
            if acc.get("org"):
                self.ignored_orgs.append(acc["org"])  # senao ela voltaria sozinha
            self.save()

    def reorder(self, ids):
        with self._lock:
            pos = {aid: i for i, aid in enumerate(ids)}
            self.accounts.sort(key=lambda a: pos.get(a["id"], len(ids)))
            self.save()


# --- aplicativos -------------------------------------------------------------

def _apps_dirs():
    if sys.platform == "darwin":
        return ["/Applications", os.path.expanduser("~/Applications")]
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA", "")
        return [os.path.join(base, "Programs"), os.environ.get("ProgramFiles", "")]
    return []


APP_PADRAO = re.compile(r"claude|chatgpt|codex|openai", re.IGNORECASE)


def list_apps():
    """Aplicativos de IA instalados (inclui copias do Parall e afins)."""
    out = []
    for d in _apps_dirs():
        try:
            nomes = sorted(os.listdir(d))
        except OSError:
            continue
        for n in nomes:
            if sys.platform == "darwin" and not n.endswith(".app"):
                continue
            if APP_PADRAO.search(n) and not re.search(r"handler|helper|uninstall", n, re.I):
                out.append({"name": n[:-4] if n.endswith(".app") else n,
                            "path": os.path.join(d, n)})
    return out


def app_valido(path):
    return any(a["path"] == path for a in list_apps())


def open_app(path):
    """Abre o app ou traz para a frente se ja estiver aberto."""
    if not app_valido(path):
        raise ValueError("aplicativo nao encontrado")
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-a", path])
    elif os.name == "nt":
        os.startfile(path)  # noqa: S606 — caminho validado contra a lista acima
    else:
        raise ValueError("abrir aplicativo nao suportado neste sistema")
