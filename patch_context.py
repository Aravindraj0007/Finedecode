import re

with open('backend/rag/context_builder.py', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace(
    'import logging\nfrom typing import Optional',
    'import logging\nimport re\nfrom typing import Optional'
)

cleanup_func = '''
def clean_rupee_symbol(text: str) -> str:
    if not text:
        return text
    text = re.sub(r'\\bA(?=\\d)', '₹', text)
    text = re.sub(r'`(?=\\d)', '₹', text)
    text = re.sub(r'\\?(?=\\d)', '₹', text)
    text = re.sub(r'\\ufffd(?=\\d)', '₹', text)
    return text

# =============================================================================
# PRIMARY CONTEXT BUILDER'''

content = content.replace(
    '# =============================================================================\n# PRIMARY CONTEXT BUILDER',
    cleanup_func
)

content = content.replace(
    '            "parent_text":       result.get("parent_text", ""),',
    '            "parent_text":       clean_rupee_symbol(result.get("parent_text", "")),'
)

content = content.replace(
    '            "child_text":        result.get("child_text", ""),',
    '            "child_text":        clean_rupee_symbol(result.get("child_text", "")),'
)

content = content.replace(
    '            "parent_text":     parent.get("parent_text", ""),',
    '            "parent_text":     clean_rupee_symbol(parent.get("parent_text", "")),'
)

with open('backend/rag/context_builder.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("Done!")
