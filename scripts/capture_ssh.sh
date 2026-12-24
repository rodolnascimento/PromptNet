#!/usr/bin/env bash
# Captura o tráfego SSH entre o nó de controle e os roteadores durante um teste.
# Uso: sudo scripts/capture_ssh.sh <interface> <nome_do_teste> -- <comando a medir>
# Ex.:  sudo scripts/capture_ssh.sh ens33 t1_3rot -- ansible-playbook playbooks/show_ip_int_brief.yml
set -euo pipefail
IFACE="$1"; NAME="$2"; shift 2
[ "${1:-}" = "--" ] && shift
mkdir -p results/pcaps
PCAP="results/pcaps/${NAME}.pcap"

tcpdump -i "$IFACE" -w "$PCAP" 'tcp port 22' >/dev/null 2>&1 &
TCPD=$!
sleep 1
START=$(date +%s.%N)
"$@"
END=$(date +%s.%N)
sleep 1
kill "$TCPD" 2>/dev/null || true; wait "$TCPD" 2>/dev/null || true

BYTES=$(stat -c %s "$PCAP")
TCPBYTES=$(tshark -r "$PCAP" -T fields -e frame.len 2>/dev/null | awk '{s+=$1} END{print s+0}')
printf '%s,%s,%.2f,%s,%s\n' "$(date -Iseconds)" "$NAME" "$(echo "$END - $START" | bc)" "${TCPBYTES:-$BYTES}" "$PCAP" \
  >> results/ssh_traffic.csv
echo "Teste $NAME: ${TCPBYTES:-$BYTES} bytes SSH, pcap em $PCAP"
