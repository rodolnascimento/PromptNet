#!/usr/bin/env python3
"""Resumo estatístico e gráficos a partir de results/results.csv."""
import sys
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
df = pd.read_csv(sys.argv[1] if len(sys.argv) > 1 else ROOT / "results" / "results.csv")
df["api_kb"] = (df.api_bytes_out + df.api_bytes_in) / 1024

print("== Taxa de validação por prompt ==")
print(df.groupby("prompt_id")["valido"].mean().round(2).to_string())
print("\n== Etapas de falha ==")
print(df[df.valido == 0].etapa_falha.value_counts().to_string() or "nenhuma")
if df.deploy_ok.notna().any() and (df.deploy_ok.astype(str) != "").any():
    d = df[df.deploy_ok.astype(str) != ""]
    print("\n== Taxa de deploy bem-sucedido sem edição ==")
    print(d.groupby("prompt_id")["deploy_ok"].mean().round(2).to_string())

agg = df.groupby(["prompt_id", "alvo"]).agg(
    gen_med=("gen_s", "mean"), gen_dp=("gen_s", "std"),
    dry_med=("dry_s", "mean"), deploy_med=("deploy_s", "mean"),
    api_kb=("api_kb", "mean")).round(2)
print("\n== Médias (s e KB) ==")
print(agg.to_string())
agg.to_csv(ROOT / "results" / "resumo.csv")

fig, ax = plt.subplots(figsize=(8, 4))
agg["gen_med"].unstack().plot.bar(ax=ax, yerr=agg["gen_dp"].unstack().fillna(0))
ax.set_ylabel("Tempo de geração (s)"); ax.set_title("Geração por prompt e alvo")
plt.tight_layout(); plt.savefig(ROOT / "results" / "tempo_geracao.png", dpi=150)

fig, ax = plt.subplots(figsize=(8, 4))
agg["api_kb"].unstack().plot.bar(ax=ax)
ax.set_ylabel("Tráfego com a API (KB)"); ax.set_title("Dados trocados com o LLM")
plt.tight_layout(); plt.savefig(ROOT / "results" / "dados_api.png", dpi=150)
print("\nGráficos em results/")
