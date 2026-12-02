import io
p = r"assistant.py"
s = io.open(p, encoding="utf-8").read()
old = 'payload = {"model": self.model, "messages": messages, "stream": False}'
new = 'payload = {"model": self.model, "messages": messages, "stream": False, "keep_alive": "30m"}'
if old in s:
    s = s.replace(old, new, 1)
    io.open(p, "w", encoding="utf-8", newline="").write(s)
    print("keep_alive added OK")
else:
    print("ANCHOR NOT FOUND - edit manually")
