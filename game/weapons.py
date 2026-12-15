# -*- coding: utf-8 -*-
"""Оружие главного героя (рогалик: находится по ходу забега).

  0 кулаки/приклад — всегда есть, слабый;
  1 пистолет      — стартовый дроп на космодроме;
  2 винтовка      — быстрый урон, точная;
  3 дробовик      — 5 картечин веером, ближний бой.

Стрельба реализована hitscan: проверяем луч до ближайшей стены и
врагов в узком угловом допуске — дёшево и точно для raycasting-движка.
"""
import math

from . import settings as S


def fire(player, enemies, rnd, pellets=None):
    """Возвращает список врагов, получивших попадание."""
    w = S.WEAPONS[player.weapon] if player.weapon in S.WEAPONS else S.WEAPONS[0]
    n = pellets or w['pellets']
    spread = math.radians(w['spread'])
    rng_max = w['range']
    # дистанция до стены по направлению взгляда
    wall_d = _ray_wall(rnd, player.x, player.y, player.angle, rng_max)
    hits = []
    for _ in range(n):
        a = player.angle + (rng_uniform(-spread, spread) if n > 1 else 0.0)
        best, best_d = None, min(wall_d, rng_max)
        for e in enemies:
            if not e.alive or e in best_hits_done(hits):
                pass
            dx, dy = e.x - player.x, e.y - player.y
            d = math.hypot(dx, dy)
            if d > best_d or d < 0.05:
                continue
            diff = (math.atan2(dy, dx) - a + math.pi) % math.tau - math.pi
            hit_ang = math.atan2(e.params.get('hit_r', 0.45), d)
            if abs(diff) < max(hit_ang, math.radians(1.5)):
                best, best_d = e, d
        if best is not None and best not in [h for h, _ in hits]:
            hits.append((best, w['dmg']))
    return hits


def best_hits_done(hits):
    return set()          # helper no-op (оставлен для читаемости)


def rng_uniform(a, b):
    import random
    return random.uniform(a, b)


def _ray_wall(rnd, px, py, ang, maxd):
    """Грубый рейкаст по сетке: дистанция до первой стены."""
    step = 0.08
    d = step
    while d < maxd:
        if rnd.is_wall(px + math.cos(ang) * d, py + math.sin(ang) * d):
            return d - step
        d += step
    return maxd
