#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gera dados/buffs.json e dados/efeitos/*.png a partir da planilha de buffs do jogo
("buffs - todas as classes.csv", separada por ';') e da pasta icones/ ao lado dela.

    python ferramentas/importar_buffs.py "C:/caminho/da/pasta/extraida"

So o mantenedor roda, quando sair uma planilha nova.
- Ignora efeitos sem tempo (ex.: Area segura).
- Um efeito por icone em cada vocacao: quando o mesmo icone aparece duas vezes
  (ex.: Critico como Buff e como Status), fica o do tipo Buff. EXTRA acrescenta
  efeitos que faltam (podem repetir icone; "chave" e unica na vocacao).
- "skill" e a magia que provavelmente da o efeito (so sugestao na tela de
  cadastro: a pessoa confirma ou troca).
"""

import csv
import json
import os
import re
import shutil
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_JSON = os.path.join(ROOT, "dados", "buffs.json")
OUT_ICONS = os.path.join(ROOT, "dados", "efeitos")

VOCACOES = {"cavaleiro": "Cavaleiro", "barbaro": "Bárbaro", "arqueiro": "Arqueiro",
            "xama": "Xamã", "mago": "Mago"}

# magia (slug da wiki) -> icone do efeito que ela da. Conferido no jogo: Ira
# Frenetica, Vampirismo, Grito de Comando e Furia do Barbaro; o resto e pelo nome.
SKILL = {
    "barbaro": {"17": "aumento-de-velocidade", "32": "ira-frenetica", "57": "vampirismo",
                "87": "grito-de-comando", "137": "furia"},
    "cavaleiro": {"17": "aumento-de-velocidade", "60": "corpo-de-ferro",
                  "59": "espirito-defensor", "57": "lamina-sanguessuga",
                  "36": "armadura-imbativel"},
    "arqueiro": {"17": "aumento-de-velocidade", "32": "ataque-critico",
                 "57": "flecha-vampirica", "38": "precisao"},
    "xama": {"17": "aumento-de-velocidade", "40": "escudo-de-mana"},
    "mago": {"17": "aumento-de-velocidade", "64": "manipulacao-de-fogo",
             "66": "manipulacao-das-trevas", "65": "manipulacao-de-ar",
             "72": "protecao-de-fogo", "75": "protecao-de-trevas", "73": "protecao-de-ar",
             "128": "barreira-arcana"},
}


# efeitos que faltam na planilha (conferidos no jogo). Podem repetir o icone de
# outro efeito: "chave" os diferencia. A Armadura Imbativel do Cavaleiro da
# Defesa fisica (mesmo icone do Espirito Defensor) e Defesa magica, por 30 min.
EXTRA = {
    "cavaleiro": [{"id": None, "nome": "Defesa física", "chave": "59-armadura",
                   "descricao": "Aumenta a defesa contra danos físicos.",
                   "duracao": 1800.0, "tipo": "Buff", "icone": "59",
                   "skill": "armadura-imbativel"}],
}


# icone errado na planilha: o efeito usa outro icone no jogo. A Precisao do
# Arqueiro veio com o 39 (alvo vermelho, o do inimigo); no jogo o buff e o 38 (alvo
# azul). O icone certo fica em ferramentas/icones_corrigidos/. "antes" deixa o
# programa trocar os buffs ja cadastrados com o icone errado.
TROCA_ICONE = {"arqueiro": {"39": "38"}}
FIXED_ICONS = os.path.join(ROOT, "ferramentas", "icones_corrigidos")


def slug_of(classe):
    plain = unicodedata.normalize("NFKD", classe).encode("ascii", "ignore").decode().lower()
    return plain.strip()


def main(src):
    with open(os.path.join(src, "buffs - todas as classes.csv"), encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    os.makedirs(OUT_ICONS, exist_ok=True)
    out = {v: [] for v in VOCACOES}
    for r in rows:
        voc = slug_of(r["Classe"])
        ms = int(r["Duração (ms)"] or 0)
        if voc not in out or ms <= 0:
            continue
        icon = str(int(r["Ícone"]))
        wrong = icon if icon in TROCA_ICONE.get(voc, {}) else None
        if wrong:
            icon = TROCA_ICONE[voc][wrong]
        lst = out[voc]
        old = next((e for e in lst if e["icone"] == icon), None)
        if old is not None:
            if old["tipo"] == "Buff" or r["Tipo"] != "Buff":
                continue
            lst.remove(old)
        dst = "%s.png" % icon
        orig = (os.path.join(FIXED_ICONS, dst) if wrong
                else os.path.join(src, r["Imagem"].replace("/", os.sep)))
        shutil.copyfile(orig, os.path.join(OUT_ICONS, dst))
        lst.append({"id": int(r["Id no jogo"]), "nome": r["Efeito"].strip(), "chave": icon,
                    "descricao": r["Descrição"].strip(), "duracao": ms / 1000.0,
                    "tipo": r["Tipo"].strip(), "icone": icon,
                    "skill": SKILL.get(voc, {}).get(icon)})
        if wrong:
            lst[-1]["antes"] = [wrong]
    for voc, extra in EXTRA.items():
        out[voc].extend(dict(e) for e in extra)
    for lst in out.values():
        lst.sort(key=lambda e: (e["tipo"] != "Buff", e["nome"]))
    data = {"fonte": "planilha de buffs do jogo (%s)" % os.path.basename(src.rstrip("/\\")),
            "vocacoes": out}
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    used = {e["icone"] + ".png" for lst in out.values() for e in lst}
    for fn in os.listdir(OUT_ICONS):
        if re.fullmatch(r"\d+\.png", fn) and fn not in used:
            os.remove(os.path.join(OUT_ICONS, fn))
    print("%d efeitos, %d icones" % (sum(len(v) for v in out.values()), len(used)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
