# -*- coding: utf-8 -*-
"""Автотест рогалика без экрана (SDL dummy).

Проверяет полный цикл: 3 локации, стрельбу, смерть->хроно-якорь, финал.
Запуск:  python smoke_test.py
"""
import math
import os
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from game.main import Game
from game.levels import LEVELS
from game import settings as S


def walk(g, seconds, toward=None):
    """Идти вперёд n секунд (или к клетке), обновляя мир."""
    frames = int(seconds * 60)
    for _ in range(frames):
        if toward is not None:
            dx, dy = toward[0] - g.player.x, toward[1] - g.player.y
            g.player.angle = math.atan2(dy, dx)
        fx, fy = math.cos(g.player.angle), math.sin(g.player.angle)
        g.player.try_move(g.rnd, fx * 0.045, fy * 0.045)
        g.t += 1 / 60
        g.update(1 / 60)
        if g.state != 'play':
            return


def kill_all(g):
    """Читерская зачистка: стреляем по каждому живому врагу до смерти."""
    guard = 0
    while any(e.alive for e in g.enemies) and guard < 500:
        guard += 1
        e = next(x for x in g.enemies if x.alive)
        # ставим врага прямо перед игроком для гарантированного hitscan
        ang = g.player.angle
        e.x = g.player.x + math.cos(ang) * 2.0
        e.y = g.player.y + math.sin(ang) * 2.0
        g.player.attack_t = 0
        g.shoot()
    return g.portal_open


def approach(g, cell):
    """Телепорт в клетку рядом с целью + шаг внутрь через try_move."""
    tx, ty = cell[0] + 0.5, cell[1] + 0.5
    for (cx, cy) in ((tx, ty + 0.9), (tx, ty - 0.9), (tx + 0.9, ty), (tx - 0.9, ty)):
        if not g.rnd.is_wall(cx, cy):
            g.player.x, g.player.y = cx, cy
            g.player.angle = math.atan2(ty - cy, tx - cx)
            for _ in range(30):
                fx, fy = math.cos(g.player.angle), math.sin(g.player.angle)
                g.player.try_move(g.rnd, fx * 0.05, fy * 0.05)
                g.t += 1 / 60
                g.update(1 / 60)
                if g.state != 'play':
                    return
            return


def main():
    t0 = time.time()
    g = Game()
    g._lock_mouse(False)
    assert len(LEVELS) == 3, "локаций должно быть 3"

    results = []

    # ---------- ЛОКАЦИЯ 1: космодром, жуки ----------
    g.state = 'play'
    assert g.level_def.enemy_kind == 'bug'
    assert isinstance(g.player.weapon, int) and g.player.weapon >= 1
    n_before = sum(e.alive for e in g.enemies)
    # проверка урона от огня
    hp0 = g.player.hp
    g.player.invuln = 0
    e = next(x for x in g.enemies if x.alive)
    e.x, e.y = g.player.x + 0.5, g.player.y
    hurt = e.touch_damage(g.player)
    results.append(("урон жука", hurt and g.player.hp < hp0))
    # стрельба: элита и обычные падают
    g.player.weapon = 2
    cleared = kill_all(g)
    results.append(("локация 1 зачищена", cleared))
    # цель — подойти к открытому шлюзу P
    approach(g, g.portal)
    results.append(("переход на локацию 2", g.state == 'transition'))
    g._enter_next_level()
    results.append(("intro локации 2", g.state == 'intro'))
    g._skip_cinematic()

    # ---------- ЛОКАЦИЯ 2: корабль, пираты (стреляют снарядами) ----------
    assert g.level_def.enemy_kind == 'pirate'
    g.projectiles.clear()
    e = next(x for x in g.enemies if x.alive)
    e.x, e.y = g.player.x + 3, g.player.y
    e.shoot_cd = 0
    e.update(1 / 60, g.rnd, g.player, g.projectiles)
    results.append(("пират выстрелил", len(g.projectiles) == 1))
    results.append(("винтовка сохранена", g.player.weapon == 2))
    cleared = kill_all(g)
    results.append(("локация 2 зачищена", cleared))
    approach(g, g.portal)
    results.append(("переход на локацию 3", g.state == 'transition'))
    g._enter_next_level()
    g._skip_cinematic()

    # ---------- ЛОКАЦИЯ 3: планета, гиганты ----------
    assert g.level_def.enemy_kind == 'giant'
    giant = next(x for x in g.enemies if x.alive)
    results.append(("гигант выше героя", giant.params['size'] >= 2.0))
    # смерть -> хроно-якорь
    anchor_pos = (g.anchor['player']['x'], g.anchor['player']['y'])
    g.save_anchor()
    g.player.hp = 1
    g.player.invuln = 0
    gg = next(x for x in g.enemies if x.alive)
    gg.x, gg.y = g.player.x + 0.4, g.player.y
    gg.touch_damage(g.player)
    g.update(1 / 60)
    results.append(("смерть -> экран сброса", g.state == 'dead'))
    g.respawn_from_anchor()
    results.append(("возврат к якорю", abs(g.player.x - g.anchor['player']['x']) < 0.01
                    and g.player.deaths >= 1))
    # зачистка и финал через алтарь
    g.player.weapon = 3
    cleared = kill_all(g)
    results.append(("локация 3 зачищена", cleared))
    approach(g, g.altar)
    results.append(("ФИНАЛ игры", g.state == 'ending'))

    # ---------- кадры/рендер ----------
    g.load_level(0)
    g.state = 'play'
    for i in range(300):
        g.t += 1 / 60
        g.player.angle += 0.02
        g.update(1 / 60)
        g.draw()
        pygame.display.flip()
    pygame.image.save(g.screen, "shot_game.png")
    g.state = 'menu'; g.draw_menu(); pygame.display.flip()
    pygame.image.save(g.screen, "shot_menu.png")
    g.state = 'intro'; g.intro_timer = 3; g.draw_intro(); pygame.display.flip()
    pygame.image.save(g.screen, "shot_intro.png")
    results.append(("рендер 300 кадров без падения", True))

    ok = all(v for _, v in results)
    for name, v in results:
        print(f"  [{'OK' if v else 'FAIL'}] {name}")
    print(f"\n{'SMOKE PASS' if ok else 'SMOKE FAIL'} "
          f"({time.time() - t0:.1f}s)")
    pygame.quit()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
