"""Lista de buffs do jogo (dados/buffs.json + dados/efeitos/)."""

import os
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import efeitos  # noqa: E402


class ListaTest(unittest.TestCase):
    def test_duracoes_do_barbaro(self):
        by = {e["nome"]: e for e in efeitos.for_vocacao("barbaro")}
        self.assertEqual(by["Crítico"]["duracao"], 90)           # Ira Frenetica
        self.assertEqual(by["Sanguessuga"]["duracao"], 600)      # Vampirismo
        self.assertEqual(by["Crítico"]["skill"], "ira-frenetica")
        self.assertNotIn("Área segura", by)                      # sem tempo: fora
        self.assertEqual(efeitos.for_vocacao("nao-existe"), [])

    def test_bug_troca_de_vocacao_usa_a_duracao_da_nova(self):
        # personagem do Barbaro trocado para Cavaleiro no assistente: a Sanguessuga
        # (mesmo icone) ficava com os 600 s do Vampirismo; no Cavaleiro sao 20 s
        b = {"name": "Vampirismo", "duration": 600.0, "learn": False, "efeito": "57"}
        ef = efeitos.adapt(b, "cavaleiro")
        self.assertEqual(ef["skill"], "lamina-sanguessuga")
        self.assertEqual(b["duration"], 20)
        self.assertIsNone(efeitos.adapt(b, "cavaleiro"))         # so uma vez
        # duracao digitada pela pessoa fica; do Barbaro mesmo nao muda nada
        b = {"duration": 45.0, "efeito": "57"}
        efeitos.adapt(b, "cavaleiro")
        self.assertEqual(b["duration"], 45)
        b = {"duration": 600.0, "efeito": "57"}
        efeitos.adapt(b, "barbaro")
        self.assertEqual(b["duration"], 600)

    def test_bug_armadura_mostra_o_escudo_do_espirito_defensor(self):
        # a Armadura Imbativel (cadastrada pela Defesa magica) tambem poe na tela o
        # escudo do Espirito Defensor: o Espirito acabava e continuava na barra
        e = [{"efeito": "57", "skill_slug": "lamina-sanguessuga"},
             {"efeito": "59", "skill_slug": "espirito-defensor"},
             {"efeito": "36", "skill_slug": "armadura-imbativel"}]
        self.assertEqual(efeitos.icon_owners(e, "cavaleiro"), {1: [2]})
        # cadastrada pela propria Defesa fisica: ja sao buffs com o mesmo icone
        e[2]["efeito"] = "59-armadura"
        self.assertEqual(efeitos.icon_owners(e, "cavaleiro"), {})
        self.assertEqual(efeitos.icon_owners(e, "barbaro"), {})

    def test_armadura_imbativel_mostra_os_dois_escudos(self):
        keys = [efeitos.key(e) for e in efeitos.same_skill("36", "cavaleiro")]
        self.assertEqual(keys, ["59-armadura", "36"])            # ordem do jogo
        self.assertEqual([efeitos.key(e) for e in efeitos.same_skill("59", "cavaleiro")],
                         ["59"])                                 # Espirito: um so
        self.assertEqual(efeitos.same_skill("nao-existe", "cavaleiro"), [])

    def test_todo_efeito_tem_icone(self):
        for voc, lst in efeitos.load().items():
            for ef in lst:
                self.assertIsNotNone(efeitos.icon(ef), (voc, ef["nome"]))


class ReconhecerTest(unittest.TestCase):
    def tela(self, ef, bg):
        """O icone como aparece no jogo, com um pouco do fundo em volta."""
        ic = efeitos.icon(ef)
        scene = Image.new("RGB", (ic.width + 6, ic.height + 6), bg)
        scene.paste(ic, (3, 3), ic)
        return scene

    def test_reconhece_o_icone_inteiro_e_pedacos(self):
        lst = efeitos.for_vocacao("barbaro")
        for ef in lst:
            for bg in ((20, 18, 25), (150, 120, 90)):
                shot = self.tela(ef, bg)
                self.assertEqual(efeitos.identify(shot.crop((3, 3, 21, 21)), "barbaro")["icone"],
                                 ef["icone"])
                piece = shot.crop((7, 8, 17, 18))          # recorte pequeno antigo
                self.assertEqual(efeitos.identify(piece, "barbaro")["icone"], ef["icone"])

    def test_icone_que_nao_e_da_lista(self):
        rng = np.random.default_rng(1)
        noise = Image.fromarray(rng.integers(0, 255, (18, 18, 3), dtype=np.uint8))
        self.assertIsNone(efeitos.identify(noise, "barbaro"))

    def test_precisao_do_arqueiro_e_o_alvo_azul(self):
        # a planilha trazia o 39 (alvo vermelho, do inimigo); no jogo o buff e o 38
        ef = next(e for e in efeitos.for_vocacao("arqueiro") if e["skill"] == "precisao")
        self.assertEqual(ef["icone"], "38")
        self.assertIs(efeitos.replaced("39", "arqueiro"), ef)
        self.assertIsNone(efeitos.replaced("38", "arqueiro"))
        self.assertIsNone(efeitos.replaced("32", "arqueiro"))
        self.assertIsNone(efeitos.replaced(None, "arqueiro"))


if __name__ == "__main__":
    unittest.main()
