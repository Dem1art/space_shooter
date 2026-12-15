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

    def _make_sword(self):
        surf = pygame.Surface((90, 260), pygame.SRCALPHA)
        blade = [(45, 0), (60, 30), (60, 190), (30, 190), (30, 30)]
        pygame.draw.polygon(surf, (200, 205, 215), blade)
        pygame.draw.polygon(surf, (120, 125, 140), blade, width=2)
        pygame.draw.rect(surf, (90, 60, 30), (18, 190, 54, 14))      # гарда
        pygame.draw.rect(surf, (70, 45, 25), (38, 204, 14, 50))      # рукоять
        return surf

    # ------------------------------------------------------------- HUD
    def draw_hud(self, screen, player, t, msg, altar_cell, portal_open):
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

        # подсказка управления
        tip = "WASD ходьба | мышь поворот | ЛКМ удар | C присед | E/Q камера выше/ниже"
        screen.blit(self.f_small.render(tip, True, (180, 180, 190)), (20, 12))

        # цель уровня
        goal = "ПОРТАЛ ОТКРЫТ — найди синий блок!" if portal_open \
            else "Уничтожь всех врагов, чтобы открыть портал"
        g = self.f_small.render(goal, True, S.CYAN if portal_open else S.ORANGE)
        screen.blit(g, (S.WIDTH - g.get_width() - 20, 12))

        # сообщение (подобрали зелье / урон)
        if msg[1] > 0:
            m = self.f_mid.render(msg[0], True, S.WHITE)
            m.set_alpha(int(255 * min(1.0, msg[1] * 2)))
            screen.blit(m, (S.WIDTH // 2 - m.get_width() // 2, S.HEIGHT - 120))

        # меч в руке: анимация удара + покачивание при ходьбе
        swing = 0.0
        if player.attack_t > 0:
            k = 1.0 - player.attack_t / S.ATTACK_COOLDOWN   # 0..1
            swing = math.sin(k * math.pi) * 55              # взмах
        bob = math.sin(player.bob_phase) * 6
        sw = pygame.transform.rotozoom(self.sword, swing, 1.0)
        screen.blit(sw, (S.WIDTH - 170, S.HEIGHT - 250 + bob))

        # красная пульсация при низком HP
        if player.hp <= 30 and player.hp > 0:
            a = int(60 + 40 * math.sin(t * 5))
            glow = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            glow.fill(S.HEALTH_GLOW + (max(0, a),))
            screen.blit(glow, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)

        # вспышка после получения урона
        if player.invuln > 0.6:
            flash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            flash.fill((255, 0, 0, int(120 * (player.invuln - 0.6) / 0.2)))
            screen.blit(flash, (0, 0))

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
