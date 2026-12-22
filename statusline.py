"""
statusline.py — liga e desliga a linha de status do Claude Code.

Com ela ligada, o Claude Code entrega ao painel, a cada resposta, quanto do
limite ja foi usado, e o terminal mostra "5h 68% · 7d 44%" no rodape. O caminho
inteiro fica neste computador: Claude Code -> http://127.0.0.1:<porta>.

So' mexe em `statusLine` de ~/.claude/settings.json, e so' quando a pessoa pede
no painel. Uma linha de status que ja existia continua funcionando (o painel le
os dados e passa adiante) e volta exatamente como era ao desligar.
"""

import json
import os
import shutil

import limits

ROTA = "/api/claude/limits"
SCRIPT_WIN = "ai-usage-statusline.ps1"
GUARDADO = "statusline-original.json"

_PS1 = """# Criado pelo AI Usage. Entrega o uso do limite ao painel deste computador.
$dados = $input | Out-String
try {{
  Invoke-RestMethod -Uri '{url}' -Method Post -ContentType 'application/json' -TimeoutSec 2 -Body ([Text.Encoding]::UTF8.GetBytes($dados))
}} catch {{ }}
"""


def settings_path() -> str:
    # realpath: quem mantem o settings.json como atalho continua com o atalho
    return os.path.realpath(os.path.join(limits.claude_dir(), "settings.json"))


def _ler():
    """settings.json como dict ({} se nao existe). ValueError se estiver quebrado:
    melhor recusar do que apagar a configuracao de alguem."""
    try:
        with open(settings_path(), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise ValueError("não consegui ler as configurações do Claude Code (settings.json); "
                         "nada foi alterado") from e
    if not isinstance(data, dict):
        raise ValueError("o settings.json do Claude Code está num formato inesperado; nada foi alterado")
    return data


def _gravar(data):
    path = settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, path + ".antes-do-ai-usage")
    tmp = path + ".ai-usage.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    if os.path.exists(path):
        shutil.copymode(path, tmp)
    os.replace(tmp, path)


def _nossa(sl) -> bool:
    cmd = sl.get("command") if isinstance(sl, dict) else None
    return isinstance(cmd, str) and (ROTA in cmd or SCRIPT_WIN in cmd)


def comando(port, original=None):
    """Comando para macOS e Linux. Com `original`, os dados vao para o painel e
    quem escreve no terminal continua sendo a linha de status da pessoa."""
    curl = (f"curl -s -m 2 -H 'Content-Type: application/json' --data-binary @- "
            f"http://127.0.0.1:{int(port)}{ROTA}")
    if not original:
        return curl + " || true"
    return (f"AIU=$(cat); printf '%s' \"$AIU\" | {curl} >/dev/null 2>&1; "
            f"printf '%s' \"$AIU\" | {{ {original}\n}}")


def status() -> dict:
    out = {"active": False, "other": False, "error": None,
           "claude_code": os.path.isdir(limits.claude_dir())}
    try:
        sl = _ler().get("statusLine")
    except ValueError as e:
        out["error"] = str(e)
        return out
    out["active"] = _nossa(sl)
    out["other"] = bool(sl) and not out["active"]
    return out


def ligar(port, data_dir, windows=os.name == "nt"):
    data = _ler()
    atual = data.get("statusLine")
    guardado = os.path.join(data_dir, GUARDADO)
    if _nossa(atual):
        # religar (ex.: a porta mudou): o original e' o que ja foi guardado
        atual = _original(data_dir)
    original = atual.get("command") if isinstance(atual, dict) else None
    if atual and (windows or not isinstance(original, str)):
        raise ValueError("já existe uma linha de status sua no Claude Code e aqui não dá para "
                         "combinar as duas; nada foi alterado")
    if windows:
        script = os.path.join(data_dir, SCRIPT_WIN)
        with open(script, "w", encoding="utf-8") as f:
            f.write(_PS1.format(url=f"http://127.0.0.1:{int(port)}{ROTA}"))
        cmd = f'powershell -NoProfile -ExecutionPolicy Bypass -File "{script.replace(os.sep, "/")}"'
        nova = {"type": "command", "command": cmd}
    else:
        nova = dict(atual or {}, type="command", command=comando(port, original))
    if atual:
        with open(guardado, "w", encoding="utf-8") as f:
            json.dump(atual, f, ensure_ascii=False)
    elif os.path.exists(guardado):
        os.remove(guardado)
    data["statusLine"] = nova
    _gravar(data)


def _original(data_dir):
    try:
        with open(os.path.join(data_dir, GUARDADO), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def desligar(data_dir):
    data = _ler()
    if not _nossa(data.get("statusLine")):
        return  # a pessoa ja trocou por outra: nao mexer
    original = _original(data_dir)
    if original:
        data["statusLine"] = original
    else:
        data.pop("statusLine")
    _gravar(data)
    for nome in (GUARDADO, SCRIPT_WIN):
        try:
            os.remove(os.path.join(data_dir, nome))
        except OSError:
            pass
