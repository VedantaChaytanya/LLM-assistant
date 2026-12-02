import io
p = r"lib\main.dart"
s = io.open(p, encoding="utf-8").read()
nl = "\r\n" if "\r\n" in s else "\n"
anchor = "import 'package:material_ui/material_ui.dart';"
imp = "import 'package:flutter/material.dart' show DefaultMaterialLocalizations;"
old = "const MirrorGate(),"
block = ("Localizations(" + nl +
         "              locale: const Locale('en')," + nl +
         "              delegates: const [DefaultMaterialLocalizations.delegate]," + nl +
         "              child: const MirrorGate()," + nl +
         "            ),")
if old not in s:
    print("ANCHOR NOT FOUND")
else:
    if imp not in s:
        s = s.replace(anchor, anchor + nl + imp, 1)
    s = s.replace(old, block, 1)
    io.open(p, "w", encoding="utf-8", newline="").write(s)
    print("FIXED OK")
