# -*- coding: utf-8 -*-
"""Автотест без экрана (SDL dummy): 600 кадров игры + скриншоты."""
import os, sys, time
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from game.main import Game
from game import settings as S

g = Game()
g.state = 'play'
g._lock_mouse(False)

t0 = time.time()
for i in range(600):
    dt = 1 / 60
    g.t += dt
    # симулируем «игрока»: идём вперёд и крутимся
    g.player.angle += 0.01
    fx, fy = __import__("math").cos(g.player.angle), __import__("math").sin(g.player.angle)
    g.player.try_move(g.rnd, fx * 0.02, fy * 0.02)
    if i % 50 == 0:
        g.attack()
    g.update(dt)
    g.draw()
    pygame.display.flip()

elapsed = time.time() - t0
print(f"OK frames=600 elapsed={elapsed:.2f}s avg_fps={600/elapsed:.0f}")
print(f"player pos=({g.player.x:.2f},{g.player.y:.2f}) hp={g.player.hp} eye={g.player.eye:.2f}")
print(f"enemies alive={sum(e.alive for e in g.enemies)} potions left={sum(not p.taken for p in g.potions)}")

# скриншоты состояний
pygame.image.save(g.screen, "/workspace/shot_game.png")
g.state = 'menu'; g.draw_menu(); pygame.display.flip()
pygame.image.save(g.screen, "/workspace/shot_menu.png")
g.state = 'dead'; g.player.hp = 0; g.draw(); pygame.display.flip()
pygame.image.save(g.screen, "/workspace/shot_dead.png")
print("screenshots saved")
pygame.quit()
