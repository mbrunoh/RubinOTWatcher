# Changelog — RubinOTWatcher

Todas as mudanças relevantes deste projeto são documentadas aqui.
O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e o versionamento segue [SemVer](https://semver.org/lang/pt-BR/): `MAJOR.MINOR.PATCH`.

O corpo da seção de cada versão é usado como notas da GitHub Release
(ver `docs/ATUALIZACOES.md`, §5 e §9).

## [1.7.2] - 2026-12-09

### Corrigido
- Diálogo "Atualização disponível": a construção quebrava com
  `TypeError` (argumento `text_color` duplicado nos botões secundários
  via `ghost_button`), impedindo o fluxo de baixar/instalar a nova
  versão. Corrigido passando a cor pelo parâmetro `color` do helper.

## [1.7.1] - 2026-12-09

### Corrigido
- Verificação manual de atualizações: o resultado ("Você já está na
  versão mais recente" ou erro de rede) agora aparece apenas como
  notificação central temporária que desaparece sozinha (~3s), sem
  deixar texto permanente no rodapé da sidebar ao lado do botão
  **Verificar**.

## [1.7.0] - 2026-12-09

### Adicionado
- Redesenho visual minimalista refinado (dark): paleta mais profunda e
  consistente, cards/pills/botões/entradas com menor raio e hierarquia
  tipográfica mais limpa em todas as telas (Painel, Canais, Contas,
  Configurações e Log), mantendo 100% do funcionamento e os atalhos
  existentes.

### Alterado
- A versão instalada e a verificação manual de atualizações foram movidas
  para o rodapé da barra lateral (sempre visível): `vX.Y.Z` compacto com
  botão **Verificar** ao lado, linha de status ("Procurando…" /
  "Você já está na versão mais recente") e botão em destaque quando há
  nova versão. A seção "Versão" saiu da página de Configurações.
- Diálogos de login e de atualização com respiro e alinhamento refinados.

## [1.6.1] - 2026-12-09

### Corrigido
- Faixa vazia no topo da janela: a linha do banner de erro tinha
  `weight=1` e dividia o espaço extra com a página; agora só a página
  recebe o espaço vertical e o conteúdo encosta no topo.

## [1.6.0] - 2026-12-09

### Adicionado
- Configurações → Versão: botão **Verificar atualizações** que consulta o
  GitHub na hora (sem esperar a checagem diária automática), mostra o
  resultado na própria tela e abre o fluxo de atualização quando há uma
  nova versão. Depende do estado atual (mais recente / ignorada /
  pré-release / falha de conexão).
- Correção visual: removida a faixa vazia de ~36px no topo do conteúdo
  (resíduo da altura do banner de erro recolhido), que aparecia como um
  quadrado vazio acima do título da página.

## [1.5.2] - 2026-12-09

### Corrigido
- Estatísticas persistidas: o flush periódico agora credita o tempo
  completo desde a última batida de visualização. Antes, reutilizava o
  teto conservador de 20s usado na pausa/troca de canal e descartava os
  minutos assistidos sempre que um ciclo ficava bloqueado em rede
  (HEADs lentos/timeouts), fazendo o total acumulado crescer em saltos
  irregulares e abaixo do tempo real. A v1.5.1 é substituída por esta
  correção.

## [1.5.1] - 2026-12-09

### Corrigido
- Estatísticas persistidas: corrigida dupla contagem no flush a cada 60s
  (o acumulador da sessão não era zerado após gravar, inflando o total
  acumulado e a estimativa de Live Coins). Release v1.5.0 é substituída
  por esta correção.

## [1.5.0] - 2026-12-09

### Adicionado
- Estatísticas persistidas por conta: o tempo assistido (e a estimativa de
  Live Coins) é gravado em `config.json` a cada 60s e no encerramento,
  somando o histórico de sessões anteriores em vez de zerar ao abrir.
- Motivo de inelegibilidade por canal: a página Canais e o Painel mostram
  por que um canal ao vivo está sendo ignorado (categoria diferente de
  Tibia, título sem `!rubinot` ou sem o filtro) em vez de apenas
  “nenhum canal elegível”.
- Banner de erro persistente no topo da tela quando a atualização visual
  falha, com botão “Ver log”; ponto vermelho na navegação Log indica
  mensagens novas enquanto outra página está aberta.

### Alterado
- Cadência de atualização da interface: barra lateral a cada 1s, página
  visível a cada 5s e pausa quase total com a janela recolhida na bandeja
  (menos CPU em uso prolongado).

## [1.4.0] - 2026-12-09

### Adicionado
- Sistema de atualizações automáticas no cliente (`src/updater.py`):
  checagem em background da última GitHub Release (máx. 1×/dia, silenciosa
  offline), aviso por toast + selo "Atualizar disponível" na barra
  lateral e diálogo de confirmação com progresso e cancelamento.
- Troca segura do executável após confirmação: download para
  `RubinOTWatcher.exe.new`, verificação de SHA-256 e helper destacado
  que instala a nova versão, religa o app e restaura a anterior em caso
  de falha. O usuário pode seguir usando a versão atual (“Agora não”)
  ou ignorar uma versão específica.

## [1.3.0] - 2026-12-09

### Adicionado
- Especificação formal de versionamento e atualizações automáticas
  (`docs/ATUALIZACOES.md`): releases pré-buildadas no GitHub, manifesto
  `latest.json` com SHA-256, aviso de nova versão no app com confirmação
  do usuário (sem instalação silenciosa).
- Pipeline de release no GitHub Actions (`.github/workflows/release.yml`):
  em cada tag `v*`, builda o `.exe` com os mesmos flags do `build.bat`,
  roda os testes, calcula o SHA-256 e publica a Release com manifesto.

### Notas
- Esta é a primeira release publicada pelo pipeline. O cliente de
  atualização (detecção + aviso na interface) é a próxima etapa da spec.
