# -*- coding: utf-8 -*-
"""
Telas do programa (CustomTkinter, tema escuro):

- Assistente: personagem -> vocacao -> magias (barra 1 e 2, orientacao, so
  buffs) -> localizacao automatica e confirmacao -> pronto.
- Configuracoes: abas Personagem, Barras, Buffs, Jogo e Sobre.
- Editor de buff: skill (da o nome), duracao opcional (aprendida) e reinicio.

As janelas que ficam por cima do jogo (barras e buffs) continuam em Tk puro no
overlay.py, porque precisam de estilos especiais do Windows.
"""

import os
import webbrowser
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

import config
import localizar
import overlay
import sistema
import efeitos
import tema
import wiki

VERSION = "0.14.9"
REPO_URL = "https://github.com/famartins/BarraDeSkills"
ICON_PATH = os.path.join(config.RES_DIR, "dados", "icone.ico")

# cores: tokens do tema (tema.py)
ACCENT, ACCENT_HOVER, ON_ACCENT = tema.ACCENT, tema.ACCENT_HOVER, tema.ON_ACCENT
PRIMARY, PRIMARY_HOVER = tema.PRIMARY, tema.PRIMARY_HOVER
BAR_COLORS, ON_BAR = tema.BAR_COLORS, tema.ON_BAR
BG = tema.BG
CARD, CARD_HOVER = tema.SURFACE, tema.SURFACE_HOVER
BORDER, SECONDARY, HIGHLIGHT = tema.BORDER, tema.SECONDARY, tema.HIGHLIGHT
TEXT, DIM = tema.TEXT, tema.DIM
OK, WARN, ERR = tema.OK, tema.WARN, tema.ERR
TIPO_COR = tema.TIPO_COR

NONE_ICON = Image.new("RGB", (44, 44), tema.BORDER)
FAMILY = tema.load_fonts(config.RES_DIR)


def apply_theme():
    """Cores e cantos padrao de todos os componentes do CustomTkinter."""
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
    t = ctk.ThemeManager.theme

    def put(widget, **kw):
        for k, v in kw.items():
            t[widget][k] = [v, v] if isinstance(v, str) and v != "transparent" else v

    put("CTk", fg_color=BG)
    put("CTkToplevel", fg_color=BG)
    put("CTkFrame", fg_color=CARD, top_fg_color=CARD, border_color=BORDER,
        corner_radius=tema.RADIUS)
    put("CTkButton", fg_color=PRIMARY, hover_color=PRIMARY_HOVER, text_color=ON_ACCENT,
        border_color=BORDER, text_color_disabled=DIM, corner_radius=tema.RADIUS_SM)
    put("CTkLabel", text_color=TEXT)
    put("CTkEntry", fg_color=BG, border_color=BORDER, text_color=TEXT,
        placeholder_text_color=DIM, corner_radius=tema.RADIUS_SM)
    put("CTkSwitch", fg_color=BORDER, progress_color=PRIMARY, button_color=TEXT,
        button_hover_color="#FFFFFF", text_color=TEXT, text_color_disabled=DIM)
    put("CTkSlider", fg_color=BORDER, progress_color=PRIMARY, button_color=TEXT,
        button_hover_color="#FFFFFF")
    put("CTkScrollbar", fg_color="transparent", button_color=BORDER,
        button_hover_color=ACCENT)
    put("CTkScrollableFrame", label_fg_color=CARD)
    put("CTkSegmentedButton", fg_color=BG, selected_color=ACCENT,
        selected_hover_color=ACCENT_HOVER, unselected_color=BG,
        unselected_hover_color=CARD_HOVER, text_color=TEXT, text_color_disabled=DIM)
    put("DropdownMenu", fg_color=CARD, hover_color=CARD_HOVER, text_color=TEXT)
    for osname in ("Windows", "macOS", "Linux"):
        if osname in t["CTkFont"]:
            t["CTkFont"][osname]["family"] = FAMILY


apply_theme()


def F(size=tema.BODY, weight="normal"):
    # "bold" com a Inter carregada sai SemiBold (600): so ha os pesos 400 e 600
    return ctk.CTkFont(family=FAMILY, size=size, weight=weight)


def cimg(pil, size):
    return ctk.CTkImage(light_image=pil, dark_image=pil, size=size)


def fit(pil, box):
    """Tamanho que cabe em `box` mantendo a proporcao."""
    w, h = pil.size
    k = min(box[0] / w, box[1] / h)
    return max(1, round(w * k)), max(1, round(h * k))


def accent_button(master, text, command, **kw):
    kw.setdefault("height", 36)
    return ctk.CTkButton(master, text=text, command=command, fg_color=PRIMARY,
                         hover_color=PRIMARY_HOVER, text_color=ON_ACCENT,
                         font=F(13, "bold"), **kw)


def ghost_button(master, text, command, **kw):
    kw.setdefault("height", 32)
    kw.setdefault("text_color", TEXT)
    return ctk.CTkButton(master, text=text, command=command, fg_color="transparent",
                         border_width=1, border_color=BORDER, hover_color=CARD_HOVER,
                         font=F(12), **kw)


def outline_button(master, text, command, color, **kw):
    """Botao com contorno e texto numa cor (ex.: GitHub em verde-limao, Sair em vermelho)."""
    kw.setdefault("height", 34)
    return ctk.CTkButton(master, text=text, command=command, fg_color="transparent",
                         border_width=1, border_color=color, text_color=color,
                         hover_color=CARD_HOVER, font=F(12, "bold"), **kw)


def set_enabled(button, ok):
    """Botao de acento ligado/desligado (desligado: superficie e texto apagado)."""
    button.configure(state="normal" if ok else "disabled",
                     fg_color=PRIMARY if ok else BORDER)


class Choice(ctk.CTkFrame):
    """Escolha entre opcoes, com o texto escuro sobre o acento na selecionada.
    style="segment": botoes colados numa moldura (Barra 1 | Barra 2).
    style="chip": pilulas separadas (filtros Todas, Ataque...).
    Mesma interface do CTkSegmentedButton: get(), set(valor) e command(valor)."""

    def __init__(self, master, values, command=None, style="segment", color=None, **kw):
        chip = style == "chip"
        self.color = color or ACCENT
        super().__init__(master, fg_color="transparent" if chip else BG,
                         corner_radius=tema.RADIUS_SM, border_width=0 if chip else 1,
                         border_color=BORDER, **kw)
        self.command, self.chip, self.value = command, chip, None
        self.buttons = {}
        for v in values:
            b = ctk.CTkButton(self, text=v, height=30, font=F(12),
                              corner_radius=tema.RADIUS_PILL if chip else tema.RADIUS_SM - 2,
                              border_width=1 if chip else 0, border_color=BORDER,
                              width=0 if chip else 96,
                              command=lambda v=v: self._click(v))
            b.pack(side="left", padx=(0, 6) if chip else 2, pady=0 if chip else 2)
            self.buttons[v] = b
        self.set(values[0])

    def _click(self, v):
        self.set(v)
        if self.command:
            self.command(v)

    def set(self, v):
        self.value = v
        for name, b in self.buttons.items():
            on = name == v
            b.configure(fg_color=self.color if on else (CARD_HOVER if self.chip else BG),
                        hover_color=self.color if on else CARD_HOVER,
                        text_color=ON_ACCENT if on else (DIM if self.chip else TEXT),
                        border_color=self.color if on else BORDER,
                        font=F(12, "bold" if on else "normal"))

    def get(self):
        return self.value


def segmented(master, values, command=None, **kw):
    return Choice(master, values, command=command, **kw)


class Tabs(ctk.CTkFrame):
    """Abas em pilula: uma moldura com as abas e a ativa preenchida de roxo."""

    def __init__(self, master, names, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        head = ctk.CTkFrame(self, fg_color=CARD, corner_radius=tema.RADIUS_SM)
        head.pack(anchor="w")
        self.body = ctk.CTkFrame(self, fg_color=CARD, corner_radius=tema.RADIUS,
                                 border_width=1, border_color=BORDER)
        self.body.pack(fill="both", expand=True, pady=(12, 0))
        self.frames, self.heads, self.current = {}, {}, None
        for n in names:
            b = ctk.CTkButton(head, text=n, height=30, fg_color="transparent",
                              width=F(13, "bold").measure(n) + 26,
                              hover_color=CARD_HOVER, text_color=DIM, font=F(13),
                              corner_radius=tema.RADIUS_SM - 3,
                              command=lambda n=n: self.set(n))
            b.pack(side="left", padx=2, pady=4)
            self.heads[n] = b
            self.frames[n] = ctk.CTkFrame(self.body, fg_color="transparent")

    def tab(self, name):
        return self.frames[name]

    def set(self, name):
        if self.current:
            self.frames[self.current].pack_forget()
        self.current = name
        self.frames[name].pack(fill="both", expand=True, padx=18, pady=16)
        for n, b in self.heads.items():
            on = n == name
            b.configure(fg_color=ACCENT if on else "transparent",
                        hover_color=ACCENT if on else CARD_HOVER,
                        text_color=ON_ACCENT if on else DIM,
                        font=F(13, "bold" if on else "normal"))


class Tooltip:
    """Caixinha que aparece ao passar o mouse (ex.: dados de uma magia).

    Uma janela Tk simples, criada uma vez e reaproveitada: so muda o texto e a
    posicao. (Uma CTkToplevel por hover deixava janelas para tras e, com a escala
    do Windows acima de 100%, a posicao saia multiplicada e longe do card.)
    O esconder espera um instante: ao passar de um filho do card para outro o
    Tk manda "saiu" e "entrou" seguidos, e a caixa nao deve piscar."""

    def __init__(self, root):
        self.root = root
        self.win = None
        self.owner = None
        self.pending = None

    def _build(self):
        win = self.win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=ACCENT)
        box = tk.Frame(win, bg=BG, padx=12, pady=8)
        box.pack(padx=1, pady=1)
        self.title = tk.Label(box, bg=BG, fg=ACCENT, anchor="w", justify="left",
                              font=(FAMILY, 11, "bold"))
        self.title.pack(fill="x", pady=(0, 4))
        self.body = tk.Label(box, bg=BG, fg=TEXT, anchor="w", justify="left",
                             font=(FAMILY, 9))
        self.body.pack(fill="x")

    def show(self, widget, title, lines):
        self._cancel()
        if self.win is None or not self.win.winfo_exists():
            self._build()
        self.owner = widget
        self.title.configure(text=title)
        self.body.configure(text="\n".join(lines))
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        x = widget.winfo_rootx() + widget.winfo_width() + 6
        y = widget.winfo_rooty()
        # sem espaco a direita: aparece a esquerda do card
        if x + w > widget.winfo_screenwidth():
            x = widget.winfo_rootx() - w - 6
        y = min(y, widget.winfo_screenheight() - h - 4)
        self.win.geometry("+%d+%d" % (x, y))
        self.win.deiconify()
        self.win.lift()

    def show_again(self):
        """O mouse continua no mesmo card: cancela o esconder pendente."""
        self._cancel()

    def hide_soon(self, widget=None):
        """Esconde daqui a pouco, se o mouse nao entrar de novo no mesmo card."""
        if widget is not None and widget is not self.owner:
            return
        self._cancel()
        self.pending = self.root.after(80, self.hide)

    def _cancel(self):
        if self.pending is not None:
            try:
                self.root.after_cancel(self.pending)
            except Exception:
                pass
            self.pending = None

    def hide(self):
        self._cancel()
        self.owner = None
        if self.win is not None:
            try:
                self.win.withdraw()
            except Exception:
                pass

    def destroy(self):
        self.hide()
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None


def bind_tree(widget, event, func):
    """Liga o evento ao widget e a todos os filhos (para cards clicaveis)."""
    widget.bind(event, func, add="+")
    for child in widget.winfo_children():
        bind_tree(child, event, func)


def hover_card(card, on_click):
    """Card clicavel: no hover a borda acende e o card "sobe" (superficie mais clara)."""
    def enter(_e):
        card.configure(border_color=ACCENT, cursor="hand2")

    def leave(_e):
        card.configure(border_color=BORDER)

    bind_tree(card, "<Enter>", enter)
    bind_tree(card, "<Leave>", leave)
    bind_tree(card, "<Button-1>", lambda _e: on_click())


def load_icon(voc_slug, magia):
    try:
        return Image.open(wiki.icon_path(voc_slug, magia)).convert("RGB")
    except OSError:
        return None


def load_art(voc, box):
    """Personagem da vocacao (pixel art do jogo) ampliado sem borrar para caber em
    `box`, com uma sombra suave embaixo dos pes. None se ainda nao foi baixado."""
    try:
        art = Image.open(wiki.art_path(voc)).convert("RGBA")
    except OSError:
        return None
    # mesma escala para todas as vocacoes (proporcoes iguais as do jogo): o maior
    # personagem (Xama, com a lanca) tem ~117x100 px. Amplia 2x sem borrar e depois reduz suave.
    k = min(box[0] / 118, (box[1] - 10) / 100)
    w, h = max(1, round(art.width * k)), max(1, round(art.height * k))
    big = art.resize((art.width * 2, art.height * 2), Image.NEAREST)
    art = big.resize((w, h), Image.LANCZOS)
    from PIL import ImageDraw, ImageFilter
    out = Image.new("RGBA", (w, h + 10), (0, 0, 0, 0))
    shadow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((w * 0.18, h - 6, w * 0.82, h + 8), fill=(0, 0, 0, 150))
    out.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(4)))
    out.alpha_composite(art, (0, 0))
    return out


def shortcut_feedback(app, label):
    """Cria os atalhos e mostra o resultado em `label`."""
    label.configure(text="Criando...", text_color=DIM)
    label.update()
    made = sistema.create_shortcuts(ICON_PATH)
    if made:
        label.configure(text="✓ Atalhos criados: procure \"Barra de Skills\"", text_color=OK)
    else:
        label.configure(text="Não consegui criar os atalhos", text_color=ERR)


def ask_text(parent, title, text):
    dlg = ctk.CTkInputDialog(title=title, text=text, font=F(13),
                             button_fg_color=PRIMARY, button_hover_color=PRIMARY_HOVER,
                             button_text_color=ON_ACCENT)
    try:
        dlg.attributes("-topmost", True)
    except Exception:
        pass
    value = dlg.get_input()
    return value.strip() if value else ""


class Window(ctk.CTkToplevel):
    """Janela base: tema escuro, sempre por cima do jogo, centralizada."""

    def __init__(self, app, title, size):
        super().__init__(app.root)
        self.app = app
        self.title(title)
        self.configure(fg_color=BG)
        self.attributes("-topmost", True)
        w, h = size
        self.geometry("%dx%d+%d+%d" % (w, h, max(0, (self.winfo_screenwidth() - w) // 2),
                                         max(0, (self.winfo_screenheight() - h) // 3)))
        self.minsize(w, h)
        self.after(250, self.bring_front)
        # o CustomTkinter poe o icone dele ~200 ms depois de abrir; troca pelo nosso
        self.after(300, self.set_icon)

    def set_icon(self):
        try:
            self.iconbitmap(ICON_PATH)
        except Exception:
            pass

    def bring_front(self):
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def run_hidden(self, func, *args):
        """Esconde esta janela enquanto `func` roda (ex.: tela congelada)."""
        self.withdraw()
        self.update()
        try:
            return func(*args)
        finally:
            self.bring_front()


# --------------------------------------------------------------------------
# Assistente
# --------------------------------------------------------------------------
class Wizard(Window):
    def __init__(self, app, start_at=None):
        super().__init__(app, "Barra de Skills", (1020, 700))
        self.vocacoes = wiki.load_vocacoes()
        self.images = {}            # slug da magia -> PIL
        self.page = None
        self.finished = False
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.load_state()
        # artes das vocacoes: baixa ja, para os cards de personagem tambem
        wiki.download_arts_async(self.vocacoes, on_done=lambda n: self.after(0, self._arts_done))
        if start_at == "magias" and self.voc is not None:
            self.show_magias()       # ja tem vocacao: direto nas magias (Voltar troca)
        elif start_at in ("vocacao", "magias"):
            self.show_vocacao()
        else:
            self.show_personagem()

    def _arts_done(self):
        """Artes baixadas: redesenha a tela de personagens, se for a atual."""
        try:
            if (self.winfo_exists() and getattr(self, "page_name", "") == "personagem"
                    and not self.new_name.get()):      # nao apaga o que esta digitando
                self.show_personagem()
        except Exception:
            pass

    def load_state(self):
        """Escolhas atuais do personagem ativo (para editar em vez de recomecar)."""
        cfg = self.app.cfg
        self.voc = wiki.find_vocacao(self.vocacoes, cfg.get("vocacao") or "")
        bars = cfg["bars"]
        self.sel = [list(bars[i].get("magias") or []) if i < len(bars) else []
                    for i in range(config.MAX_BARS)]
        self.orient = [bars[i].get("orientation", "horizontal") if i < len(bars)
                       else "horizontal" for i in range(config.MAX_BARS)]
        self.only_buffs = bool(cfg.get("only_buffs"))
        self.cur_bar = 0

    def close(self):
        if getattr(self, "tip", None) is not None:
            self.tip.destroy()
        self.destroy()
        self.app.wizard_closed(self.finished)

    def set_page(self, frame, name=""):
        if getattr(self, "tip", None) is not None:
            self.tip.destroy()
            self.tip = None
        if self.page is not None:
            self.page.destroy()
        self.page = frame
        self.page_name = name
        frame.pack(fill="both", expand=True, padx=28, pady=22)

    def header(self, parent, title, subtitle, back=None):
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x")
        if back:
            ghost_button(top, "← Voltar", back, width=90).pack(side="left", padx=(0, 14))
        box = ctk.CTkFrame(top, fg_color="transparent")
        box.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(box, text=title, font=F(24, "bold"), text_color=TEXT,
                     anchor="w").pack(fill="x")
        ctk.CTkLabel(box, text=subtitle, font=F(13), text_color=DIM, anchor="w",
                     justify="left", wraplength=840).pack(fill="x")
        return top

    # -- 0) personagem --
    def show_personagem(self):
        page = ctk.CTkFrame(self, fg_color="transparent")
        self.set_page(page, "personagem")
        self.header(page, "Quem vai jogar?",
                    "Personagens salvos: cada um guarda a sua vocação, barras e buffs. "
                    "Clique em Usar para jogar com ele, ou crie um novo com o nome do "
                    "personagem.")
        grid = ctk.CTkScrollableFrame(page, fg_color="transparent")
        grid.pack(fill="both", expand=True, pady=(16, 0))
        cfg = self.app.cfg
        cards = 0
        for name in config.profile_names(cfg):
            data = cfg["profiles"][name] if name != cfg["profile"] else config.snapshot(cfg)
            self._profile_card(grid, name, data).grid(row=cards // 4, column=cards % 4,
                                                      padx=8, pady=8, sticky="n")
            cards += 1

        new = ctk.CTkFrame(grid, width=210, height=280, fg_color=CARD, corner_radius=14,
                           border_width=2, border_color=BORDER)
        new.grid(row=cards // 4, column=cards % 4, padx=8, pady=8, sticky="n")
        new.pack_propagate(False)
        ctk.CTkLabel(new, text="+", font=F(44, "bold"), text_color=DIM).pack(pady=(26, 0))
        ctk.CTkLabel(new, text="Novo personagem", font=F(15, "bold"), text_color=TEXT).pack()
        self.new_name = ctk.CTkEntry(new, placeholder_text="Nome do personagem", font=F(13),
                                     height=32, width=176)
        self.new_name.pack(pady=(14, 6))
        self.new_name.bind("<Return>", lambda e: self.create_profile())
        self.new_err = ctk.CTkLabel(new, text="", font=F(11), text_color=ERR)
        self.new_err.pack()
        accent_button(new, "Criar", self.create_profile, width=176, height=32).pack()

        foot = ctk.CTkFrame(page, fg_color="transparent")
        foot.pack(fill="x", side="bottom", pady=(10, 0))
        ctk.CTkLabel(foot, text="Dados e imagens: Bloodpedia (bloodpedia.vercel.app)",
                     font=F(11), text_color=DIM).pack(side="left")
        if config.is_configured(cfg) and cfg.get("profile"):
            accent_button(foot, "Continuar com %s" % cfg["profile"], self.close,
                          width=220).pack(side="right")

    def _profile_card(self, parent, name, data):
        active = name == self.app.cfg["profile"]
        card = ctk.CTkFrame(parent, width=210, height=290, fg_color=CARD, corner_radius=14,
                            border_width=2, border_color=ACCENT if active else BORDER)
        card.pack_propagate(False)
        voc = wiki.find_vocacao(self.vocacoes, data.get("vocacao") or "")
        art = load_art(voc, (140, 118)) if voc else None
        panel = ctk.CTkFrame(card, width=150, height=128, fg_color=CARD_HOVER,
                             corner_radius=tema.RADIUS_SM)
        panel.pack(pady=(14, 8))
        panel.pack_propagate(False)
        ctk.CTkLabel(panel, text="" if art else "?", font=F(40, "bold"), text_color=DIM,
                     image=cimg(art, art.size) if art else None).pack(expand=True)
        ctk.CTkLabel(card, text=name, font=F(15, "bold"), text_color=TEXT,
                     wraplength=190).pack()
        if active:
            ctk.CTkLabel(card, text=" último usado ", font=F(10, "bold"),
                         text_color=ON_ACCENT, fg_color=HIGHLIGHT, corner_radius=8,
                         height=16).pack(pady=(2, 0))
        n = sum(len(b["regions"]) for b in data.get("bars", []))
        info = ("%s · %d magias" % (voc["nome"], n)) if voc else (
            "%d skills" % n if n else "Ainda não configurado")
        if data.get("only_buffs"):
            info += " · só buffs"
        ctk.CTkLabel(card, text=info, font=F(11), text_color=DIM).pack()
        ctk.CTkButton(card, text="Excluir", command=lambda: self.delete_profile(name),
                      fg_color="transparent", hover_color=CARD_HOVER, text_color=ERR,
                      font=F(11), width=70, height=20).pack(side="bottom", pady=(0, 6))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(side="bottom", pady=(10, 2))
        ready = config.is_configured(data)
        if ready:
            accent_button(row, "Usar", lambda: self.use_profile(name), width=84,
                          height=30).pack(side="left", padx=3)
        ghost_button(row, "Editar" if ready else "Configurar",
                     lambda: self.edit_profile(name), width=84, height=30
                     ).pack(side="left", padx=3)
        return card

    def create_profile(self):
        name = self.new_name.get().strip()
        if not name:
            self.new_err.configure(text="Digite o nome do personagem.")
            return
        if name in self.app.cfg["profiles"]:
            self.new_err.configure(text="Esse nome já existe.")
            return
        self.app.new_profile(name)
        self.load_state()
        self.show_vocacao()

    def delete_profile(self, name):
        if not messagebox.askyesno("Excluir personagem",
                                   "Excluir o personagem \"%s\" com as barras e buffs dele?\n"
                                   "Isso não pode ser desfeito." % name, parent=self):
            return
        self.app.delete_profile(name)
        self.load_state()
        self.show_personagem()

    def use_profile(self, name):
        if name != self.app.cfg["profile"]:
            self.app.switch_profile(name)
        self.finished = True
        self.close()

    def edit_profile(self, name):
        if name != self.app.cfg["profile"]:
            self.app.switch_profile(name)
        self.load_state()
        self.show_vocacao()

    # -- 1) vocacao --
    def show_vocacao(self):
        page = ctk.CTkFrame(self, fg_color="transparent")
        self.set_page(page)
        self.header(page, "%s: escolha a vocação" % self.app.cfg["profile"],
                    "A barra vai mostrar as magias dela por cima do jogo, com recarga e nível "
                    "iguais aos do jogo. O programa só lê a imagem da tela.",
                    back=self.show_personagem)
        if not self.vocacoes:
            ctk.CTkLabel(page, text="Não encontrei dados/vocacoes.json. Baixe o programa de novo.",
                         text_color=ERR, font=F(14)).pack(pady=40)
            return
        grid = ctk.CTkFrame(page, fg_color="transparent")
        grid.pack(expand=True)
        self.voc_pics = {}
        for i, voc in enumerate(self.vocacoes):
            card = ctk.CTkFrame(grid, width=180, height=340, fg_color=CARD, corner_radius=14,
                                border_width=2, border_color=BORDER)
            card.grid(row=0, column=i, padx=6, pady=10)
            card.pack_propagate(False)
            art = load_art(voc, (156, 226))
            panel = ctk.CTkFrame(card, width=162, height=240, fg_color=CARD_HOVER,
                                 corner_radius=tema.RADIUS_SM)
            panel.pack(pady=(9, 10))
            panel.pack_propagate(False)
            pic = ctk.CTkLabel(panel, text="" if art else "…", font=F(28), text_color=DIM,
                               image=cimg(art, art.size) if art else None)
            pic.pack(expand=True)
            ctk.CTkLabel(card, text=voc["nome"], font=F(18, "bold"), text_color=TEXT).pack()
            ctk.CTkLabel(card, text="%d magias" % len(voc["magias"]), font=F(12),
                         text_color=DIM).pack()
            self.voc_pics[voc["slug"]] = pic
            hover_card(card, lambda v=voc: self.pick_vocacao(v))
        wiki.download_arts_async(self.vocacoes,
                                 on_each=lambda v, _p: self.after(0, self._art_ready, v))
        foot = ctk.CTkFrame(page, fg_color="transparent")
        foot.pack(fill="x", side="bottom")
        if config.has_skills(self.app.cfg) and not self.app.cfg.get("vocacao"):
            ghost_button(foot, "Pular: manter minha barra atual", self.skip,
                         width=240).pack(side="right")

    def _art_ready(self, voc):
        pic = self.voc_pics.get(voc["slug"]) if hasattr(self, "voc_pics") else None
        art = load_art(voc, (156, 226))
        if art is not None and pic is not None and pic.winfo_exists():
            pic.configure(image=cimg(art, art.size), text="")

    def skip(self):
        self.app.skip_wizard()
        self.finished = True
        self.close()

    def pick_vocacao(self, voc):
        if self.voc is None or self.voc["slug"] != voc["slug"]:
            self.sel = [[] for _ in range(config.MAX_BARS)]
        self.voc = voc
        self.show_magias()

    # -- 2) magias --
    def show_magias(self):
        voc = self.voc
        page = ctk.CTkFrame(self, fg_color="transparent")
        self.set_page(page)
        self.header(page, "Magias do %s" % voc["nome"],
                    "Escolha a barra no alto e clique nas magias dela. A ordem dos cliques é "
                    "a ordem na barra (o número no canto). Clique de novo para tirar.",
                    back=self.show_vocacao)

        top = ctk.CTkFrame(page, fg_color="transparent")
        top.pack(fill="x", pady=(14, 6))
        self.bar_seg = segmented(top, ["Barra 1", "Barra 2"], command=self.pick_bar)
        self.bar_seg.set("Barra %d" % (self.cur_bar + 1))
        self.bar_seg.pack(side="left")
        ctk.CTkLabel(top, text="Orientação:", font=F(12), text_color=DIM
                     ).pack(side="left", padx=(16, 6))
        self.orient_seg = segmented(top, ["Horizontal", "Vertical"], command=self.set_orient)
        self.orient_seg.pack(side="left")
        ghost_button(top, "Separar: Ataque na barra 1, resto na barra 2", self.auto_split,
                     width=300).pack(side="right")

        bar2 = ctk.CTkFrame(page, fg_color="transparent")
        bar2.pack(fill="x", pady=(0, 8))
        self.search = ctk.CTkEntry(bar2, placeholder_text="Buscar magia pelo nome",
                                   font=F(13), height=32, width=240, fg_color=CARD)
        self.search.pack(side="left", padx=(0, 12))
        self.search.bind("<KeyRelease>", lambda _e: self.layout_cards())
        self.filter = segmented(bar2, ["Todas", "Ataque", "Cura", "Suporte"],
                                command=lambda _v: self.layout_cards(), style="chip")
        self.filter.set("Todas")
        self.filter.pack(side="left")
        self.count_lbl = ctk.CTkLabel(bar2, text="", font=F(13), text_color=DIM)
        self.count_lbl.pack(side="right")
        self.tip = Tooltip(self)

        self.scroll = ctk.CTkScrollableFrame(page, fg_color=CARD, corner_radius=12)
        self.scroll.pack(fill="both", expand=True)
        for c in range(6):
            self.scroll.grid_columnconfigure(c, weight=1)
        self.cards = {}
        for m in voc["magias"]:
            self.cards[m["slug"]] = self._magia_card(m)
        self.layout_cards()

        foot = ctk.CTkFrame(page, fg_color="transparent")
        foot.pack(fill="x", pady=(14, 0))
        self.only_sw = ctk.CTkSwitch(
            foot, text="Só buffs (esconder as barras de skills)", font=F(12),
            progress_color=PRIMARY, command=self.refresh_selection)
        if self.only_buffs:
            self.only_sw.select()
        self.only_sw.pack(side="left")
        self.next_btn = accent_button(foot, "Próximo: achar na tela  →", self.show_localizar,
                                      width=220)
        self.next_btn.pack(side="right")
        self.pick_bar(self.bar_seg.get())

        missing = [m for m in voc["magias"] if not wiki.has_icon(voc["slug"], m)]
        if missing:
            self.count_lbl.configure(text="Baixando ícones da wiki...")
            wiki.download_icons_async(
                voc["slug"], missing,
                on_each=lambda m, _p: self.after(0, self._icon_ready, m),
                on_done=lambda f: self.after(0, self._icons_done, f))

    def _magia_card(self, m):
        card = ctk.CTkFrame(self.scroll, width=138, height=132, fg_color=CARD_HOVER, corner_radius=10,
                            border_width=2, border_color=BORDER)
        card.grid_propagate(False)
        card.pack_propagate(False)
        img = load_icon(self.voc["slug"], m)
        if img is not None:
            self.images[m["slug"]] = img
        icon = ctk.CTkLabel(card, text="", image=cimg(img or NONE_ICON, (44, 44)))
        icon.pack(pady=(12, 4))
        # etiqueta sempre no rodape: nomes de 1 ou 2 linhas nao desalinham os cards
        info = ctk.CTkFrame(card, fg_color="transparent")
        info.pack(side="bottom", pady=(0, 10))
        ctk.CTkLabel(card, text=m["nome"], font=F(12, "bold"), text_color=TEXT,
                     wraplength=124).pack(expand=True)
        ctk.CTkLabel(info, text=" %s " % m["tipo"], font=F(10), corner_radius=6,
                     fg_color=TIPO_COR.get(m["tipo"], BORDER), text_color=TEXT,
                     height=18).pack(side="left", padx=2)
        if m["nivel"]:
            ctk.CTkLabel(info, text="Nv %d" % m["nivel"], font=F(10),
                         text_color=DIM).pack(side="left", padx=2)
        badge = ctk.CTkLabel(card, text="", width=34, height=22, corner_radius=11,
                             fg_color=ACCENT, text_color=ON_ACCENT, font=F(11, "bold"))
        card.icon, card.badge = icon, badge
        bind_tree(card, "<Button-1>", lambda _e, s=m["slug"]: self.toggle(s))
        bind_tree(card, "<Enter>", lambda _e, c=card, m=m: self._card_enter(c, m))
        bind_tree(card, "<Leave>", lambda _e, c=card: self.tip.hide_soon(c))
        return card

    def _card_enter(self, card, m):
        card.configure(cursor="hand2")
        if self.tip.owner is card:      # andou entre partes do mesmo card
            self.tip.show_again()
            return
        lines = ["%s  ·  nível mínimo %d" % (m["tipo"], m["nivel"]) if m.get("nivel")
                 else m["tipo"]]
        if m.get("mana"):
            lines.append("Mana: %d" % m["mana"])
        lines.append("Recarga: veja no jogo (a wiki não informa)")
        self.tip.show(card, m["nome"], lines)

    def _icon_ready(self, m):
        img = load_icon(self.voc["slug"], m)
        card = self.cards.get(m["slug"]) if hasattr(self, "cards") else None
        if img is not None and card is not None and card.winfo_exists():
            self.images[m["slug"]] = img
            card.icon.configure(image=cimg(img, (44, 44)))

    def _icons_done(self, fails):
        if fails and self.count_lbl.winfo_exists():
            self.count_lbl.configure(
                text="%d ícones não baixaram (sem internet?). Dá para continuar." % fails,
                text_color=WARN)

    def layout_cards(self):
        tipo = self.filter.get()
        busca = wiki.normalize(self.search.get()) if hasattr(self, "search") else ""
        for card in self.cards.values():
            card.grid_forget()
        i = 0
        for m in self.voc["magias"]:
            if tipo != "Todas" and m["tipo"] != tipo:
                continue
            if busca and busca not in wiki.normalize(m["nome"]):
                continue
            self.cards[m["slug"]].grid(row=i // 6, column=i % 6, padx=6, pady=6)
            i += 1

    def pick_bar(self, value):
        self.cur_bar = 1 if value == "Barra 2" else 0
        self.orient_seg.set("Vertical" if self.orient[self.cur_bar] == "vertical"
                            else "Horizontal")
        self.refresh_selection()

    def set_orient(self, value):
        self.orient[self.cur_bar] = "vertical" if value == "Vertical" else "horizontal"

    def toggle(self, slug):
        cur, other = self.sel[self.cur_bar], self.sel[1 - self.cur_bar]
        if slug in cur:
            cur.remove(slug)
        else:
            if slug in other:
                other.remove(slug)      # passa para a barra atual
            cur.append(slug)
        self.refresh_selection()

    def auto_split(self):
        by = {m["slug"]: m for m in self.voc["magias"]}
        allsel = [s for s in self.sel[0] + self.sel[1] if s in by]
        self.sel[0] = [s for s in allsel if by[s]["tipo"] == "Ataque"]
        self.sel[1] = [s for s in allsel if by[s]["tipo"] != "Ataque"]
        self.refresh_selection()

    def refresh_selection(self):
        if not hasattr(self, "cards"):
            return
        self.sel = [[s for s in bar if s in self.cards] for bar in self.sel]
        for slug, card in self.cards.items():
            where = next((i for i, bar in enumerate(self.sel) if slug in bar), None)
            if where is None:
                card.configure(border_color=BORDER, fg_color=CARD_HOVER)
                card.badge.place_forget()
                continue
            color = BAR_COLORS[where]
            card.configure(border_color=color,
                           fg_color="#2E2442" if where == self.cur_bar else CARD_HOVER)
            card.badge.configure(fg_color=color, text_color=ON_BAR[where],
                                 text="%d·%d" % (where + 1, self.sel[where].index(slug) + 1))
            card.badge.place(x=6, y=6)
        n1, n2 = len(self.sel[0]), len(self.sel[1])
        self.only_buffs = bool(self.only_sw.get()) if hasattr(self, "only_sw") else \
            self.only_buffs
        if hasattr(self, "next_btn"):
            set_enabled(self.next_btn, (n1 + n2) > 0 or self.only_buffs)
            self.next_btn.configure(text="Próximo: achar na tela  →" if n1 + n2
                                    else "Concluir  ✓")
        self.count_lbl.configure(text="Barra 1: %d   ·   Barra 2: %d" % (n1, n2),
                                 text_color=DIM)

    # -- 3) localizar e confirmar --
    def chosen(self):
        """[(indice_da_barra, magia)] na ordem: barra 1, depois barra 2."""
        by = {m["slug"]: m for m in self.voc["magias"]}
        return [(i, by[s]) for i, bar in enumerate(self.sel) for s in bar if s in by]

    def show_localizar(self):
        if not self.chosen():          # so buffs, sem magias: nada para achar
            self.results = []
            self.finish()
            return
        page = ctk.CTkFrame(self, fg_color="transparent")
        self.set_page(page)
        self.header(page, "Achar as magias na tela",
                    "Deixe o jogo aberto, com a barra lateral de skills visível. O programa "
                    "procura sozinho onde cada magia está.", back=self.show_magias)
        self.loc_body = ctk.CTkFrame(page, fg_color="transparent")
        self.loc_body.pack(fill="both", expand=True, pady=(16, 0))
        self.loc_foot = ctk.CTkFrame(page, fg_color="transparent")
        self.loc_foot.pack(fill="x", pady=(14, 0))
        self.results = None
        if self.app.cfg.get("sidebar_area"):
            self.after(200, self.run_locate)
        else:
            self.ask_sidebar()

    def clear_loc(self):
        for w in self.loc_body.winfo_children() + self.loc_foot.winfo_children():
            w.destroy()

    def ask_sidebar(self):
        self.clear_loc()
        box = ctk.CTkFrame(self.loc_body, fg_color=CARD, corner_radius=12)
        box.pack(expand=True, ipadx=30, ipady=24)
        ctk.CTkLabel(box, text="Marque a barra lateral de skills do jogo", font=F(18, "bold"),
                     text_color=TEXT).pack(pady=(10, 6))
        ctk.CTkLabel(box, justify="left", font=F(13), text_color=DIM, text=(
            "1. Deixe o jogo visível, com a barra de skills da esquerda aparecendo.\n"
            "2. Clique no botão abaixo: a tela congela.\n"
            "3. Arraste um retângulo cobrindo a coluna inteira de skills (de cima a baixo).\n"
            "4. Aperte Enter.\n\nIsso é feito uma vez só.")).pack(padx=20)
        accent_button(box, "Marcar a barra lateral", self.mark_sidebar,
                      width=240).pack(pady=(18, 6))

    def mark_sidebar(self):
        rect, _crop = self.run_hidden(
            self.app.pick_rect,
            "BARRA LATERAL DE SKILLS\nArraste um retangulo cobrindo a COLUNA INTEIRA de "
            "skills do jogo (de cima a baixo).\nEnter: confirmar.   Esc: cancelar.")
        if rect:
            self.app.cfg["sidebar_area"] = rect
            self.app.save()
            self.run_locate()

    def run_locate(self):
        self.clear_loc()
        ctk.CTkLabel(self.loc_body, text="Procurando as magias na tela...", font=F(16),
                     text_color=DIM).pack(expand=True)
        self.update()
        chosen = self.chosen()
        icons = [self.images.get(m["slug"]) or load_icon(self.voc["slug"], m)
                 for _b, m in chosen]
        area = self.app.cfg["sidebar_area"]
        shot = self.run_hidden(self.app.grab, area)
        ax, ay = area[0], area[1]
        found = [None] * len(chosen)
        have = [i for i, ic in enumerate(icons) if ic is not None]
        self.scale = 1.0
        if have:
            self.scale, res = localizar.locate(shot, [icons[i] for i in have])
            for i, r in zip(have, res):
                found[i] = r
        self.results = []
        for (bar, m), icon, r in zip(chosen, icons, found):
            item = {"bar": bar, "magia": m, "icon": icon, "shot": None, "region": None,
                    "status": "nao_achou", "removed": False}
            if r is not None and r["status"] != "nao_achou":
                x, y, w, h = r["box"]
                item["region"] = [ax + x, ay + y, w, h]
                item["shot"] = shot.crop((x, y, x + w, y + h))
                item["status"] = r["status"]
            self.results.append(item)
        self.show_confirm()

    def show_confirm(self):
        self.clear_loc()
        n_ok = sum(1 for it in self.results if it["status"] == "ok")
        ctk.CTkLabel(self.loc_body, anchor="w", font=F(13), text_color=DIM, text=(
            "Encontrei %d de %d. Confira se o ícone da wiki (esquerda) é o mesmo da tela "
            "(direita). Se algum estiver errado ou faltando, use \"Marcar\"."
            % (n_ok, len(self.results)))).pack(fill="x", pady=(0, 8))
        rows = ctk.CTkScrollableFrame(self.loc_body, fg_color=CARD, corner_radius=12)
        rows.pack(fill="both", expand=True)
        for i, it in enumerate(self.results):
            self._confirm_row(rows, i, it)

        ghost_button(self.loc_foot, "Marcar a barra lateral de novo", self.ask_sidebar,
                     width=230).pack(side="left")
        ghost_button(self.loc_foot, "Procurar de novo", self.run_locate,
                     width=150).pack(side="left", padx=8)
        ready = all(it["removed"] or it["status"] in ("ok", "manual", "aceito")
                    for it in self.results) and (
            any(not it["removed"] for it in self.results) or self.only_buffs)
        btn = accent_button(self.loc_foot, "Concluir  ✓", self.finish, width=160)
        btn.pack(side="right")
        if not ready:
            set_enabled(btn, False)
            ctk.CTkLabel(self.loc_foot, text="Resolva os itens em amarelo/vermelho",
                         font=F(12), text_color=WARN).pack(side="right", padx=12)

    def _confirm_row(self, parent, i, it):
        row = ctk.CTkFrame(parent, fg_color=CARD_HOVER, corner_radius=10)
        row.pack(fill="x", padx=6, pady=4)
        dim = it["removed"]
        ctk.CTkLabel(row, text="B%d" % (it["bar"] + 1), width=34, height=22, corner_radius=8,
                     fg_color=BAR_COLORS[it["bar"]], text_color=ON_BAR[it["bar"]],
                     font=F(11, "bold")).pack(side="left", padx=(10, 6))
        ctk.CTkLabel(row, text="", image=cimg(it["icon"] or NONE_ICON, (40, 40))
                     ).pack(side="left", padx=4, pady=6)
        ctk.CTkLabel(row, text="→", font=F(16), text_color=DIM).pack(side="left", padx=4)
        ctk.CTkLabel(row, text="", image=cimg(it["shot"] or NONE_ICON, (40, 40))
                     ).pack(side="left", padx=4)
        ctk.CTkLabel(row, text=it["magia"]["nome"], font=F(14, "bold"),
                     text_color=DIM if dim else TEXT, width=190, anchor="w"
                     ).pack(side="left", padx=12)
        status = {
            "ok": ("✓ Encontrada", OK), "manual": ("✓ Marcada por você", OK),
            "aceito": ("✓ Confirmada", OK), "duvida": ("⚠ Confira: é a mesma?", WARN),
            "nao_achou": ("✗ Não encontrada", ERR)}[it["status"]]
        if dim:
            status = ("Fora da barra", DIM)
        ctk.CTkLabel(row, text=status[0], font=F(12, "bold"), text_color=status[1],
                     width=170, anchor="w").pack(side="left")
        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.pack(side="right", padx=8)
        if dim:
            ghost_button(btns, "Pôr de volta", lambda: self._set(i, removed=False),
                         width=110).pack(side="right", padx=3)
            return
        ghost_button(btns, "Tirar da barra", lambda: self._set(i, removed=True),
                     width=110).pack(side="right", padx=3)
        ghost_button(btns, "Marcar", lambda: self.mark_manual(i),
                     width=80).pack(side="right", padx=3)
        if it["status"] == "duvida":
            accent_button(btns, "É a mesma", lambda: self._set(i, status="aceito"),
                          width=100, height=32).pack(side="right", padx=3)

    def _set(self, i, **kw):
        self.results[i].update(kw)
        self.show_confirm()

    def mark_manual(self, i):
        it = self.results[i]
        size = round(44 * self.scale)
        rect, crop = self.run_hidden(
            self.app.pick_rect,
            "MARCAR: %s\nClique no CENTRO do icone dessa magia na barra lateral\n"
            "(ou arraste um retangulo sobre ele).   Enter: confirmar.   Esc: cancelar."
            % it["magia"]["nome"].upper(), (size, size))
        if rect:
            it.update(region=rect, shot=crop, status="manual")
        self.show_confirm()

    def finish(self):
        bars = []
        for b in range(config.MAX_BARS):
            items = [it for it in self.results if it["bar"] == b and not it["removed"]]
            bars.append({"magias": [it["magia"]["slug"] for it in items],
                         "regions": [it["region"] for it in items],
                         "orientation": self.orient[b]})
        self.app.finish_wizard(self.voc["slug"], bars, self.only_buffs)
        self.finished = True
        self.show_done()

    def show_done(self):
        page = ctk.CTkFrame(self, fg_color="transparent")
        self.set_page(page)
        box = ctk.CTkFrame(page, fg_color=CARD, corner_radius=14)
        box.pack(expand=True, ipadx=40, ipady=26)
        ctk.CTkLabel(box, text="Pronto!", font=F(28, "bold"), text_color=TEXT).pack(pady=(8, 4))
        tips = ("• Os buffs aparecem numa janelinha, que você pode arrastar.\n"
                if self.only_buffs else
                "• As barras já estão na tela. Arraste cada uma com o botão esquerdo.\n"
                "• Roda do mouse sobre a barra: zoom.   %s: configurações.\n"
                % overlay.hotkey_text(self.app.cfg.get("hotkey_open")))
        tips += ("• Buffs (Ira, Vampirismo...): aperte Ctrl+Alt+F12 (ou + Adicionar\n"
                 "  buff nas configurações) e escolha o buff na lista da sua vocação.")
        ctk.CTkLabel(box, justify="left", font=F(14), text_color=DIM, text=tips
                     ).pack(padx=24, pady=8)
        sc = ctk.CTkFrame(box, fg_color="transparent")
        sc.pack(pady=(6, 0))
        lbl = ctk.CTkLabel(box, text="", font=F(11), text_color=DIM)
        ghost_button(sc, "Criar atalho na Área de Trabalho e no Menu Iniciar",
                     lambda: shortcut_feedback(self.app, lbl), width=340).pack()
        lbl.pack()
        accent_button(box, "Fechar", self.close, width=160).pack(pady=(14, 4))


# --------------------------------------------------------------------------
# Editor de buff
# --------------------------------------------------------------------------
def fmt_duration(seconds):
    s = int(round(seconds or 0))
    if s >= 3600:
        return "%dh %dm" % (s // 3600, s % 3600 // 60)
    if s >= 60:
        return "%dm %ds" % (s // 60, s % 60) if s % 60 else "%dm" % (s // 60)
    return "%ds" % s


class BuffPicker(Window):
    """Modal: escolher o buff na lista da vocacao. run() devolve o efeito,
    "tela" (cadastrar clicando no icone na tela) ou None."""

    def __init__(self, app, efeitos_voc, voc_nome, skill_names, done):
        super().__init__(app, "Adicionar buff", (640, 600))
        self.result = None
        frm = ctk.CTkFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=22, pady=18)
        ctk.CTkLabel(frm, text="Qual buff?", font=F(20, "bold"), text_color=TEXT,
                     anchor="w").pack(fill="x")
        ctk.CTkLabel(frm, text="Buffs do %s, com a duração do jogo. Clique no que quer "
                               "acompanhar." % voc_nome, font=F(12), text_color=DIM,
                     anchor="w").pack(fill="x", pady=(2, 10))
        grid = ctk.CTkScrollableFrame(frm, fg_color=CARD, corner_radius=10)
        grid.pack(fill="both", expand=True)
        cols = 2
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1, uniform="c")
        for n, ef in enumerate(efeitos_voc):
            ic = efeitos.icon(ef)
            img = efeitos.on_bg(ic, CARD_HOVER) if ic is not None else None
            sub = fmt_duration(ef["duracao"])
            if ef.get("skill") in skill_names:
                sub += "  ·  " + skill_names[ef["skill"]]
            have = efeitos.key(ef) in done
            card = ctk.CTkButton(
                grid, text="%s\n%s%s" % (ef["nome"], sub, "\n(já cadastrado)" if have else ""),
                image=cimg(img, (36, 36)) if img else None, compound="left", anchor="w",
                height=64, font=F(12), fg_color=CARD_HOVER, hover_color=BORDER,
                text_color=DIM if have else TEXT, border_width=1, border_color=BORDER,
                command=lambda ef=ef: self.pick(ef))
            try:
                card._text_label.configure(justify="left")   # texto de varias linhas
            except (AttributeError, tk.TclError):
                pass
            card.grid(row=n // cols, column=n % cols, sticky="ew", padx=4, pady=4)
        foot = ctk.CTkFrame(frm, fg_color="transparent")
        foot.pack(fill="x", pady=(12, 0))
        ghost_button(foot, "Não está na lista: clicar no ícone na tela",
                     lambda: self.pick("tela"), width=300).pack(side="left")
        ghost_button(foot, "Cancelar", self.destroy, width=100).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())

    def pick(self, value):
        self.result = value
        self.destroy()

    def run(self):
        self.after(300, self.grab_set)
        self.wait_window()
        return self.result


class BuffEditor(Window):
    """Modal. run() devolve {name, duration, learn, desc, skill, restart_on_cast},
    "retry" (recortar o icone de novo) ou None.

    Nao pede nome: o buff leva o nome da skill escolhida. A duracao e opcional:
    vazia, o programa mede sozinho quando o buff acabar (learn=True)."""

    def __init__(self, app, icon, buff=None, retry=None):
        super().__init__(app, "Buff", (600, 500))
        self.result = None
        self.buff = buff or {}
        retry = (buff is None) if retry is None else retry
        self.slots = app.skill_slots()      # [(nome, imagem PIL, magia_ou_None)]
        frm = ctk.CTkFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=22, pady=18)

        top = ctk.CTkFrame(frm, fg_color="transparent")
        top.pack(fill="x")
        scale = max(3, 64 // max(1, max(icon.size)))
        ctk.CTkLabel(top, text="", image=cimg(icon, (icon.width * scale, icon.height * scale))
                     ).pack(side="left", padx=(0, 16))
        head = ctk.CTkFrame(top, fg_color="transparent")
        head.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(head, text="De qual skill é esse buff?", font=F(16, "bold"),
                     text_color=TEXT, anchor="w").pack(fill="x")
        ctk.CTkLabel(head, text="O buff aparece junto dela e leva o nome dela.",
                     font=F(12), text_color=DIM, anchor="w").pack(fill="x")
        if retry:
            ghost_button(head, "Recortar o ícone de novo", self.retry, width=190,
                         height=28).pack(anchor="w", pady=(6, 0))

        cur = self.buff.get("skill")
        self.skill = ctk.IntVar(value=cur if isinstance(cur, int)
                                and 0 <= cur < len(self.slots) else -1)
        grid = ctk.CTkScrollableFrame(frm, fg_color=CARD, corner_radius=10, height=150,
                                      orientation="horizontal")
        grid.pack(fill="x", pady=(14, 0))
        self.skill_btns = []
        none = ctk.CTkButton(grid, text="Nenhuma\n(janelinha)", width=90, height=86,
                             font=F(11), command=lambda: self.pick_skill(-1))
        none.pack(side="left", padx=4, pady=6)
        self.skill_btns.append((-1, none))
        for i, (label, img, _m) in enumerate(self.slots):
            b = ctk.CTkButton(grid, text=label, image=cimg(img, (40, 40)), compound="top",
                              width=104, height=86, font=F(10),
                              command=lambda i=i: self.pick_skill(i))
            b.pack(side="left", padx=4, pady=6)
            self.skill_btns.append((i, b))

        self.restart = ctk.CTkSwitch(
            frm, text="Reiniciar o tempo quando eu usar a skill de novo",
            font=F(12), progress_color=PRIMARY)
        self.restart.pack(anchor="w", pady=(14, 0))
        if self.buff.get("restart_on_cast", True):
            self.restart.select()

        row = ctk.CTkFrame(frm, fg_color="transparent")
        row.pack(fill="x", pady=(14, 0))
        ctk.CTkLabel(row, text="Duração (segundos):", font=F(12), text_color=TEXT
                     ).pack(side="left")
        self.dur = ctk.CTkEntry(row, font=F(13), height=30, width=150,
                                placeholder_text="aprender sozinho")
        self.dur.pack(side="left", padx=8)
        learning = buff is None or buff.get("learn", False)
        if buff and not learning:
            self.dur.insert(0, "%g" % buff.get("duration", 0))
        if learning and self.buff.get("duration"):
            hint = "Medido até agora: %g s. Deixe vazio para continuar medindo." \
                %  self.buff["duration"]
        else:
            hint = ("Deixe vazio: o programa mede sozinho na primeira vez que o buff "
                    "acabar no jogo.")
        ctk.CTkLabel(frm, text=hint, font=F(11), text_color=DIM, anchor="w", justify="left",
                     wraplength=540).pack(fill="x", pady=(4, 0))

        self.err = ctk.CTkLabel(frm, text="", text_color=ERR, font=F(12))
        self.err.pack(anchor="w", pady=(6, 0))
        foot = ctk.CTkFrame(frm, fg_color="transparent")
        foot.pack(fill="x", side="bottom")
        accent_button(foot, "Salvar", self.save, width=120).pack(side="right")
        ghost_button(foot, "Cancelar", self.destroy, width=100).pack(side="right", padx=8)

        self.pick_skill(self.skill.get())
        self.bind("<Return>", lambda e: self.save())
        self.bind("<Escape>", lambda e: self.destroy())

    def retry(self):
        self.result = "retry"
        self.destroy()

    def pick_skill(self, idx):
        self.skill.set(idx)
        for i, b in self.skill_btns:
            b.configure(fg_color=ACCENT if i == idx else CARD_HOVER,
                        hover_color=ACCENT_HOVER if i == idx else BORDER,
                        text_color=ON_ACCENT if i == idx else TEXT)

    def save(self):
        text = self.dur.get().replace(",", ".").strip()
        learn = not text
        duration = float(self.buff.get("duration", 0) or 0) if learn else None
        if not learn:
            try:
                duration = float(text)
                if duration < 0:
                    raise ValueError
            except ValueError:
                self.err.configure(text="Duração em segundos (ex.: 90), ou deixe vazio para "
                                        "o programa medir sozinho.")
                return
        idx = self.skill.get()
        if 0 <= idx < len(self.slots):
            m = self.slots[idx][2]
            name = m["nome"] if m else self.slots[idx][0]
        else:
            name = self.buff.get("name") or "Buff"
        self.result = {"name": name, "duration": duration, "learn": learn,
                       "desc": self.buff.get("desc", ""),
                       "skill": idx if idx >= 0 else None,
                       "restart_on_cast": bool(self.restart.get())}
        self.destroy()

    def run(self):
        self.after(300, self.grab_set)
        self.wait_window()
        return self.result


# --------------------------------------------------------------------------
# Configuracoes
# --------------------------------------------------------------------------
class Settings(Window):
    TABS = ("Personagem", "Barras", "Buffs", "Jogo", "Sobre")

    def __init__(self, app, tab="Personagem"):
        super().__init__(app, "Barra de Skills - Configurações", (640, 680))
        self.tabs = Tabs(self, self.TABS)
        self.tabs.pack(fill="both", expand=True, padx=16, pady=(12, 0))
        self.build_personagem(self.tabs.tab("Personagem"))
        self.build_barras(self.tabs.tab("Barras"))
        self.build_buffs(self.tabs.tab("Buffs"))
        self.build_jogo(self.tabs.tab("Jogo"))
        self.build_sobre(self.tabs.tab("Sobre"))
        self.tabs.set(tab)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=12)
        outline_button(foot, "Sair do programa", app.quit, ERR, width=140
                       ).pack(side="left")
        accent_button(foot, "Fechar", self.destroy, width=110).pack(side="right")

    def reopen(self, tab):
        """Recria a janela (ex.: depois de trocar de personagem)."""
        app = self.app
        self.destroy()
        app.settings = Settings(app, tab)

    # -- Personagem --
    def build_personagem(self, tab):
        cfg = self.app.cfg
        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(fill="x", pady=(4, 10))
        box = ctk.CTkFrame(row, fg_color="transparent")
        box.pack(side="left")
        ctk.CTkLabel(box, text="Jogando com", font=F(12), text_color=DIM, anchor="w"
                     ).pack(fill="x")
        ctk.CTkLabel(box, text=cfg.get("profile") or "—", font=F(20, "bold"),
                     text_color=TEXT, anchor="w").pack(fill="x")
        n = len(cfg["profiles"])
        accent_button(row, "Trocar personagem (%d salvo%s)" % (n, "" if n == 1 else "s"),
                      self.app.open_wizard, width=240).pack(side="right")

        btns = ctk.CTkFrame(tab, fg_color="transparent")
        btns.pack(fill="x")
        ghost_button(btns, "+ Novo personagem", self.new_profile
                     ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ghost_button(btns, "Renomear", self.rename).pack(side="left", fill="x", expand=True,
                                                          padx=4)
        ghost_button(btns, "Apagar", self.delete).pack(side="left", fill="x", expand=True,
                                                        padx=(4, 0))

        voc = wiki.find_vocacao(wiki.load_vocacoes(), cfg.get("vocacao") or "")
        card = ctk.CTkFrame(tab, fg_color=CARD_HOVER, corner_radius=10)
        card.pack(fill="x", pady=14)
        art = load_art(voc, (80, 90)) if voc else None
        if art:
            ctk.CTkLabel(card, text="", image=cimg(art, art.size)
                         ).pack(side="left", padx=12, pady=10)
        bars = [b for b in cfg["bars"] if b["regions"]]
        info = ctk.CTkFrame(card, fg_color="transparent")
        info.pack(side="left", padx=12, pady=12)
        ctk.CTkLabel(info, text="%s  ·  %s" % (cfg.get("profile") or "—",
                                              voc["nome"] if voc else "sem vocação"),
                     font=F(15, "bold"), text_color=TEXT, anchor="w").pack(fill="x")
        txt = ("   ".join("Barra %d: %d magias" % (i + 1, len(b["regions"]))
                          for i, b in enumerate(bars)) or "Nenhuma barra")
        if cfg.get("only_buffs"):
            txt += "   (só buffs)"
        ctk.CTkLabel(info, text=txt, font=F(12), text_color=DIM, anchor="w").pack(fill="x")
        ghost_button(card, "Editar magias" if voc else "Escolher vocação",
                     lambda: self.app.open_wizard(start_at="magias"),
                     width=190).pack(side="right", padx=10)

        sw = ctk.CTkSwitch(tab, text="Só buffs: esconder as barras de skills e mostrar só os "
                           "buffs numa janelinha", font=F(12), progress_color=PRIMARY,
                           command=lambda: self.app.set_only_buffs(bool(sw.get())))
        if cfg.get("only_buffs"):
            sw.select()
        sw.pack(anchor="w", pady=(4, 0))
        lsw = ctk.CTkSwitch(tab, text="Buffs separados: os buffs ficam numa caixa própria, que "
                            "você arrasta para onde quiser (as barras continuam)", font=F(12),
                            progress_color=PRIMARY,
                            command=lambda: self.app.set_buffs_loose(bool(lsw.get())))
        if cfg.get("buffs_loose"):
            lsw.select()
        lsw.pack(anchor="w", pady=(4, 0))
        vsw = ctk.CTkSwitch(tab, text="Buffs na vertical: a janelinha de buffs mostra os "
                            "ícones um embaixo do outro, só com a borda", font=F(12), progress_color=PRIMARY,
                            command=lambda: self.app.set_buff_vertical(bool(vsw.get())))
        if cfg.get("buff_vertical"):
            vsw.select()
        vsw.pack(anchor="w", pady=(4, 0))

    def new_profile(self):
        name = ask_text(self, "Novo personagem", "Nome do personagem:")
        if not name:
            return
        if name in self.app.cfg["profiles"]:
            messagebox.showinfo("Personagem", "Esse nome já existe.", parent=self)
            return
        self.app.new_profile(name)
        self.app.open_wizard(start_at="vocacao")

    def rename(self):
        old = self.app.cfg["profile"]
        new = ask_text(self, "Renomear", "Novo nome para \"%s\":" % old)
        if new and not self.app.rename_profile(old, new):
            messagebox.showinfo("Personagem", "Nome inválido ou já usado.", parent=self)
        self.reopen("Personagem")

    def delete(self):
        name = self.app.cfg["profile"]
        if not messagebox.askyesno("Apagar personagem",
                                   "Apagar o personagem \"%s\" com as barras e buffs dele?"
                                   % name, parent=self):
            return
        self.app.delete_profile(name)
        if self.app.needs_wizard():
            self.app.open_wizard()
        else:
            self.reopen("Personagem")

    # -- Barras --
    def build_barras(self, tab):
        cfg = self.app.cfg
        for i, bar in enumerate(cfg["bars"]):
            if not bar["regions"]:
                continue
            row = ctk.CTkFrame(tab, fg_color="transparent")
            row.pack(fill="x", pady=4)
            ctk.CTkLabel(row, text="Barra %d (%d magias)" % (i + 1, len(bar["regions"])),
                         font=F(13), text_color=TEXT).pack(side="left")
            seg = segmented(row, ["Horizontal", "Vertical"], color=BAR_COLORS[i],
                            command=lambda v, i=i: self.app.set_orientation(i, v.lower()))
            seg.set("Vertical" if bar.get("orientation") == "vertical" else "Horizontal")
            seg.pack(side="right")

        self._slider(tab, "Opacidade", "opacity", 0.2, 1.0, 0.05,
                     lambda v: "%d%%" % round(v * 100), on_change=self.app.set_opacity)
        self._slider(tab, "Zoom", "zoom", 0.5, 4.0, 0.1, lambda v: "%.1fx" % v)
        self._slider(tab, "Espaço entre ícones", "gap", 0, 20, 1, lambda v: "%d px" % v)
        self._slider(tab, "Atualizações por segundo", "fps", 5, 60, 1, lambda v: "%d" % v)

        self.ct_switch = ctk.CTkSwitch(
            tab, text="Click-through: cliques atravessam as barras  (Ctrl+Alt+F10)",
            font=F(12), progress_color=PRIMARY,
            command=lambda: self.app.set_click_through(bool(self.ct_switch.get())))
        self.sync_click_through()
        self.ct_switch.pack(anchor="w", pady=(12, 6))
        cap = ctk.CTkSwitch(
            tab, text="Mostrar as barras e buffs em prints e gravações (Lightshot, OBS...)",
            font=F(12), progress_color=PRIMARY,
            command=lambda: self.app.set_show_in_captures(bool(cap.get())))
        if not self.app.cfg.get("exclude_from_capture", True):
            cap.select()
        cap.pack(anchor="w", pady=(6, 0))
        ctk.CTkLabel(tab, justify="left", anchor="w", font=F(11), text_color=DIM,
                     wraplength=560, text=(
                         "Com isso ligado, não deixe nenhuma barra EM CIMA da barra lateral de "
                         "skills ou da área de buffs do jogo: o programa passaria a copiar a "
                         "própria barra em vez do jogo.")).pack(fill="x", padx=(4, 0))
        ghost_button(tab, "Recalibrar a barra 1 manualmente (marcar cada ícone na tela)",
                     self.app.recalibrate).pack(fill="x", pady=(10, 0))

    def sync_click_through(self):
        if self.app.cfg.get("click_through"):
            self.ct_switch.select()
        else:
            self.ct_switch.deselect()

    def _slider(self, parent, label, key, lo, hi, step, fmt, on_change=None):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(row, text=label, font=F(13), text_color=TEXT).pack(side="left")
        val = ctk.CTkLabel(row, text=fmt(self.app.cfg[key]), font=F(13, "bold"),
                           text_color=TEXT, width=70, anchor="e")
        val.pack(side="right")
        steps = int(round((hi - lo) / step))
        s = ctk.CTkSlider(parent, from_=lo, to=hi, number_of_steps=steps,
                          button_color=TEXT, button_hover_color="#FFFFFF",
                          progress_color=ACCENT)
        s.set(self.app.cfg[key])

        def changed(v):
            v = round(v / step) * step
            v = float(v) if isinstance(step, float) else int(round(v))
            if on_change:
                on_change(v)
            else:
                self.app.cfg[key] = v
            val.configure(text=fmt(self.app.cfg[key]))

        s.configure(command=changed)
        s.bind("<ButtonRelease-1>", lambda e: self.app.save())
        s.pack(fill="x")

    # -- Buffs --
    def build_buffs(self, tab):
        ctk.CTkLabel(tab, justify="left", anchor="w", font=F(12), text_color=DIM,
                     wraplength=560, text=(
                         "Clique em + Adicionar buff e escolha na lista da sua vocação: o "
                         "ícone e a duração vêm do jogo. Ele aparece junto da skill enquanto "
                         "estiver ativo; passe o mouse para ver quanto falta.")).pack(fill="x")
        self.buff_rows = ctk.CTkScrollableFrame(tab, fg_color="transparent", height=150)
        self.buff_rows.pack(fill="both", expand=True, pady=8)
        accent_button(tab, "+ Adicionar buff", self.app.add_buff).pack(fill="x")
        self._slider(tab, "Tamanho dos ícones de buff", "buff_zoom", 1.0, 4.0, 0.1,
                     lambda v: "%.1fx" % v)
        tsw = ctk.CTkSwitch(tab, text="Mostrar o tempo restante no ícone (a partir de 1.4x)",
                            font=F(12), progress_color=PRIMARY,
                            command=lambda: self._set("buff_timer", bool(tsw.get())))
        if self.app.cfg.get("buff_timer", True):
            tsw.select()
        tsw.pack(anchor="w", pady=(8, 0))
        self._slider(tab, "Piscar quando faltar", "warn_seconds", 0, 30, 1,
                     lambda v: "%d s" % v if v else "nunca")
        snd = ctk.CTkFrame(tab, fg_color="transparent")
        snd.pack(fill="x", pady=(8, 0))
        sw = ctk.CTkSwitch(snd, text="Apito quando o buff começar a piscar", font=F(12),
                           progress_color=PRIMARY,
                           command=lambda: self._set("warn_sound", bool(sw.get())))
        if self.app.cfg.get("warn_sound"):
            sw.select()
        sw.pack(side="left")
        ghost_button(snd, "Testar apito", self.app.beep, width=110).pack(side="right")
        area = ctk.CTkFrame(tab, fg_color="transparent")
        area.pack(fill="x", pady=(10, 0))
        self.area_lbl = ctk.CTkLabel(area, text="", font=F(12), text_color=DIM, anchor="w",
                                     justify="left", wraplength=360)
        self.area_lbl.pack(side="left")
        ghost_button(area, "Redefinir área dos buffs", self.app.redefine_area,
                     width=180).pack(side="right")
        self.refresh_buffs()

    def _set(self, key, value):
        self.app.cfg[key] = value
        self.app.save()

    def refresh_buffs(self):
        if not self.winfo_exists():
            return
        for w in self.buff_rows.winfo_children():
            w.destroy()
        names = [s[0] for s in self.app.skill_slots(images=False)]
        if not self.app.buffs:
            ctk.CTkLabel(self.buff_rows, text="Nenhum buff cadastrado para este personagem.",
                         font=F(12), text_color=DIM).pack(pady=20)
        for i, b in enumerate(self.app.buffs):
            row = ctk.CTkFrame(self.buff_rows, fg_color=CARD_HOVER, corner_radius=10,
                               border_width=1, border_color=BORDER)
            row.pack(fill="x", padx=4, pady=3)
            img = b.get("view") or b["img"]
            ctk.CTkLabel(row, text="", image=cimg(img, (img.width * 2, img.height * 2))
                         ).pack(side="left", padx=10, pady=6)
            s = b.get("skill")
            where = ("junto de %s" % names[s]) if isinstance(s, int) and s < len(names) \
                else "janelinha"
            if b.get("learn"):
                dur = ("%g s (medido)" % b["duration"]) if b["duration"]                     else "aprendendo o tempo"
            else:
                dur = ("%g s" % b["duration"]) if b["duration"] else "sem contagem"
            box = ctk.CTkFrame(row, fg_color="transparent")
            box.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(box, text=b["name"], font=F(13, "bold"), text_color=TEXT,
                         anchor="w").pack(fill="x")
            ctk.CTkLabel(box, text="%s  ·  %s" % (dur, where), font=F(11), text_color=DIM,
                         anchor="w").pack(fill="x")
            ghost_button(row, "Remover", lambda i=i: self.app.remove_buff(i),
                         width=80, height=28, text_color=ERR).pack(side="right", padx=6)
            ghost_button(row, "Editar", lambda i=i: self.app.edit_buff(i),
                         width=70, height=28).pack(side="right")
        area = self.app.cfg.get("buff_area")
        self.area_lbl.configure(text=("Área dos buffs: %dx%d px" % (area[2], area[3])) if area
                                else "Área dos buffs: será pedida no primeiro cadastro")

    # -- Jogo --
    def build_jogo(self, tab):
        ctk.CTkLabel(tab, justify="left", anchor="w", font=F(12), text_color=DIM,
                     wraplength=560, text=(
                         "As barras podem aparecer só quando o jogo estiver em primeiro plano "
                         "(e sumir ao abrir o navegador, por exemplo).")).pack(fill="x")
        self.game_lbl = ctk.CTkLabel(tab, text=self.app.game_label_text(), font=F(14, "bold"),
                                     text_color=TEXT, anchor="w", justify="left",
                                     wraplength=560)
        self.game_lbl.pack(fill="x", pady=14)
        accent_button(tab, "Definir janela do jogo (clique nela em 3 s)",
                      lambda: self.app.capture_game_window(3, self.set_game_text)
                      ).pack(fill="x")
        ghost_button(tab, "Mostrar sempre (desativar)",
                     lambda: self.app.clear_game_window(self.set_game_text)
                     ).pack(fill="x", pady=8)

        track = ctk.CTkSwitch(
            tab, text="Acompanhar a janela do jogo quando ela mudar de lugar", font=F(12), progress_color=PRIMARY,
            command=lambda: self._set("track_game", bool(track.get())))
        if self.app.cfg.get("track_game", True):
            track.select()
        track.pack(anchor="w", pady=(14, 0))
        self._hint(tab, "As posições das skills e dos buffs se ajustam sozinhas.")
        self.auto_sw = ctk.CTkSwitch(
            tab, text="Abrir com o Windows e esperar o jogo abrir", font=F(12), progress_color=PRIMARY,
            command=lambda: self.app.set_autostart(bool(self.auto_sw.get())))
        self.sync_autostart()
        self.auto_sw.pack(anchor="w", pady=(10, 0))
        self._hint(tab, "Fica no ícone perto do relógio e mostra a escolha de personagem "
                        "quando o jogo abrir.")
        sc = ctk.CTkFrame(tab, fg_color="transparent")
        sc.pack(fill="x", pady=(8, 0))
        ghost_button(sc, "Criar atalho na Área de Trabalho e no Menu Iniciar",
                     lambda: shortcut_feedback(self.app, self.shortcut_lbl)
                     ).pack(side="left")
        self.shortcut_lbl = ctk.CTkLabel(sc, text="", font=F(11), text_color=DIM)
        self.shortcut_lbl.pack(side="left", padx=10)

        hk = ctk.CTkFrame(tab, fg_color="transparent")
        hk.pack(fill="x", pady=(14, 0))
        ctk.CTkLabel(hk, text="Atalho para abrir o programa", font=F(12), text_color=TEXT
                     ).pack(side="left")
        ghost_button(hk, "Padrão", self.reset_hotkey, width=70).pack(side="right")
        self.hotkey_btn = outline_button(hk, overlay.hotkey_text(self.app.cfg.get("hotkey_open")),
                                         self.record_hotkey, PRIMARY, width=170)
        self.hotkey_btn.pack(side="right", padx=8)
        self.hotkey_lbl = ctk.CTkLabel(tab, text="Funciona com o jogo em primeiro plano. "
                                       "Clique no atalho para trocar.", font=F(tema.CAPTION),
                                       text_color=DIM, anchor="w")
        self.hotkey_lbl.pack(fill="x")
        ctk.CTkLabel(tab, justify="left", anchor="w", font=F(11), text_color=DIM,
                     wraplength=560, text=(
                         "Fechar as janelas não encerra o programa: ele continua no ícone "
                         "perto do relógio. Para sair, clique com o botão direito no ícone > "
                         "Sair, ou use \"Sair do programa\" aqui embaixo.")
                     ).pack(fill="x", pady=(10, 0))

    # -- atalho para abrir o programa --
    def record_hotkey(self):
        """Espera a pessoa apertar o atalho novo (Esc cancela)."""
        if self.app.recording_hotkey:
            return
        self.app.recording_hotkey = True
        self.hotkey_btn.configure(text="Aperte as teclas...")
        self.hotkey_lbl.configure(text="Ex.: Ctrl+Shift+B, Alt+Q ou F9.  Esc cancela.",
                                  text_color=DIM)
        self.bind("<KeyPress>", self.on_hotkey_key)
        self.focus_force()

    def stop_recording(self, text, color=None):
        self.unbind("<KeyPress>")
        self.app.recording_hotkey = False
        self.hotkey_btn.configure(text=overlay.hotkey_text(self.app.cfg.get("hotkey_open")))
        self.hotkey_lbl.configure(text=text, text_color=color or DIM)

    def on_hotkey_key(self, e):
        if e.keysym in ("Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R",
                        "Win_L", "Win_R", "Caps_Lock", "Num_Lock"):
            return "break"                 # espera a tecla principal
        if e.keysym == "Escape":
            self.stop_recording("Atalho mantido.")
            return "break"
        vk, mods = e.keycode, overlay.held_mods()
        if not mods and not overlay.is_function_key(vk):
            self.stop_recording("Use Ctrl, Alt ou Shift junto (só as teclas F1 a F24 "
                                "funcionam sozinhas), para não atrapalhar o jogo.", ERR)
            return "break"
        name = e.keysym.upper() if len(e.keysym) == 1 else e.keysym
        new = {"mods": mods, "vk": vk, "nome": name}
        taken = {"Ctrl+Alt+F10": "click-through", "Ctrl+Alt+F12": "cadastrar buff"}
        if overlay.hotkey_text(new) in taken:
            self.stop_recording("%s já é o atalho de %s." % (
                overlay.hotkey_text(new), taken[overlay.hotkey_text(new)]), ERR)
            return "break"
        self.app.set_hotkey(new)
        self.stop_recording("Pronto: %s abre o programa." % overlay.hotkey_text(new))
        return "break"

    def reset_hotkey(self):
        self.app.set_hotkey(None)
        self.stop_recording("Voltou para %s." % overlay.hotkey_text(None))

    def _hint(self, parent, text):
        """Descricao curta embaixo de um switch, alinhada com o texto dele."""
        ctk.CTkLabel(parent, text=text, font=F(tema.CAPTION), text_color=DIM, anchor="w",
                     justify="left", wraplength=520).pack(fill="x", padx=(52, 0),
                                                          pady=(0, 4))

    def sync_autostart(self):
        if sistema.autostart_enabled():
            self.auto_sw.select()
        else:
            self.auto_sw.deselect()

    def set_game_text(self, text):
        try:
            if self.winfo_exists():
                self.game_lbl.configure(text=text)
                return True
        except Exception:
            pass
        return False

    # -- Sobre --
    def build_sobre(self, tab):
        ctk.CTkLabel(tab, text="Barra de Skills %s" % VERSION, font=F(20, "bold"),
                     text_color=TEXT).pack(pady=(10, 2))
        ctk.CTkLabel(tab, text="Só lê a imagem da tela: não mexe na memória do jogo e não "
                     "envia cliques nem teclas.", font=F(12), text_color=DIM,
                     wraplength=540).pack()
        up = ctk.CTkFrame(tab, fg_color="transparent")
        up.pack(fill="x", pady=(14, 0))
        self.update_lbl = ctk.CTkLabel(up, text="", font=F(12), text_color=DIM, anchor="w")
        self.update_lbl.pack(side="left")
        self.update_btn = outline_button(up, "Procurar atualização", self.check_update,
                                         PRIMARY, width=170)
        self.update_btn.pack(side="right")
        upd = ctk.CTkSwitch(tab, text="Procurar versão nova ao abrir o programa", font=F(12),
                            progress_color=PRIMARY,
                            command=lambda: self._set("check_updates", bool(upd.get())))
        if self.app.cfg.get("check_updates", True):
            upd.select()
        upd.pack(anchor="w", pady=(8, 0))
        sc = ctk.CTkFrame(tab, fg_color=CARD_HOVER, corner_radius=tema.RADIUS_SM,
                          border_width=1, border_color=BORDER)
        sc.pack(fill="x", pady=14)
        atalhos = (("Arrastar", "mover a barra"), ("Roda do mouse", "zoom das barras"),
                   (overlay.hotkey_text(self.app.cfg.get("hotkey_open")), "abrir o programa"),
                   ("Ctrl+Alt+F10", "click-through"), ("Ctrl+Alt+F12", "cadastrar buff"))
        for n, (k, v) in enumerate(atalhos):
            if n:
                tk.Frame(sc, height=1, bg=BORDER).pack(fill="x", padx=14)
            r = ctk.CTkFrame(sc, fg_color="transparent")
            r.pack(fill="x", padx=14, pady=6)
            ctk.CTkLabel(r, text=k, font=F(12, "bold"), text_color=TEXT,
                         anchor="w").pack(side="left")
            ctk.CTkLabel(r, text=v, font=F(12), text_color=DIM, anchor="e").pack(side="right")
        outline_button(tab, "Abrir página do projeto no GitHub",
                       lambda: webbrowser.open(REPO_URL), PRIMARY).pack(fill="x")
        ctk.CTkLabel(tab, text="Dados e imagens das magias e vocações: Bloodpedia, projeto da "
                     "comunidade.\nBloodstone e suas imagens pertencem aos seus criadores.",
                     font=F(11), text_color=DIM).pack(pady=12)

    def check_update(self):
        self.update_lbl.configure(text="Procurando...", text_color=DIM)
        self.update_btn.configure(state="disabled")
        self.app.check_update(manual=True)

    def update_status(self, text, color=DIM):
        """Resposta da procura manual (chamada pelo programa)."""
        try:
            self.update_lbl.configure(text=text, text_color=color)
            self.update_btn.configure(state="normal")
        except Exception:
            pass


# --------------------------------------------------------------------------
# Atualizacao
# --------------------------------------------------------------------------
class UpdateDialog(Window):
    """Versao nova publicada: Atualizar agora / Agora nao, com o progresso."""

    def __init__(self, app, info, can_install=True):
        super().__init__(app, "Barra de Skills - Atualização", (520, 420))
        self.info = info
        ctk.CTkLabel(self, text="Versão %s disponível" % info["version"], font=F(20, "bold"),
                     text_color=TEXT).pack(pady=(20, 2))
        ctk.CTkLabel(self, text="Você está na %s." % VERSION, font=F(12),
                     text_color=DIM).pack()
        notes = ctk.CTkTextbox(self, font=F(12), fg_color=CARD, text_color=TEXT,
                               border_width=1, border_color=BORDER, wrap="word",
                               corner_radius=tema.RADIUS_SM)
        notes.pack(fill="both", expand=True, padx=20, pady=14)
        notes.insert("1.0", info.get("notes") or "Sem descrição.")
        notes.configure(state="disabled")
        self.status = ctk.CTkLabel(self, text="Sua configuração, personagens e buffs são "
                                   "mantidos.", font=F(12), text_color=DIM)
        self.status.pack(padx=20, anchor="w")
        self.bar = ctk.CTkProgressBar(self, progress_color=PRIMARY, fg_color=BORDER)
        self.bar.set(0)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", side="bottom", padx=20, pady=16)
        if can_install:
            self.go = accent_button(foot, "Atualizar agora", self.start, width=150)
        else:   # rodando pelo Python (sem .exe): so abre a pagina da versao
            self.go = accent_button(foot, "Abrir página da versão",
                                    lambda: (webbrowser.open(info["page"]), self.destroy()),
                                    width=180)
        self.go.pack(side="right")
        self.later = ghost_button(foot, "Agora não", self.destroy, width=110)
        self.later.pack(side="right", padx=(0, 8))

    def start(self):
        set_enabled(self.go, False)
        self.later.configure(state="disabled")
        self.bar.pack(fill="x", padx=20, pady=(8, 0), before=self.status)
        self.status.configure(text="Baixando...", text_color=DIM)
        self.app.start_update(self.info)

    def progress(self, done, total):
        mb = done / 1e6
        if total:
            self.bar.set(min(1.0, done / total))
            self.status.configure(text="Baixando... %.1f de %.1f MB" % (mb, total / 1e6))
        else:
            self.status.configure(text="Baixando... %.1f MB" % mb)

    def ready(self):
        self.bar.set(1)
        self.status.configure(text="Pronto! O programa vai fechar e abrir de novo já "
                              "atualizado.", text_color=OK)

    def failed(self, text):
        self.status.configure(text=text, text_color=ERR)
        self.later.configure(state="normal")
        self.later.configure(text="Fechar")
        self.go.configure(text="Baixar pelo site",
                          command=lambda: (webbrowser.open(self.info["page"]), self.destroy()))
        set_enabled(self.go, True)
