import os
os.environ['HF_HUB_OFFLINE'] = '1'
from backend.rag.retriever import retrieve
from backend.rag.context_builder import build_context

results = retrieve('What is the minimum balance for HDFC savings account?', collection_name='bank_knowledge', top_k=5)
context = build_context('What is the minimum balance for HDFC savings account?', results)

print('--- Citations ---')
found_rupee = False
for src in context['sources']:
    text = src['child_text']
    print(f"Bank: {src['institution']}")
    print(f"Text (raw bytes): {text.encode('utf-8')}")
    print(f"Text: {text}")
    if '₹' in text:
        found_rupee = True
        print('✅ FOUND RUPEE SYMBOL')

if found_rupee:
    print("\nSUCCESS: Rupee symbol extraction bug is FIXED!")
else:
    print("\nFAILED: Rupee symbol not found.")
