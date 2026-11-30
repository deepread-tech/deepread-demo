#!/bin/bash
# Split one file that holds several documents, and extract each one
FILE=${1:?"Usage: ./05_split.sh <documents.pdf>"}

# The document types to look for. split_by names the value that changes from one document to the next.
DOCUMENT_TYPES='[
  {"name":"invoice","description":"A supplier invoice with line items and a total","split_by":"invoice number",
   "schema":{"type":"object","properties":{"vendor":{"type":"string"},"invoice_number":{"type":"string"},"total":{"type":"number"}}}},
  {"name":"bank_statement","description":"A bank account statement with a list of transactions",
   "schema":{"type":"object","properties":{"account_number":{"type":"string"},"statement_period":{"type":"string"},"closing_balance":{"type":"number"}}}}
]'

JOB_ID=$(curl -s -X POST https://api.deepread.tech/v1/split \
  -H "X-API-Key: $DEEPREAD_API_KEY" \
  -F "file=@$FILE" \
  --form-string "document_types=$DOCUMENT_TYPES" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

echo "Submitted: $JOB_ID"

HEADERS=$(mktemp)
while true; do
  sleep "${WAIT:-5}"; WAIT=5
  RESULT=$(curl -s -D "$HEADERS" "https://api.deepread.tech/v1/jobs/$JOB_ID" -H "X-API-Key: $DEEPREAD_API_KEY")
  STATUS=$(echo "$RESULT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('status', ''))" 2>/dev/null)
  if [ -z "$STATUS" ]; then  # 429 or 503: no status, wait Retry-After and retry
    WAIT=$(grep -i '^retry-after:' "$HEADERS" | tr -dc '0-9'); WAIT=${WAIT:-5}; continue
  fi
  echo "  Status: $STATUS"
  [ "$STATUS" = "completed" ] || [ "$STATUS" = "failed" ] && break
done

echo "$RESULT" | python3 -c "
import sys, json
result = json.load(sys.stdin)
if result['status'] == 'failed':
    sys.exit('Failed: ' + str(result.get('error', 'Unknown error')))
split = result['split']
for doc in split['documents']:
    print(f\"\n--- Document {doc['index']}: {doc['type']}, pages {doc['pages']} ---\")
    if doc.get('error'):
        print('  Error: ' + doc['error'])
    for field in doc.get('extraction', {}).get('fields', []):
        print(f\"  {field['key']}: {json.dumps(field['value'])}\")
print('\nUnassigned pages:', split['unassigned_pages'])
"
