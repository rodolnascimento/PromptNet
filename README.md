# Config-lab: reprodução do PromptNet

Pipeline: linguagem natural → playbook Ansible (LLM via API) → validação → dry-run → deploy.
com a API do Claude.

## Estrutura
```
ansible.cfg                  configuração do Ansible
inventory/hosts.ini          roteadores (edite os IPs)
inventory/group_vars/        conexão network_cli; usuário/senha via NET_USER / NET_PASS
playbooks/                   show_ip_int_brief, save_baseline, reset_lab, backup
prompts/prompts.csv          prompts dos experimentos (P1 a P6)
netconfig.py                 pipeline principal (CLI)
scripts/run_experiments.py   roda os experimentos e grava results/results.csv
scripts/capture_ssh.sh       mede tráfego SSH com tcpdump
scripts/analyze.py           resumo e gráficos
docs/roteiro_metricas.md     roteiro completo de coleta
```

## Início rápido
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
ansible-galaxy collection install cisco.ios ansible.netcommon ansible.posix

export ANTHROPIC_API_KEY=...  NET_USER=admin  NET_PASS=...
ansible routers -m cisco.ios.ios_command -a "commands='show ip int brief'"   # testa o lab
ansible-playbook playbooks/save_baseline.yml                                  # salva baseline

python netconfig.py "Configure OSPF processo 1 na Area 0 para 192.168.60.0/24" --limit R1
python netconfig.py "..." --limit R1 --apply
```

## Etapas de validação
1. YAML válido  2. estrutura de playbook  3. erros de digitação conhecidos e comandos proibidos
4. `ansible-playbook --syntax-check`  5. `ansible-lint` (aviso)  6. `--check --diff` (dry-run)
7. Confirmação humana antes do deploy (a menos que use `--yes`).

Limite: nenhuma etapa conhece a sintaxe do IOS. Um comando inválido só aparece no deploy,
por isso use o baseline e `reset_lab.yml` como rollback.

## Outro fabricante
Troque `ansible_network_os` e a coleção (ex.: `arista.eos.eos`) em `group_vars`, os módulos citados
no `SYSTEM_PROMPT` de `netconfig.py` e os comandos de `save_baseline.yml` / `reset_lab.yml`.

## Comandos Extras para tirar erros
Escrevi e conferi a sintaxe dos scripts, mas não os executei contra roteadores reais nem contra a API.
Os comandos de baseline (`copy` / `configure replace`) e o filesystem (`flash:` vs `bootflash:`) podem
precisar de ajuste na sua imagem.

mkdir -p ~/.ssh
chmod 700 ~/.ssh

cat << 'EOF' >> ~/.ssh/config
Host 192.168.75.*
    KexAlgorithms +diffie-hellman-group14-sha1,diffie-hellman-group1-sha1
    HostKeyAlgorithms +ssh-rsa
    PubkeyAcceptedKeyTypes +ssh-rsa
EOF

chmod 600 ~/.ssh/config



ssh -o KexAlgorithms=+diffie-hellman-group1-sha1 -o HostKeyAlgorithms=+ssh-rsa admin@192.168.75.129

printf "Host 192.168.75.*\n    KexAlgorithms +diffie-hellman-group14-sha1,diffie-hellman-group1-sha1\n    HostKeyAlgorithms +ssh-rsa\n    PubkeyAcceptedKeyTypes +ssh-rsa\n" > ~/.ssh/config && chmod 600 ~/.ssh/config

python netconfig.py "Crie um pool DHCP chamado DHCP_POOL para a rede 192.168.75.0/24 com default-router 192.168.75.129 e exclua os endereços 192.168.175.1 a 192.168.175.32." --limit R1

sed -i '0,/^import argparse/s//from __future__ import annotations\nimport argparse/' netconfig.py


sed -i 's/^from future import annotations/from \x5f\x5ffuture\x5f\x5f import annotations/' netconfig.py
grep -n future netconfig.py
python netconfig.py --help


sed -i 's/raw = resp.content\[0\].text/raw = "".join(b.text for b in resp.content if b.type == "text")/' netconfig.py
sed -i 's/"max_tokens": 2000/"max_tokens": 4096/' netconfig.py
grep -n 'raw =\|max_tokens' netconfig.py

sed -i 's/raw = resp.content.0..text/raw = "".join(b.text for b in resp.content if b.type == "text")/' netconfig.py
sed -i 's/"max_tokens": 2000/"max_tokens": 4096/' netconfig.py
grep -n -e 'raw =' -e max_tokens netconfig.py

cat generated/run_1798243442.yml

ansible-playbook generated/run_1798243442.yml --check --diff --limit R1

ansible-playbook generated/run_1798243442.yml --diff --limit R1
