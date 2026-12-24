#!/usr/bin/env python3
"""Roda os prompts de prompts/prompts.csv N vezes em 1 e 3 roteadores e grava results/results.csv.

Mede separadamente: geração (LLM), validação, dry-run, deploy; bytes de/para a API;
e se o deploy funcionou sem edição manual (acurácia).

Uso:
  python scripts/run_experiments.py --reps 10                # só gera+valida (seguro)
  python scripts/run_experiments.py --reps 10 --apply        # aplica e reseta o lab a cada rodada
"""
import argparse, csv, subprocess, sys, time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import netconfig  # noqa: E402

TARGETS = {"1_roteador": "R1", "3_roteadores": "R1,R2,R3"}
FIELDS = ["timestamp", "prompt_id", "categoria", "alvo", "rep", "gen_s", "val_s", "dry_s",
          "deploy_s", "api_bytes_out", "api_bytes_in", "tokens_in", "tokens_out",
          "valido", "etapa_falha", "dry_ok", "deploy_ok", "playbook"]


def reset_lab():
    subprocess.run(["ansible-playbook", "playbooks/reset_lab.yml"], cwd=ROOT, capture_output=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--apply", action="store_true", help="aplica nos roteadores (exige baseline salvo)")
    ap.add_argument("--only", help="ids de prompts separados por vírgula (ex.: P1,P4)")
    ap.add_argument("--out", default=str(ROOT / "results" / "results.csv"))
    a = ap.parse_args()

    prompts = list(csv.DictReader(open(ROOT / "prompts" / "prompts.csv", encoding="utf-8")))
    if a.only:
        wanted = set(a.only.split(","))
        prompts = [p for p in prompts if p["id"] in wanted]

    out = Path(a.out)
    new = not out.exists()
    with open(out, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        for p in prompts:
            for alvo, limit in TARGETS.items():
                for rep in range(1, a.reps + 1):
                    print(f"[{p['id']}] {alvo} rep {rep}/{a.reps}", flush=True)
                    try:
                        r = netconfig.run_pipeline(p["prompt"], limit, a.apply, yes=True, tag=p["id"])
                    except Exception as e:  # falha de API etc.
                        print("  erro:", e)
                        continue
                    dep = r.get("deploy")
                    w.writerow({
                        "timestamp": datetime.now().isoformat(timespec="seconds"),
                        "prompt_id": p["id"], "categoria": p["categoria"], "alvo": alvo, "rep": rep,
                        "gen_s": round(r["gen"]["gen_seconds"], 2),
                        "val_s": round(r["val_seconds"], 2),
                        "dry_s": round(r.get("dry_run", {}).get("seconds", 0), 2),
                        "deploy_s": round(dep["seconds"], 2) if dep else "",
                        "api_bytes_out": r["gen"]["api_bytes_out"],
                        "api_bytes_in": r["gen"]["api_bytes_in"],
                        "tokens_in": r["gen"]["tokens_in"], "tokens_out": r["gen"]["tokens_out"],
                        "valido": int(r["validation"]["ok"]),
                        "etapa_falha": "" if r["validation"]["ok"] else r["validation"]["stage"],
                        "dry_ok": int(r.get("dry_run", {}).get("ok", False)),
                        "deploy_ok": int(dep["ok"]) if dep else "",
                        "playbook": Path(r["playbook"]).name,
                    })
                    f.flush()
                    if a.apply:
                        reset_lab()
    print("Resultados em", out)


if __name__ == "__main__":
    main()
