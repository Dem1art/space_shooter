# -*- coding: utf-8 -*-
"""Главный цикл игры: состояния, ввод, физика, вызов рендера.

Запуск:  python main.py   (из корня проекта)
"""
import math
import pygame

from . import settings as S
from .level import parse
from .renderer import Renderer
from .entities import Player, Enemy, Potion
from .ui import UI


class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(S.TITLE)
        self.screen = pygame.display.set_mode((S.WIDTH, S.HEIGHT))
        self.clock = pygame.time.Clock()
        self.ui = UI()
        self.state = 'menu'          # menu | play | win | dead
        self.t = 0.0
        self.msg = ["", 0.0]         # текст сообщения и время жизни
        self.new_level()

    def new_level(self):
        grid, start, enemy_cells, potion_cells, self.altar, self.portal = parse()
        self.grid = grid
        self.rnd = Renderer(self.screen, grid)
        self.player = Player(*start)
        self.player.angle = 0.0      # смотрим на восток, к алтарю
        self.enemies = [Enemy(*c) for c in enemy_cells]
        self.potions = [Potion(*c) for c in potion_cells]
        self.portal_open = False
        self.mouse_locked = False

    # ------------------------------------------------------------ ввод
    def handle_events(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    if self.state == 'play':
                        self.state = 'menu'
                        pygame.mouse.set_visible(True)
                        self.mouse_locked = False
                    else:
                        return False
                if self.state in ('menu', 'win', 'dead') and ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.new_level()
                    self.state = 'play'
                    self._lock_mouse(True)
                if self.state == 'play':
                    if ev.key == pygame.K_c:
                        self.player.crouch = not self.player.crouch
                    if ev.key == pygame.K_r:
                        self.new_level()
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if self.state == 'play':
                    if not self.mouse_locked:
                        self._lock_mouse(True)
                    self.attack()
                elif self.state in ('menu', 'win', 'dead'):
                    self.new_level()
                    self.state = 'play'
                    self._lock_mouse(True)
        return True

    def _lock_mouse(self, on):
        self.mouse_locked = on
        pygame.mouse.set_visible(not on)
        if on:
            pygame.event.set_grab(True)
        else:
            pygame.event.set_grab(False)

    # ------------------------------------------------------- боевая логика
    def attack(self):
        p = self.player
        if p.attack_t > 0:
            return
        p.attack_t = S.ATTACK_COOLDOWN
        hit_any = False
        for e in self.enemies:
            if not e.alive:
                continue
            dx, dy = e.x - p.x, e.y - p.y
            dist = math.hypot(dx, dy)
            if dist > S.ATTACK_RANGE:
                continue
            ang = math.atan2(dy, dx)
            diff = (ang - p.angle + math.pi) % math.tau - math.pi
            if abs(diff) < math.radians(40):
                e.hp -= 15
                e.hit_flash = 0.15
                # отбрасывание
                if dist > 0.01:
                    kx, ky = dx / dist * 0.35, dy / dist * 0.35
                    if not self.rnd.is_wall(e.x + kx, e.y + ky):
                        e.x += kx
                        e.y += ky
                if e.hp <= 0:
                    e.alive = False
                hit_any = True
        if hit_any:
            self._set_msg("Попадание!")
        if all(not e.alive for e in self.enemies) and not self.portal_open:
            self.portal_open = True
            self._set_msg("Портал открыт!")

    def _set_msg(self, text, time=1.6):
        self.msg = [text, time]

    # -------------------------------------------------------------- update
    def update(self, dt):
        p = self.player
        keys = pygame.key.get_pressed()

        # поворот мышью
        if self.mouse_locked:
            mx, _ = pygame.mouse.get_rel()
            p.angle += mx * 0.0022
        if keys[pygame.K_LEFT] or keys[pygame.K_j]:
            p.angle -= math.radians(S.TURN_SPEED) * dt
        if keys[pygame.K_RIGHT] or keys[pygame.K_l]:
            p.angle += math.radians(S.TURN_SPEED) * dt

        # движение
        speed = S.MOVE_SPEED / S.TILE
        fx, fy = math.cos(p.angle), math.sin(p.angle)
        sx, sy = -fy, fx                      # стрейф (влево)
        dx = dy = 0.0
        moving = False
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            dx += fx; dy += fy; moving = True
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            dx -= fx; dy -= fy; moving = True
        if keys[pygame.K_d]:
            dx += sx; dy += sy; moving = True
        if keys[pygame.K_a]:
            dx -= sx; dy -= sy; moving = True
        if moving:
            n = math.hypot(dx, dy) or 1.0
            p.try_move(self.rnd, dx / n * speed * dt, dy / n * speed * dt)
            p.bob_phase += dt * 9
        else:
            p.bob_phase *= 0.9

        # высота камеры: присед + ручной лифт E/Q
        target = S.CROUCH_EYE if p.crouch else S.EYE_HEIGHT
        if keys[pygame.K_e]:
            target = min(0.95, target + 0.35)
        if keys[pygame.K_q]:
            target = max(0.05, target - 0.35)
        p.eye += (target - p.eye) * min(1.0, dt * 10)

        # таймеры
        p.attack_t = max(0.0, p.attack_t - dt)
        p.invuln = max(0.0, p.invuln - dt)
        self.msg[1] = max(0.0, self.msg[1] - dt)

        # враги
        hurt = False
        for e in self.enemies:
            e.update(dt, self.rnd, p)
            if e.touch_damage(p):
                hurt = True
        if hurt:
            self._set_msg("-жизни! Беги или бей!", 1.0)

        # зелья
        for pot in self.potions:
            if pot.check_pickup(p):
                self._set_msg(f"+{S.PICKUP_HEAL} HP (зелье)")

        # победа / поражение
        if p.hp <= 0:
            self.state = 'dead'
            pygame.mouse.set_visible(True)
            self.mouse_locked = False
        if self.portal_open:
            px, py = self.portal
            # проверяем и центр клетки портала, и точку перед ним (со стороны зала)
            tx, ty = px + 0.5, py + 0.5
            if not self.rnd.is_wall(tx, ty):          # стена «открылась» — проходим внутрь
                pass
            for (cx, cy) in ((tx, ty), (tx - 0.9, ty), (tx + 0.9, ty),
                             (tx, ty - 0.9), (tx, ty + 0.9)):
                if math.hypot(p.x - cx, p.y - cy) < 0.45:
                    self.state = 'win'
                    pygame.mouse.set_visible(True)
                    self.mouse_locked = False
                    break

    # ---------------------------------------------------------------- draw
    def draw(self):
        cam = dict(px=self.player.x, py=self.player.y,
                   angle=self.player.angle, eye=self.player.eye)
        depth_buf, _ = self.rnd.render_world(cam)

        sprites = [e.sprite(self.t) for e in self.enemies if e.alive]
        sprites += [p.sprite(self.t) for p in self.potions if not p.taken]
        self.rnd.render_sprites(cam, depth_buf, sprites)

        self.ui.draw_hud(self.screen, self.player, self.t, self.msg,
                         self.altar, self.portal_open)
        self.ui.minimap(self.screen, self.grid, self.player, self.enemies)

        if self.state == 'win':
            self.ui.overlay(self.screen, [("ПОБЕДА!", True),
                                          ("Ты прошёл Тёмный собор", False)],
                            "Enter — заново, Esc — выход")
        elif self.state == 'dead':
            self.ui.overlay(self.screen, [("ВЫ ПОГИБЛИ", True),
                                          ("Собор поглотил вас...", False)],
                            "Enter — заново, Esc — выход")

    def draw_menu(self):
        self.screen.fill(S.BLACK)
        # фон меню: просто рендер уровня из стартовой позиции
        cam = dict(px=self.player.x, py=self.player.y, angle=self.t * 0.3,
                   eye=S.EYE_HEIGHT)
        depth_buf, _ = self.rnd.render_world(cam)
        sprites = [e.sprite(self.t) for e in self.enemies if e.alive]
        self.rnd.render_sprites(cam, depth_buf, sprites)
        self.ui.overlay(self.screen,
                        [("ТЁМНЫЙ СОБОР", True),
                         ("Прототип 3D-экшена на pygame (raycasting)", False)],
                        "Enter/клик — играть | WASD + мышь | ЛКМ — меч | C — присед")

    # ------------------------------------------------------------- loop
    def run(self):
        running = True
        while running:
            dt = min(0.05, self.clock.tick(S.FPS) / 1000.0)
            self.t += dt
            running = self.handle_events()

            if self.state == 'menu':
                self.draw_menu()
            else:
                if self.state == 'play':
                    self.update(dt)
                self.draw()

            pygame.display.flip()
        pygame.quit()


def run():
    Game().run()
