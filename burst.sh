#!/bin/bash
BASE_URL="${1:-http://localhost:8080}"
ROUNDS="${2:-10}"
DELAY="${3:-0.5}"

endpoints=("/order" "/checkout" "/login" "/logout" "/error" "/simulate")

echo "Bursting $ROUNDS rounds against $BASE_URL (delay: ${DELAY}s)"
echo "---"

for ((i=1; i<=ROUNDS; i++)); do
    ep=${endpoints[$((RANDOM % ${#endpoints[@]}))]}
    status=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL$ep")
    echo "[$i/$ROUNDS] $ep -> $status"
    sleep "$DELAY"
done

echo "---"
echo "Done. Check Grafana at http://localhost:3000"
