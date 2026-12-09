#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Barra de Skills
===============
Copia, em tempo real, os icones das skills do Bloodstone e monta uma ou duas
barras (horizontais ou verticais), sempre visiveis por cima do jogo. Os buffs
ativos aparecem junto da skill que os gera, piscam quando estao acabando e,
opcionalmente, apitam.

O programa so LE a imagem da tela. Nao mexe na memoria do jogo e nao envia
cliques nem teclas para ele.

Uso:
    python skillbar.py              inicia (no primeiro uso abre o assistente)
    python skillbar.py --calibrar   marca os icones da barra 1 manualmente
    python skillbar.py --monitor 2  usa o monitor 2 nas telas de marcacao
    python skillbar.py --janelas    lista as janelas abertas (programa e titulo)
    python skillbar.py --jogo X.exe barras so aparecem com o programa X.exe ativo

Atalhos (funcionam mesmo com o foco no jogo):
    Ctrl+Alt+F10   liga/desliga o click-through (cliques atravessam as barras)
    Ctrl+Alt+F11   abre as configuracoes (da para trocar na aba Jogo)
    Ctrl+Alt+F12   cadastra um buff (com o buff ativo na tela)

Arquivos: config.py (configuracao e personagens), overlay.py (janelas por cima
do jogo), telas.py (telas), wiki.py (dados das vocacoes), localizar.py (achar as
magias na tela), buffcore.py (reconhecimento e cronometro dos buffs).
"""

import argparse
import os
import queue
import sys
import threading
import time
import unicodedata

if sys.platform != "win32":
    print("Este programa foi feito para Windows.")
    sys.exit(1)

import config  # noqa: E402  (so biblioteca padrao)
from config import BASE_DIR, load_config  # noqa: E402

FROZEN = getattr(sys, "frozen", False)   # rodando como BarraDeSkills.exe


def log_path():
    """diagnostico.txt: indicado pelo iniciar.bat ou, no .exe, ao lado dele."""
    return os.environ.get("BARRA_LOG") or (
        os.path.join(BASE_DIR, "diagnostico.txt") if FROZEN else None)


LOG_MAX_BYTES = 512 * 1024   # passou disso, o diagnostico.txt e encurtado
LOG_KEEP_LINES = 2000         # ... para as ultimas 2000 linhas


def trim_log(path, max_bytes=LOG_MAX_BYTES, keep=LOG_KEEP_LINES):
    """Mantem o diagnostico.txt pequeno: guarda so as linhas mais recentes."""
    try:
        if os.path.getsize(path) <= max_bytes:
            return
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()[-keep:]
        with open(path, "w", encoding="utf-8") as f:
            f.write("(diagnostico encurtado: so as linhas mais recentes)\n")
            f.writelines(lines)
    except OSError:
        pass


def log_error(text):
    """Acrescenta uma linha ao diagnostico.txt (com data e hora)."""
    path = log_path()
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%d/%m %H:%M:%S] ") + text.rstrip() + "\n")
    except OSError:
        return
    log_error.count = getattr(log_error, "count", 0) + 1
    if log_error.count % 200 == 0:       # confere o tamanho de vez em quando
        trim_log(path)


try:
    import tkinter as tk
    from tkinter import messagebox
    import winsound
    import mss
    import numpy as np
    from PIL import Image, ImageEnhance
    import atualizador
    import localizar
    import sistema
    import efeitos
    import telas
    import wiki
    from buffcore import (BuffTracker, CastDetector, confirm_casts, expand_buff_area,
                          find_all, icon_view_rect, learn_duration, share_icon, snap_icon,
                          find_template, renewal_time)
    from overlay import (BROWSERS, Bar, BuffWindow, Calibrator, enable_dpi_awareness,
                         grab_image, key_down, hotkey_down, list_windows, user32, window_info,
                         VK_CONTROL, VK_MENU, VK_F10, VK_F12)
except ImportError as exc:
    log_error("Faltam bibliotecas: %r" % exc)
    print("Faltam bibliotecas:", exc)
    print("Rode:  pip install -r requirements.txt   (ou use o iniciar.bat)")
    if sys.stdin is not None:
        input("Pressione Enter para sair...")
    sys.exit(1)


def _norm(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


def match_by_name(buff_name, magias):
    """Slug da magia cujo nome comeca com (ou contem) o nome do buff, se for unica.
    magias = {slug: nome}."""
    n = _norm(buff_name)
    if len(n) < 3:
        return None
    for test in (lambda m: m == n, lambda m: m.startswith(n), lambda m: n in m):
        hits = [s for s, nome in magias.items() if test(_norm(nome))]
        if len(hits) == 1:
            return hits[0]
    return None


def alive(window):
    """True se a janela existe e nao foi fechada."""
    try:
        return window is not None and bool(window.winfo_exists())
    except Exception:
        return False


def save_config(cfg):
    config.save_config(cfg)


DEFAULTS = config.DEFAULTS


# --------------------------------------------------------------------------
# Programa
# --------------------------------------------------------------------------
class SkillBar:
    def __init__(self, force_calibrate=False, monitor=None, wait_game=False, instance=None):
        self.cfg = load_config()
        if monitor:
            self.cfg["monitor"] = monitor
            save_config(self.cfg)
        self.force_calibrate = force_calibrate
        self.instance = instance      # sistema.SingleInstance (aviso de 2a copia)
        self.waiting = wait_game      # aberto com o Windows: espera o jogo abrir
        self.requests = queue.Queue() # pedidos do icone da bandeja (outra thread)
        self.tray = None
        self.game_hwnd = None
        self.game_pid = None      # processo do jogo (janela principal e janelinhas)

        # janela raiz escondida: as barras e as telas sao janelas filhas dela
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("Barra de Skills")
        self.root.report_callback_exception = self.on_tk_error

        self.sct = mss.mss()
        self.bars = []            # overlay.Bar de cada barra com skills
        self.cast_detectors = []  # um CastDetector por skill (indice global)
        self.watch = {}           # slug -> estado da skill vigiada fora das barras
        self.watch_slugs = []     # ordem: detectores depois das skills das barras
        self.paused = False
        self.choosing = False     # tela inicial de escolha do personagem aberta
        self.settings = None      # telas.Settings aberta
        self.wizard = None        # telas.Wizard aberto
        self.hk = {}
        self.recording_hotkey = False    # telas: gravando um atalho novo
        self.last_error = None
        self.bar_visible = True   # jogo em primeiro plano
        # conferencia "as skills na tela sao deste personagem?"
        self.slots = None         # localizar.SlotTracker: onde esta cada skill
        self.gray = {}            # icone apagado de cada skill fora do Set atual
        self.wrong_char = False   # outro personagem logado: barras escondidas
        self.wrong_since = None
        self.tried_presets = False
        self.next_check = 0.0
        self.vocacoes = wiki.load_vocacoes()
        self.update_dialog = None  # telas.UpdateDialog aberto
        self.updating = False

        # buffs
        self.buffs = []
        self.twin_groups = []    # buffs com o mesmo icone
        self.tracker = BuffTracker()
        self.float_win = BuffWindow(self)   # buffs soltos / modo so buffs
        self.warned = set()       # buffs que ja apitaram nesta ativacao
        self.prev_active = set()  # buffs ativos no ciclo anterior (para o diagnostico)
        self.buff_err = None
        self.load_buffs()

    def on_tk_error(self, exc_type, exc, tb):
        import traceback
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        print("Erro:", text)
        log_error(text)

    def save(self):
        save_config(self.cfg)

    # -- ciclo de vida --
    def start(self):
        if self.force_calibrate:
            self.calibrate()
        self.build_bars()
        self.root.update()
        self.start_tray()
        if self.waiting:
            # aberto com o Windows: fica so na bandeja ate o jogo abrir
            self.choosing = True
            log_error("Esperando o jogo abrir")
        elif self.needs_wizard() or self.cfg["profiles"]:
            # ao abrir, pergunta qual personagem usar (ou abre o assistente no 1o uso);
            # nada aparece por cima do jogo ate escolher
            self.choosing = True
            self.root.after(100, self.open_wizard)
        self.poll_system()
        self.tick()
        self.poll_hotkeys()
        self.keep_on_top()
        self.update_visibility()
        self.buff_tick()
        if self.cfg.get("check_updates", True):
            self.root.after(5000, self.check_update)
        if FROZEN:   # restos de uma atualizacao (o atualizador ja terminou)
            self.root.after(30000, lambda: atualizador.cleanup(sys.executable))
        try:
            self.root.mainloop()
        finally:
            save_config(self.cfg)

    def needs_wizard(self):
        """Primeiro uso, ou personagem que ainda nao escolheu a vocacao."""
        return not config.is_configured(self.cfg) or (
            not self.cfg.get("vocacao") and not self.cfg.get("wizard_skipped"))

    def quit(self):
        save_config(self.cfg)
        if self.tray is not None:
            self.tray.stop()
        self.root.quit()

    # -- bandeja, segunda copia, janela do jogo --
    def start_tray(self):
        try:
            image = Image.open(telas.ICON_PATH)
        except OSError:
            image = Image.new("RGB", (64, 64), "#b3261e")
        self.tray = sistema.Tray(image, self.requests, [
            ("Configurações", "config", None),
            ("Trocar personagem", "personagem", None),
            ("-", None, None),
            ("Abrir com o Windows (espera o jogo)", "autostart",
             sistema.autostart_enabled),
            ("-", None, None),
            ("Sair", "sair", None),
        ])
        if self.tray.icon is None:
            log_error("Icone da bandeja indisponivel (pystray nao encontrado)")
            return
        self.tray.start()
        log_error("Icone da bandeja ativo")

    def poll_system(self):
        """4x por segundo: pedidos da bandeja, 2a copia aberta, janela do jogo."""
        try:
            while True:
                req = self.requests.get_nowait()
                if isinstance(req, tuple):
                    self.on_update_event(*req)
                elif req == "config":
                    self.open_settings()
                elif req == "personagem":
                    self.open_wizard()
                elif req == "autostart":
                    self.set_autostart(not sistema.autostart_enabled())
                elif req == "sair":
                    self.quit()
                    return
        except queue.Empty:
            pass
        if self.instance is not None and self.instance.woken():
            # alguem abriu o programa de novo: mostra esta copia em vez de abrir outra
            self.waiting = False
            if self.choosing or self.needs_wizard():
                self.open_wizard()
            else:
                self.open_settings()
        try:
            self.track_game()
        except Exception as exc:
            log_error("Erro ao acompanhar a janela do jogo: %r" % exc)
        self.root.after(250, self.poll_system)

    # -- atualizacao --
    def check_update(self, manual=False):
        """Pergunta ao GitHub (em outra thread) se ha versao nova."""
        def work():
            try:
                info = atualizador.latest_release()
                self.requests.put(("checked", info, manual, None))
            except Exception as exc:
                self.requests.put(("checked", None, manual, repr(exc)))
        threading.Thread(target=work, daemon=True).start()

    def start_update(self, info):
        """Baixa e prepara a versao nova (em outra thread)."""
        if self.updating:
            return
        self.updating = True
        log_error("Atualizacao: baixando a versao %s" % info["version"])

        def work():
            try:
                new_dir = atualizador.prepare(
                    info, lambda d, t: self.requests.put(("progress", d, t)))
                self.requests.put(("ready", new_dir))
            except Exception as exc:
                self.requests.put(("failed", repr(exc)))
        threading.Thread(target=work, daemon=True).start()

    def on_update_event(self, kind, *args):
        settings = self.settings if alive(self.settings) else None
        dlg = self.update_dialog if alive(self.update_dialog) else None
        if kind == "checked":
            info, manual, err = args
            if err:
                log_error("Atualizacao: nao deu para procurar versao nova (%s)" % err)
                if settings and manual:
                    settings.update_status("Sem conexão com o GitHub.", telas.ERR)
                return
            if info and atualizador.is_newer(info["version"], telas.VERSION):
                log_error("Atualizacao: versao %s disponivel (esta e a %s)"
                          % (info["version"], telas.VERSION))
                if settings:
                    settings.update_status("Versão %s disponível!" % info["version"],
                                           telas.OK)
                if not dlg:
                    self.update_dialog = telas.UpdateDialog(self, info, can_install=FROZEN)
            elif settings and manual:
                settings.update_status("Você já tem a versão mais nova.", telas.OK)
        elif kind == "progress" and dlg:
            dlg.progress(*args)
        elif kind == "ready":
            new_dir, = args
            if dlg:
                dlg.ready()
            log_error("Atualizacao: pronta, fechando para trocar os arquivos")
            try:
                atualizador.launch(new_dir, BASE_DIR, os.getpid())
            except Exception as exc:
                self.updating = False
                log_error("Atualizacao: nao deu para abrir o atualizador (%r)" % exc)
                if dlg:
                    dlg.failed("Não deu para atualizar sozinho. Baixe pelo site.")
                return
            self.root.after(1200, self.quit)
        elif kind == "failed":
            self.updating = False
            err, = args
            log_error("Atualizacao: falhou (%s)" % err)
            if dlg:
                dlg.failed("Não deu para baixar a versão nova. Tente de novo mais tarde "
                           "ou baixe pelo site.")

    def track_game(self):
        """Acha a janela do jogo; se ela andou, desloca as posicoes marcadas nela.
        No modo 'esperar o jogo', abre a escolha de personagem quando o jogo abre."""
        rect = sistema.client_rect(self.game_hwnd) if self.game_hwnd else None
        if rect is None:
            self.game_hwnd = sistema.find_game_window(self.cfg.get("game_process"),
                                                      self.cfg.get("game_title"))
            rect = sistema.client_rect(self.game_hwnd) if self.game_hwnd else None
            if self.game_hwnd:
                self.remember_game(self.game_hwnd)
            else:
                self.game_pid = None      # jogo fechado
        if rect is None:
            return
        if self.waiting:
            self.waiting = False
            log_error("Jogo aberto: mostrando a escolha de personagem")
            self.open_wizard()
        if not self.cfg.get("track_game") or self.paused:
            return
        anchor = self.cfg.get("game_anchor")
        if not anchor:
            self.cfg["game_anchor"] = [rect[0], rect[1]]
            save_config(self.cfg)
            return
        dx, dy = rect[0] - anchor[0], rect[1] - anchor[1]
        if dx or dy:
            config.shift_positions(self.cfg, dx, dy)
            self.cfg["game_anchor"] = [rect[0], rect[1]]
            save_config(self.cfg)
            log_error("Janela do jogo andou %+d, %+d px: posicoes ajustadas" % (dx, dy))

    def set_autostart(self, on):
        ok = sistema.set_autostart(on)
        if not ok:
            log_error("Nao consegui mudar o 'abrir com o Windows'")
        if alive(self.settings):
            self.settings.sync_autostart()
        if ok and on and self.tray is not None:
            self.tray.notify("Vai abrir junto com o Windows e esperar o jogo, aqui na "
                             "bandeja.")
        return ok

    def build_bars(self):
        """(Re)cria as janelas das barras a partir de cfg["bars"]."""
        for bar in self.bars:
            bar.destroy()
        self.bars = [Bar(self, i) for i, b in enumerate(self.cfg["bars"]) if b["regions"]]
        self.cast_detectors = []
        self.float_win.key = None
        self.slots = None
        self.gray = {}
        self.wrong_char = False
        self.wrong_since = None
        self.tried_presets = False

    def first_bar_window(self):
        shown = [b for b in self.bars if b.shown]
        return shown[0].win if shown else None

    # -- aparencia --
    def apply_styles(self):
        for bar in self.bars:
            bar.apply_style()
        self.float_win.apply_alpha()

    def set_opacity(self, value):
        self.cfg["opacity"] = max(0.2, min(1.0, float(value)))
        self.apply_styles()

    def set_hotkey(self, hk):
        """Atalho que abre o programa (None = padrao Ctrl+Alt+F11)."""
        self.cfg["hotkey_open"] = hk
        self.hk["cfg"] = True        # as teclas ainda estao apertadas: nao abre agora
        save_config(self.cfg)

    def set_click_through(self, on, save=True):
        self.cfg["click_through"] = bool(on)
        self.apply_styles()
        if alive(self.settings):
            self.settings.sync_click_through()
        if save:
            save_config(self.cfg)

    def set_show_in_captures(self, on):
        """Mostrar (ou esconder) as barras e buffs em prints e gravacoes."""
        self.cfg["exclude_from_capture"] = not on
        self.apply_styles()
        save_config(self.cfg)

    def toggle_click_through(self):
        self.set_click_through(not self.cfg["click_through"])

    def set_orientation(self, index, orientation):
        if 0 <= index < len(self.cfg["bars"]):
            self.cfg["bars"][index]["orientation"] = (
                "vertical" if orientation == "vertical" else "horizontal")
            for bar in self.bars:
                if bar.index == index:
                    bar.last_size = None   # forca remontar a barra
            save_config(self.cfg)

    def set_only_buffs(self, on):
        self.cfg["only_buffs"] = bool(on)
        if on:
            for bar in self.bars:
                bar.hide()
        self.float_win.key = None
        save_config(self.cfg)

    def set_buffs_loose(self, on):
        self.cfg["buffs_loose"] = bool(on)
        self.float_win.key = None
        for bar in self.bars:
            bar.buff_win.key = None
        save_config(self.cfg)

    def set_buff_vertical(self, on):
        self.cfg["buff_vertical"] = bool(on)
        self.float_win.key = None
        save_config(self.cfg)

    def on_wheel(self, e):
        step = 0.1 if e.delta > 0 else -0.1
        self.cfg["zoom"] = round(max(0.5, min(4.0, float(self.cfg["zoom"]) + step)), 1)
        save_config(self.cfg)

    # -- calibracao manual (alternativa ao assistente) --
    def calibrate(self):
        self.paused = True
        try:
            for bar in self.bars:
                bar.hide()
            self.root.update()
            time.sleep(0.35)
            result = Calibrator(self.root, self.cfg["monitor"]).run()
        finally:
            self.paused = False
        if not result:
            return False
        old = config.all_magias(self.cfg)
        if not self.cfg["bars"]:
            self.cfg["bars"].append(config.new_bar())
        # marcacao manual: nao sabemos o nome das skills
        self.cfg["bars"][0].update(regions=result, magias=[])
        self.relink_buffs(old, config.all_magias(self.cfg))
        save_config(self.cfg)
        return True

    def recalibrate(self):
        if alive(self.settings):
            self.settings.destroy()
        self.calibrate()
        self.load_buffs()
        self.build_bars()

    # -- personagens --
    def switch_profile(self, name, create=False):
        save_config(self.cfg)
        config.switch_profile(self.cfg, name, create=create)
        save_config(self.cfg)
        self.tracker = BuffTracker()
        self.warned = set()
        self.load_buffs()
        self.build_bars()

    def new_profile(self, name):
        self.switch_profile(name, create=True)

    def rename_profile(self, old, new):
        ok = config.rename_profile(self.cfg, old, new)
        if ok:
            save_config(self.cfg)
        return ok

    def delete_profile(self, name):
        config.delete_profile(self.cfg, name)
        save_config(self.cfg)
        self.tracker = BuffTracker()
        self.load_buffs()
        self.build_bars()

    # -- desenho das barras --
    def tick(self):
        t0 = time.perf_counter()
        if not self.paused and not self.choosing and self.bar_visible and self.bars:
            try:
                self.render()
            except Exception as exc:  # nao deixa o programa cair por um frame ruim
                msg = repr(exc)
                if msg != self.last_error:
                    print("Erro ao atualizar a barra:", msg)
                    log_error("Erro ao atualizar a barra: " + msg)
                    self.last_error = msg
        fps = max(1, int(self.cfg["fps"]))
        delay = max(1, int(1000 / fps - (time.perf_counter() - t0) * 1000))
        self.root.after(delay, self.tick)

    def render(self):
        """Captura as skills, detecta quando foram usadas e redesenha as barras
        (no modo so buffs a captura continua, so para detectar o uso)."""
        all_crops, per_bar = [], []
        for bar in self.bars:
            regs = bar.data["regions"]
            left, top = min(r[0] for r in regs), min(r[1] for r in regs)
            right = max(r[0] + r[2] for r in regs)
            bottom = max(r[1] + r[3] for r in regs)
            area = grab_image(self.sct, {"left": left, "top": top,
                                         "width": right - left, "height": bottom - top})
            crops = [area.crop((x - left, y - top, x - left + w, y - top + h))
                     for x, y, w, h in regs]
            all_crops += crops
            per_bar.append(crops)
        self.check_slots(all_crops)
        raw = list(all_crops)    # o uso e detectado na tela de verdade (sem o cinza)
        # skill fora do Set atual do jogo: mostra o icone dela apagado (a barra
        # continua com as skills escolhidas, na mesma ordem)
        if self.slots is not None and len(self.slots.state) == len(all_crops):
            k = 0
            for crops in per_bar:
                for j, c in enumerate(crops):
                    if self.slots.state[k] == "missing":
                        crops[j] = all_crops[k] = self.gray_icon(k, c.size)
                    k += 1
        for bar, crops in zip(self.bars, per_bar):
            if self.cfg.get("only_buffs"):
                continue
            if self.wrong_char:
                bar.hide()
            else:
                bar.render(crops)
                bar.show()
        self.detect_casts(raw, self.watched_crops() if self.watch_slugs else ())

    def profile_icons(self, prof, everything=False):
        """Icone da wiki de cada skill (indice global) de um personagem, ou None.
        everything=True: (icones das skills, icones de todas as magias da vocacao),
        com o mesmo objeto quando a magia esta nos dois."""
        voc_slug = prof.get("vocacao") or ""
        voc = wiki.find_vocacao(self.vocacoes, voc_slug)
        cache = {}

        def load(m):
            if m is None or not wiki.has_icon(voc_slug, m):
                return None
            if m["slug"] not in cache:
                try:
                    cache[m["slug"]] = Image.open(wiki.icon_path(voc_slug, m)).convert("RGB")
                except OSError:
                    cache[m["slug"]] = None
            return cache[m["slug"]]

        by = {m["slug"]: m for m in voc["magias"]} if voc else {}
        icons = [load(by.get(slug)) if slug else None for slug in config.all_magias(prof)]
        if not everything:
            return icons
        return icons, [load(m) for m in (voc["magias"] if voc else [])]

    def gray_icon(self, i, size):
        key = (i, size)
        if key not in self.gray:
            icon = self.slots.icons[i].resize(size, Image.BILINEAR)
            self.gray[key] = ImageEnhance.Brightness(
                icon.convert("L").convert("RGB")).enhance(0.45)
        return self.gray[key]

    def grab_sidebar(self):
        area = self.cfg.get("sidebar_area")
        if not area:
            return None
        x, y, w, h = area
        return grab_image(self.sct, {"left": x, "top": y, "width": w, "height": h}), x, y

    def check_slots(self, crops):
        """~3x por segundo confere onde esta cada skill escolhida na barra lateral:
        - trocou o Set da barra lateral do jogo: segue a skill no lugar novo (ou a
          mostra apagada, se ela nao esta nesse Set);
        - nenhuma skill do personagem na tela (outro personagem logado, tela de
          selecao): esconde as barras e procura um preset salvo que combine."""
        now = time.monotonic()
        if now < self.next_check:
            return
        self.next_check = now + (1.0 if self.wrong_char else 0.3)
        if self.slots is None:
            icons, others = self.profile_icons(self.cfg, everything=True)
            self.slots = localizar.SlotTracker(icons, others)
        regions = [r for bar in self.bars for r in bar.data["regions"]]
        if len(regions) != len(self.slots.icons) or len(crops) != len(regions):
            return
        before = list(self.slots.state)
        moved = self.slots.check(crops, regions, self.grab_sidebar)
        if moved:
            names = config.all_magias(self.cfg)
            offsets = config.bar_offsets(self.cfg)
            for i, reg in moved.items():
                b = max(j for j, off in enumerate(offsets) if off <= i)
                self.bars[b].data["regions"][i - offsets[b]] = reg
                log_error("Skill %s mudou de lugar na barra lateral do jogo (troca de "
                          "Set): seguindo" % (names[i] if i < len(names) else i))
            save_config(self.cfg)
        for i, (a, b) in enumerate(zip(before, self.slots.state)):
            if (a != b or i in moved) and i < len(self.cast_detectors):
                self.cast_detectors[i] = CastDetector()   # troca de icone nao e "uso"

        if not self.slots.hidden():
            self.wrong_since = None
            self.tried_presets = False
            if self.wrong_char:
                self.wrong_char = False
                log_error("Skills do personagem %s de volta na tela: barra mostrada"
                          % self.cfg.get("profile"))
            return
        if self.wrong_since is None:
            self.wrong_since = now
        if not self.wrong_char:
            self.wrong_char = True
            log_error("Nenhuma skill do personagem %s na tela: barra escondida"
                      % self.cfg.get("profile"))
        if not self.tried_presets and now - self.wrong_since >= 1.0:
            self.tried_presets = True
            self.try_other_presets()

    def try_other_presets(self):
        """Outro personagem logado: troca sozinho para o preset salvo cujas skills
        estao na barra lateral. Sem nenhum, avisa (a barra fica escondida)."""
        side = self.grab_sidebar()
        best, best_n = None, 0
        if side:
            img = side[0]
            for name in config.profile_names(self.cfg):
                if name == self.cfg.get("profile"):
                    continue
                prof = self.cfg["profiles"].get(name) or {}
                if not prof.get("bars"):
                    continue
                icons = [ic for ic in self.profile_icons(prof) if ic is not None]
                regs = [r for b in prof.get("bars", []) for r in b.get("regions", [])]
                if not icons or not regs:
                    continue
                n = localizar.count_found(img, icons, tuple(regs[0][2:4]))
                if n >= min(2, len(icons)) and n > best_n:
                    best, best_n = name, n
        if best:
            log_error("Skills na tela sao do personagem %s: preset trocado" % best)
            self.switch_profile(best)
            if self.tray is not None:
                self.tray.notify('Trocado para o personagem "%s".' % best)
            return
        log_error("Nenhum preset salvo combina com as skills na tela")
        if self.tray is not None:
            self.tray.notify('As skills na tela não são do personagem "%s" e nenhum '
                             'preset salvo combina. Use "Trocar personagem" para '
                             'criar um.' % self.cfg.get("profile"))

    def detect_casts(self, crops, watched=()):
        """Percebe quando uma skill e usada (icone escurece) e reinicia o tempo do
        buff ligado a ela, caso ele ja esteja ativo (skill reusada antes de acabar).
        crops = skills das barras; watched = [(recorte ou None, visto)] das skills
        de buffs que nao estao nas barras (vigiadas na barra lateral do jogo)."""
        if not self.buffs:
            return
        n = len(crops)
        total = n + len(watched)
        if len(self.cast_detectors) != total:
            self.cast_detectors = [CastDetector() for _ in range(total)]
        now = time.monotonic()
        slots = self.slots
        for i, (c, det) in enumerate(zip(crops, self.cast_detectors)):
            # outra coisa no lugar (janela por cima, carregando): nao mexe no normal
            seen = slots is None or len(slots.state) != n or slots.seen(i)
            det.update(np.asarray(c).mean(), now, seen)
        for k, (c, seen) in enumerate(watched):
            self.cast_detectors[n + k].update(np.asarray(c).mean() if c is not None
                                              else 0.0, now, seen and c is not None)
        # so conta como uso o escurecimento que dura e nao foi junto com as outras
        # skills (recarga global); o tempo reinicia no instante em que escureceu
        def discarded(i, start, why):
            names = [b["name"] for b in self.buffs if self.cast_index(b) == i
                     and b.get("restart_on_cast", True) and self.tracker.active(b["file"], now)]
            if names:
                log_error("Buff %s: uso da skill ha %.1f s descartado (%s)"
                          % (", ".join(names), now - start, why))
        for i, d in enumerate(self.cast_detectors):
            if d.lost is not None:
                discarded(i, *d.lost)
                d.lost = None
        for i, cast_time in confirm_casts(self.cast_detectors, now, on_discard=discarded):
            for b in self.buffs:
                if (self.cast_index(b) == i and b.get("restart_on_cast", True)
                        and self.tracker.active(b["file"], now)):
                    old = self.tracker.elapsed(b["file"], now)
                    self.tracker.restart(b["file"], cast_time)
                    self.warned.discard(b["file"])
                    log_error("Buff %s: skill usada de novo, tempo reiniciado "
                              "(estava em %.0f s de %g s)" % (b["name"], old or 0,
                                                              b["duration"]))

    def cast_index(self, b):
        """Detector (indice em cast_detectors) da skill do buff, ou None."""
        s = b.get("skill")
        if isinstance(s, int):
            return s
        if b.get("watch") in self.watch_slugs:
            n = len(self.cast_detectors) - len(self.watch_slugs)
            return n + self.watch_slugs.index(b["watch"]) if n >= 0 else None
        return None

    # -- skills de buffs que nao estao nas barras: vigiadas na barra lateral --
    def sync_watch(self):
        """Quais skills vigiar: as dos buffs (com reiniciar ao usar) que nao estao
        nas barras. O lugar de cada uma na barra lateral fica salvo no perfil."""
        slugs = []
        for b in self.buffs:
            w = b.get("watch")
            if w and b.get("restart_on_cast", True) and w not in slugs:
                slugs.append(w)
        if slugs == self.watch_slugs:
            return
        voc_slug = self.cfg.get("vocacao") or ""
        voc = wiki.find_vocacao(self.vocacoes, voc_slug)
        by = {m["slug"]: m for m in voc["magias"]} if voc else {}
        saved = self.cfg.get("watch_regions") or {}
        self.watch = {}
        for slug in slugs:
            icon = None
            m = by.get(slug)
            if m is not None and wiki.has_icon(voc_slug, m):
                try:
                    icon = Image.open(wiki.icon_path(voc_slug, m)).convert("RGB")
                except OSError:
                    icon = None
            self.watch[slug] = {"icon": icon, "region": saved.get(slug), "next": 0.0,
                                "check": 0.0, "seen": True, "lost": None}
        self.watch_slugs = slugs
        self.cast_detectors = []

    def watched_crops(self):
        """[(recorte, visto)] de cada skill vigiada; procura na barra lateral as que
        ainda nao tem lugar (ou sairam dele: troca de Set)."""
        out = []
        now = time.monotonic()
        size = None
        for bar in self.bars:
            if bar.data["regions"]:
                size = tuple(bar.data["regions"][0][2:4])
                break
        for slug in self.watch_slugs:
            st = self.watch[slug]
            if st["icon"] is None:
                out.append((None, False))
                continue
            if st["region"] is None:
                if now >= st["next"] and size:
                    st["next"] = now + 2.0
                    self.find_watched(slug, st, size)
                if st["region"] is None:
                    out.append((None, False))
                    continue
            x, y, w, h = st["region"]
            crop = grab_image(self.sct, {"left": x, "top": y, "width": w, "height": h})
            if now >= st["check"]:
                # ainda e ela no lugar (pronta ou em recarga)? ~2x por segundo
                st["check"] = now + 0.5
                sc = localizar.match_score(crop, st["icon"])
                st["seen"] = sc <= localizar.MAYBE_SCORE or localizar.cooling(crop, st["icon"], sc)
                if st["seen"]:
                    st["lost"] = None
                elif st["lost"] is None:
                    st["lost"] = now
                elif now - st["lost"] > 5.0:
                    st["region"], st["lost"] = None, None     # procura de novo
            out.append((crop, st["seen"]))
        return out

    def find_watched(self, slug, st, size):
        side = self.grab_sidebar()
        if not side:
            return
        img, sx, sy = side
        f = localizar.find_ready(img, st["icon"], size)
        if f and f[0] <= localizar.GOOD_SCORE:
            st["region"] = [sx + f[1], sy + f[2], size[0], size[1]]
            st["seen"], st["lost"] = True, None
            self.cfg.setdefault("watch_regions", {})[slug] = st["region"]
            save_config(self.cfg)
            log_error("Skill %s (de um buff, fora das barras): vigiada na barra lateral "
                      "em %s" % (slug, st["region"]))

    # -- visibilidade: so aparece quando o jogo esta em primeiro plano --
    def game_is_active(self):
        proc = str(self.cfg.get("game_process", "")).strip().lower()
        title = str(self.cfg.get("game_title", "")).strip().lower()
        if not proc and not title:
            return True  # nada configurado: sempre visivel
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return self.bar_visible  # momento de transicao, mantem como esta
        pid, exe = window_info(hwnd)
        if pid == os.getpid():
            return True  # janelas do proprio programa (configuracoes etc.)
        if self.game_pid and pid == self.game_pid:
            return True  # janelinhas do jogo (inventario etc.), mesmo processo
        if sistema.is_game_window(hwnd, proc, title):
            self.remember_game(hwnd)
            return True
        return False

    def remember_game(self, hwnd):
        """Guarda o processo do jogo. Se o executavel mudou de nome (o jogo foi
        reconhecido pelo titulo), atualiza a configuracao."""
        pid, exe = window_info(hwnd)
        self.game_pid = pid or None
        proc = str(self.cfg.get("game_process", "")).strip()
        if exe and proc and exe.lower() != proc.lower():
            self.cfg["game_process"] = exe
            save_config(self.cfg)
            log_error("O jogo agora roda como %s (antes %s): configuracao atualizada"
                      % (exe, proc))

    def update_visibility(self):
        if not self.paused:
            try:
                want = self.game_is_active()
            except Exception:
                want = True
            if want != self.bar_visible:
                self.bar_visible = want
                if not want:
                    for bar in self.bars:
                        bar.hide()
                # ao voltar, tick() mostra as barras de novo
        self.root.after(150, self.update_visibility)

    def keep_on_top(self):
        if not self.paused:
            try:
                for bar in self.bars:
                    bar.raise_topmost()
                self.float_win.raise_topmost()
            except Exception:
                pass
        self.root.after(1500, self.keep_on_top)

    def poll_hotkeys(self):
        # durante a marcacao na tela ou a gravacao de um atalho novo, nenhum dispara
        if not self.paused and not self.recording_hotkey:
            combo = key_down(VK_CONTROL) and key_down(VK_MENU)
            keys = [("cfg", hotkey_down(self.cfg.get("hotkey_open")), self.open_settings),
                    ("ct", combo and key_down(VK_F10), self.toggle_click_through),
                    ("buff", combo and key_down(VK_F12), self.add_buff)]
            for name, down, action in keys:
                if down and not self.hk.get(name):
                    action()
                self.hk[name] = down
        self.root.after(50, self.poll_hotkeys)

    # -- buffs --
    def load_buffs(self, match=True):
        self.buffs = []
        for ci, b in enumerate(self.cfg.get("buffs", [])):
            try:
                img = Image.open(os.path.join(BASE_DIR, b["file"])).convert("RGB")
            except (OSError, KeyError):
                continue
            self.buffs.append({
                "ci": ci,
                "name": b.get("name", "Buff"),
                "duration": float(b.get("duration", 0) or 0),
                "desc": b.get("desc", ""),
                "skill": b.get("skill"),
                # skill fora das barras: vigiada na barra lateral do jogo
                "watch": b.get("skill_slug") if b.get("skill") is None else None,
                "restart_on_cast": b.get("restart_on_cast", True),
                "learn": bool(b.get("learn", False)),   # duracao medida pelo programa
                "file": b["file"],
                "img": img,
                "arr": np.asarray(img),
                "view": self.load_view(b),
            })
            self.buffs[-1]["parts"] = self.icon_parts(self.buffs[-1], b.get("efeito"))
        self.watch_slugs = []          # refaz a lista de skills vigiadas
        self.sync_watch()
        # buffs com o mesmo icone (mesmo miolo): contados juntos na busca
        sig = {}
        for b in self.buffs:
            sig.setdefault((b["arr"].shape, b["arr"].tobytes()), []).append(b)
        self.twin_groups = [g for g in sig.values() if len(g) > 1]
        # icone que o jogo tambem mostra por causa de outro buff (Armadura Imbativel
        # -> mesmo escudo do Espirito Defensor): {arquivo: [arquivos dos donos]}
        by_ci = {b["ci"]: b["file"] for b in self.buffs}
        owners = efeitos.icon_owners(self.cfg["buffs"], self.cfg.get("vocacao") or "")
        self.icon_owners = {by_ci[i]: [by_ci[j] for j in js if j in by_ci]
                            for i, js in owners.items() if i in by_ci}
        if match:
            self.match_effects()

    def icon_parts(self, b, chave):
        """Icones que a skill do buff poe na tela, na ordem do jogo (Armadura
        Imbativel: os dois escudos), para mostrar lado a lado. None se for so um."""
        effs = efeitos.same_skill(chave, self.cfg.get("vocacao") or "")
        if len(effs) < 2:
            return None
        out = []
        for e in effs:
            if efeitos.key(e) == chave:
                out.append(b["view"] or b["img"])
            elif efeitos.icon(e) is not None:
                out.append(efeitos.on_bg(efeitos.icon(e), self.cfg["bg"]))
        return out if len(out) > 1 else None

    @staticmethod
    def load_view(b):
        """Icone inteiro do buff (so para mostrar; a busca usa o miolo)."""
        if not b.get("view"):
            return None
        try:
            return Image.open(os.path.join(BASE_DIR, b["view"])).convert("RGB")
        except OSError:
            return None

    def heal_view(self, b, arr, hit):
        """Buff cadastrado antes de existir o icone inteiro: na primeira vez que ele e
        achado na tela, pega o icone inteiro em volta e guarda."""
        b["view_tried"] = True
        _score, x, y = hit
        th, tw = b["arr"].shape[:2]
        box = snap_icon(arr, x + tw // 2, y + th // 2, min_size=14, max_size=24,
                        max_ratio=1.0)
        if not box:
            return
        vx, vy, vs = icon_view_rect(box)
        if vx < 0 or vy < 0 or vx + vs > arr.shape[1] or vy + vs > arr.shape[0]:
            return
        view = Image.fromarray(np.ascontiguousarray(arr[vy:vy + vs, vx:vx + vs]))
        if not 0 <= b["ci"] < len(self.cfg["buffs"]):
            return
        fname = b["file"][:-4] + "_icone.png"
        try:
            view.save(os.path.join(BASE_DIR, fname))
        except OSError:
            return
        self.cfg["buffs"][b["ci"]]["view"] = fname
        b["view"] = view
        save_config(self.cfg)
        log_error("Buff %s: icone inteiro guardado (%dx%d)" % (b["name"], vs, vs))
        self.refresh_settings()

    def buff_tick(self):
        if not self.paused:
            try:
                self.scan_buffs()
            except Exception as exc:
                msg = repr(exc)
                if msg != self.buff_err:
                    print("Erro nos buffs:", msg)
                    log_error("Erro nos buffs: " + msg)
                    self.buff_err = msg
        self.root.after(100, self.buff_tick)

    def scan_buffs(self):
        now = time.monotonic()
        if self.choosing:
            self.show_buffs([], now, visible=False)
            return
        area = self.cfg.get("buff_area")
        if not area or not self.buffs or not self.bar_visible:
            if area and self.buffs:
                # jogo fora de foco: nao da para ver os icones; o cronometro segue valendo
                self.tracker.suspend(now)
            self.show_buffs([], now)
            return
        x, y, w, h = self.scan_area(area)
        shot = self.sct.grab({"left": x, "top": y, "width": w, "height": h})
        arr = np.frombuffer(shot.bgra, dtype=np.uint8).reshape(
            shot.height, shot.width, 4)[:, :, 2::-1]   # BGRA -> RGB
        thr = float(self.cfg["buff_threshold"])
        shared = self.shared_found(arr, thr, now)
        active = []
        for b in self.buffs:
            hit = find_template(arr, b["arr"], thr)
            found = hit is not None
            if b["file"] in shared:
                found = found and shared[b["file"]]
            busy = sum(1 for f in self.icon_owners.get(b["file"], ())
                       if self.tracker.active(f, now))
            if found and busy:
                # o icone de outro buff ativo e igual: precisa de mais um na tela
                found = len(find_all(arr, b["arr"], thr)) > busy
            if found and b["view"] is None and not b.get("view_tried"):
                self.heal_view(b, arr, hit)
            if self.tracker.update(b["file"], found, now, b["duration"]) == "novo":
                log_error("Buff %s: apareceu, contagem de %g s iniciada"
                          % (b["name"], b["duration"]))
            if self.tracker.active(b["file"], now, b["duration"]):
                self.check_renewal(b, now)
                active.append(b)
            elif b["file"] in self.prev_active:
                log_error("Buff %s: sumiu depois de %.0f s (duracao configurada: %g s)"
                          % (b["name"], self.tracker.elapsed(b["file"], now) or 0,
                             b["duration"]))
                if b["learn"]:
                    self.learn_from(b)
        self.prev_active = {b["file"] for b in active}
        self.warn_sound(active, now)
        self.show_buffs(active, now)

    def learn_from(self, b):
        """O buff acabou sozinho: guarda quanto durou e recalcula a duracao."""
        took = self.tracker.measure(b["file"])
        if took is None:
            log_error("Buff %s: medida descartada (acabou com o jogo fora de foco)"
                      % b["name"])
            return
        if not 0 <= b["ci"] < len(self.cfg["buffs"]):
            return
        entry = self.cfg["buffs"][b["ci"]]
        samples = (list(entry.get("samples") or []) + [round(took, 1)])[-10:]
        entry["samples"] = samples
        new = learn_duration(samples)
        if new and new != entry.get("duration"):
            entry["duration"] = b["duration"] = float(new)
        log_error("Buff %s: durou %.0f s; duracao aprendida: %s (medidas: %s)"
                  % (b["name"], took, ("%d s" % new) if new else "ainda nao", samples))
        save_config(self.cfg)
        self.refresh_settings()

    def shared_found(self, arr, thr, now):
        """Buffs com o MESMO icone (ex.: Defesa fisica da Armadura Imbativel e
        Espirito Defensor, do Cavaleiro): conta quantos icones iguais ha na tela e
        decide quais desses buffs estao ativos. {arquivo: ativo}."""
        out = {}
        for group in self.twin_groups:
            count = len(find_all(arr, group[0]["arr"], thr))
            by = {b["file"]: b for b in group}

            def cast_at(f):
                s = self.cast_index(by[f])
                if isinstance(s, int) and 0 <= s < len(self.cast_detectors):
                    return self.cast_detectors[s].last_drop
                return None
            on = share_icon(list(by), count,
                            lambda f: self.tracker.active(f, now, by[f]["duration"]),
                            lambda f: self.remaining(by[f], now), cast_at)
            out.update({f: f in on for f in by})
        return out

    def check_renewal(self, b, now):
        """Buff ainda no jogo depois do fim da contagem: foi renovado sem o programa
        perceber o uso da skill. Reinicia a contagem em vez de piscar sem parar."""
        last_drop = None
        s = self.cast_index(b)
        if isinstance(s, int) and 0 <= s < len(self.cast_detectors):
            last_drop = self.cast_detectors[s].last_drop
        new = renewal_time(self.tracker.since(b["file"]), b["duration"], now, last_drop)
        if new is None:
            return
        old = self.tracker.elapsed(b["file"], now) or 0
        self.tracker.restart(b["file"], new)
        self.warned.discard(b["file"])
        log_error("Buff %s: continua no jogo depois de %.0f s (duracao %g s): "
                  "renovado, contagem reiniciada (ha %.0f s)"
                  % (b["name"], old, b["duration"], now - new))

    def show_buffs(self, active, now, visible=True):
        """Distribui os buffs ativos: junto da skill (na barra dela) ou soltos."""
        visible = visible and self.bar_visible
        if self.cfg.get("only_buffs") or self.cfg.get("buffs_loose") or not self.bars:
            for bar in self.bars:
                bar.buff_win.update([], False, now)
            self.float_win.update([(b, None) for b in active], visible, now)
            return
        offsets = config.bar_offsets(self.cfg)
        placed = set()
        for bar in self.bars:
            off, n = offsets[bar.index], len(bar.data["regions"])
            items = []
            for b in active:
                s = b.get("skill")
                if isinstance(s, int) and off <= s < off + n:
                    items.append((b, s - off))
                    placed.add(b["file"])
            bar.buff_win.update(items, visible and bar.shown, now)
        loose = [(b, None) for b in active if b["file"] not in placed]
        self.float_win.update(loose, visible, now)

    def remaining(self, b, now):
        el = self.tracker.elapsed(b["file"], now)
        if el is None or not b["duration"]:
            return None
        return b["duration"] - el

    def warn_state(self, b, now):
        """0 = normal; 1/2 = acabando (alterna para piscar ~3 vezes por segundo)."""
        warn = float(self.cfg.get("warn_seconds") or 0)
        rem = self.remaining(b, now)
        if warn <= 0 or rem is None or rem > warn:
            return 0
        return 1 + int(now * 3) % 2

    def warn_sound(self, active, now):
        """Apito (opcional) uma vez quando cada buff comeca a piscar."""
        files = {b["file"] for b in active}
        self.warned &= files
        if not self.cfg.get("warn_sound"):
            return
        for b in active:
            if b["file"] not in self.warned and self.warn_state(b, now):
                self.warned.add(b["file"])
                self.beep()

    def beep(self):
        def run():
            try:
                winsound.Beep(1500, 110)
                winsound.Beep(1900, 160)
            except RuntimeError:
                pass
        threading.Thread(target=run, daemon=True).start()

    def scan_area(self, area):
        """Area realmente varrida (amplia sozinho se a marcada for pequena)."""
        iw = max((b["img"].width for b in self.buffs), default=16)
        ih = max((b["img"].height for b in self.buffs), default=16)
        vs = self.sct.monitors[0]
        return expand_buff_area(area, iw, ih, (vs["left"], vs["top"], vs["width"], vs["height"]))

    # -- marcacao na tela congelada --
    def ui_windows(self):
        """Janelas de configuracao/assistente abertas."""
        return [w for w in (self.settings, self.wizard) if alive(w)]

    def pick_rect(self, message, click_size=None, snap=None):
        """Congela a tela e deixa marcar um retangulo (ou so clicar, com click_size).
        Retorna (retangulo_na_tela, recorte_da_imagem) ou (None, None)."""
        self.paused = True
        hidden = [w for w in self.ui_windows() if w.winfo_viewable()]
        rect = crop = None
        try:
            for w in hidden:
                w.withdraw()
            for bar in self.bars:
                bar.hide()
            self.float_win.hide()
            self.root.update()
            time.sleep(0.35)
            cal = Calibrator(self.root, self.cfg["monitor"], message=message, single=True,
                             click_size=click_size, snap=snap)
            result = cal.run()
            if result:
                x, y, w, h = cal.rects[0]
                crop = cal.base.crop((x, y, x + w, y + h))
                rect = result[0]
        finally:
            self.paused = False
            self.bar_visible = True
            for w in hidden:
                if alive(w):
                    w.deiconify()
        return rect, crop

    def grab(self, rect):
        x, y, w, h = rect
        return grab_image(self.sct, {"left": x, "top": y, "width": w, "height": h})

    # -- cadastro de buffs --
    def define_buff_area(self, step=""):
        rect, _ = self.pick_rect(
            "AREA DOS BUFFS %s\n"
            "Arraste um retangulo cobrindo TODAS AS LINHAS onde os icones de buff podem\n"
            "aparecer (ao lado do nivel do personagem), do 1o ate o ultimo espaco possivel.\n"
            "Com muitos buffs ativos a fila quebra para a 2a/3a linha: inclua-as tambem.\n"
            "Enter: confirmar.   Esc: cancelar." % step)
        if rect:
            self.cfg["buff_area"] = rect
            save_config(self.cfg)
            return True
        return False

    def add_buff(self):
        """Cadastro: escolher o buff na lista da vocacao (icone e duracao do jogo) e
        a skill dele. Se nao estiver na lista: clicar no icone na tela congelada (o
        programa acha o quadrado sozinho e reconhece o efeito, se for da lista)."""
        if self.paused or not config.is_configured(self.cfg):
            return
        voc = self.cfg.get("vocacao") or ""
        lista = efeitos.for_vocacao(voc)
        choice = "tela"
        if lista:
            names = {m["slug"]: m["nome"] for _l, _i, m in self.skill_slots(images=False)
                     if m}
            done = {b.get("efeito") for b in self.cfg["buffs"]}
            vinfo = wiki.find_vocacao(self.vocacoes, voc)
            choice = telas.BuffPicker(self, lista, vinfo["nome"] if vinfo else voc, names,
                                      done).run()
            if not choice:
                return
        if choice != "tela":
            ef = choice
            icon, view = self.effect_images(ef)
            data = telas.BuffEditor(self, view, self.effect_preset(ef), retry=False).run()
            if not data:
                return
        while choice == "tela":
            snapped = []

            def snap(arr, x, y):
                box = snap_icon(arr, x, y, min_size=14, max_size=24, max_ratio=1.0)
                if not box:
                    return None
                vx, vy, vs = icon_view_rect(box)
                vx = max(0, min(vx, arr.shape[1] - vs))
                vy = max(0, min(vy, arr.shape[0] - vs))
                snapped.append((vx, vy, vs, vs))
                return snapped[-1]
            rect, icon = self.pick_rect(
                "ADICIONAR BUFF - deixe o buff ATIVO no jogo\n"
                "CLIQUE no meio do icone do buff: o programa acha o quadrado sozinho.\n"
                "Se ele errar, arraste um retangulo bem justo sobre o icone (jeito antigo).\n"
                "Esc: cancelar.", snap=snap)
            if icon is None:
                return
            view = None
            if snapped and tuple(rect[2:]) == snapped[-1][2:]:
                # mostra o icone inteiro; a busca usa so o miolo (a moldura e o
                # fundo em volta variam no jogo)
                view = icon
                m = 2
                icon = view.crop((m, m, view.width - m, view.height - m))
            if not self.cfg.get("buff_area"):
                # a busca amplia sozinha em volta (linha inteira e 3 linhas)
                self.cfg["buff_area"] = list(rect)
                save_config(self.cfg)
            ef = efeitos.identify(view or icon, voc)
            if ef is not None:      # e um buff da lista: usa o icone e a duracao dela
                icon, view = self.effect_images(ef)
            data = telas.BuffEditor(self, view or icon,
                                    self.effect_preset(ef) if ef else None,
                                    retry=True).run()
            if data == "retry":
                continue
            if not data:
                return
            if ef is not None:
                data["efeito"] = efeitos.key(ef)
                data.setdefault("skill_slug", ef.get("skill"))
            break
        else:
            data["efeito"] = efeitos.key(ef)
            data.setdefault("skill_slug", ef.get("skill"))
        folder = os.path.join(BASE_DIR, "buffs")
        os.makedirs(folder, exist_ok=True)
        slug = "".join(c if c.isalnum() else "_" for c in data["name"].lower()).strip("_") or "buff"
        used = {b.get("file") for p in self.cfg["profiles"].values() for b in p.get("buffs", [])}
        used |= {b.get("file") for b in self.cfg["buffs"]}
        fname, n = "buffs/%s.png" % slug, 1
        while fname in used or os.path.exists(os.path.join(BASE_DIR, fname)):
            n += 1
            fname = "buffs/%s_%d.png" % (slug, n)
        icon.save(os.path.join(BASE_DIR, fname))
        entry = dict(self.with_skill_slug(data), file=fname)
        if entry.get("efeito"):
            entry["efeito_voc"] = voc
        if view is not None:
            entry["view"] = fname[:-4] + "_icone.png"
            view.save(os.path.join(BASE_DIR, entry["view"]))
        self.cfg["buffs"].append(entry)
        save_config(self.cfg)
        self.load_buffs()
        self.refresh_settings()

    def effect_images(self, ef):
        """(miolo para a busca, icone inteiro para mostrar) de um efeito da lista."""
        ic = efeitos.icon(ef)
        return efeitos.core(ic), efeitos.on_bg(ic, self.cfg["bg"])

    def effect_preset(self, ef):
        """Dados iniciais do buff a partir da lista: duracao do jogo, descricao e a
        skill que provavelmente da esse efeito (se estiver nas barras)."""
        mags = config.all_magias(self.cfg)
        skill = mags.index(ef["skill"]) if ef.get("skill") in mags else None
        return {"name": ef["nome"], "duration": ef["duracao"], "learn": False,
                "desc": ef["descricao"], "skill": skill, "restart_on_cast": True,
                "skill_slug": ef.get("skill")}

    def match_effects(self):
        """Buffs cadastrados antes da lista: reconhece qual efeito cada um e, e
        completa a duracao (se ainda era aprendida) e a descricao."""
        voc = self.cfg.get("vocacao") or ""
        if not efeitos.for_vocacao(voc):
            return
        changed = False
        for b in self.buffs:
            entry = self.cfg["buffs"][b["ci"]]
            old = efeitos.replaced(entry.get("efeito"), voc)
            if old is not None:
                # cadastrado com um icone que estava errado na lista: troca as imagens
                try:
                    core, view = self.effect_images(old)
                    core.save(os.path.join(BASE_DIR, entry["file"]))
                    vname = entry.get("view") or entry["file"][:-4] + "_icone.png"
                    view.save(os.path.join(BASE_DIR, vname))
                    entry["view"] = vname
                except OSError:
                    continue
                entry["efeito"] = efeitos.key(old)
                changed = True
                log_error("Buff %s: icone corrigido para o %s da lista"
                          % (b["name"], old["icone"]))
                continue
            if "efeito" in entry:
                dur = entry.get("duration")
                ef = efeitos.adapt(entry, voc)
                if ef is not None:
                    changed = True
                    if self.adapt_skill(entry, ef, voc):
                        log_error("Buff %s: agora segue a skill %s"
                                  % (b["name"], entry["skill_slug"]))
                    if entry.get("duration") != dur:
                        log_error("Buff %s: duracao de outra vocacao (%g s) trocada pela "
                                  "desta (%g s)" % (b["name"], dur, entry["duration"]))
                continue
            ef = efeitos.identify(b["view"] or b["img"], voc)
            entry["efeito"] = efeitos.key(ef) if ef else None
            if ef:
                entry["efeito_voc"] = voc
            changed = True
            if ef is None:
                continue
            if entry.get("learn") or not entry.get("duration"):
                entry["duration"], entry["learn"] = ef["duracao"], False
            if not entry.get("desc"):
                entry["desc"] = ef["descricao"]
            try:     # icone nitido da lista no lugar do recorte da tela
                view = entry.get("view") or entry["file"][:-4] + "_icone.png"
                self.effect_images(ef)[1].save(os.path.join(BASE_DIR, view))
                entry["view"] = view
            except OSError:
                pass
            log_error("Buff %s: e o efeito %s da lista (duracao %g s)"
                      % (b["name"], ef["nome"], entry["duration"]))
        if changed:
            save_config(self.cfg)
            self.load_buffs(match=False)

    def adapt_skill(self, entry, ef, voc):
        """Buff de outra vocacao que segue uma magia que esta nao tem (Vampirismo no
        Cavaleiro): passa a seguir a magia da lista desta vocacao (Lamina
        Sanguessuga), com o nome dela. True se mudou."""
        vinfo = wiki.find_vocacao(self.vocacoes, voc)
        names = {m["slug"]: m["nome"] for m in vinfo["magias"]} if vinfo else {}
        new = ef.get("skill")
        if not new or new not in names or entry.get("skill_slug") in names:
            return False
        mags = config.all_magias(self.cfg)
        entry.update(skill_slug=new, name=names[new],
                     skill=mags.index(new) if new in mags else None)
        return True

    def with_skill_slug(self, data):
        """Guarda tambem QUAL magia o buff segue, para o vinculo sobreviver se a
        ordem das barras mudar."""
        mags = config.all_magias(self.cfg)
        s = data.get("skill")
        data["skill_slug"] = (mags[s] if isinstance(s, int) and 0 <= s < len(mags)
                              else data.get("skill_slug"))   # fora das barras: vigiada
        return data

    def edit_buff(self, i):
        if not 0 <= i < len(self.buffs):
            return
        b = self.buffs[i]
        data = telas.BuffEditor(self, b["view"] or b["img"], b).run()
        if data:
            data.setdefault("skill_slug", self.cfg["buffs"][b["ci"]].get("skill_slug"))
            self.cfg["buffs"][b["ci"]].update(self.with_skill_slug(data))
            save_config(self.cfg)
            self.load_buffs()
            self.refresh_settings()

    def remove_buff(self, i):
        if not 0 <= i < len(self.buffs):
            return
        b = self.buffs[i]
        parent = self.settings if alive(self.settings) else self.root
        if not messagebox.askyesno("Remover buff", "Remover '%s'?" % b["name"], parent=parent):
            return
        self.cfg["buffs"].pop(b["ci"])
        save_config(self.cfg)
        in_use = any(x.get("file") == b["file"]
                     for p in self.cfg["profiles"].values() for x in p.get("buffs", []))
        if not in_use:
            try:
                os.remove(os.path.join(BASE_DIR, b["file"]))
            except OSError:
                pass
        self.tracker.s.pop(b["file"], None)
        self.load_buffs()
        self.refresh_settings()

    def refresh_settings(self):
        if alive(self.settings):
            self.settings.refresh_buffs()

    def redefine_area(self):
        if self.define_buff_area():
            self.refresh_settings()

    # -- skills das barras (para o editor de buff) --
    def skill_images(self):
        """Imagem atual de cada skill, na ordem global."""
        imgs = []
        for x, y, w, h in config.all_regions(self.cfg):
            try:
                imgs.append(grab_image(self.sct, {"left": x, "top": y, "width": w, "height": h}))
            except Exception:
                imgs.append(Image.new("RGB", (w, h), "#333333"))
        return imgs

    def skill_slots(self, images=True):
        """[(nome, imagem, magia_da_wiki_ou_None)] de cada skill, na ordem global
        (barra 1, depois barra 2)."""
        voc_slug = self.cfg.get("vocacao") or ""
        voc = wiki.find_vocacao(self.vocacoes, voc_slug)
        by = {m["slug"]: m for m in voc["magias"]} if voc else {}
        known = [by.get(s) if s else None for s in config.all_magias(self.cfg)]
        live = (self.skill_images() if images and not all(known) else [None] * len(known))
        two = sum(1 for b in self.cfg["bars"] if b["regions"]) > 1
        offsets = config.bar_offsets(self.cfg)
        out = []
        for i, (m, img) in enumerate(zip(known, live)):
            # icone da wiki quando a magia e conhecida: nitido mesmo com o jogo escondido
            if images and m is not None and wiki.has_icon(voc_slug, m):
                img = Image.open(wiki.icon_path(voc_slug, m)).convert("RGB")
            if images and img is None:
                img = Image.new("RGB", (44, 44), "#333333")
            name = m["nome"] if m else "Skill %d" % (i + 1)
            if two:
                bar_no = max(j for j, off in enumerate(offsets) if off <= i) + 1
                name = "B%d · %s" % (bar_no, name)
            out.append((name, img, m))
        return out

    # -- telas (assistente e configuracoes, em telas.py) --
    def open_settings(self):
        if self.paused:
            return
        if alive(self.wizard):
            self.wizard.bring_front()
            return
        if alive(self.settings):
            self.settings.bring_front()
            return
        self.settings = telas.Settings(self)

    def open_wizard(self, start_at=None):
        if alive(self.settings):
            self.settings.destroy()
        if alive(self.wizard):
            self.wizard.bring_front()
            return
        self.wizard = telas.Wizard(self, start_at=start_at)

    def wizard_closed(self, finished):
        self.wizard = None
        self.choosing = False     # fechou a escolha: segue com o personagem ativo
        if not config.is_configured(self.cfg):
            others = [n for n in config.profile_names(self.cfg) if n != self.cfg["profile"]
                      and config.is_configured(self.cfg["profiles"][n])]
            if others:
                self.switch_profile(others[0])   # volta para um personagem pronto
            else:
                print("Nada configurado. Saindo.")
                self.quit()

    def skip_wizard(self):
        self.cfg["wizard_skipped"] = True
        save_config(self.cfg)

    def relink_buffs(self, old, magias):
        """Reposiciona cada buff na skill da SUA magia, pela ordem global nova.
        old/magias = slug de cada skill antes/depois (indice global).
        Sem magia conhecida ou fora das barras: o buff fica solto."""
        voc = wiki.find_vocacao(self.vocacoes, self.cfg.get("vocacao") or "")
        names = {m["slug"]: m["nome"] for m in voc["magias"]} if voc else {}
        for b in self.cfg["buffs"]:
            slug = b.get("skill_slug")
            s = b.get("skill")
            if not slug and isinstance(s, int) and 0 <= s < len(old):
                slug = old[s]
            if not slug:
                # buff de antes do assistente: tenta pelo nome ("IRA" -> "Ira Frenetica"),
                # entre TODAS as magias da vocacao (a dele pode ter saido da barra)
                slug = match_by_name(b.get("name", ""), names)
            b["skill_slug"] = slug
            # nunca deixa o buff em cima de outra skill que foi parar naquela posicao
            b["skill"] = magias.index(slug) if slug and slug in magias else None

    def finish_wizard(self, vocacao, bars, only_buffs=False):
        """Aplica o que foi escolhido no assistente.
        bars = [{"magias": [...], "regions": [...], "orientation": "..."}] (ate 2)."""
        old = config.all_magias(self.cfg)
        old_bars = self.cfg["bars"]
        new_bars = []
        for i, spec in enumerate(b for b in bars if b["regions"]):
            bar = config.new_bar(spec.get("orientation", "horizontal"))
            bar.update(regions=spec["regions"], magias=spec["magias"])
            if i < len(old_bars):
                bar["pos"] = old_bars[i].get("pos")
            new_bars.append(bar)
        self.cfg.update(vocacao=vocacao, bars=new_bars, only_buffs=bool(only_buffs))
        self.relink_buffs(old, config.all_magias(self.cfg))
        save_config(self.cfg)
        self.load_buffs()
        self.build_bars()

    # -- janela do jogo --
    def game_label_text(self):
        proc = self.cfg.get("game_process", "")
        title = self.cfg.get("game_title", "")
        if proc or title:
            return "Visível só com esta janela em primeiro plano:\n%s" % (
                proc or ("título contendo '%s'" % title))
        return "Desativado: a barra fica sempre visível."

    def capture_game_window(self, n, show):
        """Conta n segundos e grava qual programa esta em primeiro plano.
        show(texto) atualiza a tela e devolve False se ela foi fechada."""
        if n > 0:
            if show("Clique agora na janela do jogo... %d" % n):
                self.root.after(1000, lambda: self.capture_game_window(n - 1, show))
            return
        hwnd = user32.GetForegroundWindow()
        pid, exe = window_info(hwnd) if hwnd else (0, "")
        if not exe or pid == os.getpid():
            show("Não consegui detectar. Tente de novo e clique na janela do jogo.")
        elif exe.lower() in BROWSERS:
            show("Isso é um navegador (%s). Clique na janela do jogo e tente de novo." % exe)
        else:
            self.cfg["game_process"] = exe
            self.cfg["game_title"] = ""
            save_config(self.cfg)
            show(self.game_label_text())

    def clear_game_window(self, show):
        self.cfg["game_process"] = ""
        self.cfg["game_title"] = ""
        save_config(self.cfg)
        show(self.game_label_text())


# --------------------------------------------------------------------------
def main():
    if len(sys.argv) >= 4 and sys.argv[1] == atualizador.APPLY_FLAG:
        # .exe novo (na pasta temporaria) trocando os arquivos do programa instalado
        atualizador.apply_update(sys.argv[2], int(sys.argv[3]),
                                 start="--nao-abrir" not in sys.argv)
        return
    parser = argparse.ArgumentParser(description="Barra de Skills")
    parser.add_argument("--calibrar", action="store_true",
                        help="marca os icones da barra 1 manualmente ao iniciar")
    parser.add_argument("--monitor", type=int,
                        help="numero do monitor onde esta o jogo (1 = principal)")
    parser.add_argument("--janelas", action="store_true",
                        help="lista as janelas abertas (programa e titulo) e sai")
    parser.add_argument("--jogo", metavar="PROGRAMA.EXE",
                        help="mostra as barras so quando este programa estiver em "
                             "primeiro plano (use '' para desativar)")
    parser.add_argument("--esperar", action="store_true",
                        help="fica na bandeja ate o jogo abrir (usado ao abrir com o Windows)")
    args = parser.parse_args()

    enable_dpi_awareness()

    if args.janelas:
        for exe, title in sorted(list_windows(), key=lambda w: w[0].lower()):
            print("%-28s %s" % (exe or "?", title))
        return
    if args.jogo is not None:
        cfg = load_config()
        cfg["game_process"] = args.jogo.strip()
        cfg["game_title"] = ""
        save_config(cfg)
        print("Janela do jogo definida como: %r" % (cfg["game_process"] or "(sempre visivel)"))
    instance = sistema.SingleInstance()
    if instance.already_running:
        # ja tem uma copia aberta: pede para ela aparecer e sai
        instance.wake_other()
        log_error("O programa ja estava aberto: trazendo a copia aberta para frente")
        return
    SkillBar(force_calibrate=args.calibrar, monitor=args.monitor, wait_game=args.esperar,
             instance=instance).start()


def run():
    """Roda o programa registrando qualquer erro no diagnostico.txt."""
    import faulthandler
    import traceback
    log = log_path()
    fh = None
    if log:
        trim_log(log)
        try:   # travamentos graves (ex.: falha no Tk) tambem vao para o arquivo
            fh = open(log, "a", encoding="utf-8")
            faulthandler.enable(fh)
        except OSError:
            fh = None
    log_error("Iniciando (Python %s%s)" % (sys.version.split()[0], ", exe" if FROZEN else ""))
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        tb = traceback.format_exc()
        log_error(tb)
        print(tb)
        if FROZEN:   # sem janela preta no .exe: avisa numa caixa de mensagem
            try:
                messagebox.showerror(
                    "Barra de Skills",
                    "O programa encontrou um erro e vai fechar.\n\nOs detalhes foram "
                    "salvos em:\n%s" % log_path())
            except Exception:
                pass
        else:
            print("O erro acima tambem foi salvo em diagnostico.txt.")
        sys.exit(1)
    finally:
        if fh is not None:
            faulthandler.disable()
            fh.close()


if __name__ == "__main__":
    run()
