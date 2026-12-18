#!/usr/bin/env bash
# setup_pki.sh - create the lab root CA, two intermediates and the rogue key (run once)
set -euo pipefail
cd ~/revtest/ca
for d in root intA intB; do
  mkdir -p $d/newcerts; : > $d/index.txt; echo 1000 > $d/serial; echo 1000 > $d/crlnumber
done
openssl ecparam -name prime256v1 -genkey -noout -out root/ca.key
CA_DIR=$PWD/root openssl req -x509 -new -key root/ca.key -sha256 -days 825 -subj '/CN=RevTest Root CA' -config openssl.cnf -extensions v3_root -out root/ca.crt
for n in intA intB; do
  ext=v3_int; [ "$n" = intB ] && ext=v3_intB
  openssl ecparam -name prime256v1 -genkey -noout -out $n/ca.key
  openssl req -new -key $n/ca.key -subj "/CN=RevTest Intermediate $n" -out $n/ca.csr
  CA_DIR=$PWD/root openssl ca -batch -config openssl.cnf -extensions $ext -days 800 -notext -in $n/ca.csr -out $n/ca.crt
done
openssl ecparam -name prime256v1 -genkey -noout -out rogue.key
CA_DIR=$PWD/root openssl ca -config openssl.cnf -revoke intB/ca.crt -crl_reason keyCompromise