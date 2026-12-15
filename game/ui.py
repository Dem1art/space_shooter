# -*- coding: utf-8 -*-
"""HUD и экраны меню (main.py вызывает эти функции).

Шрифты pygame по умолчанию не содержат кириллицу — ищем DejaVuSans.
"""
import math
import pygame

from . import settings as S


def find_font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for path in candidates:
        try:
            return pygame.font.Font(path, size)
        except Exception:
            pass
    return pygame.font.SysFont("dejavusans,arial", size, bold=bold)


class UI:
    def __init__(self):
        self.f_small = find_font(16)
        self.f_mid = find_font(26)
        self.f_big = find_font(54, bold=True)
        # прорисовка меча один раз (потом масштабируем/двигаеть)
        self.sword = self._make_sword()

    def _draw_gun(self, screen, wid, kick, bob, flash):
        """Вид снизу-вверх: ствол в правой нижней четверти экрана."""
        x = S.WIDTH - 190
        y = S.HEIGHT - 130 + bob + kick
        steel = (150, 155, 165)
        dark = (45, 48, 55)
        if wid == 0:                       # приклад/кулак
            pygame.draw.rect(screen, (95, 70, 45), (x + 30, y + 30, 120, 40))
            pygame.draw.rect(screen, dark, (x + 130, y + 38, 60, 22))
        elif wid == 1:                     # пистолет
            pygame.draw.rect(screen, dark, (x + 60, y + 20, 90, 26))
            pygame.draw.rect(screen, dark, (x + 66, y + 40, 26, 55))
            pygame.draw.rect(screen, steel, (x + 140, y + 24, 26, 16))
            muzzle = (x + 170, y + 32)
        elif wid == 2:                     # винтовка
            pygame.draw.rect(screen, dark, (x + 20, y + 18, 170, 20))
            pygame.draw.rect(screen, (80, 60, 40), (x + 20, y + 34, 70, 40))
            pygame.draw.rect(screen, steel, (x + 150, y + 12, 60, 12))
            muzzle = (x + 210, y + 18)
        else:                              # дробовик
            pygame.draw.rect(screen, dark, (x + 10, y + 16, 190, 24))
            pygame.draw.rect(screen, (120, 90, 50), (x + 30, y + 36, 80, 44))
            pygame.draw.rect(screen, steel, (x + 120, y + 20, 90, 10))
            muzzle = (x + 205, y + 22)
        if flash and wid > 0:
            pygame.draw.circle(screen, (255, 230, 140), muzzle, 14)
            pygame.draw.circle(screen, (255, 255, 255), muzzle, 6)

    def cinematic(self, screen, title, lines, sub, timer):
        """Заставка локации: тёмный фон, печатающийся текст."""
        screen.fill((4, 5, 9))
        ttl = self.f_mid.render(title, True, S.CYAN)
        screen.blit(ttl, (S.WIDTH // 2 - ttl.get_width() // 2, 90))
        y = 170
        shown = int(timer * 45)                      # ~45 знаков/сек
        total = 0
        for ln in lines:
            take = max(0, min(len(ln), shown - total))
            s = self.f_small.render(ln[:take], True, S.WHITE)
            screen.blit(s, (S.WIDTH // 2 - s.get_width() // 2, y))
            total += len(ln) + 8
            y += 34
        hint = self.f_small.render(sub, True, (140, 140, 150))
        hint.set_alpha(int(160 + 95 * math.sin(timer * 4)))
        screen.blit(hint, (S.WIDTH // 2 - hint.get_width() // 2, S.HEIGHT - 70))

    def _make_sword(self):
        surf = pygame.Surface((90, 260), pygame.SRCALPHA)
        blade = [(45, 0), (60, 30), (60, 190), (30, 190), (30, 30)]
        pygame.draw.polygon(surf, (200, 205, 215), blade)
        pygame.draw.polygon(surf, (120, 125, 140), blade, width=2)
        pygame.draw.rect(surf, (90, 60, 30), (18, 190, 54, 14))      # гарда
        pygame.draw.rect(surf, (70, 45, 25), (38, 204, 14, 50))      # рукоять
        return surf

    # ------------------------------------------------------------- HUD
    def draw_hud(self, screen, player, t, msg, altar_cell, portal_open,
               level_def=None, anchor_cd=0.0):
        # здоровье
        bar = pygame.Rect(20, S.HEIGHT - 40, 220, 20)
        pygame.draw.rect(screen, (40, 40, 45), bar, border_radius=6)
        w = int(bar.w * max(0, player.hp) / S.PLAYER_HP)
        col = S.GREEN if player.hp > 50 else (S.YELLOW if player.hp > 25 else S.RED)
        if w:
            pygame.draw.rect(screen, col, (bar.x, bar.y, w, bar.h), border_radius=6)
        pygame.draw.rect(screen, (10, 10, 14), bar, 2, border_radius=6)
        screen.blit(self.f_small.render(f"HP {max(0,player.hp)}", True, S.WHITE),
                    (bar.x + 4, bar.y - 20))

        # прицел
        cx, cy = S.WIDTH // 2, S.HEIGHT // 2
        pygame.draw.line(screen, (255, 255, 255, 200), (cx - 7, cy), (cx + 7, cy), 2)
        pygame.draw.line(screen, (255, 255, 255, 200), (cx, cy - 7), (cx, cy + 7), 2)

        # название локации + подсказка управления
        if level_def is not None:
            nm = self.f_small.render(level_def.name, True, (150, 170, 200))
            screen.blit(nm, (20, 34))
        tip = "WASD+мышь | ЛКМ огонь | 1-3 оружие | F хроно-якорь | C присед"
        screen.blit(self.f_small.render(tip, True, (180, 180, 190)), (20, 12))

        # оружие
        wname = S.WEAPONS.get(player.weapon, S.WEAPONS[1])['name']
        wl = self.f_small.render(f"> {wname}", True, S.YELLOW)
        screen.blit(wl, (20, S.HEIGHT - 70))

        # кулдаун хроно-якоря
        ak = "ЯКОРЬ [F] готов" if anchor_cd <= 0 else f"ЯКОРЬ [F] {anchor_cd:.0f}с"
        a = self.f_small.render(ak, True, S.CYAN if anchor_cd <= 0 else (110, 110, 120))
        screen.blit(a, (20, S.HEIGHT - 92))

        # цель уровня
        goal = ("ЗАЧИЩЕНО — иди к выходу!" if portal_open
                else "Уничтожь всех врагов в локации")
        g = self.f_small.render(goal, True, S.CYAN if portal_open else S.ORANGE)
        screen.blit(g, (S.WIDTH - g.get_width() - 20, 12))

        # сообщение (подобрали зелье / урон)
        if msg[1] > 0:
            m = self.f_mid.render(msg[0], True, S.WHITE)
            m.set_alpha(int(255 * min(1.0, msg[1] * 2)))
            screen.blit(m, (S.WIDTH // 2 - m.get_width() // 2, S.HEIGHT - 120))

        # оружие в руке: отдача + покачивание при ходьбе
        kick = 0.0
        flash = False
        if player.attack_t > 0:
            cd = S.WEAPONS.get(player.weapon, S.WEAPONS[1])['cd']
            k = 1.0 - player.attack_t / cd                  # 0..1
            kick = math.sin(k * math.pi) * 26
            flash = k < 0.25 and player.weapon > 0          # вспышка дула
        bob = math.sin(player.bob_phase) * 5
        self._draw_gun(screen, player.weapon, kick, bob, flash)

        # красная пульсация при низком HP
        if player.hp <= 30 and player.hp > 0:
            a = int(60 + 40 * math.sin(t * 5))
            glow = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            glow.fill(S.HEALTH_GLOW + (max(0, a),))
            screen.blit(glow, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)

        # вспышка после получения урона (alpha строго в диапазоне 0..255)
        if player.invuln > 0.6 and getattr(player, 'hurt_flash', False):
            a = int(120 * (min(player.invuln, 0.8) - 0.6) / 0.2)
            a = max(0, min(255, a))
            hurt = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            hurt.fill((255, 0, 0, a))
            screen.blit(hurt, (0, 0))

    # ---------------------------------------------------------- экраны
    def overlay(self, screen, lines, sub=""):
        ov = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 170))
        screen.blit(ov, (0, 0))
        y = S.HEIGHT // 2 - 80
        for text, big in lines:
            f = self.f_big if big else self.f_mid
            s = f.render(text, True, S.WHITE)
            screen.blit(s, (S.WIDTH // 2 - s.get_width() // 2, y))
            y += s.get_height() + 12
        if sub:
            s = self.f_small.render(sub, True, (200, 200, 210))
            screen.blit(s, (S.WIDTH // 2 - s.get_width() // 2, y + 10))

    def minimap(self, screen, grid, player, enemies, scale=6):
        x0, y0 = S.WIDTH - len(grid[0]) * scale - 16, S.HEIGHT - len(grid) * scale - 16
        colors = {'#': (90, 85, 80), 'D': (90, 70, 55), 'P': (70, 200, 220),
                  'A': (200, 60, 60), '.': (25, 25, 32)}
        for gy, row in enumerate(grid):
            for gx, c in enumerate(row):
                pygame.draw.rect(screen, colors.get(c, (25, 25, 32)),
                                 (x0 + gx * scale, y0 + gy * scale, scale, scale))
        for e in enemies:
            if e.alive:
                pygame.draw.circle(screen, S.RED,
                                   (int(x0 + e.x * scale), int(y0 + e.y * scale)), 2)
        px = int(x0 + player.x * scale)
        py = int(y0 + player.y * scale)
        pygame.draw.circle(screen, S.GREEN, (px, py), 3)
        pygame.draw.line(screen, S.GREEN, (px, py),
                         (px + math.cos(player.angle) * 7, py + math.sin(player.angle) * 7), 1)
