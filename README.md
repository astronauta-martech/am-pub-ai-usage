# AI Usage

Um painel que roda no seu computador e mostra quanto ainda dá para usar do Claude
e do ChatGPT (Codex), sem login e sem senha. Ele também estima **onde o consumo
vai chegar até a renovação** e, com isso, responde se dá para usar um modelo mais
pesado agora.

Criado por [Eduardo Campos](https://github.com/eueduardocampos), conselheiro da Astronauta Martech, para quem quiser usar, de graça.

![Painel do AI Usage com o limite de cada conta](docs/painel.png)

*Os prints usam dados inventados.*

## Sem login

O AI Usage não pede sua conta, não abre tela de login e não lê senha nem chave de
acesso. Ele lê só o que o Claude e o Codex já registram no seu computador:

| De onde vem | O que informa | O que você faz |
| --- | --- | --- |
| **Aplicativo do Claude** | Quanto foi usado em 5 horas e em 7 dias, por conta | Nada, é automático |
| **Claude Code no terminal** | O mesmo, com o horário de renovação, a cada resposta | Clica em **Ligar** no painel, uma vez |
| **Codex** (aplicativo ou terminal) | Limite, renovação e plano do ChatGPT | Nada, é automático |
| **Registros das conversas** | Quantidade de tokens, por modelo e horário | Nada, é automático |

O que cada fonte não dá:

- O aplicativo do Claude anota o limite de tempos em tempos. O número pode ter
  algumas horas, e o painel mostra de quando ele é. O aplicativo também não
  informa quando o limite renova.
- O limite semanal de um modelo específico e os créditos extras não aparecem em
  nenhum desses registros. Para eles, veja a tela de uso do próprio Claude.
- O histórico do aplicativo não é um recurso documentado pela Anthropic e pode
  mudar. O do terminal é: é a
  [linha de status](https://code.claude.com/docs/en/statusline) do Claude Code.
- Conversa comum, imagem, voz e arquivo enviado não entram na contagem de tokens.

Ao clicar em **Ligar**, o painel acrescenta uma linha de status nas configurações
do Claude Code (`~/.claude/settings.json`). Se você já usa uma, ela continua
funcionando. Antes de mexer, ele guarda uma cópia ao lado, e **Desligar** devolve
como estava.

> **Projeto não oficial.** Não tem relação com a Anthropic, a OpenAI ou a Elgato.
> Use por sua conta e risco.

### As superfícies

Todas leem o mesmo backend local (`localhost:8090`); nenhuma entra em conta.

| Superfície | O que é | Como abre |
| --- | --- | --- |
| **Backend + painel** | Lê os registros, guarda o histórico e serve a interface completa | `python3 main.py` → http://localhost:8090 |
| **Widget** | Versão enxuta com as cotas e o ritmo, para deixar de canto | http://localhost:8090/widget |
| **App de mesa** | Mac, Windows e Linux: o widget numa janela flutuante, com o motor embutido (não precisa de Python) | instalador da [página de releases](https://github.com/eueduardocampos/ai-usage/releases) |
| **App nativo do macOS** | Item na barra de menu com os números em texto, mais o widget em três formatos | `native-mac/` (veja [App nativo do macOS](#app-nativo-do-macos)) |
| **Stream Deck** | Uma linha por conta (ícone do app e limites) e dials com a máquina | perfil + plugin em [`streamdeck/`](streamdeck/README.md) |

O número da versão é o mesmo em todas elas (arquivo [`VERSION`](VERSION)).

![Consumo por dia, por horário e retorno de cada assinatura](docs/comparativo.png)

*Claude em laranja e ChatGPT em verde, em todas as telas.*

![Perfil Consumo de IA para Stream Deck Plus](docs/streamdeck.png)

## Novidades da 6.0

- **Sem login.** O limite vem dos registros do próprio computador. A conexão de
  conta das versões anteriores deixou de existir. Se você usou uma delas, o
  painel mostra um botão para apagar o login guardado.
- **Contas reconhecidas sozinhas.** Cada conta do Claude usada no computador
  aparece no painel, inclusive as cópias do aplicativo feitas no Parall. Você só
  dá nome e valor da assinatura.
- **Visual novo**, claro ou escuro, no computador e no celular.
- **Vários computadores pela tela.** Escolha uma pasta que aparece em todos
  (iCloud, Google Drive, OneDrive, Dropbox) e o consumo soma, sem editar arquivo.

## O que ele mostra

- **Quanto ainda dá para usar**, por conta, com a renovação e a projeção na barra.
- **Posso trocar de modelo?** Uma resposta direta, pela janela mais apertada.
- **Ritmo agora**: tokens por hora, por modelo, nas últimas 2 horas.
- **Consumo** de hoje, 24 horas, 7 dias, semana, mês e total, com o valor
  equivalente pelo preço de API.
- **Vale a assinatura?** O que cada conta custa contra o que custaria na API.
- **Quando você usa**, por dia e por horário, e como o limite encheu em 48 horas.
- **Este computador** (macOS): processador, vídeo, memória, disco e temperatura.

O valor equivalente usa preços de tabela conferidos em 05/09/2026 e separa os
modelos sem preço. É estimativa, não cobrança. Conversas importadas do Claude para
o Codex contam só uma vez.

## Stack

- **Frontend:** React + Vite + Tailwind CSS v4 + Chart.js.
- **Backend:** Python (só biblioteca padrão). Serve o build do frontend e expõe a API de estado/uso.
- **App de desktop (macOS/Windows/Linux):** [Tauri](https://tauri.app) (Rust), janela flutuante nativa que exibe o widget. Veja a seção [App de desktop](#app-de-desktop-macos-windows-e-linux).
- **App nativo do macOS:** Swift + SwiftUI (Swift Package), cliente puro da API local. Veja [App nativo do macOS](#app-nativo-do-macos).

## Requisitos

Para **rodar** (a interface já vem compilada em `web/dist`):

- **Python 3.9+** (só biblioteca padrão). O macOS já traz 3.9 de fábrica, então
  serve sem instalar nada.
- **Claude e/ou Codex** já em uso neste computador (aplicativo ou terminal).
- Internet só para a cotação do dólar e o aviso de versão nova. Sem ela, o painel funciona.

Para **desenvolver a interface** (opcional): **Node.js 18+**.

## Instalação

```bash
git clone https://github.com/eueduardocampos/ai-usage
cd ai-usage
python3 main.py
```

No Windows, o comando é `python main.py`.

Por padrão, o painel sobe em **http://localhost:8090** e abre sozinho no navegador.

Três detalhes importantes:

- `localhost` é **a sua própria máquina**. Cada pessoa roda a sua instância, com os
  próprios dados. Não é um endereço público nem compartilhado, e
  ninguém de fora acessa o seu painel.
- Um clone não vem com `config.json` (ele está no `.gitignore`, porque guarda
  ajustes pessoais). O painel roda sem ele, nos valores padrão. Para ajustar
  qualquer coisa, copie o exemplo primeiro: `cp config.example.json config.json`.
- A porta (`8090`) é configurável em `config.json`, mas ela também está escrita
  no app de mesa, no plugin do Stream Deck e no app nativo. Se trocar, essas
  superfícies deixam de encontrar o painel até serem ajustadas junto.

Você também pode dar dois cliques num lançador, sem abrir terminal:
`iniciar-painel.bat` no Windows, `iniciar-painel.command` no macOS.

> 🍎 No macOS, o Gatekeeper barra o primeiro duplo-clique num `.command` baixado
> da internet. Libere com **botão direito → Abrir** uma vez, ou rode
> `xattr -d com.apple.quarantine iniciar-painel.command`.

> 💾 O banco local (`painel.db`) fica em `%LOCALAPPDATA%\claude-usage\` no Windows
> (ou `~/.local/share/claude-usage/` no macOS/Linux) e é migrado automaticamente
> na primeira execução. Rodar o banco em disco local é o que mantém a API
> respondendo em milissegundos mesmo com o código num drive sincronizado.
>
> Rodando pelo clone (`python3 main.py`), o `config.json` fica
> **na pasta do projeto**. Quem instala pelo app de mesa tem tudo na pasta de
> dados do usuário (veja [Onde ficam os dados](#onde-ficam-os-dados)).

## App de desktop (macOS, Windows e Linux)

A partir da versão **3.0**, o instalador inclui o painel, a interface e o Python
necessário para executá-lo. Abra **AI Usage**: o motor inicia automaticamente e
o widget aparece, com uma linha por conta. Clique no ícone, em uma conta
ou em **Painel completo** para abrir a versão web no navegador. Não precisa de terminal, Python ou Node instalados.

### Instalar pelo release

Baixe na [página de releases](https://github.com/eueduardocampos/ai-usage/releases):

| Sistema | Arquivo |
| --- | --- |
| Mac Apple Silicon (M1 ou posterior) | `.dmg` com `aarch64` no nome |
| Mac Intel | `.dmg` com `x64` no nome |
| Windows 10/11 64 bits | `setup.exe` ou `.msi` |
| Linux 64 bits | `.AppImage`, `.deb` ou `.rpm` |

No Mac, arraste para Aplicativos. No Windows, siga o instalador. No Linux,
instale o pacote da sua distribuição ou dê permissão de execução ao AppImage.
Os instaladores ainda não são assinados/notarizados: macOS e Windows podem
pedir liberação de segurança na primeira abertura. O AppImage pode precisar de FUSE.

O aplicativo usa a porta local **8090**, também consumida pelo Stream Deck.
Se encontrar uma instância compatível, reutiliza-a. Se a porta estiver ocupada
por outra aplicação ou uma versão antiga, mostra uma mensagem para resolver.
Use **Sair** no menu da bandeja para encerrar o motor iniciado pelo app.

### O widget

![Widget com o limite de cada conta](docs/widget-mac.png)

Laranja identifica o Claude e verde identifica o ChatGPT em todas as telas.

### Onde ficam os dados

Configuração e banco ficam na pasta de dados do usuário, fora da instalação:

- macOS: `~/Library/Application Support/claude-usage/`
- Windows: `%LOCALAPPDATA%\claude-usage\`
- Linux: `$XDG_DATA_HOME/claude-usage/` ou `~/.local/share/claude-usage/`

### Desenvolver e gerar instaladores

No ambiente de desenvolvimento, instale Python, Node e Rust. Então execute:

```bash
npm --prefix web ci
npm --prefix web run build
python -m pip install pyinstaller==6.22.2 certifi
python desktop/packaging/build.py
python desktop/packaging/smoke.py
cd desktop
npx @tauri-apps/cli@2 dev
npx @tauri-apps/cli@2 build
```

O GitHub Actions gera cada pacote no sistema e arquitetura correspondentes,
verifica o motor com HOME temporário e PATH vazio, e só publica o release quando
todos os builds passam. Versões 2.x continham apenas o widget e exigiam iniciar
o backend separadamente; não oferecem essa instalação autônoma.

## App nativo do macOS

Um app de barra de menu escrito em Swift/SwiftUI, em [`native-mac/`](native-mac/).
Diferente do app de mesa, ele **não** embute o motor: é um cliente do painel que
já estiver rodando na máquina.

- Mostra as métricas **como texto na própria barra** (ex.: `5h 68% · 7d 44%`),
  com o ícone tingido pelo semáforo. Em Preferências (⌘,) você escolhe quais
  cotas aparecem ali.
- O widget tem três formatos: **Padrão** (Claude e Codex lado a lado),
  **Vertical** (empilhado, para encostar na lateral da tela) e **Compacto**
  (uma linha por cota). Cada um guarda posição e tamanho próprios.
- No menu: atualizar agora, contas e limites, abrir ao iniciar sessão e o
  aviso de versão nova.

```bash
cd native-mac
swift run                 # roda direto
./build-app.sh            # gera .build/AIUsageWidget.app
```

Também dá para abrir o `native-mac/Package.swift` no Xcode e rodar por lá. O
`.app` gerado tem assinatura ad-hoc: em outra máquina, o macOS pede **botão
direito → Abrir** na primeira vez.

## Stream Deck

O plugin **AI Usage** acompanha Claude e Codex com o perfil diário
**Consumo de IA** para Stream Deck +. Cotas e cobrança na primeira linha;
ritmo e retorno mensal na segunda. Os dials alternam janelas, modelos,
equivalência de API e totais. As ações e os perfis anteriores continuam disponíveis.

Baixe o [perfil Consumo de IA](streamdeck/Consumo%20de%20IA.streamDeckProfile)
e siga a [instalação do plugin](streamdeck/README.md#instalar).

### iOS

Uma versão para **iPhone/iPad** está no radar para o futuro. O backend e a
interface já são compartilhados, então o caminho é levar o mesmo widget para um
app iOS, ainda sem data definida.

## Desenvolvimento da interface

A interface fica em `web/` (React + Vite). O build versionado em
`web/dist` é o que o `python3 main.py` serve. Por isso quem só quer **usar** não
precisa de Node. Para **mexer na interface**:

```bash
cd web
npm install
npm run dev          # Vite em http://localhost:5173 (com a API do Python via proxy)
npm run build        # regera web/dist (rode antes de commitar mudanças de UI)
```

No `npm run dev`, deixe o backend rodando em paralelo (`python3 main.py`) para a
API responder.

## Testes

Os testes são scripts soltos, sem framework: cada um imprime `TUDO PASSOU` ou
sai com erro. É o que o CI roda.

```bash
for t in test/test_*.py; do python3 "$t" || break; done
node streamdeck/test/unified.js
node streamdeck/test/fake_sd.js
```

`docs/demo.py` sobe o painel de verdade com uma pessoa inventada, sem ler nada do
seu computador. Serve para testar e para gerar os prints daqui:

```bash
python3 docs/demo.py            # abre em http://localhost:8098
CHROME_CHANNEL=chrome node docs/capture.mjs
```

## Como funciona o alerta

- **Projeção:** usa a velocidade medida (%/hora) quando há amostras suficientes
  (≥ 30 min de coleta); antes disso, usa a média desde a abertura da janela. Uma
  queda no valor é lida como reset da janela, não como consumo negativo. Vale
  para as janelas do Claude e para as do Codex, pelo mesmo cálculo.
- **Conselho de modelo:** projeta o mesmo ritmo aplicando um fator de
  intensidade (a razão entre o preço de saída dos modelos) sobre a sessão (5h),
  a semana (7d) e, quando existe, o teto semanal do próprio modelo. O texto fala
  de "modelo mais pesado" e "modelo mais leve" em vez de nomear um modelo, porque
  o padrão de cada pessoa é diferente. É uma **estimativa** e fica mais precisa
  conforme o painel coleta amostras.

## Configuração

Copie `config.example.json` para `config.json` e ajuste o que quiser:

| Campo | Descrição |
|---|---|
| `port` | Porta do painel (padrão 8090). Veja a ressalva em [Instalação](#instalação) |
| `open_browser` | Abrir o navegador sozinho ao iniciar (padrão `true`) |
| `currency` | Moeda de exibição do painel (ex.: `BRL`) |
| `usd_brl` | Câmbio fixo. Vazio = cotação automática, atualizada a cada hora |
| `daily_days` | Quantos dias o gráfico diário mostra (padrão 30) |
| `intended_hours` | Quantas horas você pretende trabalhar, usado no conselho de modelo |
| `subscription_brl` | Mensalidade do Claude, para o comparativo de retorno |
| `chatgpt_subscription_brl` | Mensalidade do ChatGPT |
| `chatgpt_extra_brl` | Compras extras de Codex no mês atual |
| `plan` | Força o plano detectado (`max_20x`, `pro`...) quando a detecção erra |
| `switch_target` | Fixa o modelo usado como referência de "mais pesado" no conselho |
| `sync_dir` | Pasta compartilhada entre os seus computadores, para somar o consumo de todos (veja [Várias máquinas](#várias-máquinas)). Vazio = só esta máquina |
| `machine_name` | Nome desta máquina no painel (ex.: `Mac`, `Windows`). Vazio = nome do computador |
| `theme` | `auto` (igual ao computador), `claro` ou `escuro` |

Os três valores em reais e as horas pretendidas também são editáveis pela
própria interface, sem mexer no arquivo.

## Várias máquinas

O limite é da conta, então já é o mesmo em todo computador. Os tokens vêm dos
registros de cada um. Para somar, abra **Configurações → Computadores** em cada
computador e escolha a mesma pasta. Quem prefere o arquivo usa `sync_dir` e
`machine_name` no `config.json`.

Cada painel grava ali o arquivo `<maquina>.json` com o próprio histórico,
agregado por hora (Codex vai chamada a chamada, porque o preço muda acima de
272 mil tokens de entrada), e lê os arquivos das outras. Cada máquina só
escreve o seu arquivo, então não há conflito; o banco `painel.db` continua
local. O painel passa a somar todas no histórico, no mês, no gráfico diário e
no mapa de calor, e mostra a tabela "Consumo por máquina" com cada uma e o
total. O ritmo por hora e as projeções continuam só da máquina local.
`AI_USAGE_SYNC_DIR` e `AI_USAGE_MACHINE` substituem os dois campos por
variável de ambiente.

## Privacidade e segurança

- Tudo roda em `localhost`. Nenhum dado de uso sai do computador, a não ser para a
  pasta que você escolher em **Computadores**, com horário, modelo e quantidade de
  tokens. Nunca as conversas.
- O painel não abre os arquivos em que o Claude e o Codex guardam login.
- As duas únicas consultas à internet são a cotação do dólar e a versão nova no
  GitHub.

## Contribuições

Este projeto é mantido por **Eduardo Campos**, conselheiro da Astronauta Martech, e
**não aceita contribuições externas**. Pull requests de quem não faz parte da
organização são fechados automaticamente. Fique à vontade para **usar,
clonar e dar fork** e adaptar para o seu uso.

## Licença

[MIT](LICENSE) © 2026 Eduardo Campos
