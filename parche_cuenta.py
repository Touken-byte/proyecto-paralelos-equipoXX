p = "juego/guardianes.py"
s = open(p, encoding="utf-8").read()
v = '    if est["nivel"] == "critica":\n        if est["cuenta"] is None:\n'
n = '    if est["nivel"] == "critica" and MODO_ESP["id"] not in ("record", "desafio"):\n        if est["cuenta"] is None:\n'
assert s.count(v) == 1, "no coincide: no se toco nada"
open(p, "w", encoding="utf-8").write(s.replace(v, n))
print("ok")
