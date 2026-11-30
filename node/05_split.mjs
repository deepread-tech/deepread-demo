// Split one file that holds several documents, and extract each one

import { readFileSync } from "fs";

const API_KEY = process.env.DEEPREAD_API_KEY;
const BASE = "https://api.deepread.tech";
const filePath = process.argv[2];

if (!API_KEY) { console.error("Set DEEPREAD_API_KEY"); process.exit(1); }
if (!filePath) { console.error("Usage: node 05_split.mjs <documents.pdf>"); process.exit(1); }

// The document types to look for, each with the fields to extract
const documentTypes = JSON.stringify([
  {
    name: "invoice",
    description: "A supplier invoice with line items and a total",
    split_by: "invoice number", // the value that changes from one invoice to the next
    schema: {
      type: "object",
      properties: {
        vendor: { type: "string", description: "Company or vendor name" },
        invoice_number: { type: "string", description: "Invoice number" },
        total: { type: "number", description: "Total amount due" },
      },
    },
  },
  {
    name: "bank_statement",
    description: "A bank account statement with a list of transactions",
    schema: {
      type: "object",
      properties: {
        account_number: { type: "string", description: "Account number" },
        statement_period: { type: "string", description: "Period the statement covers" },
        closing_balance: { type: "number", description: "Closing balance" },
      },
    },
  },
]);

const form = new FormData();
form.append("file", new Blob([readFileSync(filePath)]), filePath.split("/").pop());
form.append("document_types", documentTypes);

const { id: jobId } = await fetch(`${BASE}/v1/split`, {
  method: "POST",
  headers: { "X-API-Key": API_KEY },
  body: form,
}).then(r => r.json());

console.log(`Submitted: ${jobId}`);

let delay = 5000;
while (true) {
  await new Promise(r => setTimeout(r, delay));
  const res = await fetch(`${BASE}/v1/jobs/${jobId}`, {
    headers: { "X-API-Key": API_KEY },
  });
  if (res.status === 429 || res.status === 503) { // rate limited or busy: no status, wait and retry
    delay = Number(res.headers.get("retry-after")) * 1000 || 5000;
    continue;
  }
  const result = await res.json();

  console.log(`  Status: ${result.status}`);

  if (result.status === "completed") {
    for (const doc of result.split.documents) {
      console.log(`\n--- Document ${doc.index}: ${doc.type}, pages ${JSON.stringify(doc.pages)} ---`);
      if (doc.split_key) console.log(`  Split key: ${doc.split_key}`);
      if (doc.error) console.log(`  Error: ${doc.error}`);
      for (const field of doc.extraction?.fields ?? []) {
        console.log(`  ${field.key}: ${JSON.stringify(field.value)}`);
      }
      if (doc.needs_review) console.log(`  Warning: flagged for review (confidence: ${doc.confidence})`);
    }
    console.log(`\nUnassigned pages: ${JSON.stringify(result.split.unassigned_pages)}`);
    break;
  } else if (result.status === "failed") {
    console.error(`Failed: ${result.error}`);
    break;
  }
  delay = Math.min(delay * 1.5, 15000);
}
