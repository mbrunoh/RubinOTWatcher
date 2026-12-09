# Changelog — RubinOTWatcher

Todas as mudanças relevantes deste projeto são documentadas aqui.
O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e o versionamento segue [SemVer](https://semver.org/lang/pt-BR/): `MAJOR.MINOR.PATCH`.

O corpo da seção de cada versão é usado como notas da GitHub Release
(ver `docs/ATUALIZACOES.md`, §5 e §9).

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
