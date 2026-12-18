#!/usr/bin/env bash
# usage: mkleaf.sh HOST ISSUER AIA_URL CDP_URL MUST_STAPLE(0|1)
set -euo pipefail
HOST=$1; ISS=$2; AIA=${3:-}; CDP=${4:-}; MS=${5:-0}
cd ~/revtest/ca
OUT=../pki/$HOST; mkdir -p $OUT
openssl ecparam -name prime256v1 -genkey -noout -out $OUT/leaf.key
ARGS=(-addext "subjectAltName=DNS:$HOST")
[ -n "$AIA" ] && ARGS+=(-addext "authorityInfoAccess=OCSP;URI:$AIA")
[ -n "$CDP" ] && ARGS+=(-addext "crlDistributionPoints=URI:$CDP")
[ "$MS" = 1 ] && ARGS+=(-addext "tlsfeature=status_request")
openssl req -new -key $OUT/leaf.key -subj "/CN=$HOST" "${ARGS[@]}" -out $OUT/leaf.csr
CA_DIR=$PWD/$ISS openssl ca -batch -config openssl.cnf -extensions v3_leaf -days 90 -notext -in $OUT/leaf.csr -out $OUT/leaf.crt
cat $OUT/leaf.crt $ISS/ca.crt > $OUT/chain.pem