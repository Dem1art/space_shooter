# -*- coding: utf-8 -*-
"""Главный цикл рогалика «ПОСЛЕДНИЙ РУБЕЖ»: 3 локации, хроно-якорь.

Запуск:  python main.py   (из корня проекта)

Состояния: menu -> intro -> play -> (dead | transition) -> ... -> ending

Сюжетная механика рогалика:troфейное устройство с убитого инопланетянина —
хроно-якорь. При смерти герой возвращается к сохранённой временной точке:
убитые враги остаются мёртвыми, подобранное сохраняется, но часть подкреплений
прибывает и усиливается (защита от гринда). Якорь ставится автоматически при
входе на локацию и вручную клавишей F (кулдаун ANCHOR_INTERVAL), и пишется в
save.json рядом с проектом.
"""
import json
import math
import os
import random
import time
import pygame

from . import settings as S
from .levels import LEVELS, parse
from .renderer import Renderer
from .entities import Player, Enemy, Medkit, WeaponPickup
from .weapons import fire
from .ui import UI


class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(S.TITLE)
        self.screen = pygame.display.set_mode((S.WIDTH, S.HEIGHT))
        self.clock = pygame.time.Clock()
        self.ui = UI()
        self.state = 'menu'          # menu|intro|play|dead|transition|ending
        self.t = 0.0
        self.msg = ["", 0.0]
        self.run_seed = int(time.time()) % 100000   # рогалик: свой забег
        self.anchor = None           # состояние сохранённой временной точки
        self.anchor_cd = 0.0
        self.level_idx = 0
        self.intro_timer = 0.0
        self.transition_timer = 0.0
        self.player = None
        self.new_run()

    # ------------------------------------------------------ забег/локации
    def new_run(self):
        """Новый забег: новый сид, первая локация, первый якорь."""
        self.run_seed = int(time.time() * 1000) % 1000000
        self.level_idx = 0
        self.anchor = None
        self.load_level(0)
        self.save_anchor()

    def load_level(self, idx):
        """Грузит локацию idx: с нуля или из хроно-якоря."""
        self.level_idx = idx
        defn = LEVELS[idx]
        data = parse(defn, run_seed=self.run_seed)
        self.grid = data['grid']
        self.rnd = Renderer(self.screen, self.grid, palette=vars(defn))
        self.level_def = defn
        self.altar = data['altar']
        self.portal = data['portal']
        self.portal_open = False
        self.mouse_locked = False
        kind = defn.enemy_kind

        a = self.anchor if (self.anchor and self.anchor.get('level') == idx) else None
        dead = set(tuple(v) for v in a['dead']) if a else set()
        taken = set(tuple(v) for v in a['taken']) if a else set()
        boost = a.get('boost', 1.0) if a else 1.0

        if a:
            p = a['player']
            self.player = Player(p['x'], p['y'])
            self.player.angle = p['angle']
            self.player.hp = p['hp']
            self.player.weapon = p['weapon']
            self.player.deaths = p.get('deaths', 0)
        else:
            keep = self.player
            self.player = Player(*data['start'])
            self.player.angle = defn.start_angle
            # оружие остаётся с героем между локациями (и после сброса тоже)
            self.player.weapon = keep.weapon if keep else 1

        # ---- враги: обычные + элитные; мёртвые из якоря остаются мёртвыми,
        #      но после сброса время линии добавляет усиленное подкрепление
        rr = random.Random(self.run_seed * 7 + idx)
        self.enemies = []
        for (x, y) in data['enemies']:
            if (round(x, 2), round(y, 2)) in dead:
                e = Enemy(x, y, kind)
                e.alive = False
            elif boost > 1.0 and rr.random() < 0.45:
                e = Enemy(x, y, kind, scale=boost)     # прибывшее подкрепление
            else:
                e = Enemy(x, y, kind)
            self.enemies.append(e)
        for (x, y) in data['elites']:
            e = Enemy(x, y, kind, scale=1.6)
            if (round(x, 2), round(y, 2)) in dead:
                e.alive = False
            self.enemies.append(e)

        self.medkits = [Medkit(*c) for c in data['pickups']]
        for m in self.medkits:
            if (round(m.x, 2), round(m.y, 2)) in taken:
                m.taken = True
        self.crates = [WeaponPickup(x, y, wid) for (x, y, wid) in data['weapons']]
        for c in self.crates:
            if (round(c.x, 2), round(c.y, 2)) in taken:
                c.taken = True

        self.projectiles = []
        if a and all(not e.alive for e in self.enemies):
            self.portal_open = True                    # дверь уже открыта во времени
            self._open_door()

    # ------------------------------------------------------- хроно-якорь
    def save_anchor(self):
        prev_boost = self.anchor.get('boost', 1.0) if self.anchor else 1.0
        self.anchor = dict(
            level=self.level_idx,
            player=dict(x=self.player.x, y=self.player.y,
                        angle=self.player.angle, hp=self.player.hp,
                        weapon=self.player.weapon, deaths=self.player.deaths),
            dead=[(round(e.x, 2), round(e.y, 2)) for e in self.enemies if not e.alive],
            taken=[(round(m.x, 2), round(m.y, 2)) for m in self.medkits if m.taken] +
                  [(round(c.x, 2), round(c.y, 2)) for c in self.crates if c.taken],
            boost=min(2.2, prev_boost + 0.15),
        )
        try:
            path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                S.SAVE_PATH)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.anchor, f, ensure_ascii=False)
        except OSError:
            pass      # нет прав на запись — играем без файла сохранения

    def respawn_from_anchor(self):
        """Смерть -> возврат к сохранённой временной точке (хроно-устройство)."""
        deaths = self.anchor['player'].get('deaths', 0) + 1
        self.load_level(self.anchor['level'])
        self.player.deaths = deaths
        self.anchor['player']['deaths'] = deaths
        self.state = 'play'
        self._lock_mouse(True)
        self._set_msg("Хроно-якорь активирован. Время сброшено.", 2.5)

    # ------------------------------------------------------------ ввод
    def handle_events(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    if self.state == 'play':
                        self.state = 'menu'
                        self._lock_mouse(False)
                    elif self.state in ('intro', 'transition'):
                        self._skip_cinematic()
                    else:
                        return False
                if self.state in ('menu', 'dead', 'ending') and ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self._start()
                if self.state in ('intro', 'transition') and ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self._skip_cinematic()
                if self.state == 'play':
                    if ev.key == pygame.K_f and self.anchor_cd <= 0:
                        self.save_anchor()
                        self.anchor_cd = S.ANCHOR_INTERVAL
                        self._set_msg("Хроно-якорь установлен")
                    if ev.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                        wid = ev.key - pygame.K_1
                        if wid <= self.player.weapon:
                            self.player.weapon = wid
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if self.state == 'play':
                    if not self.mouse_locked:
                        self._lock_mouse(True)
                    self.shoot()
                elif self.state in ('menu', 'dead', 'ending'):
                    self._start()
                else:
                    self._skip_cinematic()
        return True

    def _start(self):
        if self.state == 'dead':
            self.respawn_from_anchor()
            return
        if self.state == 'ending':
            self.new_run()
        elif self.level_def is None:          # из главного меню — начинаем забег заново
            self.new_run()
        self.state = 'intro'
        self.intro_timer = 0.0

    def _skip_cinematic(self):
        if self.state == 'intro':
            self.state = 'play'
            self._lock_mouse(True)
        elif self.state == 'transition':
            self._enter_next_level()

    def _lock_mouse(self, on):
        self.mouse_locked = on
        pygame.mouse.set_visible(not on)
        pygame.event.set_grab(on)

    # ------------------------------------------------------- боевая логика
    def shoot(self):
        p = self.player
        w = S.WEAPONS.get(p.weapon, S.WEAPONS[0])
        if p.attack_t > 0:
            return
        p.attack_t = w['cd']
        hits = fire(p, self.enemies, self.rnd)
        if hits:
            for e, dmg in hits:
                e.hp -= dmg
                e.hit_flash = 0.15
                if e.hp <= 0:
                    e.alive = False
            self._set_msg(f"{w['name']}: попадание x{len(hits)}", 0.7)
        self._check_clear()

    def _check_clear(self):
        if all(not e.alive for e in self.enemies) and not self.portal_open:
            self.portal_open = True
            self._open_door()
            name = ("ШЛЮЗ ОТКРЫТ — садись на «Зарю»!" if self.level_idx == 0 else
                    "ДОСТУП К МОСТИКУ ОТКРЫТ!" if self.level_idx == 1 else
                    "Гиганты пали. Иди к алтарю племени.")
            self._set_msg(name, 3.0)

    def _open_door(self):
        if self.portal is not None:
            self.rnd.open_cell(*self.portal)

    def _set_msg(self, text, time_left=1.6):
        self.msg = [text, time_left]

    # -------------------------------------------------------------- update
    def update(self, dt):
        p = self.player
        keys = pygame.key.get_pressed()

        if self.mouse_locked:
            mx, _ = pygame.mouse.get_rel()
            p.angle += mx * 0.0022
        if keys[pygame.K_LEFT] or keys[pygame.K_j]:
            p.angle -= math.radians(S.TURN_SPEED) * dt
        if keys[pygame.K_RIGHT] or keys[pygame.K_l]:
            p.angle += math.radians(S.TURN_SPEED) * dt

        speed = S.MOVE_SPEED / S.TILE
        fx, fy = math.cos(p.angle), math.sin(p.angle)
        sx, sy = -fy, fx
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

        target = S.CROUCH_EYE if p.crouch else S.EYE_HEIGHT
        if keys[pygame.K_e]:
            target = min(0.95, target + 0.35)
        if keys[pygame.K_q]:
            target = max(0.05, target - 0.35)
        p.eye += (target - p.eye) * min(1.0, dt * 10)

        p.attack_t = max(0.0, p.attack_t - dt)
        p.invuln = max(0.0, p.invuln - dt)
        self.anchor_cd = max(0.0, self.anchor_cd - dt)
        self.msg[1] = max(0.0, self.msg[1] - dt)

        # автоогонь винтовки, пока зажата ЛКМ
        if self.mouse_locked and pygame.mouse.get_pressed()[0] and p.weapon == 2:
            self.shoot()

        hurt = False
        for e in self.enemies:
            e.update(dt, self.rnd, p, self.projectiles)
            if e.touch_damage(p):
                hurt = True
        if hurt:
            p.hurt_flash = True                       # только что получили урон -> вспышка
        else:
            p.hurt_flash = getattr(p, 'hurt_flash', False) and p.invuln > 0.6
        if hurt:
            self._set_msg("Принято повреждение!", 1.0)

        for pr in list(self.projectiles):
            pr.update(dt, self.rnd, p)
            if not pr.alive:
                self.projectiles.remove(pr)

        for m in self.medkits:
            if m.check_pickup(p):
                self._set_msg(f"+{S.PICKUP_HEAL} HP (медиапак)")
        for c in self.crates:
            if c.check_pickup(p):
                p.weapon = max(p.weapon, c.weapon_id)
                self._set_msg(f"Найдено: {S.WEAPONS[c.weapon_id]['name']} (клавиши 1-{c.weapon_id})")

        if p.hp <= 0:
            self.state = 'dead'
            self._lock_mouse(False)
            return

        # цель локации: шлюз P (1-2) или алтарь A (3), только после зачистки
        if not self.portal_open:
            goal_cell = None
        elif self.level_idx == 2:
            goal_cell = self.altar
        else:
            goal_cell = self.portal
        if goal_cell is not None:
            gx, gy = goal_cell[0] + 0.5, goal_cell[1] + 0.5
            near = any(math.hypot(p.x - cx, p.y - cy) < 0.45 for cx, cy in
                       ((gx, gy), (gx - 0.9, gy), (gx + 0.9, gy),
                        (gx, gy - 0.9), (gx, gy + 0.9)))
            if near:
                self._finish_level()

    def _finish_level(self):
        self._lock_mouse(False)
        if self.level_idx >= len(LEVELS) - 1:
            self.state = 'ending'
        else:
            self.state = 'transition'
            self.transition_timer = 0.0

    def _enter_next_level(self):
        self.anchor = None               # новый этап — новый хроно-якорь
        self.load_level(self.level_idx + 1)
        self.save_anchor()
        self.state = 'intro'
        self.intro_timer = 0.0

    # ---------------------------------------------------------------- draw
    def render_scene(self):
        cam = dict(px=self.player.x, py=self.player.y,
                   angle=self.player.angle, eye=self.player.eye)
        depth_buf, _ = self.rnd.render_world(cam)
        sprites = [e.sprite(self.t) for e in self.enemies if e.alive]
        sprites += [m.sprite(self.t) for m in self.medkits if not m.taken]
        sprites += [c.sprite(self.t) for c in self.crates if not c.taken]
        sprites += [pr.sprite(self.t) for pr in self.projectiles]
        self.rnd.render_sprites(cam, depth_buf, sprites)
        self.ui.draw_hud(self.screen, self.player, self.t, self.msg,
                         self.altar, self.portal_open, self.level_def,
                         self.anchor_cd)
        self.ui.minimap(self.screen, self.grid, self.player, self.enemies)

    def draw(self):
        self.render_scene()
        if self.state == 'dead':
            self.ui.overlay(self.screen,
                            [("ВРЕМЕННАЯ ЛИНИЯ СБРОШЕНА", True),
                             (f"Хроно-якорь вернёт тебя к точке "
                              f"(смертей в забеге: {self.player.deaths})", False)],
                            "Enter/клик — вернуться к якорю | Esc — выход")
        elif self.state == 'ending':
            self.ui.overlay(self.screen,
                            [("ПОСЛЕДНИЙ РУБЕЖ ПРОЙДЕН", True),
                             ("По обычаю гигантов ты стал их правителем,", False),
                             ("но пришёл с миром — и народ это принял.", False),
                             ("Земля потеряна. Новый дом найден.", False)],
                            "Enter — новый забег | Esc — выход")

    def draw_menu(self):
        self.screen.fill(S.BLACK)
        cam = dict(px=self.player.x, py=self.player.y, angle=self.t * 0.3,
                   eye=S.EYE_HEIGHT)
        depth_buf, _ = self.rnd.render_world(cam)
        sprites = [e.sprite(self.t) for e in self.enemies if e.alive]
        self.rnd.render_sprites(cam, depth_buf, sprites)
        self.ui.overlay(self.screen,
                        [("ПОСЛЕДНИЙ РУБЕЖ", True),
                         ("Рогалик: 3 локации • хроно-якорь вместо permadeath", False),
                         ("Космодром → Корабль → Планета", False)],
                        "Enter/клик — начать забег | WASD+мышь | ЛКМ — огонь | F — якорь")

    def draw_intro(self):
        defn = self.level_def
        self.ui.cinematic(self.screen, defn.name, defn.intro,
                          "Enter/клик — далее", self.intro_timer)

    def draw_transition(self):
        self.ui.cinematic(self.screen, "ПРОДОЛЖЕНИЕ СЛЕДУЕТ…",
                          [self.level_def.outro],
                          "Enter/клик — далее", self.transition_timer)

    # ------------------------------------------------------------- loop
    def run(self):
        running = True
        while running:
            dt = min(0.05, self.clock.tick(S.FPS) / 1000.0)
            self.t += dt
            running = self.handle_events()

            if self.state == 'menu':
                self.draw_menu()
            elif self.state == 'intro':
                self.intro_timer += dt
                self.draw_intro()
                if self.intro_timer > 12:
                    self._skip_cinematic()
            elif self.state == 'transition':
                self.transition_timer += dt
                self.draw_transition()
                if self.transition_timer > 8:
                    self._enter_next_level()
            else:
                if self.state == 'play':
                    self.update(dt)
                self.draw()

            pygame.display.flip()
        pygame.quit()


def run():
    Game().run()
