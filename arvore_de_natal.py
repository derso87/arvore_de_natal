#!/usr/bin/env python3
"""Árvore de Natal ASCII em 16:9 para tela 1920x1080. Ctrl+C para sair.

Grade padrão: 240x67 caracteres (fonte de 8x16 pixels em tela cheia).
Uso: python arvore_1080p.py [--fps 30] [--colunas 240 --linhas 67] [--uma-vez]
"""
import argparse
import os
import shutil
import sys
import time

import numpy as np

BG = np.array([3, 5, 12], float)
# medidas em frações da altura da tela (1080 px)
R, H, BASE, TILT, DIST = 0.41, 0.70, 0.855, 0.07, 3.5
DURACAO = 19.4
rng = np.random.default_rng(25)


def ease(t, ini, fim):
    x = np.clip((t - ini) / (fim - ini), 0, 1)
    return x * x * (3 - 2 * x)


def chars(s, n):
    return rng.choice(np.frombuffer(s.encode(), np.uint8), n)


def polar(r, a, y):
    return np.stack([r * np.cos(a), y * np.ones_like(a), r * np.sin(a)], 1)


class Cena:
    def __init__(self, cols, rows):
        self.cols, self.rows = cols, rows
        k = cols * rows / (240 * 67)              # densidade proporcional à grade
        letras = "AAEEXXHKMNRVY&%*+=IT#"

        # folhagem em camadas (saias) sobre um cone
        n = int(17000 * k)
        h = 1 - np.sqrt(rng.random(n))
        a = rng.random(n) * 2 * np.pi
        saia = (h * 7) % 1                        # 0 = borda de baixo da camada
        r = (R * (1 - h) + 0.008) * (1.08 - 0.20 * saia) * (0.86 + 0.14 * rng.random(n))
        self.folha = polar(r, a, h * H)
        self.folha_h = h
        self.folha_cor = np.array([45, 175, 75]) * (1.08 - 0.55 * saia)[:, None]
        self.folha_cor *= (0.8 + 0.4 * rng.random(n))[:, None]
        self.folha_ch = chars(letras, n)
        self.geada = (rng.random(n) < 0.22) & (saia < 0.18)
        self.fase = rng.random(n) * 6.28

        # tronco
        n = int(900 * k)
        self.tronco = polar(0.05 * np.sqrt(rng.random(n)) ** 0.3,
                            rng.random(n) * 2 * np.pi, rng.random(n) * 0.11 - 0.075)
        self.tronco_ch = chars("HI#=|0", n)

        # chão escuro, ocupando toda a largura
        n = int(5000 * k)
        self.chao_x = rng.random(n) * cols
        self.chao_y = (0.83 + 0.17 * rng.random(n)) * rows
        self.chao_ch = chars(".:-=|#", n)

        # guirlanda
        n = int(600 * k)
        h = np.linspace(0.04, 0.92, n)
        self.fio = polar(R * (1 - h) * 1.05 + 0.01, h * 6 * 2 * np.pi, h * H)
        self.fio_h = h
        self.fio_cor = np.where((np.arange(n) % 5 < 3)[:, None], [215, 165, 50], [205, 70, 45])
        self.fio_ch = chars("*o^~.", n)

        # enfeites
        m, p = 30, max(6, int(22 * k))
        h = np.linspace(0.08, 0.82, m)
        centros = polar(R * (1 - h) * 1.04, np.arange(m) * 2.39996, h * H)
        self.bola = np.repeat(centros, p, 0) + rng.normal(0, 0.006, (m * p, 3))
        cor = np.where((np.arange(m) % 3 == 0)[:, None], [245, 190, 45], [230, 40, 40])
        self.bola_cor = np.repeat(cor, p, 0)
        self.bola_t = np.repeat(7.6 + rng.permutation(m) / m * 2.4, p)
        self.bola_ch = chars("@0O#&", m * p)

        # presentes que giram junto com a árvore
        self.presentes = []
        azul, verm, branco, ouro = (45, 70, 190), (180, 40, 45), (205, 205, 215), (235, 195, 60)
        lista = [(1.7, .095, azul, ouro, 11.0), (0.1, .080, verm, branco, 11.3),
                 (4.0, .070, verm, ouro, 11.7), (5.2, .105, branco, verm, 12.1)]
        for a, lado, cor, fita, ini in lista:
            n = max(150, int(700 * k))
            q = rng.random((n, 3)) - 0.5
            q[np.arange(n), rng.integers(0, 3, n)] = rng.choice([-0.5, 0.5], n)
            faixa = ((np.abs(q[:, 0]) < 0.08) | (np.abs(q[:, 2]) < 0.08)
                     | (np.abs(q[:, 1]) < 0.08))
            c = np.where(faixa[:, None], fita, cor).astype(float)
            pos = q * lado + polar(0.43, np.array([a]), lado / 2 - 0.06)[0]
            self.presentes.append((pos, c, chars("#%HM", n), ini))

        # céu
        n = int(1300 * k)
        self.ceu_x = rng.integers(0, cols, n)
        self.ceu_y = rng.integers(0, rows, n)
        self.ceu_ch = chars(".....'+*", n)
        self.ceu_fase = rng.random(n) * 6.28
        self.ceu_b = rng.uniform(60, 190, n)

    def render(self, t):
        rows, cols = self.rows, self.cols
        tela = np.full((rows, cols), 32, np.uint8)
        cor = np.zeros((rows, cols, 3)) + BG
        brilho = np.zeros((rows, cols, 3))

        # chão surge aos poucos; estrelas por cima
        gx, gy = self.chao_x.astype(int), self.chao_y.astype(int)
        tela[gy, gx] = self.chao_ch
        cor[gy, gx] = BG + ease(t, 0.3, 1.5) * np.array([25, 30, 52])
        b = self.ceu_b + 45 * np.sin(t * 2.5 + self.ceu_fase)
        tela[self.ceu_y, self.ceu_x] = self.ceu_ch
        cor[self.ceu_y, self.ceu_x] = b[:, None] * [0.9, 0.93, 1.0]

        lotes = []

        def add(p, c, ch, emite=0.0):
            c = np.broadcast_to(c, (len(p), 3))
            lotes.append((p, c, ch, np.full(len(p), emite)))

        if t > 0.6:
            sobe = ease(t, 0.6, 1.0)
            add(self.tronco, sobe * np.array([135, 82, 35]), self.tronco_ch)

        # primeiro a base se abre em branco, depois a árvore sobe
        if t > 0.9:
            abre = ease(t, 0.9, 1.9)
            topo = 0.12 + 0.88 * ease(t, 1.8, 6.0)
            h = self.folha_h
            v = h <= topo
            p = self.folha[v] * [abre, 1, abre]
            h = h[v]
            c = self.folha_cor[v].copy()
            neve = ((h > topo - 0.10) & (t < 5.9)) | (t < 1.8)
            c[neve] = [220, 225, 232]
            flocos = self.geada[v] & (np.sin(t * 3 + self.fase[v]) > -0.3)
            c[flocos] = [185, 225, 195]
            add(p, c, self.folha_ch[v], 0.12)

        v = self.fio_h < ease(t, 6.4, 9.0)
        if v.any():
            add(self.fio[v], self.fio_cor[v], self.fio_ch[v], 0.15)

        v = self.bola_t < t
        if v.any():
            f = 0.8 + 0.2 * np.sin(t * 5 + self.bola_t[v] * 9)
            add(self.bola[v], self.bola_cor[v] * f[:, None], self.bola_ch[v], 0.3)

        for p, c, ch, ini in self.presentes:
            if t > ini:
                queda = 0.2 * (1 - ease(t, ini, ini + 0.6))
                add(p + [0, queda, 0], c, ch)

        if lotes:
            p, c, ch, e = (np.concatenate(x) for x in zip(*lotes))
            ang = t * 0.6
            ca, sa = np.cos(ang), np.sin(ang)
            x = p[:, 0] * ca - p[:, 2] * sa
            z = p[:, 0] * sa + p[:, 2] * ca
            s = DIST / (DIST - z)
            # projeção numa tela virtual de 1920x1080, convertida para a grade
            sx = 960 + x * s * 1080
            sy = (BASE + (z * TILT - p[:, 1]) * s) * 1080
            px = (sx * cols / 1920).astype(int)
            py = (sy * rows / 1080).astype(int)
            ok = (px >= 0) & (px < cols) & (py >= 0) & (py < rows)
            ordem = np.argsort(z[ok])
            px, py, z, c, ch, e = (a[ok][ordem] for a in (px, py, z, c, ch, e))
            sombra = np.clip(0.88 + z * 0.9, 0.5, 1.15)[:, None]
            tela[py, px] = ch
            cor[py, px] = np.clip(c * sombra, 0, 255)
            brilho[py, px] = c * e[:, None]

        self.estrela(t, tela, cor, brilho)

        halo = brilho.copy()
        for eixo, passos in ((1, (-3, -2, -1, 1, 2, 3)), (0, (-1, 1))):
            base = halo.copy()
            for d in passos:
                halo += np.roll(base, d, eixo) * (0.35 / abs(d))
        fundo = BG + halo * 0.12
        cor = np.clip(cor + halo * 0.08, 0, 255)
        cor[tela == 32] = fundo[tela == 32]
        fundo = np.where((tela != 32)[..., None], fundo * 0.75 + cor * 0.25, fundo)
        return tela, cor.astype(np.uint8), np.clip(fundo, 0, 255).astype(np.uint8)

    def estrela(self, t, tela, cor, brilho):
        forca = ease(t, 10.3, 11.8)
        if forca == 0:
            return
        rows, cols = self.rows, self.cols
        cx, cy = cols // 2, int((BASE - H - 0.035) * rows)
        pulso = 0.85 + 0.15 * np.sin(t * 4)

        def ponto(x, y, ch, rgb, e=0.0):
            if 0 <= x < cols and 0 <= y < rows:
                tela[y, x] = ord(ch)
                cor[y, x] = np.array(rgb) * forca * pulso
                brilho[y, x] = np.array(rgb) * e * forca

        alcance = max(4, rows // 7)
        for i in range(2, alcance):               # raios longos e fracos
            f = np.array([150, 130, 75]) * (1 - i / alcance * 0.7)
            ponto(cx, cy - i, "|", f)
            ponto(cx - 2 * i, cy - i, "\\", f)
            ponto(cx + 2 * i, cy - i, "/", f)
            ponto(cx - 2 * i - 1, cy, "-", f)
            ponto(cx + 2 * i + 1, cy, "-", f)
        for dy, linha in enumerate((" * ", "*#*", "*###*", " *#* "), -2):
            for dx, ch in enumerate(linha, -(len(linha) // 2)):
                if ch != " ":
                    ponto(cx + dx, cy + dy, ch, (250, 215, 100), 0.6)


def para_ansi(tela, cor, fundo, margem):
    saida = ["\x1b[H"]
    for linha, cores, fundos in zip(tela.tolist(), cor.tolist(), fundo.tolist()):
        saida.append("\x1b[0m" + " " * margem)
        ult_f = ult_b = None
        for ch, f, b in zip(linha, cores, fundos):
            # quantiza as cores para enviar menos bytes ao terminal
            b = (b[0] & 252, b[1] & 252, b[2] & 252)
            if b != ult_b:
                saida.append("\x1b[48;2;%d;%d;%dm" % b)
                ult_b = b
            if ch != 32:
                f = (f[0] & 248, f[1] & 248, f[2] & 248)
                if f != ult_f:
                    saida.append("\x1b[38;2;%d;%d;%dm" % f)
                    ult_f = f
            saida.append(chr(ch))
        saida.append("\x1b[0m\n")
    return "".join(saida)[:-1]


def main():
    ap = argparse.ArgumentParser(description="Árvore de Natal ASCII")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--colunas", type=int, default=240)
    ap.add_argument("--linhas", type=int, default=67)
    ap.add_argument("--uma-vez", action="store_true", help="para após 20 s")
    args = ap.parse_args()

    os.system("")                                 # ativa ANSI no Windows
    cena = None
    sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[2J")
    inicio = time.perf_counter()
    try:
        while True:
            t0 = time.perf_counter()
            t = t0 - inicio
            if t >= DURACAO:
                if args.uma_vez:
                    break
                inicio, t = t0, 0.0
            tam = shutil.get_terminal_size()
            # usa a grade pedida; se não couber, reduz mantendo 16:9
            f = min(1, tam.columns / args.colunas, tam.lines / args.linhas)
            cols = max(80, int(args.colunas * f))
            rows = max(22, int(args.linhas * f))
            if cena is None or (cena.cols, cena.rows) != (cols, rows):
                cena = Cena(cols, rows)
                sys.stdout.write("\x1b[0m\x1b[2J")
            margem = max(0, (tam.columns - cols) // 2)
            sys.stdout.write(para_ansi(*cena.render(t), margem))
            sys.stdout.flush()
            time.sleep(max(0, 1 / args.fps - (time.perf_counter() - t0)))
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[0m\x1b[?25h\x1b[?1049l")


if __name__ == "__main__":
    main()
