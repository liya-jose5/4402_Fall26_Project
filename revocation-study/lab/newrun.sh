#!/usr/bin/env bash 

# newrun.sh RUN_ID [RUN_ID ...]   build runs and publish them 

# usage: SERVER_IP=192.168.1.50 ./newrun.sh l1 l2 l3 

set -euo pipefail 

cd ~/revtest 

SERVER_IP=${SERVER_IP:-127.0.0.1} 

venv/bin/python build.py "$@" 

{ echo 'server_names_hash_max_size 8192;'; echo "include $HOME/revtest/nginx/*.conf;"; } | sudo tee /etc/nginx/conf.d/revtest.conf > /dev/null 

for run in "$@"; do 

  sed 's/^/127.0.0.1 /' hosts/$run.names | sudo tee -a /etc/hosts > /dev/null 

  sed "s/^/$SERVER_IP /" hosts/$run.names >> hosts-client.txt 

done 

sudo nginx -t && sudo systemctl restart nginx 

echo "ready: $*  (client host lines are in ~/revtest/hosts-client.txt)"