# -*- coding: utf-8 -*-
"""Atalho configuravel que abre o programa."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import overlay  # noqa: E402


def pressed(*vks):
    return lambda vk: vk in vks


class Atalho(unittest.TestCase):
    def test_texto(self):
        self.assertEqual(overlay.hotkey_text(None), "Ctrl+Alt+F11")
        hk = {"mods": ["Shift", "Ctrl"], "vk": 0x42, "nome": "B"}
        self.assertEqual(overlay.hotkey_text(hk), "Ctrl+Shift+B")
        self.assertEqual(overlay.hotkey_text({"mods": [], "vk": 0x78, "nome": "F9"}), "F9")

    def test_precisa_dos_modificadores_exatos(self):
        hk = {"mods": ["Ctrl", "Shift"], "vk": 0x42, "nome": "B"}
        with mock.patch.object(overlay, "key_down", pressed(0x11, 0x10, 0x42)):
            self.assertTrue(overlay.hotkey_down(hk))
        with mock.patch.object(overlay, "key_down", pressed(0x42)):       # so o B
            self.assertFalse(overlay.hotkey_down(hk))
        with mock.patch.object(overlay, "key_down", pressed(0x11, 0x10, 0x12, 0x42)):
            self.assertFalse(overlay.hotkey_down(hk))                    # Alt a mais

    def test_padrao(self):
        with mock.patch.object(overlay, "key_down", pressed(0x11, 0x12, 0x7A)):
            self.assertTrue(overlay.hotkey_down(None))

    def test_teclas_de_funcao(self):
        self.assertTrue(overlay.is_function_key(0x70))     # F1
        self.assertTrue(overlay.is_function_key(0x87))     # F24
        self.assertFalse(overlay.is_function_key(0x42))    # B


if __name__ == "__main__":
    unittest.main()
