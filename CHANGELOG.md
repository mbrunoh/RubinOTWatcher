# Changelog — RubinOTWatcher

Todas as mudanças relevantes deste projeto são documentadas aqui.
O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e o versionamento segue [SemVer](https://semver.org/lang/pt-BR/): `MAJOR.MINOR.PATCH`.

O corpo da seção de cada versão é usado como notas da GitHub Release
(ver `docs/ATUALIZACOES.md`, §5 e §9).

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
