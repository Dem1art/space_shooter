# -*- coding: utf-8 -*-
"""3D-рендер через raycasting (Wolfsbane/Doom-подобный).

Почему raycasting, а не PyOpenGL/ursina:
  * гарантирует 60 FPS на любом ноутбуке (профессор точно не даст SSD :));
  * остаётся «чистым» pygame — как ты и просил;
  * даёт честную псевдо-3D картинку: перспектива, окклюзия спрайтов,
    разная высота стен за счёт положения камеры.

Алгоритм (DDA): из глаз игрока пускаем N лучей веером (FOV), для каждого
ищем ближайшую стену по сетке, рисуем вертикальную полосу высотой,
обратно пропорциональной дистанции. Спрайты (враги/зелья) проецируются
в ту же систему координат и рисуются с z-буфером по колонкам.

Камера может двигаться вверх/вниз (E/Q или присед C) — это «лифт»,
который показывает верх или низ стен.
"""
import math
import pygame

from . import settings as S
from .level import WALL_CHARS

_CHAR2ID = dict(WALL_CHARS)          # '#'->1, 'D'->2, 'P'->3, 'A'->4


class Renderer:
    def __init__(self, screen, grid):
        self.screen = screen
        self.grid = grid                      # список строк
        self.gw = len(grid[0])
        self.gh = len(grid)

        # внутреннее разрешение: число лучей <= MAX_RAYS
        self.ray_w = min(S.WIDTH, S.MAX_RAYS)
        self.scale_x = S.WIDTH / self.ray_w   # ширина полосы в экранных px
        self.horizon = S.HEIGHT // 2          # линия горизонта (камера без наклона)

        self.dir_len = 1.0
        self.plane_half = math.tan(math.radians(S.FOV) / 2.0)

        # кэш маленьких Surface под стены/спрайты
        self._wall_cache = {}
        self._floor_surf = self._make_floor()

    # --------------------------------------------------------- helpers
    def _cell(self, x, y):
        xi, yi = int(x), int(y)
        if 0 <= xi < self.gw and 0 <= yi < self.gh:
            return self.grid[yi][xi]
        return '#'

    def is_wall(self, x, y):
        return self._cell(x, y) in _CHAR2ID

    def _make_floor(self):
        surf = pygame.Surface((S.WIDTH, S.HEIGHT - self.horizon))
        h = surf.get_height()
        for i in range(h):
            t = i / max(1, h - 1)
            c = tuple(int(a + (b - a) * t) for a, b in zip(S.FLOOR_TOP, S.FLOOR_BOT))
            pygame.draw.line(surf, c, (0, i), (S.WIDTH, i))
        return surf

    def wall_surface(self, color_id, height, shade):
        """Вертикальная полоса стены нужной высоты с затемнением."""
        key = (color_id, height, shade)
        surf = self._wall_cache.get(key)
        if surf is None:
            base = S.WALL_COLORS[color_id]
            col = tuple(max(0, min(255, int(c * shade))) for c in base)
            surf = pygame.Surface((max(1, round(self.scale_x) + 1), height))
            surf.fill(col)
            # лёгкая «кладка»: тёмная линия сверху/снизу полосы
            top = tuple(max(0, c - 25) for c in col)
            pygame.draw.line(surf, top, (0, 0), (surf.get_width(), 0))
            if len(self._wall_cache) > 4000:
                self._wall_cache.clear()
            self._wall_cache[key] = surf
        return surf

    # ------------------------------------------------------ raycasting
    def cast(self, px, py, angle):
        """DDA. Возвращает (dist, tex_id, side, hitx, hity) для одного луча."""
        rdx, rdy = math.cos(angle), math.sin(angle)
        mapx, mapy = int(px), int(py)
        ddx = abs(1.0 / rdx) if rdx else 1e30
        ddy = abs(1.0 / rdy) if rdy else 1e30
        if rdx < 0:
            stepx, sidex = -1, (px - mapx) * ddx
        else:
            stepx, sidex = 1, (mapx + 1.0 - px) * ddx
        if rdy < 0:
            stepy, sidey = -1, (py - mapy) * ddy
        else:
            stepy, sidey = 1, (mapy + 1.0 - py) * ddy

        side, hit = 0, 0
        for _ in range(96):                    # защита от бесконечного цикла
            if sidex < sidey:
                sidex += ddx
                mapx += stepx
                side = 0
            else:
                sidey += ddy
                mapy += stepy
                side = 1
            cell = self._cell(mapx + 0.5, mapy + 0.5)
            if cell in _CHAR2ID:
                hit = _CHAR2ID[cell]
                break
        if not hit:
            return None
        dist = (sidex - ddx) if side == 0 else (sidey - ddy)
        # точка попадания (для цвета стороны)
        hx = px + rdx * dist
        hy = py + rdy * dist
        return dist, hit, side, hx, hy

    # ------------------------------------------------------- main draw
    def render_world(self, cam):
        """cam: dict(px, py, angle, eye) — eye в диапазоне 0..1 (высота глаз)."""
        px, py, ang, eye = cam['px'], cam['py'], cam['angle'], cam['eye']
        scr = self.screen
        wall_h_full = S.HEIGHT               # стена во всю высоту экрана на dist=1

        # фон: потолок + градиент пола
        scr.fill(S.CEIL_COLOR)
        scr.blit(self._floor_surf, (0, self.horizon))

        center_ray = self.cast(px, py, ang)  # для тумана у ног не нужен, но дёшево
        depth_buf = [float('inf')] * self.ray_w

        half = self.plane_half
        for i in range(self.ray_w):
            camera_x = 2.0 * i / (self.ray_w - 1) - 1.0     # -1 .. 1
            ray_ang = ang + math.atan(camera_x * half)
            res = self.cast(px, py, ray_ang)
            if res is None:
                continue
            dist, tex, side, _, _ = res
            perp = dist * math.cos(ray_ang - ang)           # против fish-eye
            if perp < 0.05:
                perp = 0.05
            depth_buf[i] = perp

            line_h = int(wall_h_full / perp)
            # смещение горизонта из-за высоты глаз: eye=0.5 -> центр экрана
            shift = (eye - 0.5) * 2.0 * wall_h_full
            cy = self.horizon + shift
            top = int(cy - line_h / 2.0)
            if line_h < 2:
                continue

            shade = 1.0 / (1.0 + perp * 0.16)
            if side == 1:
                shade *= 0.72                               # боковые грани темнее
            shade = max(0.12, min(1.0, shade))
            h = min(line_h, S.HEIGHT * 3)
            surf = self.wall_surface(tex, h, round(shade, 2))
            sw = surf.get_width()
            x = int(i * self.scale_x) - sw // 2
            scr.blit(surf, (x, top))

        return depth_buf, wall_h_full

    # -------------------------------------------------- проекция точек
    def project(self, cam, wx, wy):
        """Мировые координаты -> (экран.x, dist). None если позади."""
        dx, dy = wx - cam['px'], wy - cam['py']
        ang = math.atan2(dy, dx) - cam['angle']
        # нормализация в (-pi, pi]
        ang = (ang + math.pi) % (2 * math.pi) - math.pi
        dist = math.hypot(dx, dy)
        if abs(ang) > math.radians(S.FOV) * 0.75:
            return None                                     # вне поля зрения
        camera_x = math.tan(ang) / self.plane_half          # -1..1 по ширине
        return (camera_x + 1) / 2.0 * self.ray_w * self.scale_x, dist, ang

    def render_sprites(self, cam, depth_buf, sprites):
        """sprites: список dict(x, y, size(клетки), color, hp_ratio|None, bob)."""
        wall_h_full = S.HEIGHT
        items = []
        for sp in sprites:
            pr = self.project(cam, sp['x'], sp['y'])
            if pr is None:
                continue
            sx, dist, _ = pr
            items.append((dist, sx, sp))
        items.sort(key=lambda t: -t[0])                     # дальние первыми

        shift = (cam['eye'] - 0.5) * 2.0 * wall_h_full
        for dist, sx, sp in items:
            perp = max(dist, 0.1)                           # без поправки: спрайты в центрах клеток
            full_h = wall_h_full / perp * sp.get('size', 0.8)
            if full_h > 6000:                               # слишком близко — не рисуем
                continue
            base_y = self.horizon + shift + full_h / 2.0    # ноги на полу
            bob = sp.get('bob', 0.0)
            w = int(full_h * 0.7)
            h = int(full_h)
            if h < 3 or w < 2:
                continue
            left = int(sx - w / 2)
            # ---- z-буфер по колонкам: не рисуем то, что за стеной
            seg_start = None
            col0 = max(0, left)
            col1 = min(S.WIDTH, left + w)
            for x in range(col0, col1 + 1):
                visible = x < col1 and depth_buf[min(self.ray_w - 1, int(x / self.scale_x))] > perp
                if visible and seg_start is None:
                    seg_start = x
                elif not visible and seg_start is not None:
                    self._draw_sprite_part(sp, seg_start, x, sx, base_y,
                                           w, h, perp, bob)
                    seg_start = None

    def _draw_sprite_part(self, sp, x0, x1, sx, base_y, w, h, dist, bob):
        """Рисует видимую часть спрайта (человек/зелье) как простую фигуру."""
        scr = self.screen
        shade = 1.0 / (1.0 + dist * 0.16)
        shade = max(0.15, min(1.0, shade))
        color = tuple(max(0, min(255, int(c * shade))) for c in sp['color'])
        y_top = int(base_y - h + bob)
        rect = pygame.Rect(x0, y_top, x1 - x0, h)
        kind = sp.get('kind', 'body')

        if kind == 'potion':
            body = pygame.Rect(0, 0, max(2, int(w * 0.5)), max(3, int(h * 0.55)))
            body.center = (int(sx), int(base_y - h * 0.28 + bob))
            body = body.clip(rect)
            if body.w > 0:
                pygame.draw.rect(scr, color, body, border_radius=max(1, body.w // 4))
                cork = pygame.Rect(0, 0, max(1, body.w // 3), max(2, int(h * 0.12)))
                cork.midbottom = body.midtop
                pygame.draw.rect(scr, (120, 80, 40), cork.clip(rect))
            return

        # ------ гуманоид: тело + голова + глаза
        bw = max(2, int((x1 - x0)))
        body = pygame.Rect(x0, int(base_y - h * 0.72 + bob), bw, int(h * 0.72))
        pygame.draw.rect(scr, color, body.clip(rect))
        hr = max(2, int(w * 0.18))
        head = pygame.Rect(0, 0, hr * 2, hr * 2)
        head.center = (int(sx), int(base_y - h * 0.82 + bob))
        pygame.draw.circle(scr, color, head.center, hr)
        # светящиеся глаза — читаемость врага издалека
        if sp.get('eyes'):
            er = max(1, hr // 3)
            ec = tuple(min(255, c + 120) for c in sp['eyes'])
            for off in (-hr // 2, hr - hr // 2):
                pygame.draw.circle(scr, ec, (head.centerx + off, head.centery - er), er)
        # полоска HP над головой
        hp = sp.get('hp_ratio')
        if hp is not None and hp < 1.0 and bw > 12:
            bar = pygame.Rect(x0, y_top - 6, bw, 4)
            pygame.draw.rect(scr, (40, 40, 40), bar)
            fill = pygame.Rect(x0, y_top - 6, int(bw * hp), 4)
            pygame.draw.rect(scr, S.RED, fill)
