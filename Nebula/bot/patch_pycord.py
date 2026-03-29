import re

path = r"C:/Users/mcdon/OneDrive/Documents/Nebula/.venv/Lib/site-packages/discord/commands/core.py"

# Read
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# The buggy line - wrap issubclass call with a safety check
old = "            elif issubclass(op._raw_type, Enum):"
new = "            elif op._raw_type is not None and isinstance(op._raw_type, type) and issubclass(op._raw_type, Enum):"

if old in content:
    content = content.replace(old, new)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Patched successfully.")
else:
    print("Line not found - already patched or different version.")