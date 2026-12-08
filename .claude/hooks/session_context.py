#!/usr/bin/env python3
"""SessionStart: injeta estado real do ambiente no contexto inicial da sessao.

Suporta protocolo Claude Code / Codex (texto puro em stdout) e Google Antigravity
(JSON com injectSteps em stdout quando hookEventName == SessionStart).
"""

import glob
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("BIO_STACK_ROOT") or Path(__file__).resolve().parents[2])

WIN_TOOLS = ["uv", "ruff", "git", "Rscript", "pymol", "slicer", "blender", "chimerax"]
WSL_TOOLS = [
    "docker", "nextflow", "nf-core", "iqtree3", "mafft", "famsa", "muscle",
    "clipkit", "trimal", "raxml-ng", "FastTree", "astral4", "hyphy", "codeml",
    "blastn", "diamond", "hmmsearch", "mmseqs", "orthofinder", "featureCounts",
    "stringtie", "miniprot", "minimap2", "samtools", "bcftools", "bedtools",
    "seqkit", "csvtk", "taxonkit", "datasets", "esearch", "gffread",
    "liftOver", "bigWigAverageOverBed", "duckdb", "parallel", "nf-test",
]
ENV_KEYS = ["NVIDIA_API_KEY", "NCBI_API_KEY", "WANDB_API_KEY"]

# Nenhum destes entra no PATH pelo instalador, e a versao vai no nome da pasta:
# por isso padroes glob, e nao uma lista de versoes que envelhece a cada
# atualizacao (a anterior parava em Slicer 5.8.1 e ChimeraX 1.11).
WIN_FALLBACKS = {
    "uv": [str(Path.home() / ".local" / "bin" / "uv.exe")],
    "ruff": [str(Path.home() / ".local" / "bin" / "ruff.exe")],
    "Rscript": [
        "C:/Program Files/R/R-*/bin/Rscript.exe",
        "C:/Program Files/R/R-*/bin/x64/Rscript.exe",
    ],
    "pymol": [
        "C:/ProgramData/pymol/PyMOLWin.exe",
        "C:/ProgramData/pymol/Scripts/pymol.cmd",
    ],
    "slicer": [
        str(Path.home() / "AppData" / "Local" / "slicer.org" / "3D Slicer *" / "Slicer.exe"),
        "C:/ProgramData/slicer.org/3D Slicer */Slicer.exe",
    ],
    "blender": ["C:/Program Files/Blender Foundation/Blender */blender.exe"],
    "chimerax": ["C:/Program Files/ChimeraX*/bin/ChimeraX-console.exe"],
}


def _carregar_dotenv() -> None:
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                for k in (*ENV_KEYS, "BIO_STACK_WSL_DISTRO"):
                    if not os.environ.get(k):
                        try:
                            v, _ = winreg.QueryValueEx(key, k)
                            if isinstance(v, str) and v.strip():
                                os.environ[k] = v.strip()
                        except OSError:
                            pass
        except OSError:
            pass
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    try:
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, _, v = s.partition("=")
            k, v = k.strip(), v.strip().strip("'\"")
            if k and v and k not in os.environ:
                os.environ[k] = v
    except OSError:
        pass


def _win_presente(cmd: str) -> bool:
    if shutil.which(cmd):
        return True
    return any(glob.glob(p) for p in WIN_FALLBACKS.get(cmd, []))


def _distro() -> str:
    """Lida depois de _carregar_dotenv(): a variavel pode existir so no registro
    (HKCU\\Environment), quando a sessao nasceu antes de ela ser criada."""
    return os.environ.get("BIO_STACK_WSL_DISTRO") or "Ubuntu-26.04"


def _wsl_presentes(distro: str) -> tuple[list[str], list[str], str | None]:
    """(presentes, ausentes, motivo). Com motivo, a sonda nao respondeu e nada
    foi conferido.

    Nunca preenche a lista a partir do manifesto. Ate 2026-12-08 este hook caia
    no bootstrap/pixi-global.toml quando a sonda falhava, e anunciava 37/37
    ferramentas numa distro que nem existia.
    """
    if not shutil.which("wsl"):
        return [], [], "wsl.exe fora do PATH"
    probe = "command -v " + " ".join(WSL_TOOLS) + " 2>/dev/null || true"
    try:
        proc = subprocess.run(
            ["wsl", "-d", distro, "--", "bash", "-lc", probe],
            capture_output=True, text=True, timeout=15,
            encoding="utf-8", errors="replace",
            env={**os.environ, "WSL_UTF8": "1"},
        )
    except subprocess.TimeoutExpired:
        return [], [], "a distro nao respondeu em 15 s (parada ou subindo)"
    except OSError as exc:
        return [], [], f"wsl.exe falhou: {exc}"
    found = {
        line.rsplit("/", 1)[-1].strip()
        for line in proc.stdout.replace("\r", "").splitlines()
        if line.strip().startswith("/")
    }
    if proc.returncode != 0 and not found:
        msg = (proc.stdout + proc.stderr).replace("\x00", "").strip().splitlines()
        return [], [], f"distro indisponivel ({msg[0] if msg else f'codigo {proc.returncode}'})"
    return [t for t in WSL_TOOLS if t in found], [t for t in WSL_TOOLS if t not in found], None


def gpu_summary() -> str:
    if not shutil.which("nvidia-smi"):
        return "GPU: nvidia-smi nao encontrado"
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version",
             "--format=csv,noheader"],
            text=True, timeout=5, encoding="utf-8", errors="replace",
        ).strip()
        return f"GPU: {out}"
    except Exception as e:
        return f"GPU: erro ao consultar ({e})"


def build_context_text() -> str:
    sys.stdout.reconfigure(encoding="utf-8")
    _carregar_dotenv()
    lines = ["=== bio-stack: contexto da sessao ==="]
    lines.append(gpu_summary())

    win_ok = [t for t in WIN_TOOLS if _win_presente(t)]
    win_miss = [t for t in WIN_TOOLS if t not in win_ok]
    lines.append(f"Ferramentas presentes (Windows): {', '.join(win_ok) or 'nenhuma'}")
    if win_miss:
        lines.append(f"Ferramentas ausentes (Windows): {', '.join(win_miss)}")

    distro = _distro()
    wsl_ok, wsl_miss, motivo = _wsl_presentes(distro)
    if motivo:
        lines.append(f"Ferramentas no WSL ({distro}): NAO CONFERIDAS - {motivo}. "
                     f"Esperadas pela stack: {', '.join(WSL_TOOLS)}")
    else:
        lines.append(f"Ferramentas no WSL ({distro}, {len(wsl_ok)}/{len(WSL_TOOLS)}): "
                     f"{', '.join(wsl_ok) or 'nenhuma'}")
        if wsl_miss:
            lines.append(f"Ferramentas ausentes no WSL ({distro}): {', '.join(wsl_miss)}")

    key_status = [f"{k}={'OK' if os.environ.get(k) else 'AUSENTE'}" for k in ENV_KEYS]
    lines.append(f"Chaves: {', '.join(key_status)}")

    prov = ROOT / "runs" / "provenance.jsonl"
    if prov.exists():
        try:
            n = sum(1 for _ in prov.open(encoding="utf-8", errors="ignore"))
            lines.append(f"Provenance log: {n} operacoes registradas em runs/provenance.jsonl")
        except Exception:
            pass

    lines.append("Escopo: pesquisa academica em bioinformatica e biologia estrutural. "
                 "Dados em data/raw/ sao somente-leitura.")
    return "\n".join(lines)


def main() -> None:
    payload = {}
    try:
        raw = sys.stdin.read().strip()
        if raw:
            payload = json.loads(raw)
    except Exception:
        payload = {}

    text = build_context_text()
    if isinstance(payload, dict) and payload.get("hookEventName") == "SessionStart":
        print(json.dumps({
            "injectSteps": [
                {"systemMessage": {"systemMessage": text}}
            ]
        }, ensure_ascii=False))
    else:
        print(text)
    sys.exit(0)


if __name__ == "__main__":
    main()
