# -*- coding: utf-8 -*-
"""Сущности: игрок, враги, зелья. Простой ИИ врагов — движение к игроку."""
import math
import random

from . import settings as S


class Player:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.angle = 0.0                      # радианы; 0 = вдоль +X (на восток)
        self.hp = S.PLAYER_HP
        self.eye = S.EYE_HEIGHT               # высота камеры 0..1
        self.crouch = False
        self.attack_t = 0.0                   # таймер удара (для анимации меча)
        self.invuln = 0.0                     # неуязвимость после урона
        self.bob_phase = 0.0                  # фаза покачивания при ходьбе

    def try_move(self, rnd, dx, dy):
        """Скольжение вдоль стен: раздельная проверка осей."""
        r = 0.25                              # радиус «тела»
        nx = self.x + dx
        if not self._blocked(rnd, nx, self.y, r):
            self.x = nx
        ny = self.y + dy
        if not self._blocked(rnd, self.x, ny, r):
            self.y = ny

    @staticmethod
    def _blocked(rnd, x, y, r):
        for cx in (x - r, x + r):
            for cy in (y - r, y + r):
                if rnd.is_wall(cx, cy):
                    return True
        return False


class Enemy:
    RADIUS = 0.3

    def __init__(self, x, y):
        self.x, self.y = x, y
        self.hp = S.ENEMY_HP
        self.alive = True
        self.hit_flash = 0.0
        self._wander = random.uniform(0, math.tau)

    def update(self, dt, rnd, player):
        if not self.alive:
            return
        dx, dy = player.x - self.x, player.y - self.y
        dist = math.hypot(dx, dy)
        if dist < 9 and dist > 0.01:
            vx, vy = dx / dist, dy / dist
        else:
            # ленивое блуждание, если игрок далеко/за стеной
            self._wander += random.uniform(-1, 1) * dt * 2
            vx, vy = math.cos(self._wander), math.sin(self._wander)
        step = S.ENEMY_SPEED * dt
        # не заходим в стены, но друг друга не избегаем (упрощение прототипа)
        for axis, d in (('x', vx * step), ('y', vy * step)):
            nx = getattr(self, 'x') + (d if axis == 'x' else 0)
            ny = getattr(self, 'y') + (d if axis == 'y' else 0)
            if not rnd.is_wall(nx, ny):
                setattr(self, axis, nx if axis == 'x' else ny)
        if self.hit_flash > 0:
            self.hit_flash -= dt

    def touch_damage(self, player):
        """True, если враг коснулся игрока и нанёс урон в этот кадр."""
        if not self.alive or player.invuln > 0:
            return False
        if math.hypot(player.x - self.x, player.y - self.y) < self.RADIUS + 0.3:
            player.hp -= S.ENEMY_DAMAGE
            player.invuln = 0.8
            return True
        return False

    def sprite(self, t):
        bob = abs(math.sin(t * 6 + self.x)) * 6
        return dict(x=self.x, y=self.y, size=0.75, color=(140, 30, 40),
                    eyes=(255, 220, 60), kind='body', bob=bob,
                    hp_ratio=max(0.0, self.hp / S.ENEMY_HP))


class Potion:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.taken = False

    def check_pickup(self, player):
        if not self.taken and math.hypot(player.x - self.x, player.y - self.y) < 0.45:
            self.taken = True
            player.hp = min(S.PLAYER_HP, player.hp + S.PICKUP_HEAL)
            return True
        return False

    def sprite(self, t):
        bob = math.sin(t * 3 + self.x * 2) * 5
        return dict(x=self.x, y=self.y, size=0.4, color=(70, 220, 120),
                    kind='potion', bob=bob)
