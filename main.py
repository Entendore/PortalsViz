import sys
import math
import random
import time
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QPushButton, QSlider, QLabel, QComboBox, QCheckBox)
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QPainterPath, QRadialGradient, QPolygonF, QFont

# --- 3D Math Helper Functions ---
def rotate_x(point, angle):
    y = point[1] * math.cos(angle) - point[2] * math.sin(angle)
    z = point[1] * math.sin(angle) + point[2] * math.cos(angle)
    return [point[0], y, z]

def rotate_y(point, angle):
    x = point[0] * math.cos(angle) + point[2] * math.sin(angle)
    z = -point[0] * math.sin(angle) + point[2] * math.cos(angle)
    return [x, point[1], z]

def project(point, scale=300, cam_dist=5):
    factor = scale / (cam_dist - point[2])
    return point[0] * factor, point[1] * factor

def normalize(v):
    mag = math.sqrt(v[0]**2 + v[1]**2 + v[2]**2)
    if mag == 0: return [0, 0, 0]
    return [v[0]/mag, v[1]/mag, v[2]/mag]

def cross_product(v1, v2):
    return [v1[1]*v2[2] - v1[2]*v2[1], v1[2]*v2[0] - v1[0]*v2[2], v1[0]*v2[1] - v1[1]*v2[0]]

class PortalCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(700, 700)
        self.setMouseTracking(True)
        
        self.time = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_animation)
        self.timer.start(16) # ~60 FPS target
        
        self.current_portal = "pendulum"
        self.speed = 1.0
        
        # Camera State
        self.cam_yaw = 0.5
        self.cam_pitch = 0.3
        self.cam_zoom = 1.0
        self.last_mouse_pos = None

        # Render Settings
        self.auto_rotate = False
        self.lighting_enabled = True
        self.shadows_enabled = True
        self.glow_enabled = True
        self.wireframe_mode = False

        # Physics/Math State
        self.lorenz_state = [0.1, 0.0, 0.0]
        self.lorenz_history = []
        self.aizawa_state = [0.1, 0.0, 0.0]
        self.aizawa_history = []
        self.quantum_collapse_time = 0
        self.quantum_pos = [0, 0, 0]
        self.holographic_stars = [[random.uniform(-1, 1) for _ in range(3)] for _ in range(125)]
        self.dp_theta1 = math.pi / 2
        self.dp_theta2 = math.pi / 2
        self.dp_w1 = 0.0
        self.dp_w2 = 0.0
        self.dp_history = []
        self.sh_points = [(random.uniform(0, math.pi), random.uniform(0, 2*math.pi), random.uniform(0, 1)) for _ in range(800)]
        
        # FPS Counter
        self.frame_count = 0
        self.last_fps_time = time.time()
        self.fps = 0

    def update_animation(self):
        self.time += self.speed
        if self.current_portal == "lorenz": self.update_lorenz()
        elif self.current_portal == "aizawa": self.update_aizawa()
        elif self.current_portal == "quantum": self.update_quantum()
        elif self.current_portal == "pendulum": self.update_double_pendulum()
        self.update()
        
        # Calculate FPS
        self.frame_count += 1
        current_time = time.time()
        if current_time - self.last_fps_time >= 1.0:
            self.fps = self.frame_count
            self.frame_count = 0
            self.last_fps_time = current_time
            self.parent_window.lbl_fps.setText(f"FPS: {self.fps}")

    def apply_camera(self, p):
        if self.auto_rotate:
            p = rotate_y(p, self.time * 0.01)
            p = rotate_x(p, self.time * 0.005)
        p = rotate_y(p, self.cam_yaw)
        p = rotate_x(p, self.cam_pitch)
        return p

    def calc_lighting(self, color, normal):
        if not self.lighting_enabled: return color
        light_dir = normalize([0.5, -0.7, -0.5])
        dot = max(0.0, normal[0]*light_dir[0] + normal[1]*light_dir[1] + normal[2]*light_dir[2])
        ambient = 0.3
        intensity = ambient + (1.0 - ambient) * dot
        return QColor(min(255, int(color.red() * intensity)), min(255, int(color.green() * intensity)), min(255, int(color.blue() * intensity)))

    def draw_glow(self, painter, x, y, radius, color):
        if not self.glow_enabled: return
        grad = QRadialGradient(x, y, radius * 2.5)
        c1 = QColor(color); c1.setAlpha(120)
        c2 = QColor(color); c2.setAlpha(0)
        grad.setColorAt(0, c1)
        grad.setColorAt(1, c2)
        painter.setBrush(grad)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(x, y), radius * 2.5, radius * 2.5)

    def draw_shadow(self, painter, points_3d, ground_y=-200, alpha=80):
        if not self.shadows_enabled: return
        shadow_pts = []
        for p in points_3d:
            # Simple parallel projection straight down to ground plane
            sp = self.apply_camera([p[0], ground_y, p[2]])
            shadow_pts.append(QPointF(*project(sp, scale=300, cam_dist=5)))
        painter.setBrush(QColor(0, 0, 0, alpha))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(QPolygonF(shadow_pts))

    # --- Mouse Events ---
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton: self.last_mouse_pos = event.position()

    def mouseMoveEvent(self, event):
        if self.last_mouse_pos:
            delta = event.position() - self.last_mouse_pos
            self.cam_yaw += delta.x() * 0.01
            self.cam_pitch += delta.y() * 0.01
            self.cam_pitch = max(-math.pi/2 + 0.1, min(math.pi/2 - 0.1, self.cam_pitch))
            self.last_mouse_pos = event.position()

    def mouseReleaseEvent(self, event): self.last_mouse_pos = None

    def wheelEvent(self, event):
        delta = event.angleDelta().y() / 1200.0
        self.cam_zoom = max(0.2, min(3.0, self.cam_zoom + delta))

    # --- Math Updates ---
    def update_lorenz(self):
        x, y, z = self.lorenz_state; dt = 0.005 * self.speed
        dx = 10.0 * (y - x) * dt; dy = (x * (28.0 - z) - y) * dt; dz = (x * y - 8.0/3.0 * z) * dt
        self.lorenz_state = [x + dx, y + dy, z + dz]
        self.lorenz_history.append(self.lorenz_state.copy())
        if len(self.lorenz_history) > 500: self.lorenz_history.pop(0)

    def update_aizawa(self):
        x, y, z = self.aizawa_state; dt = 0.01 * self.speed; a, b, c = 0.95, 0.7, 0.6
        dx = (z - y) * dt; dy = (x + a*y) * dt; dz = (b + x*z - c*z**2) * dt
        self.aizawa_state = [x + dx, y + dy, z + dz]
        self.aizawa_history.append(self.aizawa_state.copy())
        if len(self.aizawa_history) > 400: self.aizawa_history.pop(0)

    def update_quantum(self):
        if self.time - self.quantum_collapse_time > 150:
            self.quantum_collapse_time = self.time
            self.quantum_pos = [random.uniform(-40, 40) for _ in range(3)]

    def update_double_pendulum(self):
        g, L1, L2, m1, m2 = 9.8, 1.0, 1.0, 1.0, 1.0; dt = 0.02 * self.speed
        delta = self.dp_theta2 - self.dp_theta1
        den1 = (m1 + m2) * L1 - m2 * L1 * math.cos(delta)**2; den2 = (L2 / L1) * den1
        if abs(den1) < 0.001: den1 = 0.001
        if abs(den2) < 0.001: den2 = 0.001
        dw1 = (m2 * L1 * self.dp_w1**2 * math.sin(delta) * math.cos(delta) + m2 * g * math.sin(self.dp_theta2) * math.cos(delta) + m2 * L2 * self.dp_w2**2 * math.sin(delta) - (m1 + m2) * g * math.sin(self.dp_theta1)) / den1
        dw2 = (-m2 * L2 * self.dp_w2**2 * math.sin(delta) * math.cos(delta) + (m1 + m2) * g * math.sin(self.dp_theta1) * math.cos(delta) - (m1 + m2) * L1 * self.dp_w1**2 * math.sin(delta) - (m1 + m2) * g * math.sin(self.dp_theta2)) / den2
        self.dp_w1 += dw1 * dt; self.dp_w2 += dw2 * dt
        self.dp_theta1 += self.dp_w1 * dt; self.dp_theta2 += self.dp_w2 * dt
        x2 = L1 * math.sin(self.dp_theta1) + L2 * math.sin(self.dp_theta2); y2 = -L1 * math.cos(self.dp_theta1) - L2 * math.cos(self.dp_theta2)
        self.dp_history.append((x2, y2))
        if len(self.dp_history) > 300: self.dp_history.pop(0)

    # --- Main Paint Event ---
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(5, 5, 10))
        painter.translate(self.width() / 2, self.height() / 2)
        painter.scale(self.cam_zoom, self.cam_zoom)

        portals = {
            "knot": self.draw_knot_portal, "vortex": self.draw_vortex_portal, "tunnel": self.draw_warp_tunnel,
            "tesseract": self.draw_tesseract_portal, "lissajous": self.draw_lissajous_portal, "rose": self.draw_rose_curve_portal,
            "droste": self.draw_droste_portal, "mobius": self.draw_mobius_portal, "gravity": self.draw_gravity_well,
            "penrose": self.draw_penrose_portal, "hyperbolic": self.draw_hyperbolic_disk, "lorenz": self.draw_lorenz_attractor,
            "klein": self.draw_klein_bottle, "quantum": self.draw_quantum_superposition, "holographic": self.draw_holographic_boundary,
            "aizawa": self.draw_aizawa_attractor, "harmonics": self.draw_spherical_harmonics, "pendulum": self.draw_double_pendulum,
            "calabiyau": self.draw_calabi_yau
        }
        if self.current_portal in portals:
            portals[self.current_portal](painter)

    # --- PORTAL DRAWING METHODS ---
    
    def draw_knot_portal(self, painter):
        p, q, steps = 3, 5, 400; segments = []
        for i in range(steps):
            t = (i / steps) * 2 * math.pi; t2 = ((i + 1) / steps) * 2 * math.pi
            r = 150 + 60 * math.cos(q * t)
            x1, y1 = r * math.cos(p * t + self.time * 0.05), r * math.sin(p * t + self.time * 0.05); z1 = 60 * math.sin(q * t)
            r2 = 150 + 60 * math.cos(q * t2)
            x2, y2 = r2 * math.cos(p * t2 + self.time * 0.05), r2 * math.sin(p * t2 + self.time * 0.05); z2 = 60 * math.sin(q * t2)
            p1 = self.apply_camera([x1, y1, z1]); p2 = self.apply_camera([x2, y2, z2])
            segments.append(((p1[2]+p2[2])/2, QPointF(*project(p1)), QPointF(*project(p2)), t))
        segments.sort(key=lambda s: s[0])
        for seg in segments:
            z, p1, p2, t = seg
            color = QColor.fromHsv((t * 57 + self.time * 2) % 360, 255, 255); depth = (z + 100) / 200
            color.setAlpha(int(100 + 155 * depth))
            painter.setPen(QPen(color, 4 + 8 * depth, Qt.SolidLine, Qt.RoundCap)); painter.drawLine(p1, p2)
            
        # Add traveling 3D spheres on the knot
        num_spheres = 3
        for i in range(num_spheres):
            t = (self.time * 0.02 + i / num_spheres) % 1.0 * 2 * math.pi
            r = 150 + 60 * math.cos(q * t)
            x, y, z = r * math.cos(p * t), r * math.sin(p * t), 60 * math.sin(q * t)
            p_sph = self.apply_camera([x, y, z])
            px, py = project(p_sph)
            self.draw_shadow(painter, [[x, y, z]], ground_y=-150)
            self.draw_glow(painter, px, py, 15, QColor(0, 255, 255))
            grad = QRadialGradient(px - 5, py - 5, 15); grad.setColorAt(0, QColor(255, 255, 255)); grad.setColorAt(1, QColor(0, 100, 255))
            painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), 15, 15)

    def draw_vortex_portal(self, painter):
        painter.save(); painter.rotate(self.time * 2)
        for i in range(60):
            painter.save(); painter.rotate(i * 6)
            path = QPainterPath(); path.moveTo(0, 0); path.arcTo(-250, -250, 500, 500, 0, 60); path.closeSubpath()
            color = QColor.fromHsv((i * 6 + self.time * 3) % 360, 255, 200); color.setAlpha(150)
            painter.setPen(Qt.NoPen); painter.setBrush(color); painter.drawPath(path); painter.restore()
        grad = QRadialGradient(0, 0, 60); grad.setColorAt(0, QColor(255, 255, 255, 255)); grad.setColorAt(1, QColor(0, 0, 0, 0))
        painter.setBrush(grad); painter.drawEllipse(-60, -60, 120, 120); painter.restore()

    def draw_warp_tunnel(self, painter):
        num_rings, max_radius = 30, 500
        for i in range(num_rings, 0, -1):
            progress = (i + (self.time * 0.05) % 1.0) / num_rings; radius = progress * max_radius
            painter.save(); painter.rotate(self.time * (5 if i % 2 == 0 else -5))
            alpha = int(255 * (1 - progress)); color = QColor.fromHsv((i * 15 + self.time) % 360, 255, 255, alpha)
            painter.setPen(QPen(color, 5)); painter.drawRect(-radius/2, -radius/2, radius, radius); painter.restore()

    def draw_tesseract_portal(self, painter):
        vertices = [(x, y, z, w) for x in [-1, 1] for y in [-1, 1] for z in [-1, 1] for w in [-1, 1]]
        edges = [(i, j) for i in range(16) for j in range(i+1, 16) if sum(1 for a, b in zip(vertices[i], vertices[j]) if a != b) == 1]
        angle1, angle2 = self.time * 0.02, self.time * 0.03
        c1, s1, c2, s2 = math.cos(angle1), math.sin(angle1), math.cos(angle2), math.sin(angle2)
        projected = []
        for x, y, z, w in vertices:
            x, w = x * c1 - w * s1, x * s1 + w * c1; y, w = y * c2 - w * s2, y * s2 + w * c2
            f4 = 1.0 / (3.0 - w); x3, y3, z3 = x * f4, y * f4, z * f4; f3 = 200.0 / (4.0 - z3)
            p = self.apply_camera([x3 * f3, y3 * f3, z3 * f3])
            projected.append((project(p), (z3 + w) / 2))
        for i, j in edges:
            (x1, y1), d1 = projected[i]; (x2, y2), d2 = projected[j]; depth = (d1 + d2) / 2
            color = QColor.fromHsv((60 + depth * 120 + self.time) % 360, 255, 255, int(150 + 105 * (depth + 1)))
            painter.setPen(QPen(color, 3 + abs(depth * 3))); painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        for (px, py), d in projected:
            self.draw_glow(painter, px, py, 10, QColor(0, 150, 255))
            grad = QRadialGradient(px, py, 10); grad.setColorAt(0, QColor(255, 255, 255)); grad.setColorAt(1, QColor(0, 50, 150))
            painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), 8, 8)

    def draw_lissajous_portal(self, painter):
        steps = 400; segments = []
        for i in range(steps):
            t = (i / steps) * 2 * math.pi; t2 = ((i + 1) / steps) * 2 * math.pi
            x1, y1 = 200 * math.sin(3 * t + self.time * 0.05), 200 * math.sin(2 * t + math.pi/2); z1 = 100 * math.sin(4 * t)
            x2, y2 = 200 * math.sin(3 * t2 + self.time * 0.05), 200 * math.sin(2 * t2 + math.pi/2); z2 = 100 * math.sin(4 * t2)
            p1 = self.apply_camera([x1, y1, z1]); p2 = self.apply_camera([x2, y2, z2])
            segments.append(((p1[2]+p2[2])/2, QPointF(*project(p1)), QPointF(*project(p2)), t))
        segments.sort(key=lambda s: s[0])
        for seg in segments:
            z, p1, p2, t = seg
            color = QColor.fromHsv((t * 50 + self.time) % 360, 200, 255); depth = (z + 100) / 200
            color.setAlpha(int(80 + 175 * depth))
            painter.setPen(QPen(color, 2 + 5 * depth, Qt.SolidLine, Qt.RoundCap)); painter.drawLine(p1, p2)

    def draw_rose_curve_portal(self, painter):
        k = 2 + 2 * math.sin(self.time * 0.02); steps = 720; path1, path2 = QPainterPath(), QPainterPath()
        for i in range(steps):
            theta = (i / steps) * 2 * math.pi
            r = 250 * math.cos(k * theta); r2 = 250 * math.cos(k * (theta + math.pi))
            x, y = r * math.cos(theta), r * math.sin(theta); x2, y2 = r2 * math.cos(theta), r2 * math.sin(theta)
            if i == 0: path1.moveTo(x, y); path2.moveTo(x2, y2)
            else: path1.lineTo(x, y); path2.lineTo(x2, y2)
        painter.setPen(QPen(QColor(0, 200, 255, 200), 2)); painter.drawPath(path1)
        painter.setPen(QPen(QColor(255, 50, 150, 200), 2)); painter.drawPath(path2)

    def draw_droste_portal(self, painter):
        painter.save()
        for i in range(12):
            grad = QRadialGradient(0, 0, 100); hue = (i * 30 + self.time) % 360
            grad.setColorAt(0, QColor.fromHsv(hue, 255, 255, 0)); grad.setColorAt(0.7, QColor.fromHsv(hue, 255, 255, 100))
            grad.setColorAt(1, QColor.fromHsv(hue, 255, 50, 255))
            painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(-100, -100, 200, 200)
            painter.setBrush(QColor(0, 0, 0, 255)); painter.drawEllipse(-20, -20, 40, 40)
            painter.scale(0.8, 0.8); painter.rotate(self.time * 0.05); painter.translate(30, 30)
        painter.restore()

    def draw_mobius_portal(self, painter):
        R = 150; items = []; steps = 60
        for i in range(steps):
            u = (i / steps) * 2 * math.pi; u2 = ((i + 1) / steps) * 2 * math.pi
            for v in [-20, 20]:
                x1, y1 = (R + v * math.cos(u / 2)) * math.cos(u), (R + v * math.cos(u / 2)) * math.sin(u); z1 = v * math.sin(u / 2)
                x2, y2 = (R + v * math.cos(u2 / 2)) * math.cos(u2), (R + v * math.cos(u2 / 2)) * math.sin(u2); z2 = v * math.sin(u2 / 2)
                p1 = self.apply_camera([x1, y1, z1]); p2 = self.apply_camera([x2, y2, z2]); p3 = self.apply_camera([x2, -y2, z2]); p4 = self.apply_camera([x1, -y1, z1])
                v1 = [p2[0]-p1[0], p2[1]-p1[1], p2[2]-p1[2]]; v2 = [p3[0]-p1[0], p3[1]-p1[1], p3[2]-p1[2]]
                normal = normalize(cross_product(v1, v2))
                items.append((p1[2]+p2[2]+p3[2]+p4[2])/4, [p1, p2, p3, p4], "quad", normal))
        num_objs = 6
        for i in range(num_objs):
            u = (i / num_objs) * 2 * math.pi + self.time * 0.03; v = 0; h = 25
            c = [(R + v * math.cos(u / 2)) * math.cos(u), (R + v * math.cos(u / 2)) * math.sin(u), v * math.sin(u / 2)]
            n = [math.cos(u) * math.cos(u/2), math.sin(u) * math.cos(u/2), math.sin(u/2)]
            pts = [c]
            for ang in [0, 2*math.pi/3, 4*math.pi/3]:
                pts.append([c[0] + 10 * math.cos(ang) * n[0], c[1] + 10 * math.sin(ang) * n[1], c[2] + 10 * n[2]])
            pts.append([c[0] + h*n[0], c[1] + h*n[1], c[2] + h*n[2]])
            r_pts = [self.apply_camera(p) for p in pts]
            # Shadow
            self.draw_shadow(painter, pts, ground_y=-200)
            items.append((sum(p[2] for p in r_pts)/5, r_pts, "pyramid", n))
        items.sort(key=lambda x: x[0])
        for z, pts, type_, n in items:
            proj_pts = [QPointF(*project(p)) for p in pts]
            color = QColor.fromHsv((z * 0.5 + 180 + self.time) % 360, 200, 255)
            if type_ == "quad":
                lit_color = self.calc_lighting(color.darker(150), n)
                painter.setBrush(lit_color); painter.setPen(QPen(color.darker(200), 1))
                painter.drawPolygon(QPolygonF(proj_pts))
            else:
                lit_color = self.calc_lighting(color, n)
                painter.setBrush(lit_color); painter.setPen(QPen(color.lighter(150), 2))
                faces = [[1, 2, 4], [2, 3, 4], [3, 1, 4]]
                for f in faces: painter.drawPolygon(QPolygonF([proj_pts[i] for i in f]))

    def draw_gravity_well(self, painter):
        items = []; grid_size, spacing, M = 10, 40, 80.0
        for i in range(-grid_size, grid_size):
            for j in range(-grid_size, grid_size):
                x1, y1 = i * spacing, j * spacing; x2, y2 = (i+1) * spacing, j * spacing
                x3, y3 = (i+1) * spacing, (j+1) * spacing; x4, y4 = i * spacing, (j+1) * spacing
                def get_z(x, y):
                    r = math.sqrt(x**2 + y**2); return -M / math.sqrt(r**2 + 10) - 100 if r < M*1.5 else 0
                p1 = self.apply_camera([x1, y1, get_z(x1, y1)]); p2 = self.apply_camera([x2, y2, get_z(x2, y2)])
                p3 = self.apply_camera([x3, y3, get_z(x3, y3)]); p4 = self.apply_camera([x4, y4, get_z(x4, y4)])
                v1 = [p2[0]-p1[0], p2[1]-p1[1], p2[2]-p1[2]]; v2 = [p3[0]-p1[0], p3[1]-p1[1], p3[2]-p1[2]]
                normal = normalize(cross_product(v1, v2))
                items.append(((p1[2]+p2[2]+p3[2]+p4[2])/4, [p1, p2, p3, p4], "grid", normal))
        items.sort(key=lambda x: x[0])
        for z, pts, type_, n in items:
            proj_pts = [QPointF(*project(p, scale=300, cam_dist=800)) for p in pts]
            color = QColor.fromHsv((z + 200) % 360, 150, 255)
            lit_color = self.calc_lighting(color.darker(200), n); lit_color.setAlpha(180)
            painter.setBrush(lit_color); painter.setPen(QPen(lit_color.darker(200), 1))
            painter.drawPolygon(QPolygonF(proj_pts))
        p_center = self.apply_camera([0, 0, -180])
        px, py = project(p_center, scale=300, cam_dist=800)
        self.draw_glow(painter, px, py, 40, QColor(255, 100, 0))
        grad = QRadialGradient(px, py, 40); grad.setColorAt(0, QColor(255, 255, 255, 255)); grad.setColorAt(1, QColor(0, 0, 0, 0))
        painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), 40, 40)

    def draw_penrose_portal(self, painter):
        painter.save(); painter.rotate(self.time * 1.0)
        for rot in range(3):
            painter.save(); painter.rotate(rot * 120)
            path = QPainterPath(); path.moveTo(0, -150); path.lineTo(80, -150); path.lineTo(80, -50); path.lineTo(0, -50); path.closeSubpath()
            top_path = QPainterPath(); top_path.moveTo(0, -150); top_path.lineTo(30, -180); top_path.lineTo(110, -180); top_path.lineTo(80, -150); top_path.closeSubpath()
            right_path = QPainterPath(); right_path.moveTo(80, -150); right_path.lineTo(110, -180); right_path.lineTo(110, -80); right_path.lineTo(80, -50); right_path.closeSubpath()
            painter.setBrush(QColor(30, 60, 90)); painter.drawPath(path)
            painter.setBrush(QColor(50, 90, 130)); painter.drawPath(top_path)
            painter.setBrush(QColor(20, 40, 70)); painter.drawPath(right_path)
            painter.setBrush(QColor(30, 60, 90)); painter.drawRect(0, -50, 30, 30); painter.restore()
        grad = QRadialGradient(0, 0, 50); grad.setColorAt(0, QColor(255, 255, 255, 255)); grad.setColorAt(1, QColor(0, 0, 0, 0))
        painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(-50, -50, 100, 100); painter.restore()

    def draw_hyperbolic_disk(self, painter):
        painter.setPen(QPen(QColor(100, 100, 150), 2)); painter.setBrush(Qt.NoBrush); painter.drawEllipse(QPointF(0,0), 300, 300); rings = 8
        for ring in range(1, rings + 1):
            d = ring * 0.6; r = 300 * math.tanh(d / 2.0); num_squares = 5 * ring
            for i in range(num_squares):
                angle = (i / num_squares) * 2 * math.pi + self.time * 0.01 * (1 if ring % 2 == 0 else -1)
                x, y = r * math.cos(angle), r * math.sin(angle); size_scale = 1 - math.tanh(d / 2.0)**2; size = 30 * size_scale
                painter.save(); painter.translate(x, y); painter.rotate(angle * 180 / math.pi + self.time * 2)
                color = QColor.fromHsv((ring * 40 + self.time) % 360, 255, 200); color.setAlpha(int(200 * size_scale) + 50)
                painter.setBrush(color); painter.setPen(QPen(color.lighter(150), 1))
                painter.drawRect(-size/2, -size/2, size, size)
                top = QPolygonF([QPointF(-size/2, -size/2), QPointF(-size/2 + size/4, -size/2 - size/4), QPointF(size/2 + size/4, -size/2 - size/4), QPointF(size/2, -size/2)])
                painter.setBrush(color.lighter(120)); painter.drawPolygon(top)
                right = QPolygonF([QPointF(size/2, -size/2), QPointF(size/2 + size/4, -size/2 - size/4), QPointF(size/2 + size/4, size/2 - size/4), QPointF(size/2, size/2)])
                painter.setBrush(color.darker(120)); painter.drawPolygon(right); painter.restore()

    def draw_lorenz_attractor(self, painter):
        if not self.lorenz_history: return
        items = []
        for i, pos in enumerate(self.lorenz_history):
            p = self.apply_camera([pos[0]*5, pos[1]*5, pos[2]*5 - 250])
            items.append((p[2], p, "echo", i / len(self.lorenz_history)))
        head_pos = self.lorenz_history[-1]
        p_head = self.apply_camera([head_pos[0]*5, head_pos[1]*5, head_pos[2]*5 - 250])
        items.append((p_head[2], p_head, "comet", 1.0))
        items.sort(key=lambda x: x[0])
        for z, p, type_, alpha in items:
            px, py = project(p, scale=300, cam_dist=8)
            if type_ == "echo":
                r = 5 * alpha; color = QColor(0, 255, 200, int(100 * alpha))
                painter.setBrush(color); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), r, r)
            else:
                self.draw_glow(painter, px, py, 15, QColor(0, 255, 255))
                r = 15; grad = QRadialGradient(px - r/3, py - r/3, r)
                grad.setColorAt(0, QColor(255, 255, 255)); grad.setColorAt(0.5, QColor(0, 255, 255, 200)); grad.setColorAt(1, QColor(0, 100, 255, 0))
                painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), r, r)

    def draw_klein_bottle(self, painter):
        items = []; u_steps, v_steps = 40, 10; R = 60
        for i in range(u_steps):
            for j in range(v_steps):
                u = (i / u_steps) * 2 * math.pi; u2 = ((i + 1) / u_steps) * 2 * math.pi; v = (j / v_steps) * 2 * math.pi; v2 = ((j + 1) / v_steps) * 2 * math.pi
                def klein_pt(u, v):
                    x = (R + math.cos(u/2)*math.sin(v) - math.sin(u/2)*math.sin(2*v)) * math.cos(u)
                    y = (R + math.cos(u/2)*math.sin(v) - math.sin(u/2)*math.sin(2*v)) * math.sin(u)
                    z = math.sin(u/2)*math.sin(v) + math.cos(u/2)*math.sin(2*v)
                    return [x, y, z * 2]
                p1 = self.apply_camera(klein_pt(u, v)); p2 = self.apply_camera(klein_pt(u2, v)); p3 = self.apply_camera(klein_pt(u2, v2)); p4 = self.apply_camera(klein_pt(u, v2))
                v1 = [p2[0]-p1[0], p2[1]-p1[1], p2[2]-p1[2]]; v2_ = [p3[0]-p1[0], p3[1]-p1[1], p3[2]-p1[2]]
                normal = normalize(cross_product(v1, v2_))
                items.append(((p1[2]+p2[2]+p3[2]+p4[2])/4, [p1, p2, p3, p4], "quad", normal))
        items.sort(key=lambda x: x[0])
        for z, pts, type_, n in items:
            proj_pts = [QPointF(*project(p)) for p in pts]
            color = QColor.fromHsv((200 + z * 0.5 + self.time) % 360, 150, 255)
            lit_color = self.calc_lighting(color.darker(200), n); lit_color.setAlpha(150)
            painter.setBrush(lit_color); painter.setPen(QPen(color.darker(300), 1)); painter.drawPolygon(QPolygonF(proj_pts))

    def draw_quantum_superposition(self, painter):
        box_pts = [[-80, -80, -80], [80, -80, -80], [80, 80, -80], [-80, 80, -80], [-80, -80, 80], [80, -80, 80], [80, 80, 80], [-80, 80, 80]]
        edges = [(0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)]
        r_box = [self.apply_camera(p) for p in box_pts]; proj_box = [project(p) for p in r_box]
        painter.setPen(QPen(QColor(100, 255, 100, 150), 2))
        for i, j in edges: painter.drawLine(QPointF(*proj_box[i]), QPointF(*proj_box[j]))
        time_since_collapse = self.time - self.quantum_collapse_time; is_collapsed = time_since_collapse < 30
        if is_collapsed:
            p = self.apply_camera(self.quantum_pos); px, py = project(p)
            self.draw_glow(painter, px, py, 20, QColor(255, 0, 100))
            grad = QRadialGradient(px - 5, py - 5, 20); grad.setColorAt(0, QColor(255, 255, 255, 255)); grad.setColorAt(1, QColor(255, 0, 100, 255))
            painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), 20, 20)
        else:
            for i in range(10):
                angle = (i / 10) * 2 * math.pi + self.time * 0.05; r = 30 * math.sin(time_since_collapse * 0.1 + i)
                p = self.apply_camera([r * math.cos(angle), r * math.sin(angle) * 0.5, r * math.sin(angle)])
                px, py = project(p)
                dist = math.sqrt(p[0]**2 + p[1]**2 + p[2]**2); radius = 40 / (1 + dist / 20); alpha = int(80 / (1 + dist / 30))
                grad = QRadialGradient(px, py, radius); grad.setColorAt(0, QColor(100, 200, 255, alpha)); grad.setColorAt(1, QColor(100, 200, 255, 0))
                painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), radius, radius)

    def draw_holographic_boundary(self, painter):
        painter.setPen(QPen(QColor(255, 255, 255, 100), 2)); painter.setBrush(Qt.NoBrush); painter.drawEllipse(QPointF(0,0), 250, 250)
        items = []
        for star in self.holographic_stars:
            star[0] += 0.005 * self.speed; star[1] += 0.005 * self.speed; star[2] += 0.005 * self.speed
            r_raw = math.sqrt(star[0]**2 + star[1]**2 + star[2]**2)
            if r_raw > 5: star = [random.uniform(-1, 1) for _ in range(3)]; r_raw = math.sqrt(star[0]**2 + star[1]**2 + star[2]**2)
            p = self.apply_camera(star); r_proj = 250 * math.tanh(r_raw / 2.0); mag = math.sqrt(p[0]**2 + p[1]**2 + p[2]**2)
            p_proj = [(p[0]/mag) * r_proj, (p[1]/mag) * r_proj, (p[2]/mag) * r_proj] if mag > 0 else [0,0,0]
            size = max(0.5, 20 * (1 - math.tanh(r_raw / 2.0)**2))
            items.append((p_proj[2], QPointF(*project(p_proj, scale=1, cam_dist=5)), size, r_raw))
        items.sort(key=lambda x: x[0])
        for z, pt, size, r_raw in items:
            color = QColor.fromHsv((r_raw * 50) % 360, 200, 255)
            painter.setBrush(color); painter.setPen(QPen(color.lighter(150), 1))
            painter.drawRect(QRectF(pt.x() - size/2, pt.y() - size/2, size, size))

    def draw_aizawa_attractor(self, painter):
        if not self.aizawa_history: return
        items = []; scale = 40.0
        for i, pos in enumerate(self.aizawa_history):
            p = self.apply_camera([pos[0]*scale, pos[1]*scale, pos[2]*scale - 150])
            items.append((p[2], p, "echo", i / len(self.aizawa_history)))
        head_pos = self.aizawa_history[-1]
        p_head = self.apply_camera([head_pos[0]*scale, head_pos[1]*scale, head_pos[2]*scale - 150])
        items.append((p_head[2], p_head, "drone", 1.0))
        items.sort(key=lambda x: x[0])
        for z, p, type_, alpha in items:
            px, py = project(p, scale=300, cam_dist=6)
            if type_ == "echo":
                r = 4 * alpha; color = QColor(255, 100, 200, int(80 * alpha))
                painter.setBrush(color); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), r, r)
            else:
                self.draw_glow(painter, px, py, 12, QColor(255, 0, 255))
                s = 12; pts = [[0,0,0], [-s,s,s], [s,s,s], [0,s,-s]]
                r_pts = [self.apply_camera(pt) for pt in pts]
                for i in range(len(r_pts)): r_pts[i] = [r_pts[i][0] + p_head[0], r_pts[i][1] + p_head[1], r_pts[i][2] + p_head[2]]
                proj_pts = [QPointF(*project(pt, scale=300, cam_dist=6)) for pt in r_pts]
                color = QColor(255, 255, 255); painter.setBrush(color); painter.setPen(QPen(color.darker(200), 2))
                faces = [[1, 2, 3], [0, 1, 2], [0, 2, 3], [0, 1, 3]]
                for f in faces: painter.drawPolygon(QPolygonF([proj_pts[i] for i in f]))

    def draw_spherical_harmonics(self, painter):
        l = 2 + math.sin(self.time * 0.02) * 1.0; m = 2.0; items = []
        for theta, phi, rand_r in self.sh_points:
            r = abs( (math.sin(theta)**l) * math.cos(m * phi) ) * 150
            if r > rand_r * 150:
                x = r * math.sin(theta) * math.cos(phi); y = r * math.sin(theta) * math.sin(phi); z = r * math.cos(theta)
                p = self.apply_camera([x, y, z]); items.append((p[2], p))
        items.sort(key=lambda x: x[0])
        for z, p in items:
            px, py = project(p, scale=1.5, cam_dist=5)
            color = QColor.fromHsv((z + 200 + self.time) % 360, 255, 255, 150)
            grad = QRadialGradient(px, py, 6); grad.setColorAt(0, color.lighter(150)); grad.setColorAt(1, color.darker(200))
            painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), 6, 6)

    def draw_double_pendulum(self, painter):
        items = []; L1, L2 = 120, 120
        grid_y = 200
        painter.setPen(QPen(QColor(50, 50, 80, 100), 1))
        for i in range(-5, 6):
            p1 = self.apply_camera([i*50, grid_y, -200]); p2 = self.apply_camera([i*50, grid_y, 200])
            painter.drawLine(QPointF(*project(p1, scale=1, cam_dist=5)), QPointF(*project(p2, scale=1, cam_dist=5)))
            p1 = self.apply_camera([-200, grid_y, i*50]); p2 = self.apply_camera([200, grid_y, i*50])
            painter.drawLine(QPointF(*project(p1, scale=1, cam_dist=5)), QPointF(*project(p2, scale=1, cam_dist=5)))
        path = QPainterPath()
        for i, (x, y) in enumerate(self.dp_history):
            p = self.apply_camera([x*80, grid_y, y*80]); px, py = project(p, scale=1, cam_dist=5)
            if i == 0: path.moveTo(px, py)
            else: path.lineTo(px, py)
        painter.setPen(QPen(QColor(0, 255, 100, 150), 2)); painter.drawPath(path)
        
        x1 = L1 * math.sin(self.dp_theta1); y1 = -L1 * math.cos(self.dp_theta1)
        x2 = x1 + L2 * math.sin(self.dp_theta2); y2 = y1 - L2 * math.cos(self.dp_theta2)
        
        # 3D Extruded Bars
        def draw_bar(p1_3d, p2_3d, thickness, color):
            # Generate 4 corners of the bar (simplified Z-axis extrusion)
            t = thickness
            corners1 = [[p1_3d[0]-t, p1_3d[1], p1_3d[2]-t], [p1_3d[0]+t, p1_3d[1], p1_3d[2]-t], 
                        [p1_3d[0]+t, p1_3d[1], p1_3d[2]+t], [p1_3d[0]-t, p1_3d[1], p1_3d[2]+t]]
            corners2 = [[p2_3d[0]-t, p2_3d[1], p2_3d[2]-t], [p2_3d[0]+t, p2_3d[1], p2_3d[2]-t], 
                        [p2_3d[0]+t, p2_3d[1], p2_3d[2]+t], [p2_3d[0]-t, p2_3d[1], p2_3d[2]+t]]
            # Shadows
            self.draw_shadow(painter, corners1 + corners2, ground_y=grid_y, alpha=100)
            
            r_c1 = [self.apply_camera(c) for c in corners1]
            r_c2 = [self.apply_camera(c) for c in corners2]
            # Z-sort faces
            faces = [
                ([r_c1[0], r_c1[1], r_c2[1], r_c2[0]], color.darker(150)), # Front
                ([r_c1[2], r_c1[3], r_c2[3], r_c2[2]], color.darker(100)), # Back
                ([r_c1[1], r_c1[2], r_c2[2], r_c2[1]], color.lighter(120)), # Right
                ([r_c1[3], r_c1[0], r_c2[0], r_c2[3]], color), # Left
                ([r_c1[0], r_c1[1], r_c1[2], r_c1[3]], color.darker(200)) # Cap 1
            ]
            # Draw sorted
            for pts, col in sorted(faces, key=lambda f: sum(p[2] for p in f[0])/4, reverse=True):
                proj_pts = [QPointF(*project(p, scale=1, cam_dist=5)) for p in pts]
                painter.setBrush(col); painter.setPen(QPen(col.darker(200), 1))
                painter.drawPolygon(QPolygonF(proj_pts))
                
        p_pivot = [0, 0, 0]; p_m1 = [x1, y1, 0]; p_m2 = [x2, y2, 0]
        draw_bar(p_pivot, p_m1, 6, QColor(180, 180, 180))
        draw_bar(p_m1, p_m2, 5, QColor(120, 120, 120))
        
        # Spheres
        items.append((self.apply_camera(p_pivot), 10, QColor(255, 255, 0)))
        items.append((self.apply_camera(p_m1), 15, QColor(255, 0, 0)))
        items.append((self.apply_camera(p_m2), 20, QColor(0, 0, 255)))
        items.sort(key=lambda x: x[0][2])
        for p, r, color in items:
            px, py = project(p, scale=1, cam_dist=5)
            self.draw_shadow(painter, [[p[0], p[1], p[2]]], ground_y=grid_y, alpha=120)
            self.draw_glow(painter, px, py, r, color)
            grad = QRadialGradient(px - r/3, py - r/3, r)
            grad.setColorAt(0, QColor(255, 255, 255)); grad.setColorAt(1, color)
            painter.setBrush(grad); painter.setPen(Qt.NoPen); painter.drawEllipse(QPointF(px, py), r, r)

    def draw_calabi_yau(self, painter):
        items = []; u_steps, v_steps = 40, 40; scale = 120.0
        for i in range(u_steps):
            for j in range(v_steps):
                u1 = (i / u_steps) * 2 * math.pi; u2 = ((i + 1) / u_steps) * 2 * math.pi
                v1 = (j / v_steps) * 2 * math.pi; v2 = ((j + 1) / v_steps) * 2 * math.pi
                def cy_pt(u, v):
                    x = math.cos(u) * (1 + 0.5 * math.cos(3*v)); y = math.sin(u) * (1 + 0.5 * math.cos(3*v)); z = 0.5 * math.sin(3*v)
                    return [x * scale, y * scale, z * scale]
                p1 = self.apply_camera(cy_pt(u1, v1)); p2 = self.apply_camera(cy_pt(u2, v1)); p3 = self.apply_camera(cy_pt(u2, v2)); p4 = self.apply_camera(cy_pt(u1, v2))
                v1_ = [p2[0]-p1[0], p2[1]-p1[1], p2[2]-p1[2]]; v2_ = [p3[0]-p1[0], p3[1]-p1[1], p3[2]-p1[2]]
                normal = normalize(cross_product(v1_, v2_))
                items.append(((p1[2]+p2[2]+p3[2]+p4[2])/4, [p1, p2, p3, p4], "quad", normal))
        items.sort(key=lambda x: x[0])
        for z, pts, type_, n in items:
            proj_pts = [QPointF(*project(p)) for p in pts]
            color = QColor.fromHsv((z * 0.5 + 180 + self.time) % 360, 150, 255)
            lit_color = self.calc_lighting(color.darker(200), n); lit_color.setAlpha(80)
            painter.setBrush(lit_color); painter.setPen(QPen(color.darker(300), 1)); painter.drawPolygon(QPolygonF(proj_pts))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Academic Portals: Advanced Rendering Engine")
        self.resize(1000, 850)
        self.setStyleSheet("background-color: #05050a; color: #e0e0e0;")

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(10, 10, 10, 10)
        
        self.canvas = PortalCanvas()
        self.canvas.parent_window = self
        layout.addWidget(self.canvas, 1)

        controls_layout = QHBoxLayout()
        
        self.combo_portals = QComboBox()
        portals = [
            ("knot", "1. Torus Knot (Topology)"), ("vortex", "2. Vortex (Trigonometry)"), ("tunnel", "3. Warp Tunnel (Perspective)"),
            ("tesseract", "4. Tesseract (4D Geometry)"), ("lissajous", "5. Lissajous Weave (Harmonic Motion)"), ("rose", "6. Rose Curve (Algebraic Geometry)"),
            ("droste", "7. Droste Effect (Fractals)"), ("mobius", "8. Mobius Strip (Non-Orientability)"), ("gravity", "9. Gravity Well (Differential Geometry)"),
            ("penrose", "10. Penrose Triangle (Impossible Object)"), ("hyperbolic", "11. Hyperbolic Disk (Non-Euclidean Geometry)"), ("lorenz", "12. Lorenz Attractor (Chaos Theory)"),
            ("klein", "13. Klein Bottle (4D Topology)"), ("quantum", "14. Quantum Superposition (Probability)"), ("holographic", "15. Holographic Boundary (AdS Space)"),
            ("aizawa", "16. Aizawa Attractor (Dynamical Systems)"), ("harmonics", "17. Spherical Harmonics (Quantum Chemistry)"), ("pendulum", "18. Double Pendulum (Lagrangian Mechanics)"),
            ("calabiyau", "19. Calabi-Yau Manifold (String Theory)")
        ]
        for pid, pname in portals: self.combo_portals.addItem(pname, pid)
        self.combo_portals.currentIndexChanged.connect(self.change_portal)
        self.combo_portals.setStyleSheet("padding: 5px; font-size: 14px; min-width: 350px;")
        controls_layout.addWidget(self.combo_portals)

        self.chk_auto = QCheckBox("Auto-Rotate"); self.chk_auto.setChecked(False); self.chk_auto.stateChanged.connect(self.toggle_auto); controls_layout.addWidget(self.chk_auto)
        self.chk_light = QCheckBox("Lighting"); self.chk_light.setChecked(True); self.chk_light.stateChanged.connect(self.toggle_light); controls_layout.addWidget(self.chk_light)
        self.chk_shadow = QCheckBox("Shadows"); self.chk_shadow.setChecked(True); self.chk_shadow.stateChanged.connect(self.toggle_shadow); controls_layout.addWidget(self.chk_shadow)
        self.chk_glow = QCheckBox("Bloom"); self.chk_glow.setChecked(True); self.chk_glow.stateChanged.connect(self.toggle_glow); controls_layout.addWidget(self.chk_glow)

        self.speed_label = QLabel("Speed: 1.0x"); self.speed_label.setFixedWidth(80)
        self.speed_slider = QSlider(Qt.Horizontal); self.speed_slider.setRange(0, 50); self.speed_slider.setValue(10)
        self.speed_slider.valueChanged.connect(self.change_speed); controls_layout.addWidget(self.speed_label); controls_layout.addWidget(self.speed_slider)
        
        self.lbl_fps = QLabel("FPS: 0"); self.lbl_fps.setFixedWidth(60); controls_layout.addWidget(self.lbl_fps)
        layout.addLayout(controls_layout)
        
        help_label = QLabel("Drag mouse to orbit camera. Scroll to zoom.")
        help_label.setAlignment(Qt.AlignCenter); help_label.setStyleSheet("color: #888; font-size: 12px;")
        layout.addWidget(help_label)

    def change_portal(self, index):
        portal_id = self.combo_portals.itemData(index)
        self.canvas.current_portal = portal_id
        if portal_id == "lorenz": self.canvas.lorenz_state = [0.1, 0.0, 0.0]; self.canvas.lorenz_history.clear()
        elif portal_id == "aizawa": self.canvas.aizawa_state = [0.1, 0.0, 0.0]; self.canvas.aizawa_history.clear()
        elif portal_id == "pendulum": self.canvas.dp_theta1 = math.pi/2; self.canvas.dp_theta2 = math.pi/2; self.canvas.dp_w1 = 0.0; self.canvas.dp_w2 = 0.0; self.canvas.dp_history.clear()
        elif portal_id == "quantum": self.canvas.quantum_collapse_time = self.canvas.time

    def change_speed(self, value):
        speed = value / 10.0; self.canvas.speed = speed; self.speed_label.setText(f"Speed: {speed:.1f}x")
        
    def toggle_auto(self, state): self.canvas.auto_rotate = bool(state)
    def toggle_light(self, state): self.canvas.lighting_enabled = bool(state)
    def toggle_shadow(self, state): self.canvas.shadows_enabled = bool(state)
    def toggle_glow(self, state): self.canvas.glow_enabled = bool(state)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())