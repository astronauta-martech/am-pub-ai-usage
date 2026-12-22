## Novidades da 6.0

- **Sem login.** O AI Usage não pede mais a sua conta, nem senha nem chave de acesso. Ele lê só o que o Claude e o Codex já registram no seu computador.
- **Contas reconhecidas sozinhas.** Cada conta do Claude usada no computador aparece no painel. Você só dá nome e valor da assinatura.
- **Visual novo**, claro ou escuro, no computador e no celular. O widget tem uma linha por conta.
- **Vários computadores pela tela.** Escolha uma pasta que aparece em todos (iCloud, Google Drive, OneDrive, Dropbox) e o consumo soma.

### Antes de atualizar da 5.0

Sem o login, algumas informações deixam de existir:

- **Limite por modelo e créditos extras** não aparecem mais. Veja na tela de uso do próprio Claude.
- **No aplicativo do Claude**, o limite pode ter algumas horas e não vem com o horário de renovação. O painel mostra de quando é a leitura.
- **No Claude Code pelo terminal**, o limite atualiza a cada resposta, com a renovação. Clique em **Ligar** no painel, uma vez.

Nomes, valores e histórico continuam. O login guardado pela versão anterior não é mais usado, e o painel mostra um botão para apagá-lo.

## Baixar

| Sistema | Baixe |
| --- | --- |
| Mac com Apple Silicon (M1 ou posterior) | `.dmg` com `aarch64` no nome |
| Mac Intel | `.dmg` com `x64` no nome |
| Windows 10/11 64 bits | `setup.exe` ou `.msi` |
| Linux 64 bits | `.AppImage`, `.deb` ou `.rpm` |

Abra o aplicativo **AI Usage**. Ele inicia o motor local sozinho (não precisa de Python nem de servidor manual) e, no primeiro uso, mostra as contas que encontrou neste computador.

O aplicativo fica na bandeja ou na barra de menus. Use **Sair** para encerrar também o motor iniciado por ele.

**Aplicativos sem assinatura de distribuição:** o macOS pode pedir liberação em Privacidade e Segurança; o Windows pode mostrar o SmartScreen. No Linux, o AppImage pode exigir permissão de execução e FUSE; os pacotes `.deb` e `.rpm` são alternativas.

**Stream Deck (opcional, macOS e Windows):** dois cliques no `.streamDeckPlugin` e depois no perfil **Consumo de IA · Contas**. O perfil vem com duas contas do Claude e uma do ChatGPT; ajuste a conta de cada tecla no próprio Stream Deck.

Os testes automáticos verificam o motor empacotado e os instaladores nas quatro plataformas. Isso não substitui testar a instalação em cada computador.
