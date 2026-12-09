# Documento de Versionamento e Atualizações — RubinOTWatcher

> **Status:** implementado na v1.4.0 (cliente + pipeline de release; assinatura Authenticode segue como evolução futura, §8.2)  
> **Objetivo:** permitir que novas versões publiquem no GitHub e que o aplicativo instalado detecte, avise e atualize — sem baixar código-fonte nem compilar nada na máquina do usuário.  
> **Decisão-chave:** o usuário **sempre pode continuar na versão atual**. Atualizar exige confirmação explícita em um botão. Nada é baixado ou instalado automaticamente sem clique.

Este documento é autocontido: um contexto separado (outra sessão, outro agente ou outro desenvolvedor) deve conseguir implementar o sistema só lendo este arquivo — sem depender do histórico da conversa em que foi escrito. Quando algo aqui divergir do código, **este documento prevalece como especificação** e o código deve ser ajustado; se um comportamento já implementado for preferível, atualize o documento no mesmo commit.

---

## 1. Resumo executivo

| Tema | Decisão |
|---|---|
| Fonte da verdade da versão | Tag Git `vX.Y.Z` no GitHub + constante `APP_VERSION` em `src/config.py` (hoje `"1.3.0"`) |
| Canal de distribuição | GitHub Releases do repositório `mbrunoh/RubinOTWatcher` |
| Artefato por release | `RubinOTWatcher.exe` pré-compilado (PyInstaller `--onefile --windowed`) + `latest.json` com hash SHA-256 |
| Detecção | Consulta em background na inicialização (e no máximo 1×/dia), sem bloquear a UI |
| Aviso | Toast + selo/badge “Nova versão disponível” com botão **Atualizar** |
| Instalação | Download → verificar SHA-256 → troca segura do `.exe` → religar → limpar resíduo |
| Recusa / adiamento | O app continua funcionando na versão atual; pode avisar de novo na próxima abertura (ou nunca, se o usuário marcar “não avisar sobre esta versão”) |
| Build na máquina do usuário | **Nunca** no fluxo do usuário final. Só em modo desenvolvedor (ver §11) |
| Autoupdate silencioso | **Não.** Download apenas após confirmação |

**Por que não “baixar o repo e rebuildar”?** Exigiria Python, Git e PyInstaller na máquina do usuário, build lento e falho (antivírus, falta de rede, permissões), e executaria código remoto sem nenhuma garantia. O `.exe` pré-buildado e verificado por hash resolve os três problemas: instalação rápida, determinística e auditável.

---

## 2. Glossário

- **Release:** versão publicada no GitHub (`vX.Y.Z`), com `.exe` e `latest.json` anexados.
- **Artefato:** o arquivo `RubinOTWatcher.exe` binário daquela release.
- **Launcher/atualizador:** o fluxo dentro do próprio app (não um segundo `.exe` separado): detectar → avisar → (com confirmação) baixar, verificar e trocar o executável.
- **`latest.json`:** manifesto mínimo da release mais recente (versão, URL, hash, notas). É a única fonte que o cliente lê para decidir atualizar.
- **Versão instalada:** o valor de `APP_VERSION` embutido no `.exe` em execução.
- **Modo congelado (frozen):** executando como `.exe` do PyInstaller (`getattr(sys, "frozen", False)` é verdadeiro). Modo dev = rodando `python src/main.py`.

---

## 3. Estado atual do repositório (âncoras para implementação)

Fatos verificados no código em 2026-12-09 — use como ponto de partida, não como verdade eterna:

- Repositório: `https://github.com/mbrunoh/RubinOTWatcher.git` (`origin`), branch `main`, **sem tags** até o momento.
- Versão exibida na UI: `APP_VERSION = "1.3.0"` (`src/config.py:19`), importada em `src/gui.py:14` e mostrada na sidebar em `src/gui.py:288` (`f"v{APP_VERSION}"`).
- Build atual: `build.bat` local — detecta Python 3.12/3.13/3.11, cria `.venv`, instala `requests`, `pystray`, `Pillow`, `websocket-client`, `customtkinter`, `pywebview`, `pyinstaller`, gera `assets/icon.ico` via `src/icon.py` e empacota com PyInstaller `--onefile --windowed --name RubinOTWatcher --paths src --hidden-import pystray._win32 --collect-data customtkinter --collect-all webview src/main.py` → `dist/RubinOTWatcher.exe`.
- Dependências declaradas em `requirements.txt`: `requests>=2.31`, `pystray>=0.19.5`, `Pillow>=10.0`, `websocket-client>=1.6`, `customtkinter>=5.2`, `pywebview>=5.0 ; sys_platform == "win32"`.
- Autostart do Windows: `src/autostart.py` grava `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` → `"RubinOTWatcher" = "<exe>" --minimized` (modo frozen usa `sys.executable`; modo dev usa `pythonw.exe` + `src/main.py`). A cada abertura com autostart habilitado o valor é regravado — ou seja, **basta relançar o `.exe` novo uma vez para o atalho de inicialização apontar pro caminho/versão novos**.
- Persistência: `%APPDATA%\RubinOTWatcher\config.json` (tokens DPAPI por usuário do Windows). Atualização **nunca** toca nessa pasta.
- UI: CustomTkinter (`src/gui.py`), com `App.toast(texto, cor)` (`src/gui.py:201`) para avisos não-bloqueantes, sidebar com versão (`src/gui.py:288`) e janela modal “Conectar conta” (`src/gui.py:822`) — padrão visual a reutilizar para o diálogo de atualização.
- Entrada: `src/main.py:300` (`main()`), `App.start_hidden = "--minimized" in args`, classe `App` em `src/main.py:55`, login embutido via subprocesso `--login` (`src/main.py:157-169`) — padrão a espelhar para o relançamento pós-update.
- Ícone: `assets/icon.ico`, embutido no `.exe` pelo PyInstaller.

---

## 4. Versionamento (SemVer aplicado)

### 4.1 Formato

`MAJOR.MINOR.PATCH` — ex.: `1.3.0`, `1.4.0`, `1.4.1`. Também aceito sufixo de pré-release `-beta.N` / `-rc.N` para homologação (nunca servido como “latest” sem promoção manual).

### 4.2 Regras de incremento

| Mudança | Incremento | Exemplo |
|---|---|---|
| Correção de bug, sem funcionalidade nova | `PATCH` | `1.3.0 → 1.3.1` |
| Funcionalidade nova, compatível | `MINOR` | `1.3.0 → 1.4.0` |
| Reescrita incompatível (config, dados, comportamento) | `MAJOR` | `1.3.0 → 2.0.0` |

### 4.3 Fonte de verdade — três lugares, sempre sincronizados

1. **Tag Git** `v{APP_VERSION}` (ex.: `git tag v1.4.0`). É o gatilho do CI e a referência pública.
2. **`APP_VERSION`** em `src/config.py` — o que o `.exe` reporta como “versão instalada”.
3. **`latest.json`** da Release — o que o cliente compara.

Checklist de release (§9) exige os três sincronizados. Divergência = não publicar.

### 4.4 Comparação

Comparar por tupla de inteiros (`1.10.0 > 1.9.0` — comparação lexicográfica de string está **proibida**):

```python
def _parse(v: str) -> tuple[int, int, int]:
    v = v.strip().lstrip("v").split("-")[0]
    parts = (v.split(".") + ["0", "0", "0"])[:3]
    return tuple(int(p) for p in parts)  # type: ignore[return-value]
```

- `remota > instalada` → há atualização.
- `remota == instalada` → nada.
- `remota < instalada` (rollback publicado por engano, ou dev à frente) → **nunca** oferecer downgrade; apenas logar.

Pré-releases (`-beta`, `-rc`) participam da comparação apenas dentro do mesmo canal; o cliente stable ignora pré-releases.

---

## 5. Publicação — GitHub Releases + CI

### 5.1 Gatilho

Push de tag `v*` na `main` (ex.: `git tag v1.4.0 && git push origin v1.4.0`). Nenhuma publicação manual de binário fora do CI.

### 5.2 Workflow (`.github/workflows/release.yml`)

Novo arquivo; runner `windows-latest`. Passos obrigatórios:

1. `actions/checkout` no ref da tag.
2. Setup Python 3.12 (`actions/setup-python`).
3. Instalar dependências de `requirements.txt` + `pyinstaller`.
4. Gerar ícone (`src/icon.py`) e **buildar com os mesmos flags do `build.bat`** (centralizar: ou o workflow chama `build.bat`, ou extrai os flags para um script único — nunca duplicar argumentos à mão).
5. Rodar os testes (`pytest tests/ -q`) — falha = release abortada.
6. Calcular SHA-256 de `dist/RubinOTWatcher.exe`.
7. Montar `latest.json` (schema em §6).
8. Publicar Release com `softprops/action-gh-release` (ou equivalente) anexando `RubinOTWatcher.exe` e `latest.json`, com corpo extraído da seção da versão no `CHANGELOG.md` (§9).
9. Marcar como **“Latest release”** apenas se a tag não for pré-release (sem `-beta`/`-rc`).

Requisitos de segurança do CI: `permissions: contents: write` mínimo necessário; nenhum secret além do `GITHUB_TOKEN` automático; runner descartável.

### 5.3 Alternativa manual (só contingência)

Se o CI estiver fora do ar: buildar local com `build.bat`, gerar `latest.json` com hash real (`python -c` + hashlib) e anexar manualmente na Release. Registrar o motivo no corpo da release. Nunca publicar `.exe` buildado “de memória” sem hash conferido.

---

## 6. Manifesto `latest.json`

Contrato público entre publicação e cliente. Campos:

```json
{
  "version": "1.4.0",
  "url": "https://github.com/mbrunoh/RubinOTWatcher/releases/download/v1.4.0/RubinOTWatcher.exe",
  "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "notes": "O que mudou nesta versão, em uma ou duas frases.",
  "published_at": "2026-12-10T00:00:00Z"
}
```

| Campo | Tipo | Regra |
|---|---|---|
| `version` | string `v?X.Y.Z` | Idêntico à tag; sufixo de pré-release permitido |
| `url` | string HTTPS `github.com/.../releases/download/...` | Apenas HTTPS; o cliente rejeita `http://` e qualquer host fora de `github.com` |
| `sha256` | string hex minúscula, 64 chars | Hash do `.exe` **anexado** — conferido no cliente (§8.3) |
| `notes` | string curta | Exibido no diálogo de atualização |
| `published_at` | ISO 8601 UTC | Informativo/log; não usado para decisão |

Localização canônica: asset `latest.json` da release marcada *Latest* (URL estável via API, §7.1). Não depender de URL “latest/download” sem validar a versão retornada.

---

## 7. Cliente — detecção (módulo `src/updater.py`, novo)

### 7.1 Consulta

- Endpoint preferencial: `GET https://api.github.com/repos/mbrunoh/RubinOTWatcher/releases/latest` → localizar asset `latest.json` e o `.exe`. (Alternativa aceita: URL direta do asset `latest.json` fixada em constante — mas a API é preferível porque não exige conhecer a tag.)
- Timeout curto (ex.: 8s), `User-Agent` identificando o app, **sem** credenciais/authtoken (repo público).
- Frequência: na inicialização **e** no máximo 1×/dia (persistir `last_update_check` em `config.json`, respeitando o formato existente; chave nova não quebra configs antigas).
- Thread separada, com a mesma disciplina de threads da UI já usada no app; resultado chega à UI via fila/evento existente. **Falha de rede, 404, JSON inválido ou timeout = silêncio total para o usuário** (apenas log). O app nunca depende da checagem para funcionar.

### 7.2 Decisão

```text
remota = _parse(manifesto.version)
if remota > instalada: oferecer atualização (§8) — só após confirmação
elif remota == instalada: nada
else: logar "remota < instalada (rollback/dev)" — nunca oferecer downgrade
```

Opcional (config, padrão desligado): pular pré-releases. Canal stable ignora releases marcadas pré-release no GitHub.

### 7.3 Onde o aviso aparece

1. **Toast** não-bloqueante (“Nova versão vX.Y.Z disponível”) usando `App.toast` existente.
2. **Selo na sidebar** ao lado de `v{APP_VERSION}` (`src/gui.py:288`): texto clicável/botão “Atualizar”.
3. **Diálogo de confirmação** (padrão visual da janela “Conectar conta”, `src/gui.py:822`): versão atual → nova versão, `notes`, botões **Atualizar agora** / **Agora não** / **Não avisar sobre esta versão**. Fechar a janela ≡ “Agora não”.

---

## 8. Cliente — instalação (depois da confirmação)

### 8.1 Baixar

- Baixar para arquivo temporário **ao lado do executável atual** (ex.: `RubinOTWatcher.exe.new`) — mesmo volume, para o rename ser atômico. Fora de `%TEMP%` de outro disco.
- HTTPS apenas; seguir redirects apenas para `github.com` / `objects.githubusercontent.com`; tamanho esperado conferido contra o `Content-Length`/asset quando disponível.
- Progresso visível no diálogo; cancelar limpa o parcial.

### 8.2 Verificar

- Calcular SHA-256 do arquivo baixado e exigir igualdade exata com `manifesto.sha256`. Divergiu → apagar, abortar, avisar (“download corrompido, tente de novo”), **manter a versão atual intacta**.
- (Endurecimento futuro, não bloquear o v1: assinatura Authenticode no `.exe` publicada e conferida antes da troca.)

### 8.3 Trocar com segurança (Windows não sobrescreve `.exe` em execução)

1. Baixar e verificar `RubinOTWatcher.exe.new` (§8.1–8.2).
2. Escrever flag/arquivo temporário próximo ao exe (ex.: `.update_pending`) para o processo novo saber que é pós-update (log + limpeza).
3. Lançar processo-helper mínimo e **desanexado** (ex.: `subprocess.Popen(..., creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP)`, sem herdar handles) que:
   a. aguarda o PID atual terminar (com timeout);
   b. renomeia `RubinOTWatcher.exe` → `RubinOTWatcher.exe.old`;
   c. renomeia `RubinOTWatcher.exe.new` → `RubinOTWatcher.exe`;
   d. relança `RubinOTWatcher.exe` preservando o argumento `--minimized` se o app estava minimizado/não visível;
   e. apaga `.old` e `.update_pending`;
   f. se algo falhar no meio: restaurar `.old` → `.exe` e relançar a versão antiga.
4. O app atual sai **somente depois** de lançar o helper (nunca fecha antes de garantir a troca).
5. Na religação, o processo novo regrava o autostart automaticamente (§3) — nenhum passo manual.

O helper é código mínimo e testável à parte; não embutir lógica de rede/UI nele.

### 8.4 Fora de escopo da troca

- Nada em `%APPDATA%\RubinOTWatcher\` é lido/escrito pela atualização, além de `last_update_check` (§7.1) e a eventual chave “não avisar sobre esta versão”.
- Nada exige admin: a troca acontece na pasta onde o `.exe` está (instalação por usuário, padrão atual). Se o `.exe` estiver em pasta protegida (`Program Files`), a atualização falha graciosamente — instruir mover o `.exe` para pasta de usuário (comportamento já documentado no `build.bat`).

### 8.5 Delorme / pós-update

- Logar em `app.log`: versão antiga → nova, sucesso/erro de cada etapa.
- Se o processo novo não subir em X segundos, o helper restaura `.old` (§8.3.3f).
- Limpeza de resíduos (`.new`/`.old`/`.update_pending`) órfãos na próxima inicialização.

---

## 9. Processo de release (checklist do mantenedor)

1. Implementar, testar (`pytest tests/ -q`) e revisar na `main`.
2. Bump de `APP_VERSION` em `src/config.py` (§4.2) **no mesmo commit** da tag.
3. Entrada no `CHANGELOG.md` (novo arquivo) na seção da versão — vira o corpo da release.
4. `git tag vX.Y.Z && git push origin main vX.Y.Z`.
5. Aguardar o workflow `release.yml` (§5.2): testes verdes + build + hash + assets.
6. Conferir na página da Release: `.exe` anexado, `latest.json` com `version`/`sha256` batendo com o binário.
7. Smoke-test: instalar/baixar o `.exe` da release em pasta limpa, abrir, confirmar que sobe e que **não** oferece update para si mesmo.
8. (Opcional, homologação) Publicar primeiro como pré-release `-rc.1` contra uma máquina de teste.

Nunca reescrever tag publicada; correção = nova versão `PATCH`.

---

## 10. Segurança (resumo normativo)

1. **Transporte:** apenas HTTPS; rejeitar URL não-HTTPS ou host fora do GitHub esperado (§6).
2. **Integridade:** SHA-256 obrigatório e conferido antes de qualquer troca (§8.2). Hash divergente = aborto com a versão atual preservada.
3. **Consentimento:** nenhuma instalação sem clique explícito (§1). “Agora não” e fechar a janela são recusas plenas (o app segue utilizável).
4. **Sem execução de código remoto arbitrário:** o cliente só baixa o `.exe` único da release; nunca baixa scripts, `.bat` ou código-fonte para executar (exceto o modo dev §11, fora do fluxo do usuário final).
5. **Superfície do helper:** mínimo, sem rede, sem UI (§8.3). Entradas validadas (caminhos derivados de `sys.executable`, nunca de input do usuário/rede).
6. **Credenciais:** nenhuma chave/token embutido no cliente; consultas públicas anônimas. Tokens da Twitch continuam só em `%APPDATA%` via DPAPI, intocados pelo update (§8.4).
7. **Falha segura:** qualquer erro após a confirmação preserva ou restaura a versão anterior (§8.3.3f). Erro antes (rede/hash) não altera nada.

Ameaça residual conhecida: quem comprometer o repositório/GitHub pode publicar um `.exe` malicioso com hash “correto”. Mitigações previstas: releases só via CI a partir de tag (§5), revisão de código antes do bump (§9), e assinatura Authenticode como evolução (§8.2). Isso é risco aceito e documentado — não ignorado.

---

## 11. Modo desenvolvedor (não é o fluxo do usuário)

Rodando `python src/main.py` (não congelado), o botão de update **não** baixa `.exe`: ele informa que o rebuild é manual (`git pull` + `build.bat` + reiniciar) — ou, se um dia for implementado, faz `git fetch` apenas para *detectar* e continua exigindo confirmação + comandos manuais. Motivo: build local depende de Python/PyInstaller que nem todo usuário tem, e compilar código baixado na máquina é exatamente o anti-padrão que §1 evita.

---

## 12. Riscos e alternativas consideradas

| Risco / alternativa | Tratamento |
|---|---|
| Windows impede sobrescrever `.exe` rodando | Helper com rename `.old`/`.new` + rollback (§8.3) |
| Antivírus sinaliza `.exe` novo/hash novo | Hash publicado no `latest.json` + releases só via CI; assinatura Authenticode como evolução (§8.2) |
| Usuário em pasta protegida (`Program Files`) | Falha graciosa + instrução de mover para pasta de usuário (§8.4) |
| Rede cai no meio do download | Arquivo parcial apagado; versão atual intacta (§8.1) |
| Release errada publicada (versão menor/hash errado) | Cliente nunca faz downgrade (§4.4); correção = nova `PATCH` (§9) |
| Update “automático” (baixar sem perguntar) | **Rejeitado** — viola o consentimento (§10.3) |
| Velopack / Squirrel.Windows | **Rejeitado por ora** — maduros, mas exigem empacotamento próprio; overkill para um `.exe` PyInstaller único. Reavaliar se o app ganhar instalador |
| `winget` / loja | Fora de escopo |

---

## 13. Plano de implementação (ordem sugerida, para o próximo contexto)

1. Bump inicial + `CHANGELOG.md` (§9) e tag de base `v1.3.0` se ainda não existir.
2. `.github/workflows/release.yml` (§5.2) chamando build/teste existentes; publicar primeira release e conferir assets/hash.
3. `src/updater.py`: parse de versão (§4.4), consulta `latest.json` (§7.1), decisão (§7.2) — com testes em `tests/` (mock de rede; nenhum teste deve chamar o GitHub real).
4. UI em `src/gui.py`: toast (§7.3.1), badge na sidebar (§7.3.2), diálogo de confirmação (§7.3.3).
5. Download + verificação SHA-256 (§8.1–8.2) com progresso/cancelamento.
6. Helper de troca + rollback (§8.3), limpeza de resíduos (§8.5) e religação preservando `--minimized`.
7. Aceite: (a) release `X > instalada` → aviso → atualizar → religa na nova versão, autostart correto; (b) “Agora não” → segue usando; (c) hash adulterado → aborto preservando a atual; (d) offline → app sobe normal, sem aviso.

Ao concluir qualquer etapa, atualizar este documento (status no topo) no mesmo commit.

---

## 14. Referências internas

- Versão: `src/config.py:19` (`APP_VERSION`), exibida em `src/gui.py:288`.
- Build: `build.bat` (flags do PyInstaller — replicar exatamente no CI, §5.2.4).
- Autostart: `src/autostart.py` (chave `Run`/`RubinOTWatcher`, relançamento `--minimized`).
- Dados do usuário (intocados pelo update): `%APPDATA%\RubinOTWatcher\config.json` — ver `src/config.py`.
- UI/toast/diálogos: `src/gui.py` (`toast` em `:201`, sidebar em `:288`, padrão modal em `:822`).
- Entrada/processos filhos: `src/main.py` (`main()` em `:300`, `login_embedded` em `:157` como padrão de subprocesso).

---

*Fim da especificação. Próximo passo: aprovar §13 ou ajustar qualquer decisão acima antes de codar.*
