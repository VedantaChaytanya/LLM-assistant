import io
p = r"lib\main.dart"
s = io.open(p, encoding="utf-8").read()
nl = "\r\n" if "\r\n" in s else "\n"
mirror = "Tab(text: '\u0417\u0435\u0440\u043a\u0430\u043b\u043e'),"
notes = "Tab(text: '\u0417\u0430\u043c\u0435\u0442\u043a\u0438'),"
print("---- lines 35-55 ----")
lines = s.splitlines()
for i, line in enumerate(lines[34:55], start=35):
    print(i, repr(line.rstrip()))
if mirror in s:
    print("TAB ALREADY THERE")
elif notes in s:
    s = s.replace(notes, notes + nl + "              " + mirror, 1)
    io.open(p, "w", encoding="utf-8", newline="").write(s)
    print("TAB INSERTED OK")
else:
    print("ANCHOR NOT FOUND - need manual look")
