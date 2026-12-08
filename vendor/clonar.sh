#!/usr/bin/env bash
# bio-stack — clones de terceiros que nao sao pacote instalavel.
#
#   bash vendor/clonar.sh
#
# Idempotente. O conteudo de vendor/ NAO e versionado aqui (sao clones, e o
# .gitignore os exclui): este script e o artefato que reconstroi.
#
# BoneJ_Headless (harshamarupudi56, BSD-3-Clause) nao existe no PyPI nem no
# conda — e um conjunto de scripts que pilota o Fiji+BoneJ em modo headless
# pela API do ImageJ. O repositorio inteiro tem 415 MB, e quase tudo e imagem
# de exemplo em ROIs/ e Examples/; o codigo sao ~20 KB. Por isso o checkout e
# esparso: `--filter=blob:none` nao baixa blob que o checkout nao pedir, e
# sparse-checkout pede so os diretorios de codigo.
#
# Para trazer tambem os exemplos (os 400 MB), depois do clone:
#   git -C vendor/BoneJ_Headless sparse-checkout add Examples ROIs
set -euo pipefail

# `pwd -W` (Git Bash) da C:/...: o git.exe do Windows nao entende /c/... quando
# MSYS_NO_PATHCONV=1 esta exportado (armadilha 2 do CLAUDE.md), e o `git -C`
# morre com "cannot change to". Fora do Git Bash o -W nao existe e vale o pwd.
aqui="$(cd "$(dirname "${BASH_SOURCE[0]}")" && { pwd -W 2>/dev/null || pwd; })"

# opencap-processing (stanfordnmbl, Apache-2.0) tambem nao e pacote: sao
# scripts que importam `opensim`. O ambiente que os roda e ~/envs/opencap no
# WSL, montado por bootstrap/06_wsl_envs_biomec.sh. Clone completo e raso: os
# 13 MB sao codigo e modelo de exemplo, nao ha o que podar.
if [ ! -d "$aqui/opencap-processing/.git" ]; then
  git clone --depth 1 https://github.com/stanfordnmbl/opencap-processing.git     "$aqui/opencap-processing"
else
  git -C "$aqui/opencap-processing" fetch --depth 1 origin
  git -C "$aqui/opencap-processing" reset --hard origin/HEAD
fi
echo "opencap-processing em $aqui/opencap-processing"
echo "  rodar com: pixi run --manifest-path ~/envs/opencap/pixi.toml python <script>"
echo "  o servico OpenCap exige conta: python createAuthenticationEnvFile.py"

if [ ! -d "$aqui/BoneJ_Headless/.git" ]; then
  git clone --filter=blob:none --no-checkout --depth 1 \
    https://github.com/harshamarupudi56/BoneJ_Headless.git \
    "$aqui/BoneJ_Headless"
  git -C "$aqui/BoneJ_Headless" sparse-checkout init --cone
  git -C "$aqui/BoneJ_Headless" sparse-checkout set \
    BoneJ_Scripts BoneJ_Analysis Secondary_Scripts Doc
  git -C "$aqui/BoneJ_Headless" checkout
else
  git -C "$aqui/BoneJ_Headless" fetch --depth 1 origin
  git -C "$aqui/BoneJ_Headless" reset --hard origin/HEAD
fi

echo "BoneJ_Headless em $aqui/BoneJ_Headless"
echo "Requer Fiji com a update site BoneJ habilitada. Nesta maquina:"
echo "  C:/Users/user/Apps/Fiji.app/ImageJ-win64.exe"

# addgene-mcp (longevity-genie, MIT) e pacote no PyPI, mas parou em 2025-06-20
# (v0.1.3) e a busca voltava vazia, sem erro, por dois motivos medidos em
# 2026-12-08:
#   - o Scrapy 2.14 tirou scrapy.spidermiddlewares.offsite, que o settings do
#     pacote ainda carrega: o spider morre antes do primeiro request. O pino
#     scrapy<2.14 entra pelo `uvx --with` do .mcp.json;
#   - a Addgene trocou o titulo do resultado de h3.search-result-title para h2,
#     e o seletor nao acha nenhum plasmideo.
# O clone fica no ultimo commit e recebe a troca de seletor abaixo.
ADDGENE_COMMIT=b402762fdf10de6c5a179700f4dd7912a31682f2
ADDGENE_SPIDER="$aqui/addgene-mcp/src/addgene_mcp/scrapy_addgene/spiders/plasmids.py"
if [ ! -d "$aqui/addgene-mcp/.git" ]; then
  git init -q "$aqui/addgene-mcp"
  git -C "$aqui/addgene-mcp" remote add origin https://github.com/longevity-genie/addgene-mcp.git
fi
git -C "$aqui/addgene-mcp" fetch -q --depth 1 origin "$ADDGENE_COMMIT"
git -C "$aqui/addgene-mcp" reset -q --hard "$ADDGENE_COMMIT"
sed -i "s/entry.css('h3.search-result-title span a')/entry.css('h2 span a, h3.search-result-title span a')/" "$ADDGENE_SPIDER"
if ! grep -qF "entry.css('h2 span a, h3.search-result-title span a')" "$ADDGENE_SPIDER"; then
  echo "FALHA: o seletor do addgene-mcp nao foi trocado em $ADDGENE_SPIDER" >&2
  exit 1
fi
echo "addgene-mcp em $aqui/addgene-mcp (commit ${ADDGENE_COMMIT:0:7}, seletor h2 aplicado)"
