---
description: Diagnostica a bio-stack — ferramentas, chaves, GPU, servidores MCP e endpoints NVIDIA — e diz exatamente o que consertar.
allowed-tools: Bash, Read, Glob, mcp__nvidia-bio__nim_config, mcp__nvidia-bio__nim_probe_endpoints
---

Faça um diagnóstico completo da bio-stack e entregue um relatório acionável.

## 1. Ferramentas de base

```bash
nvidia-smi --query-gpu=name,memory.total,memory.used,compute_cap,driver_version --format=csv
```

Depois verifique a presença de: `git`, `node`, `npm`, `uv`, `uvx`, `python`,
`Rscript`. No PowerShell (`nextflow`, `docker` e `samtools` ficam de fora de
propósito: só existem no WSL, e MISS deles aqui é o esperado — a presença
real é conferida na seção 1b):

```powershell
'git','node','npm','uv','uvx','python' | ForEach-Object { $c = Get-Command $_ -CommandType Application -ErrorAction SilentlyContinue | Where-Object Source -notlike '*\WindowsApps\*' | Select-Object -First 1; if ($c) { "OK   $_  $($c.Source)" } else { "MISS $_" } }
$r = Get-ChildItem 'C:\Program Files\R\R-*\bin\Rscript.exe' -ErrorAction SilentlyContinue | Select-Object -Last 1; if ($r) { "OK   Rscript  $($r.FullName)" } else { "MISS Rscript" }
```

> `-CommandType Application` não é enfeite: sem ele, `Get-Command R` acha o
> alias `r → Invoke-History` do PowerShell e responde `OK R` numa máquina sem
> R (medido em 2026-12-08). O instalador do R não põe nada no PATH, por isso o
> `Rscript.exe` é procurado pelo caminho. O filtro de `WindowsApps` descarta o
> stub de `python.exe` da Microsoft Store, que não é interpretador.

## 1b. Camada de CLIs no WSL (pixi)

As ferramentas de bioinformática vivem no WSL, num ambiente pixi por
ferramenta, declaradas em `bootstrap/pixi-global.toml`. Sem cifrão na linha
de comando (armadilha 1) e com `bash -lc` (armadilha 3):

```powershell
$d = [Environment]::GetEnvironmentVariable('BIO_STACK_WSL_DISTRO', 'User'); if (-not $d) { $d = 'Ubuntu-26.04' }
wsl -d $d -- bash -lc "pixi --version && pixi global list"
wsl -d $d -- bash -lc "command -v nextflow docker iqtree3 mafft hyphy codeml blastn diamond miniprot datasets nf-test samtools"
```

A distro vem de `BIO_STACK_WSL_DISTRO` (variável de usuário; nesta máquina,
`Ubuntu`). O `$d` é expandido pelo PowerShell antes de chegar ao `wsl`, então
não esbarra na armadilha 1. `WSL_E_DISTRO_NOT_FOUND` aqui é o primeiro item do
relatório: sem a distro, nada das seções 1b e 1c existe.

Ferramenta faltando: `wsl -d $d -- bash -l /mnt/c/Users/user/bio-stack/bootstrap/05_wsl_ferramentas.sh`
reaplica o manifesto inteiro e regrava `bootstrap/pixi-global.snapshot.tsv`.

> `samtools`/`bcftools` respondem pelo pixi (1.24) e não mais pelo apt
> (1.19): o `~/.pixi/bin` vem antes de `/usr/bin` no PATH. O htslib 1.19 do
> Ubuntu tem CVEs abertas no decodificador CRAM, corrigidas na 1.23.1.

## 1c. Pipeline de filogenia

```powershell
wsl -d $d -- bash -lc "cd /mnt/c/Users/user/bio-stack/pipelines/filogenia && nextflow lint main.nf nextflow.config conf modules/local"
uv run --script tests/check_filogenia.py   # ponta a ponta, ~1 min com imagens em cache
```

> `PULADO` no `check_filogenia.py` sai com código 0, mas não é verde: WSL,
> docker ou nextflow não responderam e o pipeline nem rodou.

## 2. Chaves de API

Verifique se estão definidas (sem imprimir o valor):

```powershell
'NVIDIA_API_KEY','NCBI_API_KEY' | ForEach-Object { $v = [Environment]::GetEnvironmentVariable($_, 'User'); if ($v) { "OK   $_ ($($v.Length) chars)" } else { "MISS $_" } }
```

> O `S2_API_KEY` saiu desta sonda em 2026-10-10. Ele era repassado ao servidor
> `biomcp`, e o `biomcp-python` não tem uma única ocorrência de `S2_API_KEY`
> nem de `semanticscholar` — a variável ia para um processo que a ignora.
> Reportar `MISS` para ela criava uma lacuna falsa que já custou tempo de
> investigação. Ver `docs/CHAVES.md` seção 2. **Não reponha** sem antes achar
> um consumidor real.

## 3. Camada NVIDIA

Chame `nim_config` e depois `nim_probe_endpoints`. Reporte quais modelos
respondem e quais deram 404 (slug mudou) ou 403 (licença não cobre).

Sem chave, o `nim_probe_endpoints` recusa. Um `POST {}` sem credencial em cada
rota de `nim_list_models` ainda separa slug errado (404) de rota viva (401) —
mas 403 de licença só aparece com a chave.

## 4. Ambiente Python

Se `.venv` existir, liste os pacotes-chave:

```powershell
.\.venv\Scripts\python.exe -c "import importlib.metadata as m
for p in ['biopython','scanpy','pydeseq2','gget','rdkit','torch']:
    try: print(f'{p}: {m.version(p)}')
    except m.PackageNotFoundError: print(f'{p}: AUSENTE')"
```

> Consulte os **metadados da distribuição**, não o módulo importável: o pacote
> `biopython` importa como `Bio`, e checar por `find_spec("biopython")` reporta
> "AUSENTE" mesmo com ele instalado.

E se torch estiver instalado, confirme CUDA com um kernel de verdade — um wheel
sem `sm_120` instala calado, e o `cuda.is_available()` responde `True` mesmo assim:

```powershell
.\.venv\Scripts\python.exe -c "import torch; a = torch.randn(256, 256, device='cuda'); (a @ a).sum().item(); print('torch', torch.__version__, '| cuda', torch.version.cuda, '| kernel sm_%d%d OK' % torch.cuda.get_device_capability(0))"
```

## 5. Relatório

Entregue uma tabela com três colunas: **componente | estado | o que fazer**.

Ordene por impacto: o que bloqueia mais trabalho primeiro. Para cada item
quebrado, dê o comando exato de correção, não uma descrição.

Se tudo estiver verde, diga isso em uma linha e liste os agentes disponíveis
(`structure-bio`, `omics-analyst`, `seq-designer`, `variant-curator`,
`evo-devo`, `phylo-analyst`, `pipeline-engineer`, `lit-scout`) com um
exemplo de uso de cada.

Não conserte nada sem perguntar — este comando é só diagnóstico.
