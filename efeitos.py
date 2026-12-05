# -*- coding: utf-8 -*-
"""
Lista de buffs/efeitos do jogo por vocacao (dados/buffs.json + dados/efeitos/),
com nome, descricao, duracao e icone. Gerada por ferramentas/importar_buffs.py a
partir da planilha de buffs do jogo.

Os icones do jogo tem 18x18 px com os cantos transparentes. Para achar o buff na
tela usa-se o MIOLO (14x14, sem a moldura), que e opaco e nao depende do fundo.
"""

import json
import os

import numpy as np
from PIL import Image

from buffcore import find_template
from config import RES_DIR

DATA_PATH = os.path.join(RES_DIR, "dados", "buffs.json")
ICON_DIR = os.path.join(RES_DIR, "dados", "efeitos")
MARGIN = 2           # miolo = icone sem 2 px de cada lado

_cache = {}


def load():
    """{vocacao: [efeito]}; efeito = {id, nome, descricao, duracao, tipo, icone,
    skill}. Vazio se o arquivo nao existir."""
    if "data" not in _cache:
        try:
            with open(DATA_PATH, encoding="utf-8") as f:
                _cache["data"] = json.load(f).get("vocacoes", {})
        except (OSError, ValueError):
            _cache["data"] = {}
    return _cache["data"]


def for_vocacao(slug):
    return list(load().get(slug or "", []))


def key(efeito):
    """Identifica o efeito na vocacao. Normalmente o numero do icone, mas dois
    efeitos podem ter o mesmo icone (Defesa fisica da Armadura Imbativel e o
    Espirito Defensor, do Cavaleiro)."""
    return efeito.get("chave") or efeito["icone"]


def replaced(chave, vocacao):
    """Efeito que substituiu `chave` (icone que estava errado na lista e foi
    corrigido), ou None se a chave ainda vale ou nunca existiu."""
    if not chave:
        return None
    lst = for_vocacao(vocacao)
    if any(key(ef) == chave for ef in lst):
        return None
    return next((ef for ef in lst if chave in ef.get("antes", [])), None)


def adapt(entry, vocacao):
    """Buff cadastrado em outra vocacao (o personagem trocou de vocacao no
    assistente): o mesmo icone pode ter outra duracao nesta (Sanguessuga: 600 s no
    Barbaro, 20 s no Cavaleiro). Troca a duracao que veio da lista da outra
    vocacao pela desta; uma duracao que a pessoa digitou fica.
    Retorna o efeito desta vocacao se mudou algo na entrada, senao None."""
    k = entry.get("efeito")
    if not k or entry.get("efeito_voc") == vocacao:
        return None
    ef = next((e for e in for_vocacao(vocacao) if key(e) == k), None)
    if ef is None:
        return None
    entry["efeito_voc"] = vocacao
    outras = {e["duracao"] for v, lst in load().items() if v != vocacao
              for e in lst if key(e) == k}
    if (not entry.get("learn") and entry.get("duration") in outras
            and entry["duration"] != ef["duracao"]):
        entry["duration"] = ef["duracao"]
        entry["desc"] = ef["descricao"]
    return ef


def same_skill(chave, vocacao):
    """Efeitos que a skill deste efeito poe na tela, na ordem da lista (a mesma do
    jogo): a Armadura Imbativel mostra dois escudos (Defesa fisica e Defesa
    magica). So o proprio efeito quando a skill tem um so."""
    lst = for_vocacao(vocacao)
    ef = next((e for e in lst if key(e) == chave), None)
    if ef is None:
        return []
    if not ef.get("skill"):
        return [ef]
    return [e for e in lst if e.get("skill") == ef["skill"]]


def icon_owners(entries, vocacao):
    """Buffs cadastrados cujo icone o jogo tambem mostra por causa de OUTRO buff
    cadastrado: a Armadura Imbativel (cadastrada pela Defesa magica) poe na tela a
    Defesa fisica, com o mesmo escudo do Espirito Defensor. Com a Armadura ativa,
    um escudo e dela: o Espirito so esta ativo se houver dois.
    entries = cadastros (com "efeito" e "skill_slug").
    Retorna {indice: [indices dos cadastros que tambem mostram esse icone]}."""
    lst = for_vocacao(vocacao)
    by_key = {key(e): e for e in lst}
    out = {}
    for i, b in enumerate(entries):
        ef = by_key.get(b.get("efeito"))
        if ef is None:
            continue
        owners = []
        for e in lst:
            if e is ef or e["icone"] != ef["icone"] or not e.get("skill"):
                continue
            owners += [j for j, o in enumerate(entries)
                       if j != i and j not in owners and o.get("skill_slug") == e["skill"]
                       and o.get("efeito") != key(e)]
        if owners:
            out[i] = owners
    return out


def icon(efeito):
    """Icone RGBA (18x18) do efeito, ou None."""
    key = efeito["icone"]
    if key not in _cache:
        try:
            _cache[key] = Image.open(os.path.join(ICON_DIR, "%s.png" % key)).convert("RGBA")
        except OSError:
            _cache[key] = None
    return _cache[key]


def on_bg(img, bg):
    """Icone RGBA sobre uma cor de fundo (para mostrar)."""
    base = Image.new("RGB", img.size, bg)
    base.paste(img, (0, 0), img)
    return base


def core(img):
    """Miolo opaco do icone (o que se procura na tela)."""
    w, h = img.size
    return on_bg(img, (0, 0, 0)).crop((MARGIN, MARGIN, w - MARGIN, h - MARGIN))


def identify(img, vocacao, threshold=14.0):
    """Qual efeito da vocacao e este icone recortado da tela (o icone inteiro, ou
    um pedaco dele, de cadastros antigos)? Retorna o efeito ou None."""
    arr = np.asarray(img.convert("RGB"))
    best = None
    for ef in for_vocacao(vocacao):
        ic = icon(ef)
        if ic is None:
            continue
        c = np.asarray(core(ic))
        if arr.shape[0] >= c.shape[0] and arr.shape[1] >= c.shape[1]:
            hit = find_template(arr, c, threshold)          # o miolo dentro do recorte
        else:
            # recorte pequeno (cadastro antigo): ele dentro do icone, sem os cantos
            hit = find_template(np.asarray(core(ic)), arr, threshold)
        if hit and (best is None or hit[0] < best[0]):
            best = (hit[0], ef)
    return best[1] if best else None
