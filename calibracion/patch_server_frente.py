import os

file_path = r"d:\100k\calibracion\server_frente.py"
with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# First, extract the is_step4 rule loading block
block_start = content.find("                                    if is_step4:")
block_end = content.find("                                    else:", block_start)
if block_start == -1 or block_end == -1:
    print("Block not found!")
    exit(1)

rule_loading_block = content[block_start:block_end].strip()

# Next, we remove it from its original location
# We remove from "if is_step4:" to the end of its else block which handles sub_buttons
original_block_start = content.find("                                    if is_step4:")
original_block_end = content.find("                                        else:\n                                            yield f\"data: ℹ No se encontraron botones adicionales dentro del selectionsBlock.\\n\\n\"", original_block_start)
if original_block_start != -1 and original_block_end != -1:
    original_block_end += len("                                        else:\n                                            yield f\"data: ℹ No se encontraron botones adicionales dentro del selectionsBlock.\\n\\n\"")
    content = content[:original_block_start] + content[original_block_end:]

# Now we inject it right before step 8
injection_point = content.find("                            # 8. Buscar botones de expansión y todas las cuotas")
if injection_point != -1:
    # Adjust indentation
    lines = rule_loading_block.split('\n')
    # The original indentation is 36 spaces. We want 28 spaces.
    adjusted_lines = []
    for line in lines:
        if line.startswith("                                    "):
            adjusted_lines.append(line[8:])
        else:
            adjusted_lines.append(line)
            
    injected_code = "\n".join(adjusted_lines)
    # Add a return to skip the rest if is_step4 is true
    injected_code += "\n                                return\n\n                            "
    
    content = content[:injection_point] + injected_code + content[injection_point:]

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

print("server_frente.py patched successfully!")
