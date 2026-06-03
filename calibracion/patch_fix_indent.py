import os

file_path = r"d:\100k\calibracion\server_frente.py"
with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

bad_str = "if is_step4:"
good_str = "                            if is_step4:"

if "\nif is_step4:" in content:
    content = content.replace("\nif is_step4:", "\n" + good_str)

bad_return = "\nreturn\n"
good_return = "\n                                return\n"

if bad_return in content:
    content = content.replace(bad_return, good_return)

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
