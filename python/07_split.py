"""Split one file that holds several documents, and extract each one.

You send the file and the document types you expect. DeepRead finds where each
document starts and ends, says which type it is, and extracts it with the
schema of its type. Pages that match no type come back as unassigned.
"""

import os
import sys
import json
import time
import requests

API_KEY = os.environ.get("DEEPREAD_API_KEY")
BASE = "https://api.deepread.tech"

if not API_KEY:
    print("Set DEEPREAD_API_KEY in your environment or .env file")
    sys.exit(1)

file_path = sys.argv[1] if len(sys.argv) > 1 else None
if not file_path:
    print("Usage: python 07_split.py <documents.pdf>")
    sys.exit(1)

headers = {"X-API-Key": API_KEY}

# The document types to look for, each with the fields to extract
document_types = json.dumps([
    {
        "name": "invoice",
        "description": "A supplier invoice with line items and a total",
        # The value that changes from one invoice to the next
        "split_by": "invoice number",
        "schema": {
            "type": "object",
            "properties": {
                "vendor": {"type": "string", "description": "Company or vendor name"},
                "invoice_number": {"type": "string", "description": "Invoice number"},
                "total": {"type": "number", "description": "Total amount due"},
            },
        },
    },
    {
        "name": "bank_statement",
        "description": "A bank account statement with a list of transactions",
        "schema": {
            "type": "object",
            "properties": {
                "account_number": {"type": "string", "description": "Account number"},
                "statement_period": {"type": "string", "description": "Period the statement covers"},
                "closing_balance": {"type": "number", "description": "Closing balance"},
            },
        },
    },
])

# Submit the file with the document types
with open(file_path, "rb") as f:
    resp = requests.post(
        f"{BASE}/v1/split",
        headers=headers,
        files={"file": f},
        data={"document_types": document_types},
    )
    resp.raise_for_status()

job = resp.json()
job_id = job["id"]
print(f"Submitted: {job_id}")

# Poll with backoff
delay = 5
while True:
    time.sleep(delay)
    resp = requests.get(f"{BASE}/v1/jobs/{job_id}", headers=headers)
    if resp.status_code in (429, 503):  # rate limited or busy: no status, wait and retry
        delay = float(resp.headers.get("Retry-After", 5))
        continue
    result = resp.json()
    status = result["status"]
    print(f"  Status: {status}")

    if status == "completed":
        split = result["split"]
        for doc in split["documents"]:
            print(f"\n--- Document {doc['index']}: {doc['type']}, pages {doc['pages']} ---")
            if doc.get("split_key"):
                print(f"  Split key: {doc['split_key']}")
            if doc.get("error"):
                print(f"  Error: {doc['error']}")
            for field in doc.get("extraction", {}).get("fields", []):
                print(f"  {field['key']}: {json.dumps(field['value'])}")
            if doc.get("needs_review"):
                print(f"  Warning: flagged for review (confidence: {doc['confidence']})")
        print(f"\nUnassigned pages: {split['unassigned_pages']}")
        break
    elif status == "failed":
        print(f"Failed: {result.get('error', 'Unknown error')}")
        break

    delay = min(delay * 1.5, 15)
