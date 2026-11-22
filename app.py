import sys
import math
import random
from typing import List, Tuple, Optional

from PySide6.QtCore import Qt, QTimer, QPointF, QElapsedTimer, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QRadialGradient, QLinearGradient,
    QPolygonF, QPaintEvent, QPainterPath, QFont,
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QSlider, QLabel, QPushButton,
    QGridLayout,
)

# ───────────────────── helpers ─────────────────────

def ease_in_out_cubic(t: float) -> float:
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def blend(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t, 0.0, 1.0)
    return QColor(
        int(a.red()   * (1 - t) + b.red()   * t),
        int(a.green() * (1 - t) + b.green() * t),
        int(a.blue()  * (1 - t) + b.blue()  * t),
    )

# ───────────────────── background ─────────────────────

class CityBackground:
    def __init__(self, w: int, h: int):
        self.layers = []
        for layer_idx in range(4):
            depth = 0.2 + layer_idx * 0.25
            buildings = []
            x = -50
            while x < w + 50:
                bw = random.randint(30, 100) + layer_idx * 10
                bh = random.randint(60, 300) + layer_idx * 50
                win_rows = random.randint(4, 16)
                win_cols = random.randint(2, 6)
                windows = []
                for r in range(win_rows):
                    for c in range(win_cols):
                        if random.random() < 0.6:
                            windows.append((c, r, random.choice([
                                QColor(255, 200, 0, int(60 + layer_idx * 30)),
                                QColor(0, 240, 255, int(60 + layer_idx * 30)),
                                QColor(255, 60, 160, int(50 + layer_idx * 30))
                            ])))
                buildings.append({
                    "x": x, "w": bw, "h": bh,
                    "win_size": 3 + layer_idx,
                    "win_pad": 5 + layer_idx * 2,
                    "windows": windows
                })
                x += bw + random.randint(5, 20)
            base_y = h - 80 + layer_idx * 30
            self.layers.append({
                "depth": depth,
                "color": QColor(int(5+depth*15), int(8+depth*15), int(15+depth*25)),
                "buildings": buildings,
                "base_y": base_y
            })

    def draw(self, qp: QPainter, w: int, h: int):
        for layer in self.layers:
            qp.setPen(Qt.NoPen)
            qp.setBrush(layer["color"])
            for b in layer["buildings"]:
                bx = b["x"]
                by = layer["base_y"] - b["h"]
                qp.drawRect(QRectF(bx, by, b["w"], b["h"]))
                for c, r, wc in b["windows"]:
                    wx = bx + b["win_pad"] + c * (b["win_size"] + 4)
                    wy = by + b["win_pad"] + r * (b["win_size"] + 4)
                    qp.setBrush(wc)
                    qp.drawRect(QRectF(wx, wy, b["win_size"], b["win_size"]))
                qp.setBrush(layer["color"])

# ───────────────────── level model ─────────────────────

class Level:
    def __init__(self, y: float, width: int):
        self.y = y
        self.segments: List[Tuple[float, float]] = []
        # Generate 2 to 4 segments per floor
        x = 40.0
        while x < width - 40.0:
            seg_w = random.uniform(200, 400)
            end_x = min(x + seg_w, width - 40.0)
            self.segments.append((x, end_x))
            x = end_x + random.uniform(80, 150) # Gap size
        if not self.segments or self.segments[-1][1] < width - 40.0:
             self.segments.append((x, width - 40.0))

# ───────────────────── effects ─────────────────────

class Shockwave:
    __slots__ = ("x", "y", "radius", "max_radius", "color", "life", "max_life")
    def __init__(self, x: float, y: float, color: QColor, max_r: float = 80.0):
        self.x = x
        self.y = y
        self.radius = 5.0
        self.max_radius = max_r
        self.color = QColor(color)
        self.life = 1.0
        self.max_life = 1.0

    def step(self, dt: float) -> None:
        self.radius += (self.max_radius - self.radius) * dt * 4.0
        self.life -= dt * 2.0

    def draw(self, qp: QPainter) -> None:
        if self.life <= 0: return
        alpha = int(200 * (self.life / self.max_life))
        c = QColor(self.color); c.setAlpha(alpha)
        qp.setPen(QPen(c, 2.0))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(self.x, self.y), self.radius, self.radius)

# ───────────────────── portal types ─────────────────────

PORTAL_SWIRL = 0
PORTAL_BLACKHOLE = 1
PORTAL_RELAY = 2
PORTAL_BOOST = 3
PORTAL_LOOP = 4
PORTAL_SCRAMBLER = 5
PORTAL_UPDRAFT = 6
PORTAL_REPULSOR = 7
PORTAL_SLINGSHOT = 8
PORTAL_VORTEX = 9
PORTAL_MINIATURE = 10
PORTAL_SPLITTER = 11
PORTAL_STASIS = 12
PORTAL_OSCILLATOR = 13
PORTAL_EJECTOR = 14

class Portal:
    def __init__(self, x: float, y: float, color: QColor, level: Level, p_type: int = PORTAL_SWIRL, pair_id: int = -1):
        self.x = x
        self.oscillate_base_x = x
        self.y = y
        self.radius: float = 40.0
        self.color = color
        self.level = level
        self.t: float = 0.0
        self.rotation: float = 0.0
        self.breath: float = random.uniform(0, math.pi)
        self.pulse: float = 0.0
        self.dragging: bool = False
        self.hovered: bool = False
        self.rot_speed: float = 0.55
        self.cooldown: float = 0.0
        
        self.portal_type = p_type
        self.pair_id = pair_id
        self.accretion_rot = 0.0
        self.boost_pulse = 0.0
        self.glitch_offset = 0.0
        self.spawn_t = 0.0  # For spawn animation

    def _eased(self) -> float:
        return ease_in_out_cubic(self.t)

    def radius_at_angle(self, angle: float) -> float:
        if self.portal_type == PORTAL_RELAY:
            local_angle = (angle + self.rotation) % (math.pi / 3)
            return self.radius / math.cos(local_angle - math.pi / 6)
        sq = 1.0 / max(abs(math.cos(angle)), abs(math.sin(angle)), 1e-6)
        return (sq * (1 - self._eased()) + 1.0 * self._eased()) * self.radius

    def polygon(self, rot_offset: float = 0.0, scale: float = 1.0, sides: int = 64) -> QPolygonF:
        pts: List[QPointF] = []
        r_base = self.radius * scale
        k = self._eased()
        
        if self.portal_type == PORTAL_RELAY:
            for i in range(6):
                theta = (math.pi / 3) * i + self.rotation + rot_offset
                pts.append(QPointF(self.x + r_base * math.cos(theta), self.y + r_base * math.sin(theta)))
            return QPolygonF(pts)

        for i in range(sides):
            theta = 2 * math.pi * i / sides
            sq = 1.0 / max(abs(math.cos(theta)), abs(math.sin(theta)), 1e-6)
            r = (sq * (1 - k) + 1.0 * k) * r_base
            a = theta + rot_offset
            pts.append(QPointF(self.x + r * math.cos(a), self.y + r * math.sin(a)))
        return QPolygonF(pts)

    def contains_point(self, px: float, py: float) -> bool:
        dx, dy = px - self.x, py - self.y
        dist = math.hypot(dx, dy)
        if dist > self.radius * 1.25:
            return False
        return dist < self.radius_at_angle(math.atan2(dy, dx))

    def step(self, dt: float) -> None:
        self.rotation += dt * self.rot_speed
        self.breath   += dt * 1.8
        self.accretion_rot += dt * 2.5
        self.glitch_offset = random.uniform(-6, 6)
        self.spawn_t = min(1.0, self.spawn_t + dt * 3.0)
        
        if self.portal_type == PORTAL_OSCILLATOR:
            self.x = self.oscillate_base_x + math.sin(self.breath * 1.5) * 80.0
            
        if self.pulse > 0: self.pulse = max(0.0, self.pulse - dt * 2.4)
        if self.cooldown > 0: self.cooldown -= dt
        if self.boost_pulse > 0: self.boost_pulse = max(0.0, self.boost_pulse - dt * 1.5)


class Walker:
    WALKING = 0
    WAITING = 1
    ENTERING = 2
    INSIDE = 3
    EXITING = 4
    FALLING = 5
    STUNNED = 6

    def __init__(self, portals: List[Portal], levels: List[Level], start_level: Level):
        self.portals = portals
        self.levels = levels
        self.level = start_level
        self.x = random.uniform(150, 800)
        self.y = start_level.y
        self.start_fall_y = self.y
        
        self.dir = random.choice([-1.0, 1.0])
        self.base_speed = random.uniform(80, 140)
        self.speed = self.base_speed
        self.boost_timer = 0.0
        self.slow_timer = 0.0
        
        self.state = Walker.WALKING
        self.alpha = 1.0
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.target_scale = 1.0
        self.color = QColor(255, 255, 255)
        self.bob = random.uniform(0, 2 * math.pi)
        self.scan_angle = random.uniform(0, 2 * math.pi)
        self.trail = []
        
        self.target_portal: Optional[Portal] = None
        self.entry_portal: Optional[Portal] = None
        self.timer = 0.0
        self.split_flag = False
        self.stun_stars = 0.0

    def is_on_solid_ground(self) -> bool:
        for s, e in self.level.segments:
            if s <= self.x <= e: return True
        return False

    def step(self, dt: float, width: int) -> List[Tuple[str, QPointF, QColor, Portal]]:
        events = []
        self.bob += dt * 8.0
        self.scan_angle += dt * 4.0
        
        if self.state != Walker.FALLING:
            if self.boost_timer > 0:
                self.boost_timer -= dt
                if self.boost_timer <= 0: self.speed = self.base_speed
            
            if self.slow_timer > 0:
                self.slow_timer -= dt
                if self.slow_timer <= 0: self.speed = self.base_speed

            if self.scale_x < 1.0:
                self.scale_x = min(1.0, self.scale_x + dt * 0.3)
                self.scale_y = min(1.0, self.scale_y + dt * 0.3)

        if self.state == Walker.WALKING:
            self.x += self.dir * self.speed * dt
            
            # Check for gaps (Falling)
            if not self.is_on_solid_ground():
                self.state = Walker.FALLING
                self.start_fall_y = self.y
                return events
                
            for p in self.portals:
                if p.level is self.level and p.portal_type == PORTAL_BLACKHOLE:
                    dist = abs(self.x - p.x)
                    if dist < 180 and dist > 1:
                        pull_dir = 1.0 if p.x > self.x else -1.0
                        self.x += pull_dir * 120 * dt * (1 - dist / 180)
                        self.dir = pull_dir 
                        if (pull_dir > 0 and self.x > p.x) or (pull_dir < 0 and self.x < p.x):
                            self.x = p.x 
                elif p.level is self.level and p.portal_type == PORTAL_EJECTOR:
                    dist = abs(self.x - p.x)
                    if dist < 160 and dist > 1:
                        push_dir = -1.0 if p.x > self.x else 1.0
                        self.x += push_dir * 200 * dt * (1 - dist / 160)
                        self.dir = push_dir

            if self.x < 50: 
                self.x = 50
                self.dir = 1.0
            elif self.x > width - 50:
                self.x = width - 50
                self.dir = -1.0
                
            for p in self.portals:
                if p.level is self.level:
                    dist = abs(self.x - p.x)
                    if dist < p.radius * 0.8:
                        if p.cooldown <= 0:
                            self.state = Walker.ENTERING
                            self.target_portal = p
                            self.entry_portal = p
                            p.cooldown = 1.2
                            events.append(("enter", QPointF(self.x, self.y), p.color, p))
                            break
                        else:
                            self.state = Walker.WAITING
                            self.target_portal = p
                            if self.dir > 0: self.x = p.x - p.radius * 0.9
                            else: self.x = p.x + p.radius * 0.9
                            break
                            
        elif self.state == Walker.WAITING:
            if self.target_portal.cooldown <= 0:
                self.state = Walker.ENTERING
                self.target_portal.cooldown = 1.2
                events.append(("enter", QPointF(self.x, self.y), self.target_portal.color, self.target_portal))
                
        elif self.state == Walker.ENTERING:
            dx = self.target_portal.x - self.x
            self.x += dx * dt * 12.0
            self.scale_x -= dt * 8.0 if abs(dx) > 10 else dt * 3.0
            self.scale_y -= dt * 4.0
            self.alpha -= dt * 5.0
            
            if self.scale_x <= 0 or self.scale_y <= 0:
                self.scale_x = 0; self.scale_y = 0; self.alpha = 0
                self.state = Walker.INSIDE
                
                if self.entry_portal:
                    p_type = self.entry_portal.portal_type
                    if p_type == PORTAL_VORTEX: self.timer = 1.2
                    elif p_type == PORTAL_STASIS: self.timer = 2.0
                    else: self.timer = 0.4
                else:
                    self.timer = 0.4
                self.trail.clear()
                
        elif self.state == Walker.INSIDE:
            self.timer -= dt
            if self.timer <= 0:
                target_portal = None
                self.split_flag = False
                
                if self.entry_portal:
                    p_type = self.entry_portal.portal_type
                    
                    if p_type == PORTAL_RELAY:
                        targets = [p for p in self.portals if p.pair_id == self.entry_portal.pair_id and p is not self.entry_portal]
                        if targets: target_portal = random.choice(targets)
                    elif p_type == PORTAL_LOOP:
                        target_portal = self.entry_portal
                        self.dir *= -1.0 
                    elif p_type == PORTAL_SCRAMBLER:
                        target_portal = random.choice(self.portals)
                        self.color = QColor(random.randint(50, 255), random.randint(50, 255), random.randint(50, 255))
                    elif p_type == PORTAL_UPDRAFT:
                        above_levels = [lvl for lvl in self.levels if lvl.y < self.level.y]
                        if above_levels:
                            next_lvl = max(above_levels, key=lambda l: l.y)
                            targets = [p for p in self.portals if p.level is next_lvl]
                            if targets: target_portal = random.choice(targets)
                    elif p_type == PORTAL_REPULSOR:
                        target_portal = self.entry_portal
                        self.dir *= -1.0
                        self.speed = self.base_speed * 2.0
                        self.boost_timer = 1.5
                    elif p_type == PORTAL_SLINGSHOT:
                        same_floor = [p for p in self.portals if p.level is self.level and p.portal_type == PORTAL_SLINGSHOT and p is not self.entry_portal]
                        if same_floor: 
                            target_portal = random.choice(same_floor)
                            self.speed = self.base_speed * 3.0
                            self.boost_timer = 2.0
                    elif p_type == PORTAL_VORTEX:
                        self.slow_timer = 3.0
                        self.speed = self.base_speed * 0.5
                    elif p_type == PORTAL_MINIATURE:
                        self.target_scale = 0.4
                    elif p_type == PORTAL_SPLITTER:
                        target_portal = random.choice(self.portals)
                        self.split_flag = True
                    elif p_type == PORTAL_STASIS:
                        target_portal = self.entry_portal
                    elif p_type == PORTAL_EJECTOR:
                        target_portal = max(self.portals, key=lambda p: math.hypot(p.x - self.entry_portal.x, p.y - self.entry_portal.y))
                        self.speed = self.base_speed * 2.5
                        self.boost_timer = 2.5
                        
                if not target_portal:
                    others = [p for p in self.portals if p.level is not self.level]
                    if not others: others = [p for p in self.portals if p is not self.target_portal]
                    target_portal = random.choice(others)
                
                self.target_portal = target_portal
                self.level = target_portal.level
                self.y = self.level.y
                self.x = self.target_portal.x
                
                if self.target_portal.portal_type != PORTAL_SCRAMBLER:
                    self.color = QColor(self.target_portal.color)
                
                if self.target_portal.portal_type == PORTAL_BOOST:
                    self.speed = self.base_speed * 2.0
                    self.boost_timer = 3.0
                    self.target_portal.boost_pulse = 1.0
                    
                self.state = Walker.EXITING
                events.append(("exit", QPointF(self.x, self.y), self.target_portal.color, self.target_portal))
                if self.split_flag:
                    events.append(("split", QPointF(self.x, self.y), self.target_portal.color, self.target_portal))
                
        elif self.state == Walker.EXITING:
            self.x += self.dir * self.speed * dt
            self.scale_x += dt * 6.0
            self.scale_y += dt * 6.0
            self.alpha += dt * 5.0
            
            if self.scale_x >= self.target_scale:
                self.scale_x = self.target_scale
                self.scale_y = self.target_scale
                self.alpha = 1
                self.state = Walker.WALKING
                self.target_scale = 1.0 

        elif self.state == Walker.FALLING:
            self.y += 400 * dt
            self.bob += dt * 10.0
            # Check collision with lower levels
            for lvl in self.levels:
                if lvl.y > self.start_fall_y and self.y >= lvl.y:
                    for s, e in lvl.segments:
                        if s <= self.x <= e:
                            self.y = lvl.y
                            self.level = lvl
                            self.state = Walker.STUNNED
                            self.timer = 1.5
                            self.stun_stars = 0.0
                            return events
            # Fell through bottom level, wrap to top
            if self.y > self.levels[-1].y + 300:
                top_lvl = self.levels[0]
                self.level = top_lvl
                self.y = top_lvl.y - 100  # Drop in from top
                self.x = random.uniform(200, width - 200)
                self.state = Walker.FALLING
                self.start_fall_y = self.y

        elif self.state == Walker.STUNNED:
            self.timer -= dt
            self.stun_stars += dt * 10.0
            if self.timer <= 0:
                self.state = Walker.WALKING
                
        return events

# ───────────────────── canvas ─────────────────────

class PortalCanvas(QWidget):

    def __init__(self):
        super().__init__()
        self.setMinimumSize(1100, 950)
        self.setMouseTracking(True)

        # Generate 10 initial levels with gaps
        self.levels: List[Level] = []
        for i in range(10):
            self.levels.append(Level(120.0 + i * 90.0, self.width()))
        
        self.relay_pair_counter = 0
        self.portals: List[Portal] = self._init_portals()

        self.walkers: List[Walker] = []
        self.shockwaves: List[Shockwave] = []
        self.transit_links: List[Tuple[Portal, Portal, float]] = []
        
        self.walker_count = 60
        self.max_walker_count = 150
        self._init_walkers()

        self.add_portal_type = PORTAL_SWIRL

        self.elapsed = QElapsedTimer()
        self.elapsed.start()
        self._last_ms = self.elapsed.elapsed()
        self._fps = 0.0
        self._frame_count = 0
        self._fps_timer = 0.0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)

    def _init_portals(self) -> List[Portal]:
        p_list = []
        colors = [
            QColor(0, 240, 255), QColor(255, 60, 160), QColor(160, 255, 80),
            QColor(255, 200, 0), QColor(180, 100, 255), QColor(255, 120, 50),
            QColor(50, 255, 200), QColor(255, 50, 255), QColor(255, 255, 0),
            QColor(0, 255, 255), QColor(255, 120, 0), QColor(150, 0, 255),
            QColor(100, 255, 255), QColor(200, 255, 0), QColor(255, 0, 100)
        ]
        types = [
            PORTAL_SWIRL, PORTAL_BLACKHOLE, PORTAL_RELAY, PORTAL_BOOST,
            PORTAL_LOOP, PORTAL_SCRAMBLER, PORTAL_UPDRAFT, PORTAL_REPULSOR,
            PORTAL_SLINGSHOT, PORTAL_VORTEX, PORTAL_MINIATURE, PORTAL_SPLITTER,
            PORTAL_STASIS, PORTAL_OSCILLATOR, PORTAL_EJECTOR
        ]
        
        idx = 0
        for y_idx, lvl in enumerate(self.levels):
            if y_idx % 2 == 0 and idx < len(types):
                # Place portal on a solid segment
                seg = lvl.segments[len(lvl.segments)//2]
                px = (seg[0] + seg[1]) / 2.0
                p_list.append(Portal(px, lvl.y - 40, colors[idx], lvl, types[idx]))
                idx += 1
        return p_list

    def resizeEvent(self, event):
        self.city_bg = CityBackground(self.width(), self.height())
        super().resizeEvent(event)

    def _init_walkers(self):
        self.walkers.clear()
        for _ in range(self.walker_count):
            lvl = random.choice(self.levels)
            seg = random.choice(lvl.segments)
            w = Walker(self.portals, self.levels, lvl)
            w.x = random.uniform(seg[0], seg[1])
            self.walkers.append(w)

    def set_walker_count(self, count: int):
        self.walker_count = count
        while len(self.walkers) < count:
            lvl = random.choice(self.levels)
            seg = random.choice(lvl.segments)
            w = Walker(self.portals, self.levels, lvl)
            w.x = random.uniform(seg[0], seg[1])
            self.walkers.append(w)
        while len(self.walkers) > count:
            self.walkers.pop()

    def add_level(self):
        if len(self.levels) >= 24: return
        # Insert below the bottom level
        new_y = self.levels[-1].y + 90.0
        self.levels.append(Level(new_y, self.width()))

    def remove_level(self):
        if len(self.levels) <= 3: return
        removed_lvl = self.levels.pop()
        new_bot_lvl = self.levels[-1]
        for p in self.portals:
            if p.level is removed_lvl:
                p.level = new_bot_lvl
                p.y = new_bot_lvl.y - p.radius
        for w in self.walkers:
            if w.level is removed_lvl:
                w.level = new_bot_lvl
                w.y = new_bot_lvl.y
                if w.state in [Walker.WAITING, Walker.ENTERING]:
                    w.state = Walker.WALKING; w.scale_x = 1.0; w.scale_y = 1.0; w.alpha = 1.0; w.target_portal = None

    def add_portal(self, x: float, y: float):
        if len(self.portals) >= 32: return
        closest_lvl = min(self.levels, key=lambda lvl: abs(lvl.y - y))
        
        # Find nearest solid segment to snap to
        best_seg = max(closest_lvl.segments, key=lambda seg: min(abs(seg[0]-x), abs(seg[1]-x)))
        if best_seg[0] <= x <= best_seg[1]:
            snapped_x = x
        else:
            snapped_x = (best_seg[0] + best_seg[1]) / 2.0
            
        colors = [
            QColor(0, 240, 255), QColor(255, 60, 160), QColor(160, 255, 80),
            QColor(255, 200, 0), QColor(180, 100, 255), QColor(255, 120, 50),
            QColor(50, 255, 200), QColor(255, 50, 255), QColor(255, 255, 0),
            QColor(0, 255, 255), QColor(255, 120, 0), QColor(150, 0, 255),
            QColor(100, 255, 255), QColor(200, 255, 0), QColor(255, 0, 100)
        ]
        used = [p.color.rgb() for p in self.portals]
        avail = [c for c in colors if c.rgb() not in used]
        color = avail[0] if avail else QColor(random.randint(50, 255), random.randint(50, 255), random.randint(50, 255))
        
        p_type = self.add_portal_type
        pair_id = -1
        
        if p_type == PORTAL_RELAY:
            unpaired = [p for p in self.portals if p.portal_type == PORTAL_RELAY]
            if len(unpaired) % 2 == 1:
                pair_id = unpaired[-1].pair_id
            else:
                self.relay_pair_counter += 1
                pair_id = self.relay_pair_counter
                
        new_p = Portal(snapped_x, closest_lvl.y - 40, color, closest_lvl, p_type, pair_id)
        if self.portals:
            new_p.t = self.portals[0].t
            new_p.rot_speed = self.portals[0].rot_speed
        new_p.spawn_t = 0.0
        self.portals.append(new_p)
        self.shockwaves.append(Shockwave(snapped_x, closest_lvl.y - 40, color, 120.0))

    def remove_portal(self, portal: Portal):
        if len(self.portals) <= 3: return
        self.portals.remove(portal)
        for w in self.walkers:
            if w.target_portal is portal:
                w.state = Walker.WALKING; w.scale_x = 1.0; w.scale_y = 1.0; w.alpha = 1.0; w.target_portal = None

    def overclock_network(self):
        """Global boost for all walkers and pulses all portals."""
        for w in self.walkers:
            w.speed = w.base_speed * 2.5
            w.boost_timer = 3.0
        for p in self.portals:
            p.boost_pulse = 1.0
            self.shockwaves.append(Shockwave(p.x, p.y, p.color, 100.0))

    def _tick(self) -> None:
        now = self.elapsed.elapsed()
        dt = min((now - self._last_ms) / 1000.0, 1 / 30)
        self._last_ms = now

        for p in self.portals: p.step(dt)
        
        # Drone Soft Collision
        for i in range(len(self.walkers)):
            w1 = self.walkers[i]
            if w1.state not in [Walker.WALKING, Walker.STUNNED, Walker.WAITING]: continue
            for j in range(i + 1, len(self.walkers)):
                w2 = self.walkers[j]
                if w2.state not in [Walker.WALKING, Walker.STUNNED, Walker.WAITING]: continue
                if w1.level is w2.level:
                    dist = abs(w1.x - w2.x)
                    if dist < 20.0 and dist > 0.1:
                        overlap = 20.0 - dist
                        push = overlap * 0.5 * dt * 10.0
                        if w1.x < w2.x:
                            w1.x -= push; w2.x += push
                        else:
                            w1.x += push; w2.x -= push
        
        for w in self.walkers:
            events = w.step(dt, self.width())
            for evt_type, pos, color, p_ref in events:
                if evt_type == "enter":
                    self.shockwaves.append(Shockwave(pos.x(), pos.y(), color, 60.0))
                elif evt_type == "exit":
                    self.shockwaves.append(Shockwave(pos.x(), pos.y(), color, 100.0))
                    if w.entry_portal and p_ref is not w.entry_portal:
                        self.transit_links.append((w.entry_portal, p_ref, 1.0))
                        w.entry_portal = None
                elif evt_type == "split":
                    if len(self.walkers) < self.max_walker_count:
                        new_w = Walker(self.portals, self.levels, w.level)
                        new_w.x = w.x; new_w.y = w.y
                        new_w.dir = -w.dir
                        new_w.state = Walker.EXITING
                        new_w.scale_x = 0; new_w.scale_y = 0; new_w.alpha = 0
                        new_w.color = QColor(w.color)
                        new_w.target_portal = w.target_portal
                        self.walkers.append(new_w)
                        
        for sw in self.shockwaves: sw.step(dt)
        self.shockwaves = [sw for sw in self.shockwaves if sw.life > 0]
        
        new_links = []
        for start, end, life in self.transit_links:
            life -= dt * 1.5
            if life > 0: new_links.append((start, end, life))
        self.transit_links = new_links

        self._frame_count += 1
        self._fps_timer += dt
        if self._fps_timer >= 0.5:
            self._fps = self._frame_count / self._fps_timer
            self._frame_count = 0
            self._fps_timer = 0.0

        self.update()

    # ── painting ──────────────────────────────────
    def paintEvent(self, _event: QPaintEvent) -> None:
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing, True)
        self._draw_background(qp)
        self._draw_transit_links(qp)
        self._draw_levels(qp)
        self._draw_portals(qp)
        self._draw_walkers(qp)
        self._draw_effects(qp)
        self._draw_hud(qp)

    def _draw_background(self, qp: QPainter) -> None:
        bg = QLinearGradient(0, 0, 0, self.height())
        bg.setColorAt(0.0, QColor(5, 8, 18))
        bg.setColorAt(0.5, QColor(12, 15, 28))
        bg.setColorAt(1.0, QColor(2, 3, 8))
        qp.fillRect(self.rect(), QBrush(bg))
        
        if hasattr(self, 'city_bg'):
            self.city_bg.draw(qp, self.width(), self.height())
            
        glow = QRadialGradient(self.width()*0.5, self.height()*0.7, self.width()*0.6)
        glow.setColorAt(0.0, QColor(0, 100, 150, 40))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        qp.fillRect(self.rect(), QBrush(glow))

    def _draw_levels(self, qp: QPainter) -> None:
        top_y = min(lvl.y for lvl in self.levels) - 20
        bot_y = max(lvl.y for lvl in self.levels) + 20
        
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor(15, 18, 28))
        qp.drawRect(QRectF(30, top_y, 12, bot_y - top_y))
        qp.drawRect(QRectF(self.width() - 42, top_y, 12, bot_y - top_y))
        
        qp.setPen(QPen(QColor(0, 240, 255, 80), 2))
        qp.drawLine(36, top_y, 36, bot_y)
        qp.drawLine(self.width() - 36, top_y, self.width() - 36, bot_y)

        for i, lvl in enumerate(self.levels):
            thickness = 12
            for seg in lvl.segments:
                # Underside bevel
                qp.setPen(Qt.NoPen)
                qp.setBrush(QColor(8, 10, 18))
                qp.drawRect(QRectF(seg[0], lvl.y + thickness, seg[1] - seg[0], 15))
                
                # Main slab
                qp.setBrush(QColor(22, 25, 38))
                qp.drawRect(QRectF(seg[0], lvl.y, seg[1] - seg[0], thickness))
                
                # Neon top edge
                qp.setPen(QPen(QColor(100, 120, 180, 220), 2))
                qp.drawLine(seg[0], lvl.y, seg[1], lvl.y)
                
                # Floor glow
                grad = QLinearGradient(0, lvl.y, 0, lvl.y + 80)
                grad.setColorAt(0.0, QColor(100, 120, 180, 30))
                grad.setColorAt(1.0, QColor(100, 120, 180, 0))
                qp.fillRect(QRectF(seg[0], lvl.y + thickness, seg[1] - seg[0], 80), QBrush(grad))
                
            # Level Labels
            qp.setPen(QColor(0, 240, 255, 200))
            qp.setFont(QFont("DejaVu Sans", 8, QFont.Bold))
            qp.drawText(15, lvl.y + 4, f"L{len(self.levels) - i}")

    def _draw_transit_links(self, qp: QPainter) -> None:
        qp.setPen(QPen(QColor(100, 120, 180, 15), 1, Qt.DotLine))
        for i, p1 in enumerate(self.portals):
            for p2 in self.portals[i+1:]:
                qp.drawLine(QPointF(p1.x, p1.y), QPointF(p2.x, p2.y))

        for start, end, life in self.transit_links:
            alpha = int(200 * life)
            color = blend(start.color, end.color, 0.5)
            color.setAlpha(alpha)
            
            path = QPainterPath()
            path.moveTo(start.x, start.y)
            ctrl_x = (start.x + end.x) / 2
            ctrl_y = min(start.y, end.y) - 120
            path.quadTo(QPointF(ctrl_x, ctrl_y), end.x, end.y)
            
            c_glow = QColor(color); c_glow.setAlpha(int(alpha * 0.3))
            qp.setPen(QPen(c_glow, 6, Qt.SolidLine, Qt.RoundCap))
            qp.drawPath(path)
            qp.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap))
            qp.drawPath(path)

    def _draw_walkers(self, qp: QPainter) -> None:
        for w in self.walkers:
            if w.alpha <= 0.0: continue
            
            bob_y = math.sin(w.bob) * (2.5 if w.state != Walker.FALLING else 8.0)
            cx, cy = w.x, w.y - 14 * w.scale_y + bob_y
            
            if w.state in [Walker.WALKING, Walker.EXITING] and len(w.trail) > 1:
                trail_width = 4.0 if w.boost_timer > 0 else 2.0
                trail_alpha = 180 if w.boost_timer > 0 else 100
                for i, (tx, ty) in enumerate(w.trail):
                    t_alpha = int(trail_alpha * (i / len(w.trail)))
                    t_size = (i / len(w.trail)) * (trail_width + 2)
                    c = QColor(w.color); c.setAlpha(t_alpha)
                    qp.setBrush(c)
                    qp.setPen(Qt.NoPen)
                    qp.drawEllipse(QPointF(tx, ty), t_size, t_size)
            
            shadow_alpha = int(100 * w.alpha * (1.0 - abs(bob_y)/5.0))
            qp.setBrush(QColor(0, 0, 0, shadow_alpha))
            qp.setPen(Qt.NoPen)
            qp.drawEllipse(QPointF(w.x, w.y), 14 * w.scale_x, 4 * w.scale_y)
            
            if w.state == Walker.WAITING:
                pulse_size = 4 + math.sin(w.bob * 2.0) * 2
                qp.setPen(QPen(QColor(255, 200, 0, 200), 2))
                qp.setBrush(Qt.NoBrush)
                qp.drawEllipse(QPointF(cx, cy - 25 * w.scale_y), pulse_size, pulse_size)
            
            if w.state == Walker.STUNNED:
                # Draw spinning stars
                for i in range(3):
                    ang = w.stun_stars + i * (2 * math.pi / 3)
                    sx = cx + math.cos(ang) * 15
                    sy = cy - 20 * w.scale_y + math.sin(ang) * 5
                    qp.setBrush(QColor(255, 255, 0, 200))
                    qp.setPen(Qt.NoPen)
                    # Draw a tiny star (circle for simplicity)
                    qp.drawEllipse(QPointF(sx, sy), 3, 3)
            
            if w.state in [Walker.WALKING, Walker.WAITING]:
                scan_len = 35.0
                sweep = math.sin(w.scan_angle) * 0.785 
                ang = sweep if w.dir > 0 else math.pi - sweep
                grad = QRadialGradient(cx, cy, scan_len)
                c_scan = QColor(w.color); c_scan.setAlpha(60)
                grad.setColorAt(0.0, c_scan)
                grad.setColorAt(1.0, QColor(0, 0, 0, 0))
                path = QPainterPath()
                path.moveTo(cx, cy)
                path.arcTo(QRectF(cx - scan_len, cy - scan_len, scan_len*2, scan_len*2), 
                           -math.degrees(ang) - 10, 20)
                path.closeSubpath()
                qp.setBrush(QBrush(grad))
                qp.setPen(Qt.NoPen)
                qp.drawPath(path)
            
            shell_color = QColor(40, 45, 55)
            if w.state == Walker.STUNNED: shell_color = QColor(100, 40, 40) # Reddish when stunned
            shell_color.setAlpha(int(255 * w.alpha))
            qp.setBrush(shell_color)
            qp.setPen(QPen(QColor(w.color.red(), w.color.green(), w.color.blue(), int(200*w.alpha)), 1.5))
            
            path = QPainterPath()
            rx = 10 * w.scale_x
            ry = 10 * w.scale_y
            if w.dir > 0:
                path.moveTo(cx + rx, cy)
                path.quadTo(cx, cy - ry, cx - rx, cy)
                path.quadTo(cx, cy + ry, cx + rx, cy)
            else:
                path.moveTo(cx - rx, cy)
                path.quadTo(cx, cy - ry, cx + rx, cy)
                path.quadTo(cx, cy + ry, cx - rx, cy)
            qp.drawPath(path)
            
            core_color = QColor(w.color)
            core_color.setAlpha(int(255 * w.alpha))
            qp.setBrush(core_color)
            qp.setPen(Qt.NoPen)
            qp.drawEllipse(QPointF(cx, cy), 3.5 * w.scale_x, 3.5 * w.scale_y)

    def _draw_portals(self, qp: QPainter) -> None:
        for p in self.portals:
            others = [op for op in self.portals if op is not p]
            self._draw_portal_cables(qp, p)
            self._draw_portal_pedestal(qp, p)
            
            # Scale portal for spawn animation
            qp.save()
            qp.translate(p.x, p.y)
            qp.scale(p.spawn_t, p.spawn_t)
            qp.translate(-p.x, -p.y)
            
            if p.portal_type == PORTAL_SWIRL: self._draw_swirl_portal(qp, p, others)
            elif p.portal_type == PORTAL_BLACKHOLE: self._draw_blackhole_portal(qp, p)
            elif p.portal_type == PORTAL_RELAY: self._draw_relay_portal(qp, p, others)
            elif p.portal_type == PORTAL_BOOST: self._draw_boost_portal(qp, p, others)
            elif p.portal_type == PORTAL_LOOP: self._draw_loop_portal(qp, p)
            elif p.portal_type == PORTAL_SCRAMBLER: self._draw_scrambler_portal(qp, p)
            elif p.portal_type == PORTAL_UPDRAFT: self._draw_updraft_portal(qp, p)
            elif p.portal_type == PORTAL_REPULSOR: self._draw_repulsor_portal(qp, p)
            elif p.portal_type == PORTAL_SLINGSHOT: self._draw_slingshot_portal(qp, p)
            elif p.portal_type == PORTAL_VORTEX: self._draw_vortex_portal(qp, p)
            elif p.portal_type == PORTAL_MINIATURE: self._draw_miniature_portal(qp, p)
            elif p.portal_type == PORTAL_SPLITTER: self._draw_splitter_portal(qp, p)
            elif p.portal_type == PORTAL_STASIS: self._draw_stasis_portal(qp, p)
            elif p.portal_type == PORTAL_OSCILLATOR: self._draw_oscillator_portal(qp, p)
            elif p.portal_type == PORTAL_EJECTOR: self._draw_ejector_portal(qp, p)
            
            qp.restore()

    def _draw_portal_cables(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        base_y = portal.y + r
        base_w = r * 1.4
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor(15, 18, 25))
        
        # Only draw cables if they are on a solid segment edge
        path_l = QPainterPath()
        path_l.moveTo(portal.oscillate_base_x - base_w/2, base_y + 10)
        path_l.cubicTo(portal.oscillate_base_x - base_w - 20, base_y + 20, portal.oscillate_base_x - base_w - 40, base_y + 40, portal.oscillate_base_x - base_w - 60, base_y + 50)
        qp.drawPath(path_l)
        
        path_r = QPainterPath()
        path_r.moveTo(portal.oscillate_base_x + base_w/2, base_y + 10)
        path_r.cubicTo(portal.oscillate_base_x + base_w + 20, base_y + 20, portal.oscillate_base_x + base_w + 40, base_y + 40, portal.oscillate_base_x + base_w + 60, base_y + 50)
        qp.drawPath(path_r)

    def _draw_portal_pedestal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        base_y = portal.y + r
        base_w = r * 1.4
        base_h = 18
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor(35, 40, 55))
        qp.drawRoundedRect(QRectF(portal.oscillate_base_x - base_w/2, base_y, base_w, base_h), 4, 4)
        qp.setBrush(QColor(20, 25, 35))
        qp.drawRoundedRect(QRectF(portal.oscillate_base_x - base_w/2 - 5, base_y + 5, base_w + 10, 10), 3, 3)
        
        grad = QRadialGradient(portal.x, base_y, base_w)
        grad.setColorAt(0.0, QColor(portal.color.red(), portal.color.green(), portal.color.blue(), 100))
        grad.setColorAt(1.0, QColor(portal.color.red(), portal.color.green(), portal.color.blue(), 0))
        qp.setBrush(QBrush(grad))
        qp.drawRect(QRectF(portal.oscillate_base_x - base_w/2, base_y, base_w, 12))

    def _draw_swirl_portal(self, qp: QPainter, portal: Portal, others: List[Portal]) -> None:
        r = portal.radius
        eased = portal._eased()
        pulse = portal.pulse
        breath = 0.5 + 0.5 * math.sin(portal.breath)

        for i in range(4, 0, -1):
            scale = 1 + i * 0.10 + pulse * 0.18
            poly = portal.polygon(0.0, scale)
            alpha = int(16 + (4 - i) * 9 + pulse * 55 + breath * 6)
            c = QColor(portal.color); c.setAlpha(min(220, alpha))
            qp.setPen(QPen(c, 1 + i * 0.55))
            qp.setBrush(Qt.NoBrush)
            qp.drawPolygon(poly)

        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)

        depth = QRadialGradient(portal.x, portal.y, r * 1.35)
        depth.setColorAt(0.00, QColor(255, 255, 255, 235))
        depth.setColorAt(0.16, QColor(portal.color).lighter(165))
        if others:
            mid_c = QColor(0,0,0)
            for o in others: mid_c = blend(mid_c, o.color, 1.0 / len(others))
            depth.setColorAt(0.42, mid_c.darker(230))
        else: depth.setColorAt(0.42, QColor(0,0,0,0))
        depth.setColorAt(1.00, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(depth)); qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)

        layers = 5
        for i in range(layers, 0, -1):
            s = i / layers
            ring_rot = portal.rotation * (1.9 - s * 1.3) * ((-1) ** i)
            poly = portal.polygon(ring_rot, scale=0.16 + s * 0.76)
            target_color = others[i % len(others)].color if others else portal.color
            c = QColor(target_color); c.setAlpha(int(170 * (1 - s) + 35))
            qp.setPen(QPen(c, 1.1 + (1 - s) * 1.1))
            qp.setBrush(Qt.NoBrush); qp.drawPolygon(poly)

        if eased > 0.05: self._draw_sphere_wireframe(qp, portal, eased)

        vig = QRadialGradient(portal.x, portal.y, r)
        vig.setColorAt(0.00, QColor(0, 0, 0, 0)); vig.setColorAt(0.55, QColor(0, 0, 0, 0)); vig.setColorAt(1.00, QColor(0, 0, 0, 225))
        qp.setBrush(QBrush(vig)); qp.drawPolygon(main_poly)
        qp.restore()

        if eased > 0.04:
            off = r * 0.42
            hi = QRadialGradient(portal.x - off, portal.y - off, r * 1.7)
            hi.setColorAt(0.00, QColor(255, 255, 255, int(125 * eased)))
            hi.setColorAt(0.35, QColor(255, 255, 255, 0)); hi.setColorAt(1.00, QColor(0, 0, 0, 0))
            qp.setBrush(QBrush(hi)); qp.setPen(Qt.NoPen); qp.drawPolygon(main_poly)

        bc = QColor(portal.color)
        if portal.hovered or portal.dragging: bc = bc.lighter(160)
        if pulse > 0: bc = bc.lighter(100 + int(pulse * 80))
        qp.setPen(QPen(bc, 2.6 + pulse * 1.6)); qp.setBrush(Qt.NoBrush); qp.drawPolygon(main_poly)

    def _draw_blackhole_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        for i in range(4, 0, -1):
            scale = 1 + i * 0.15 + pulse * 0.1
            alpha = int(30 + (4 - i) * 15)
            c = QColor(255, 100, 0, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            qp.drawEllipse(QPointF(portal.x, portal.y), r * scale, r * scale * 0.4)
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        qp.save()
        qp.translate(portal.x, portal.y)
        qp.rotate(portal.accretion_rot * 30)
        qp.scale(1, 0.3)
        grad = QRadialGradient(0, 0, r * 1.5)
        grad.setColorAt(0.0, QColor(0, 0, 0, 255))
        grad.setColorAt(0.5, QColor(255, 100, 0, 200))
        grad.setColorAt(0.8, QColor(255, 200, 50, 100))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawEllipse(QPointF(0, 0), r * 1.5, r * 1.5)
        qp.restore()
        
        qp.setBrush(QColor(0, 0, 0, 255))
        qp.drawEllipse(QPointF(portal.x, portal.y), r * 0.7, r * 0.7)
        qp.setBrush(Qt.NoBrush)
        qp.setPen(QPen(QColor(255, 150, 50, 200), 2))
        qp.drawEllipse(QPointF(portal.x, portal.y), r * 0.75, r * 0.75)
        qp.restore()
        
        bc = QColor(255, 100, 0)
        if portal.hovered or portal.dragging: bc = bc.lighter(150)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)

    def _draw_relay_portal(self, qp: QPainter, portal: Portal, others: List[Portal]) -> None:
        r = portal.radius
        pulse = portal.pulse
        twin = next((p for p in others if p.pair_id == portal.pair_id and p.pair_id != -1), None)
        link_color = twin.color if twin else portal.color
        
        for i in range(3, 0, -1):
            scale = 1 + i * 0.1 + pulse * 0.15
            alpha = int(40 + pulse * 80)
            c = QColor(portal.color); c.setAlpha(alpha)
            qp.setPen(QPen(c, 1 + i * 0.6))
            qp.setBrush(Qt.NoBrush)
            qp.drawPolygon(portal.polygon(0.0, scale))
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.5, portal.color.lighter(150))
        grad.setColorAt(1.0, link_color.darker(150))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for i in range(3, 0, -1):
            s = i / 3
            poly = portal.polygon(portal.rotation * (-1 if i%2==0 else 1) * 2.0, scale=s * 0.8)
            c = QColor(255, 255, 255, int(150 * (1 - s) + 50))
            qp.setPen(QPen(c, 1.5))
            qp.setBrush(Qt.NoBrush)
            qp.drawPolygon(poly)
        qp.restore()
        
        bc = QColor(portal.color)
        if portal.hovered or portal.dragging: bc = bc.lighter(160)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawPolygon(main_poly)
        
        if twin:
            qp.setPen(QPen(QColor(255, 255, 255, 40), 1, Qt.DashLine))
            qp.drawLine(QPointF(portal.x, portal.y), QPointF(twin.x, twin.y))

    def _draw_boost_portal(self, qp: QPainter, portal: Portal, others: List[Portal]) -> None:
        r = portal.radius
        pulse = portal.pulse
        boost = portal.boost_pulse
        
        for i in range(5, 0, -1):
            scale = 1 + i * 0.12 + pulse * 0.15 + boost * 0.2
            alpha = int(30 + (5 - i) * 15 + boost * 100)
            c = QColor(portal.color); c.setAlpha(min(220, alpha))
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            pts = []
            for s_idx in range(16):
                ang = (math.pi / 8) * s_idx + portal.rotation
                rad = r * scale * (1.2 if s_idx % 2 == 0 else 0.9)
                pts.append(QPointF(portal.x + rad * math.cos(ang), portal.y + rad * math.sin(ang)))
            qp.drawPolygon(QPolygonF(pts))
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.3)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.3, portal.color.lighter(150))
        grad.setColorAt(0.7, portal.color.darker(150))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for i in range(6):
            ang = (math.pi / 3) * i - portal.rotation * 3
            ax = portal.x + math.cos(ang) * r * 0.8
            ay = portal.y + math.sin(ang) * r * 0.8
            c = QColor(255, 255, 255, 180)
            qp.setPen(QPen(c, 2))
            qp.drawLine(QPointF(ax, ay), QPointF(portal.x, portal.y))
        qp.restore()
        
        bc = QColor(portal.color)
        if portal.hovered or portal.dragging: bc = bc.lighter(160)
        qp.setPen(QPen(bc, 2.5 + boost * 2))
        qp.setBrush(Qt.NoBrush)
        qp.drawPolygon(main_poly)

    def _draw_loop_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        
        for i in range(4, 0, -1):
            scale = 1 + i * 0.1 + pulse * 0.15
            alpha = int(40 + pulse * 60)
            c = QColor.fromHsv(int((portal.rotation * 100 + i * 60) % 360), 200, 255, alpha)
            qp.setPen(QPen(c, 1 + i * 0.6))
            qp.setBrush(Qt.NoBrush)
            qp.drawEllipse(QPointF(portal.x, portal.y), r * scale, r * scale)
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.5, QColor.fromHsv(int((portal.rotation * 150) % 360), 255, 255, 200))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)
        
        for i in range(3, 0, -1):
            s = i / 3
            rot = portal.rotation * (4 if i%2==0 else -4)
            pts = []
            for s_idx in range(12):
                ang = (math.pi / 6) * s_idx + rot
                rad = r * s * 0.8
                pts.append(QPointF(portal.x + rad * math.cos(ang), portal.y + rad * math.sin(ang)))
            c = QColor.fromHsv(int((portal.rotation * 200 + i * 100) % 360), 255, 255, 180)
            qp.setPen(QPen(c, 1.5))
            qp.setBrush(Qt.NoBrush)
            qp.drawPolygon(QPolygonF(pts))
            
        qp.restore()
        
        bc = QColor.fromHsv(int((portal.rotation * 100) % 360), 255, 255)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)

    def _draw_scrambler_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        g_off = portal.glitch_offset
        
        for i in range(3, 0, -1):
            scale = 1 + i * 0.12 + pulse * 0.1
            alpha = int(40 + pulse * 80)
            c = QColor(255, 50, 50, alpha)
            qp.setPen(QPen(c, 1 + i * 0.6))
            qp.setBrush(Qt.NoBrush)
            pts = []
            for s_idx in range(20):
                ang = (math.pi / 10) * s_idx + portal.rotation
                rad = r * scale * (1.0 + random.uniform(-0.2, 0.2))
                pts.append(QPointF(portal.x + rad * math.cos(ang), portal.y + rad * math.sin(ang)))
            qp.drawPolygon(QPolygonF(pts))
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x + g_off, portal.y, r * 1.2)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.4, QColor(255, 50, 50, 200))
        grad.setColorAt(0.8, QColor(100, 0, 0, 255))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for _ in range(5):
            ly = portal.y + random.uniform(-r, r)
            lw = r * 1.8
            lh = random.uniform(2, 6)
            qp.setBrush(QColor(255, 255, 255, random.randint(100, 200)))
            qp.drawRect(QRectF(portal.x - lw/2, ly, lw, lh))
            
        qp.restore()
        
        bc = QColor(255, 50, 50)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        pts = []
        for s_idx in range(16):
            ang = (math.pi / 8) * s_idx
            rad = r * (1.0 + random.uniform(-0.1, 0.1))
            pts.append(QPointF(portal.x + rad * math.cos(ang), portal.y + rad * math.sin(ang)))
        qp.drawPolygon(QPolygonF(pts))

    def _draw_updraft_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        
        for i in range(4, 0, -1):
            scale = 1 + i * 0.1 + pulse * 0.15
            alpha = int(30 + (4 - i) * 15)
            c = QColor(50, 255, 100, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            qp.drawEllipse(QPointF(portal.x, portal.y), r * scale, r * scale)
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.2)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.3, QColor(50, 255, 100, 200))
        grad.setColorAt(0.8, QColor(0, 100, 50, 255))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for i in range(4):
            ang = (math.pi / 2) * i + portal.rotation
            base_y = portal.y + r * 0.8 - (portal.accretion_rot * 40) % (r * 1.6)
            ax = portal.x + math.cos(ang) * r * 0.6
            ay = base_y + math.sin(ang) * r * 0.6
            c = QColor(255, 255, 255, 180)
            qp.setPen(QPen(c, 2))
            qp.drawLine(QPointF(ax, ay + 10), QPointF(ax, ay - 10))
            qp.drawLine(QPointF(ax, ay - 10), QPointF(ax - 4, ay - 6))
            qp.drawLine(QPointF(ax, ay - 10), QPointF(ax + 4, ay - 6))
            
        qp.restore()
        
        bc = QColor(50, 255, 100)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)

    def _draw_repulsor_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        boost = portal.boost_pulse
        
        for i in range(5, 0, -1):
            scale = 1 + i * 0.15 + pulse * 0.2 + boost * 0.3
            alpha = int(30 + (5 - i) * 15 + boost * 100)
            c = QColor(0, 255, 255, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            pts = []
            for s_idx in range(10):
                ang = (math.pi / 5) * s_idx + portal.rotation
                rad = r * scale * (1.3 if s_idx % 2 == 0 else 0.6)
                pts.append(QPointF(portal.x + rad * math.cos(ang), portal.y + rad * math.sin(ang)))
            qp.drawPolygon(QPolygonF(pts))
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.3)
        grad.setColorAt(0.0, QColor(0, 0, 0, 255))
        grad.setColorAt(0.5, QColor(0, 100, 100, 255))
        grad.setColorAt(0.8, QColor(0, 255, 255, 200))
        grad.setColorAt(1.0, QColor(255, 255, 255, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for i in range(6):
            ang = (math.pi / 3) * i + portal.rotation
            ax = portal.x + math.cos(ang) * r * 0.8
            ay = portal.y + math.sin(ang) * r * 0.8
            c = QColor(255, 255, 255, 180)
            qp.setPen(QPen(c, 2))
            qp.drawLine(QPointF(portal.x, portal.y), QPointF(ax, ay))
            
        qp.restore()
        
        bc = QColor(0, 255, 255)
        qp.setPen(QPen(bc, 2.5 + boost * 2))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)

    def _draw_slingshot_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        
        for i in range(4, 0, -1):
            scale = 1 + i * 0.1 + pulse * 0.15
            alpha = int(30 + (4 - i) * 15)
            c = QColor(255, 120, 0, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            qp.drawEllipse(QPointF(portal.x, portal.y), r * scale * 1.3, r * scale * 0.5)
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.3)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.3, QColor(255, 120, 0, 255))
        grad.setColorAt(0.8, QColor(100, 50, 0, 255))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawEllipse(QPointF(portal.x, portal.y), r * 1.3, r * 0.5)
        
        for i in range(3):
            base_x = portal.x - r + ((portal.accretion_rot * 100) % (r * 2))
            ay = portal.y + (i - 1) * 8
            c = QColor(255, 255, 255, 200)
            qp.setPen(QPen(c, 2))
            qp.drawLine(QPointF(base_x, ay), QPointF(base_x + 15, ay))
            qp.drawLine(QPointF(base_x + 15, ay), QPointF(base_x + 10, ay - 4))
            qp.drawLine(QPointF(base_x + 15, ay), QPointF(base_x + 10, ay + 4))
            
        qp.restore()
        
        bc = QColor(255, 120, 0)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r * 1.3, r * 0.5)

    def _draw_vortex_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        
        for i in range(4, 0, -1):
            scale = 1 + i * 0.1 + pulse * 0.15
            alpha = int(30 + (4 - i) * 15)
            c = QColor(150, 0, 255, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            qp.drawEllipse(QPointF(portal.x, portal.y), r * scale, r * scale)
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.2)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.3, QColor(150, 0, 255, 255))
        grad.setColorAt(0.8, QColor(50, 0, 100, 255))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for i in range(3):
            rot = portal.rotation * (5 + i * 2)
            pts = []
            for s_idx in range(40):
                t = s_idx / 40.0
                ang = t * 4 * math.pi + rot
                rad = r * t
                pts.append(QPointF(portal.x + rad * math.cos(ang), portal.y + rad * math.sin(ang)))
            c = QColor(255, 255, 255, 150)
            qp.setPen(QPen(c, 1.5))
            qp.drawPolyline(QPolygonF(pts))
            
        qp.restore()
        
        bc = QColor(150, 0, 255)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)

    def _draw_miniature_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        
        for i in range(4, 0, -1):
            scale = 1 + i * 0.1 + pulse * 0.15
            alpha = int(30 + (4 - i) * 15)
            c = QColor(255, 255, 0, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            qp.drawEllipse(QPointF(portal.x, portal.y), r * scale, r * scale)
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.2)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.2, QColor(255, 255, 0, 255))
        grad.setColorAt(0.6, QColor(150, 150, 0, 255))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for i in range(4, 0, -1):
            s = i / 4.0
            ring_r = r * s * 0.8
            alpha = int(150 * (1 - s) + 50)
            c = QColor(255, 255, 255, alpha)
            qp.setPen(QPen(c, 1.5))
            qp.setBrush(Qt.NoBrush)
            qp.drawEllipse(QPointF(portal.x, portal.y), ring_r, ring_r)
            
        qp.restore()
        
        bc = QColor(255, 255, 0)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)

    def _draw_splitter_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        
        for i in range(4, 0, -1):
            scale = 1 + i * 0.1 + pulse * 0.15
            alpha = int(30 + (4 - i) * 15)
            c = QColor(255, 0, 255, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            for off_x in (-r*0.4, 0, r*0.4):
                qp.drawEllipse(QPointF(portal.x + off_x, portal.y), r * scale * 0.7, r * scale * 0.7)
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.2)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.4, QColor(255, 0, 255, 255))
        grad.setColorAt(0.8, QColor(100, 0, 100, 255))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for i in range(3):
            ang = portal.rotation + i * (math.pi * 2 / 3)
            p1 = QPointF(portal.x, portal.y)
            p2 = QPointF(portal.x + math.cos(ang) * r, portal.y + math.sin(ang) * r)
            qp.setPen(QPen(QColor(255, 255, 255, 200), 2))
            qp.drawLine(p1, p2)
            
        qp.restore()
        
        bc = QColor(255, 0, 255)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)

    def _draw_stasis_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        
        for i in range(4, 0, -1):
            scale = 1 + i * 0.1 + pulse * 0.15
            alpha = int(30 + (4 - i) * 15)
            c = QColor(100, 255, 255, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            pts = []
            for s_idx in range(6):
                ang = (math.pi / 3) * s_idx + portal.rotation * 0.2
                pts.append(QPointF(portal.x + math.cos(ang) * r * scale, portal.y + math.sin(ang) * r * scale))
            qp.drawPolygon(QPolygonF(pts))
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.2)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.4, QColor(100, 255, 255, 200))
        grad.setColorAt(0.8, QColor(0, 100, 150, 255))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for i in range(6):
            ang = (math.pi / 3) * i + portal.rotation * 0.1
            p1 = QPointF(portal.x, portal.y)
            p2 = QPointF(portal.x + math.cos(ang) * r * 0.8, portal.y + math.sin(ang) * r * 0.8)
            qp.setPen(QPen(QColor(255, 255, 255, 200), 2))
            qp.drawLine(p1, p2)
            bp1 = QPointF(portal.x + math.cos(ang) * r * 0.4, portal.y + math.sin(ang) * r * 0.4)
            bp2 = QPointF(bp1.x() + math.cos(ang + 0.5) * 8, bp1.y() + math.sin(ang + 0.5) * 8)
            qp.drawLine(bp1, bp2)
            
        qp.restore()
        
        bc = QColor(100, 255, 255)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)

    def _draw_oscillator_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        
        for i in range(4, 0, -1):
            scale = 1 + i * 0.1 + pulse * 0.15
            alpha = int(30 + (4 - i) * 15)
            c = QColor(200, 255, 0, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            qp.drawRoundedRect(QRectF(portal.x - r*scale, portal.y - r*scale, r*2*scale, r*2*scale), 10, 10)
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.2)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.4, QColor(200, 255, 0, 255))
        grad.setColorAt(0.8, QColor(50, 100, 0, 255))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        offset = math.sin(portal.breath * 10) * 10
        for d in (-1, 1):
            ax = portal.x + d * (r * 0.5 + offset)
            ay = portal.y
            qp.setPen(QPen(QColor(255, 255, 255, 200), 2))
            qp.drawLine(QPointF(ax - d*10, ay), QPointF(ax + d*10, ay))
            qp.drawLine(QPointF(ax + d*10, ay), QPointF(ax + d*5, ay - 5))
            qp.drawLine(QPointF(ax + d*10, ay), QPointF(ax + d*5, ay + 5))
            
        qp.restore()
        
        bc = QColor(200, 255, 0)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawRoundedRect(QRectF(portal.x - r, portal.y - r, r*2, r*2), 10, 10)

    def _draw_ejector_portal(self, qp: QPainter, portal: Portal) -> None:
        r = portal.radius
        pulse = portal.pulse
        
        for i in range(5, 0, -1):
            scale = 1 + i * 0.12 + pulse * 0.2
            alpha = int(30 + (5 - i) * 15)
            c = QColor(255, 0, 100, alpha)
            qp.setPen(QPen(c, 1 + i * 0.5))
            qp.setBrush(Qt.NoBrush)
            pts = []
            for s_idx in range(12):
                ang = (math.pi / 6) * s_idx + portal.rotation
                rad = r * scale * (1.4 if s_idx % 2 == 0 else 0.7)
                pts.append(QPointF(portal.x + rad * math.cos(ang), portal.y + rad * math.sin(ang)))
            qp.drawPolygon(QPolygonF(pts))
            
        main_poly = portal.polygon()
        clip = QPainterPath(); clip.addPolygon(main_poly)
        qp.save(); qp.setClipPath(clip)
        
        grad = QRadialGradient(portal.x, portal.y, r * 1.3)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.3, QColor(255, 0, 100, 255))
        grad.setColorAt(0.7, QColor(100, 0, 50, 255))
        grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        qp.setBrush(QBrush(grad))
        qp.setPen(Qt.NoPen)
        qp.drawPolygon(main_poly)
        
        for i in range(8):
            ang = (math.pi / 4) * i + portal.rotation
            base_x = portal.x + math.cos(ang) * r * 0.4
            base_y = portal.y + math.sin(ang) * r * 0.4
            tip_x = portal.x + math.cos(ang) * r * 0.9
            tip_y = portal.y + math.sin(ang) * r * 0.9
            qp.setPen(QPen(QColor(255, 255, 255, 180), 2))
            qp.drawLine(QPointF(base_x, base_y), QPointF(tip_x, tip_y))
            
        qp.restore()
        
        bc = QColor(255, 0, 100)
        qp.setPen(QPen(bc, 2.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(QPointF(portal.x, portal.y), r, r)

    def _draw_sphere_wireframe(self, qp: QPainter, portal: Portal, t: float):
        r = portal.radius
        rot = portal.rotation
        qp.setPen(QPen(QColor(255, 255, 255, int(60 * t)), 1.2))
        for i in range(4):
            angle = rot + (i * math.pi / 4)
            w = abs(math.cos(angle)) * r * 0.9
            qp.drawEllipse(QPointF(portal.x, portal.y), w, r * 0.9)
        for i in range(1, 4):
            phi = (i / 4) * math.pi
            y_off = math.cos(phi) * r * 0.6
            h = math.sin(phi) * r * 0.9
            alpha = int(80 * t * math.sin(phi))
            qp.setPen(QPen(QColor(255, 255, 255, alpha), 1.2))
            qp.drawEllipse(QPointF(portal.x, portal.y + y_off), r * 0.9, h)

    def _draw_effects(self, qp: QPainter) -> None:
        for sw in self.shockwaves: sw.draw(qp)

    def _draw_hud(self, qp: QPainter) -> None:
        qp.setPen(QColor(220, 225, 235, 160))
        qp.setFont(QFont("DejaVu Sans", 9))
        qp.drawText(16, 22,
                    "Left-Drag: Move/Snap Portals  •  Double-Click: Add Selected Portal  •  "
                    "Right-Click: Remove Portal")
        
        falling_count = sum(1 for w in self.walkers if w.state == Walker.FALLING)
        stunned_count = sum(1 for w in self.walkers if w.state == Walker.STUNNED)
        
        qp.setPen(QColor(140, 150, 170, 120))
        qp.drawText(16, self.height() - 12,
                    f"FPS: {self._fps:.0f}   "
                    f"Levels: {len(self.levels)}/24   "
                    f"Active Portals: {len(self.portals)}/32   "
                    f"Walkers: {len(self.walkers)}/{self.max_walker_count}   "
                    f"Falling: {falling_count}   "
                    f"Stunned: {stunned_count}")

    def _portal_at(self, x: float, y: float) -> Optional[Portal]:
        for p in self.portals:
            if p.contains_point(x, y):
                return p
        return None

    def mousePressEvent(self, event) -> None:
        pos = event.position()
        p = self._portal_at(pos.x(), pos.y())
        if event.button() == Qt.LeftButton:
            if p: p.dragging = True
        elif event.button() == Qt.RightButton:
            if p: self.remove_portal(p)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            pos = event.position()
            if not self._portal_at(pos.x(), pos.y()):
                self.add_portal(pos.x(), pos.y())

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        hovered = self._portal_at(pos.x(), pos.y())
        any_drag = False
        for p in self.portals:
            if p.dragging:
                closest_lvl = min(self.levels, key=lambda lvl: abs(lvl.y - (pos.y() + p.radius)))
                p.oscillate_base_x = clamp(pos.x(), p.radius + 40, self.width() - p.radius - 40)
                p.x = p.oscillate_base_x
                p.y = closest_lvl.y - p.radius
                p.level = closest_lvl
                any_drag = True
            p.hovered = (p is hovered)
        self.setCursor(Qt.OpenHandCursor if (any_drag or hovered) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event) -> None:
        for p in self.portals: p.dragging = False


# ───────────────────── main window ─────────────────────

class MainWindow(QWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("PySide6 Portal Platformer Viz - Ultimate Physics Grid")
        self.resize(1400, 1050)
        self.setStyleSheet("background-color: #12121a; color: #e0e0e8;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self.canvas = PortalCanvas()
        layout.addWidget(self.canvas, 1)

        # --- Top Control Panel ---
        top_ctrl = QWidget()
        top_ctrl.setStyleSheet("background-color: #1a1a25; border-radius: 8px;")
        top_layout = QHBoxLayout(top_ctrl)
        top_layout.setContentsMargins(15, 10, 15, 10)
        top_layout.setSpacing(20)

        v1 = QVBoxLayout()
        l1 = QLabel("Geometry  ◇  ⟷  ●")
        l1.setStyleSheet("color: #a0a0b0; font-size: 11px; font-weight: 600;")
        v1.addWidget(l1)
        self.s_morph = QSlider(Qt.Horizontal)
        self.s_morph.setRange(0, 100)
        self.s_morph.setValue(0)
        self._style_slider(self.s_morph, "#00f0ff", "#ff3ca0")
        self.s_morph.valueChanged.connect(self._on_morph)
        v1.addWidget(self.s_morph)
        top_layout.addLayout(v1, 3)

        v2 = QVBoxLayout()
        l2 = QLabel("Walker Population (Max 150)")
        l2.setStyleSheet("color: #a0a0b0; font-size: 11px; font-weight: 600;")
        v2.addWidget(l2)
        self.s_count = QSlider(Qt.Horizontal)
        self.s_count.setRange(0, 150)
        self.s_count.setValue(60)
        self._style_slider(self.s_count, "#ffffff", "#888888")
        self.s_count.valueChanged.connect(self._on_count)
        v2.addWidget(self.s_count)
        top_layout.addLayout(v2, 2)

        v3 = QVBoxLayout()
        l3 = QLabel("Walk Speed")
        l3.setStyleSheet("color: #a0a0b0; font-size: 11px; font-weight: 600;")
        v3.addWidget(l3)
        self.s_spd = QSlider(Qt.Horizontal)
        self.s_spd.setRange(20, 300)
        self.s_spd.setValue(100)
        self._style_slider(self.s_spd, "#ff3ca0", "#00f0ff")
        self.s_spd.valueChanged.connect(self._on_spd)
        v3.addWidget(self.s_spd)
        top_layout.addLayout(v3, 2)

        v4 = QVBoxLayout()
        l4 = QLabel("Structure Levels (Max 24)")
        l4.setStyleSheet("color: #a0a0b0; font-size: 11px; font-weight: 600;")
        v4.addWidget(l4)
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(5)
        self.btn_add = QPushButton("Add Floor")
        self.btn_add.setStyleSheet(self._btn_style())
        self.btn_add.clicked.connect(self.canvas.add_level)
        btn_layout.addWidget(self.btn_add)
        self.btn_rem = QPushButton("Remove Floor")
        self.btn_rem.setStyleSheet(self._btn_style())
        self.btn_rem.clicked.connect(self.canvas.remove_level)
        btn_layout.addWidget(self.btn_rem)
        
        self.btn_oc = QPushButton("Overclock Network")
        self.btn_oc.setStyleSheet("""
            QPushButton {
                background-color: #2a2a35; color: #00ff00;
                border: 1px solid #00ff00; padding: 6px 12px;
                border-radius: 4px; font-size: 10px; font-weight: 800;
            }
            QPushButton:hover { background-color: #00ff00; color: #12121a; }
            QPushButton:pressed { background-color: #00aa00; color: #12121a; }
        """)
        self.btn_oc.clicked.connect(self.canvas.overclock_network)
        btn_layout.addWidget(self.btn_oc)
        
        v4.addLayout(btn_layout)
        top_layout.addLayout(v4, 3)

        layout.addWidget(top_ctrl)

        # --- Bottom Portal Type Panel ---
        bottom_ctrl = QWidget()
        bottom_ctrl.setStyleSheet("background-color: #1a1a25; border-radius: 8px;")
        bottom_layout = QGridLayout(bottom_ctrl)
        bottom_layout.setContentsMargins(15, 10, 15, 10)
        bottom_layout.setSpacing(8)

        lbl = QLabel("Select Portal Type to Place (Max 32 Portals):")
        lbl.setStyleSheet("color: #a0a0b0; font-size: 11px; font-weight: 600;")
        bottom_layout.addWidget(lbl, 0, 0, 1, 5)

        self.btn_types = []
        types = [
            ("Swirl (Random)", PORTAL_SWIRL, "#00f0ff"),
            ("Gravity Well", PORTAL_BLACKHOLE, "#ff6400"),
            ("Quantum Relay", PORTAL_RELAY, "#ffffff"),
            ("Overclock Boost", PORTAL_BOOST, "#ffc800"),
            ("Time Loop", PORTAL_LOOP, "#ff00ff"),
            ("Chaos Scrambler", PORTAL_SCRAMBLER, "#ff3232"),
            ("Ascension Gate", PORTAL_UPDRAFT, "#32ff64"),
            ("Repulsor (Bounce)", PORTAL_REPULSOR, "#00ffff"),
            ("Slingshot (Cannon)", PORTAL_SLINGSHOT, "#ff7800"),
            ("Vortex (Spinner)", PORTAL_VORTEX, "#9600ff"),
            ("Miniature (Shrinker)", PORTAL_MINIATURE, "#ffff00"),
            ("Splitter (Clone)", PORTAL_SPLITTER, "#ff00ff"),
            ("Stasis (Freeze)", PORTAL_STASIS, "#64ffff"),
            ("Oscillator (Moving)", PORTAL_OSCILLATOR, "#c8ff00"),
            ("Ejector (Fling)", PORTAL_EJECTOR, "#ff0064")
        ]
        for i, (name, p_type, color) in enumerate(types):
            btn = QPushButton(name)
            btn.setStyleSheet(self._btn_type_style(color, p_type == PORTAL_SWIRL))
            btn.clicked.connect(lambda checked, t=p_type: self._set_portal_type(t))
            self.btn_types.append((btn, p_type, color))
            bottom_layout.addWidget(btn, 1 + i // 5, i % 5)

        layout.addWidget(bottom_ctrl)

    def _btn_style(self) -> str:
        return """
            QPushButton {
                background-color: #2a2a35; color: #e0e0e8;
                border: 1px solid #3a3a45; padding: 6px 12px;
                border-radius: 4px; font-size: 10px; font-weight: 800;
            }
            QPushButton:hover { background-color: #3a3a45; color: #00f0ff; border: 1px solid #00f0ff; }
            QPushButton:pressed { background-color: #1a1a25; }
        """

    def _btn_type_style(self, color: str, active: bool) -> str:
        return f"""
            QPushButton {{
                background-color: {'#3a3a45' if active else '#2a2a35'};
                color: {color if active else '#e0e0e8'};
                border: 1px solid {color if active else '#3a3a45'};
                padding: 8px 16px; border-radius: 4px;
                font-size: 11px; font-weight: 800;
            }}
            QPushButton:hover {{
                background-color: #3a3a45; color: {color}; border: 1px solid {color};
            }}
        """

    def _set_portal_type(self, p_type: int):
        self.canvas.add_portal_type = p_type
        for btn, b_type, color in self.btn_types:
            btn.setStyleSheet(self._btn_type_style(color, p_type == b_type))

    def _style_slider(self, slider: QSlider, c1: str, c2: str):
        slider.setStyleSheet(f"""
            QSlider::groove:horizontal {{
                border: 1px solid #2a2a35; height: 6px;
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {c1}, stop:1 {c2});
                border-radius: 3px;
            }}
            QSlider::handle:horizontal {{
                background: #ffffff; width: 14px; margin: -5px 0;
                border-radius: 7px; border: 2px solid {c1};
            }}
            QSlider::sub-page:horizontal {{ background: transparent; }}
        """)

    def _on_morph(self, val: int) -> None:
        t = val / 100.0
        for p in self.canvas.portals: p.t = t

    def _on_count(self, val: int) -> None:
        self.canvas.set_walker_count(val)

    def _on_spd(self, val: int) -> None:
        for w in self.canvas.walkers:
            w.base_speed = val * random.uniform(0.8, 1.2)
            if w.boost_timer <= 0:
                w.speed = w.base_speed


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())