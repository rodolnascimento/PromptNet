# Roteiro de coleta de métricas

Objetivo: reproduzir os testes do artigo (1 e 3 roteadores) corrigindo as lacunas
de medição: tempos separados por etapa, tráfego da API separado do tráfego SSH,
baseline manual e taxa de acerto.

## 0. Preparação (uma vez)
1. Laboratório no ar, SSH funcionando nos 3 roteadores, IPs em `inventory/hosts.ini`.
2. `export NET_USER=admin NET_PASS=... ANTHROPIC_API_KEY=...`
3. Conferir conectividade: `ansible routers -m cisco.ios.ios_command -a "commands='show version'"`
4. Com a rede no estado limpo: `ansible-playbook playbooks/save_baseline.yml`
   (se o filesystem for `bootflash:`, use `-e baseline_fs=bootflash:`).
5. Testar o reset: `ansible-playbook playbooks/reset_lab.yml`

## 1. Teste 1: `show ip interface brief` (só Ansible, sem IA)
Mede o custo do Ansible isolado, como no artigo (Figs. 7.a e 7.b).

Repita 10 vezes para R1 e 10 para R1,R2,R3:
```bash
sudo scripts/capture_ssh.sh <iface> t1_1rot_01 -- ansible-playbook playbooks/show_ip_int_brief.yml --limit R1
sudo scripts/capture_ssh.sh <iface> t1_3rot_01 -- ansible-playbook playbooks/show_ip_int_brief.yml
```
Cada execução acrescenta uma linha a `results/ssh_traffic.csv`
(timestamp, teste, segundos, bytes SSH, pcap).

## 2. Testes 2 e 3: com IA (IP básico, DHCP, OSPF, rota estática, composto)
```bash
python scripts/run_experiments.py --reps 10                # gera + valida + dry-run
python scripts/run_experiments.py --reps 10 --apply        # idem + deploy e reset do lab
```
Faça primeiro a rodada sem `--apply` para ver a taxa de validação, depois a com `--apply`.
Para medir o tráfego SSH do deploy, rode também algumas repetições via `capture_ssh.sh`:
```bash
sudo scripts/capture_ssh.sh <iface> p6_3rot_01 -- python netconfig.py "<prompt P6>" --apply --yes
```
(Nesse caso o pcap só filtra a porta 22, então o tráfego da API não entra.)

## 3. Baseline manual (o que falta no artigo)
Peça a 1 a 3 pessoas que apliquem a mesma configuração (P1 a P6) pelo CLI em 1 e em 3
roteadores, cronometrando do início da digitação até o `show run` confirmando.
Registre em `results/manual.csv`: `pessoa,prompt_id,alvo,segundos,erros_corrigidos`.
Sem isso, a frase "de horas para minutos" continua sendo só uma afirmação.

## 4. Acurácia
Para cada execução, `results.csv` traz:
- `valido`: passou na validação (YAML, estrutura, léxica, `--syntax-check`).
- `dry_ok`: passou no `--check`.
- `deploy_ok`: o Ansible aplicou sem erro (só com `--apply`).

Para confirmar que a configuração está **semanticamente** correta, confira ao fim de cada
prompt (manualmente, por amostragem ou por script) o `show run` contra o esperado,
por exemplo `show ip ospf interface brief`, `show ip dhcp pool`, `show ip route static`.
Lembre que `valido=1` não significa configuração correta: a validação não conhece o IOS.

## 5. Análise
```bash
python scripts/analyze.py
```
Gera `results/resumo.csv`, `tempo_geracao.png` e `dados_api.png`.

## 6. O que reportar
| Métrica | Fonte |
|---|---|
| Tempo de geração (LLM) | `gen_s` |
| Tempo de validação e dry-run | `val_s`, `dry_s` |
| Tempo de deploy | `deploy_s` |
| Dados com a API (KB) | `api_bytes_out + api_bytes_in` |
| Dados SSH com os roteadores (KB) | `ssh_traffic.csv` |
| Taxa de validação / deploy sem edição | `valido`, `deploy_ok` |
| Baseline manual | `manual.csv` |

Reporte média, desvio padrão e n. O artigo não informa o número de repetições.

## 7. Cuidados
- Não envie IPs ou topologias reais de produção a uma API externa.
- Rode `--apply` só no laboratório.
- Fixe e registre o modelo (`NETCONFIG_MODEL`) e a data dos testes.
