#!/usr/bin/env python3
"""NetConfig (reprodução): linguagem natural -> playbook Ansible -> validação -> deploy.

Fases (como no artigo, com a API oficial no lugar do Puppeteer):
  1. requisição   2. geração (LLM)   3. filtragem/validação   4. implantação (Ansible)

Uso:
  export ANTHROPIC_API_KEY=...  NET_PASS=...
  python netconfig.py "Configure OSPF area 0 ..." --limit R1
  python netconfig.py            # modo interativo (pede o prompt)
  python netconfig.py "..." --apply   # aplica após confirmação (use --yes para pular)
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).parent
OUT_DIR = ROOT / "generated"
MODEL = os.environ.get("NETCONFIG_MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = """Você gera playbooks Ansible para roteadores Cisco IOS.
Regras:
- Responda SOMENTE com um playbook YAML válido, começando com '---'. Sem explicações.
- Use `hosts: routers` e `gather_facts: no`.
- Prefira cisco.ios.ios_config (com `lines` e `parents`) ou módulos de recurso
  (ios_interfaces, ios_l3_interfaces, ios_ospfv2, ios_static_routes).
- Use sintaxe IOS exata, sem abreviações duvidosas. Nunca use 'reload' nem 'erase'.
- Adicione `save_when: modified` na última tarefa de ios_config.
"""

# Erros de digitação / comandos perigosos que a validação sintática de YAML não pega.
IOS_TYPOS = {"execluded": "excluded", "adress": "address", "defualt": "default",
             "shudown": "shutdown", "netowrk": "network"}
FORBIDDEN = [r"\breload\b", r"\berase\b", r"\bformat\b", r"\bdelete\b"]


def generate(prompt: str) -> dict:
    """Chama a LLM. Retorna yaml_text e métricas (tempo, bytes de requisição/resposta)."""
    import anthropic
    client = anthropic.Anthropic()
    payload = {"model": MODEL, "max_tokens": 2000, "system": SYSTEM_PROMPT,
               "messages": [{"role": "user", "content": prompt}]}
    t0 = time.perf_counter()
    resp = client.messages.create(**payload)
    elapsed = time.perf_counter() - t0
    raw = resp.content[0].text
    return {
        "yaml_text": extract_yaml(raw),
        "raw": raw,
        "gen_seconds": elapsed,
        "api_bytes_out": len(json.dumps(payload).encode()),
        "api_bytes_in": len(raw.encode()),
        "tokens_in": resp.usage.input_tokens,
        "tokens_out": resp.usage.output_tokens,
    }


def extract_yaml(text: str) -> str:
    m = re.search(r"```(?:ya?ml)?\n(.*?)```", text, re.S)
    body = (m.group(1) if m else text).strip()
    idx = body.find("---")
    if idx > 0:
        body = body[idx:]
    return body + "\n"


def validate(path: Path) -> dict:
    """Retorna {ok, stage, errors}. Etapas: yaml -> estrutura -> léxica -> ansible syntax -> lint."""
    errors = []
    text = path.read_text()
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        return {"ok": False, "stage": "yaml", "errors": [str(e)]}
    if not isinstance(data, list) or not all(isinstance(p, dict) and "tasks" in p for p in data):
        return {"ok": False, "stage": "estrutura", "errors": ["playbook deve ser lista de plays com 'tasks'"]}
    low = text.lower()
    for wrong, right in IOS_TYPOS.items():
        if wrong in low:
            errors.append(f"possível erro de digitação: '{wrong}' (correto: '{right}')")
    for pat in FORBIDDEN:
        if re.search(pat, low):
            errors.append(f"comando proibido: {pat}")
    if errors:
        return {"ok": False, "stage": "lexica", "errors": errors}
    r = subprocess.run(["ansible-playbook", str(path), "--syntax-check"],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        return {"ok": False, "stage": "ansible_syntax", "errors": [r.stderr or r.stdout]}
    if subprocess.run(["which", "ansible-lint"], capture_output=True).returncode == 0:
        r = subprocess.run(["ansible-lint", "-q", str(path)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            # lint costuma reclamar de estilo; registramos, mas não bloqueamos.
            return {"ok": True, "stage": "lint_warn", "errors": [r.stdout.strip()[:500]]}
    return {"ok": True, "stage": "ok", "errors": []}


def deploy(path: Path, limit: str | None, check: bool = False) -> dict:
    cmd = ["ansible-playbook", str(path), "--diff"]
    if limit:
        cmd += ["--limit", limit]
    if check:
        cmd.append("--check")
    t0 = time.perf_counter()
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return {"ok": r.returncode == 0, "seconds": time.perf_counter() - t0,
            "output": r.stdout + r.stderr}


def run_pipeline(prompt: str, limit: str | None, apply: bool, yes: bool, tag: str = "run") -> dict:
    OUT_DIR.mkdir(exist_ok=True)
    g = generate(prompt)
    path = OUT_DIR / f"{tag}_{int(time.time())}.yml"
    path.write_text(g["yaml_text"])
    t0 = time.perf_counter()
    v = validate(path)
    val_seconds = time.perf_counter() - t0
    result = {"playbook": str(path), "gen": g, "validation": v, "val_seconds": val_seconds, "deploy": None}
    if not v["ok"]:
        return result
    dry = deploy(path, limit, check=True)           # dry-run (--check) antes de aplicar
    result["dry_run"] = {"ok": dry["ok"], "seconds": dry["seconds"]}
    if apply and dry["ok"]:
        if not yes:
            print(g["yaml_text"])
            if input("Aplicar nos roteadores? [s/N] ").strip().lower() != "s":
                return result
        result["deploy"] = deploy(path, limit)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", nargs="?", help="Descrição em linguagem natural")
    ap.add_argument("--limit", help="Hosts do inventário (ex.: R1 ou R1,R2,R3)")
    ap.add_argument("--apply", action="store_true", help="Aplica o playbook após validar")
    ap.add_argument("--yes", action="store_true", help="Não pedir confirmação")
    a = ap.parse_args()
    prompt = a.prompt or input("Descreva a configuração desejada: ")
    res = run_pipeline(prompt, a.limit, a.apply, a.yes)
    print(f"\nPlaybook: {res['playbook']}")
    print(f"Geração: {res['gen']['gen_seconds']:.1f}s | Validação: {res['validation']['stage']} "
          f"({'OK' if res['validation']['ok'] else 'FALHOU'})")
    for e in res["validation"]["errors"]:
        print("  -", e)
    if res.get("deploy"):
        print(f"Deploy: {'OK' if res['deploy']['ok'] else 'FALHOU'} em {res['deploy']['seconds']:.1f}s")
    sys.exit(0 if res["validation"]["ok"] else 1)


if __name__ == "__main__":
    main()
