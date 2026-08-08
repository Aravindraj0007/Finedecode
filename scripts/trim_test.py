"""Remove dead code at the bottom of test_retrieval.py."""
with open("scripts/test_retrieval.py", encoding="utf-8") as f:
    content = f.read()

marker = 'if __name__ == "__main__":\n    main()\n'
# Find the FIRST occurrence (our clean entry guard inside main())
idx = content.find(marker)
if idx == -1:
    print("ERROR: marker not found")
else:
    # Keep everything up to and including the first occurrence of the marker
    content = content[:idx + len(marker)]
    with open("scripts/test_retrieval.py", "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Done — file trimmed, {content.count(chr(10))} lines")
