# -*- coding: utf-8 -*-
"""Сущности: игрок, три типа врагов, медиапаки, снаряды.

Враги различаются цветом И поведением:
  bug    — гуманоидный жук: быстрый рой, слабый урон касания;
  pirate — пират: держит дистанцию и стреляет плазмой;
  giant  — синий гигант: медленный, спрайт size=2.4 (выше стен-переборок),
           сокрушительный таран с увеличенным радиусом.
"""
import math
import random

from . import settings as S


class Player:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.angle = 0.0                      # радианы; 0 = вдоль +X
        self.hp = S.PLAYER_HP
        self.eye = S.EYE_HEIGHT               # высота камеры 0..1
        self.crouch = False
        self.attack_t = 0.0                   # таймер удара (анимация)
        self.invuln = 0.0                     # неуязвимость после урона
        self.hurt_flash = False               # вспышка экрана в кадр получения урона
        self.bob_phase = 0.0                  # покачивание при ходьбе
        self.deaths = 0                       # сколько раз сработал хроно-якорь

    def try_move(self, rnd, dx, dy):
        """Скольжение вдоль стен: раздельная проверка осей.

        Шаг дробится на мелкие подшаги: даже при лаге/просадке FPS
        (большом dt) игрок не «телепортируется» сквозь тонкие стены
        и не оказывается внутри них.
        """
        r = 0.25                              # радиус «тела»
        n = max(1, int(math.hypot(dx, dy) / 0.1 + 0.999))
        sx, sy = dx / n, dy / n
        for _ in range(n):
            moved = False
            nx = self.x + sx
            if not self._blocked(rnd, nx, self.y, r):
                self.x = nx; moved = True
            ny = self.y + sy
            if not self._blocked(rnd, self.x, ny, r):
                self.y = ny; moved = True
            if not moved and sx == 0 and sy == 0:
                break
        # страховка: если по любой причине оказались в стене — выталкиваем
        if self._blocked(rnd, self.x, self.y, r * 0.5):
            for rad in (0.3, 0.6, 1.0, 1.6):
                for a in range(8):
                    ang = a * math.tau / 8
                    tx, ty = self.x + math.cos(ang) * rad, self.y + math.sin(ang) * rad
                    if not self._blocked(rnd, tx, ty, r):
                        self.x, self.y = tx, ty
                        return

    @staticmethod
    def _blocked(rnd, x, y, r):
        for cx in (x - r, x + r):
            for cy in (y - r, y + r):
                if rnd.is_wall(cx, cy):
                    return True
        return False


class Projectile:
    """Плазменный снаряд пиратов."""
    SPEED = 3.4          # клеток/сек

    def __init__(self, x, y, vx, vy, damage):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.damage = damage
        self.alive = True
        self.life = 6.0

    def update(self, dt, rnd, player):
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            return
        self.x += self.vx * dt
        self.y += self.vy * dt
        if rnd.is_wall(self.x, self.y):
            self.alive = False
            return
        if math.hypot(player.x - self.x, player.y - self.y) < 0.32:
            if player.invuln <= 0:
                player.hp -= self.damage
                player.invuln = 0.6
            self.alive = False

    def sprite(self, t):
        return dict(x=self.x, y=self.y, size=0.14,
                    color=(255, 220, 90), kind='bolt',
                    bob=math.sin(t * 20 + self.x) * 2)


class Enemy:
    RADIUS = 0.3

    def __init__(self, x, y, kind='bug', scale=1.0):
        p = S.ENEMY_TYPES[kind]
        self.kind = kind
        self.params = p
        self.scale = scale                 # рогалик: элитные враги (x1.6 hp/dmg)
        self.x, self.y = x, y
        self.hp = int(p['hp'] * scale)
        self.max_hp = self.hp
        self.alive = True
        self.hit_flash = 0.0
        self.shoot_cd = random.uniform(1.0, 2.5)   # таймер выстрела (пираты)
        self._wander = random.uniform(0, math.tau)
        self.contact_cd = random.uniform(0.0, 1.0) # пауза между таранами жука/гиганта
        self.lunge_t = 0.0                         # остаток времени рывка к игроку

    @property
    def damage(self):
        return int(self.params['damage'] * self.scale)

    def update(self, dt, rnd, player, projectiles=None):
        if not self.alive:
            return
        dx, dy = player.x - self.x, player.y - self.y
        dist = math.hypot(dx, dy)
        chase = dist < 10 and dist > 0.01
        if chase:
            vx, vy = dx / dist, dy / dist
        else:
            self._wander += random.uniform(-1, 1) * dt * 2
            vx, vy = math.cos(self._wander), math.sin(self._wander)

        step = self.params['speed'] * dt
        # пираты держат дистанцию: слишком близко — отступают
        if self.kind == 'pirate' and chase and dist < 2.6:
            vx, vy = -vx, -vy
        # жуки и гиганты НЕ прилипают к лицу: держат «боевую дистанцию».
        # Цикл атаки: подход -> замирание (заметная подготовка) -> короткий рывок-таран -> отскок.
        if self.kind in ('bug', 'giant') and chase:
            min_d = 1.35 if self.kind == 'bug' else 1.75   # боевая дистанция
            back_d = min_d + 0.9                           # на столько отпрыгивает после удара
            self.contact_cd -= dt
            if dist < min_d and self.contact_cd <= 0 and self.lunge_t <= 0:
                self.contact_cd = random.uniform(1.6, 2.4)  # пауза до следующей атаки
                self.lunge_t = -0.4                          # сначала 0.4с «зарядка» (стоим)
            if self.lunge_t < 0:
                self.lunge_t += dt                           # тикаем к нулю (значение отрицательное)
                vx, vy = 0.0, 0.0                            # замираем перед броском
                if self.lunge_t >= -0.02:
                    self.lunge_t = 0.35                      # старт рывка вперёд
            elif self.lunge_t > 0:
                self.lunge_t -= dt                           # рывок — вперёд, ускоренно
                step *= 1.8
            elif dist < min_d + 0.35:
                vx, vy = -vx, -vy                            # слишком близко — отходим
            elif dist < back_d:
                step *= 0.3                                  # у боевой дистанции почти стоим
            # если враг по любой причине оказался вплотную — разрываем дистанцию,
            # иначе он будет «висеть на лице» и спамить таранами
            if dist < min_d and self.lunge_t <= 0:
                vx, vy = -vx, -vy
        for axis, d in (('x', vx * step), ('y', vy * step)):
            nx = self.x + (d if axis == 'x' else 0)
            ny = self.y + (d if axis == 'y' else 0)
            if not rnd.is_wall(nx, ny):
                setattr(self, axis, nx if axis == 'x' else ny)

        # стрельба пиратов — только при прямой видимости
        if self.kind == 'pirate' and projectiles is not None:
            self.shoot_cd -= dt
            if self.shoot_cd <= 0 and chase and dist < 8 \
                    and self._line_of_sight(rnd, player):
                self.shoot_cd = random.uniform(1.6, 2.6)
                k = Projectile.SPEED
                projectiles.append(Projectile(
                    self.x, self.y, dx / dist * k, dy / dist * k,
                    self.damage))

        if self.hit_flash > 0:
            self.hit_flash -= dt

    def _line_of_sight(self, rnd, player, steps=24):
        x0, y0 = self.x, self.y
        dx, dy = player.x - x0, player.y - y0
        n = max(4, int(math.hypot(dx, dy) * steps))
        for i in range(1, n):
            if rnd.is_wall(x0 + dx * i / n, y0 + dy * i / n):
                return False
        return True

    def touch_damage(self, player):
        """Урон тарана. Сработав, жук/гигант «перезаряжается» — не долбит без пауз."""
        reach = self.RADIUS + 0.3 + (0.5 if self.kind == 'giant' else 0.0)
        if not self.alive or player.invuln > 0:
            return False
        if math.hypot(player.x - self.x, player.y - self.y) < reach:
            player.hp -= self.damage
            player.invuln = 1.2                       # longer grace window for the player
            if self.kind in ('bug', 'giant'):
                self.contact_cd = max(self.contact_cd, random.uniform(1.4, 2.2))
                self.lunge_t = 0.0
            return True
        return False

    def sprite(self, t):
        p = self.params
        elite = self.scale > 1.0
        rate = 7 if self.kind == 'bug' else (4 if self.kind == 'pirate' else 2.5)
        amp = 4 if self.kind == 'giant' else 8
        bob = abs(math.sin(t * rate + self.x)) * amp
        body = p['body']
        if elite:
            body = tuple(min(255, c + 40) for c in body)   # элита ярче
        return dict(x=self.x, y=self.y, size=p['size'] * (1.15 if elite else 1.0),
                    color=body, dark=p['dark'],
                    eyes=(255, 60, 60) if elite else p['eyes'],
                    kind=self.kind, bob=bob,
                    hp_ratio=max(0.0, self.hp / self.max_hp))


class Medkit:
    """Медиапак (зелёный ящик с белым крестом)."""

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


# обратная совместимость со старым кодом
Potion = Medkit


class WeaponPickup:
    """Ящик с оружием: подбираешь — получаешь weapon_id (1 pistol, 2 rifle, 3 shotgun)."""

    COLORS = {1: (200, 190, 120), 2: (120, 180, 255), 3: (255, 140, 70)}

    def __init__(self, x, y, weapon_id):
        self.x, self.y = x, y
        self.weapon_id = weapon_id
        self.taken = False

    def check_pickup(self, player):
        if not self.taken and math.hypot(player.x - self.x, player.y - self.y) < 0.45:
            self.taken = True
            return True
        return False

    def sprite(self, t):
        bob = math.sin(t * 3 + self.y * 2) * 5
        return dict(x=self.x, y=self.y, size=0.42,
                    color=self.COLORS[self.weapon_id], kind='crate', bob=bob)
