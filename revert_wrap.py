import io, re
p = r"lib\main.dart"
s = io.open(p, encoding="utf-8").read()
nl = "\r\n" if "\r\n" in s else "\n"
bad_imp = "import 'package:flutter/material.dart' show DefaultMaterialLocalizations;"
s = s.replace(bad_imp + nl, "")
s = s.replace(bad_imp, "")
block = re.compile(r"Localizations\(" + re.escape(nl) +
                   r"\s*locale: const Locale\('en'\)," + re.escape(nl) +
                   r"\s*delegates: const \[DefaultMaterialLocalizations\.delegate\]," + re.escape(nl) +
                   r"\s*child: const MirrorGate\(\)," + re.escape(nl) +
                   r"\s*\),")
s, n1 = block.subn("const MirrorApp(),", s)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("wrapper removed:", n1)
print("bad import removed:", s.find("DefaultMaterialLocalizations") == -1)
