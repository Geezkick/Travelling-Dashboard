"""
time_dashboard_super.py
Supercharged Time Travelling Dashboard with:
 - Pygame visuals + vortex particle system
 - Procedural ambient synth during travel (generated PCM)
 - Export logs to file (press E)
 - Particle-based year-readout animation on arrival
 - Preset buttons for famous years
Run: pip install pygame
     python time_dashboard_super.py
"""
import pygame, sys, math, random, os, threading
from collections import deque
from datetime import datetime
from array import array
from time import sleep

# ---------- CONFIG ----------
WIDTH, HEIGHT = 1100, 720
FPS = 60
BG_TOP = (8, 8, 12)
BG_BOTTOM = (4, 0, 18)
NEON = (45, 220, 255)
ACCENT = (140, 30, 255)
FONT_NAME = None
SAMPLE_RATE = 44100
# ----------------------------

pygame.mixer.pre_init(SAMPLE_RATE, -16, 1, 1024)
pygame.init()
screen = pygame.display.set_mode((WIDTH, HEIGHT))
clock = pygame.time.Clock()
pygame.display.set_caption("⏳ TIMECORE • Super Dashboard")
font_small = pygame.font.Font(FONT_NAME, 16)
font_med = pygame.font.Font(FONT_NAME, 20)
font_big = pygame.font.Font(FONT_NAME, 44)
font_mono = pygame.font.Font(FONT_NAME, 18)

# events
PAST_EVENTS = [
    "Steam engines reshape travel","Printing revolution spreads literacy",
    "First public electric grid powers a city","A bold expedition maps unknown coasts",
    "Electric trams push urban growth"
]
FUTURE_EVENTS = [
    "Mars colony celebrates first harvest","AI council mediates governance",
    "Quantum networks enable instant art exchange","Fusion micro-reactors stabilize grids",
    "Neural-class interfaces allow memory-sharing"
]

def lerp(a,b,t): return a + (b-a)*t
def clamp(x,a,b): return max(a, min(b,x))

# ------------------ Sound generation (procedural synth) ------------------
def generate_sine_buffer(freqs, duration=1.0, vol=0.6):
    """Generate mono signed 16-bit PCM bytes for a sequence of (freq, duration_ratio) pairs.
       freqs: list of (freq, dur_ratio) -> we play them sequentially within duration
    """
    total_samples = int(SAMPLE_RATE * duration)
    buf = array('h')
    pos = 0
    for i in range(total_samples):
        t = i / SAMPLE_RATE
        # pick frequency by progress in duration:
        prog = i / total_samples
        # linear interpolate across freqs list
        # freqs is list of (freq_at_point), but allow simple constant sweep:
        # We'll compute base freq by mapping prog to a simple sweep using freqs[0] and freqs[-1]
        if len(freqs) == 1:
            f = freqs[0]
        else:
            f = lerp(freqs[0], freqs[-1], prog)
        # simple sine + gentle FM for richer sound
        fm = 0.5 * math.sin(2*math.pi*(f*0.5)*t)
        sample = int(vol * 32767 * math.sin(2*math.pi*(f + fm) * t))
        buf.append(sample)
        pos += 1
    return buf.tobytes()

def make_travel_sound(duration=3.0):
    # create a sweep from low to high to simulate a warp
    low = random.uniform(60, 120)
    high = random.uniform(600, 1200)
    raw = generate_sine_buffer([low, high], duration=duration, vol=0.7)
    try:
        snd = pygame.mixer.Sound(buffer=raw)
        return snd
    except Exception as e:
        print("Audio creation failed:", e)
        return None

# ------------------ UI widgets ------------------
class Button:
    def __init__(self, rect, text, onclick=None, small=False):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.onclick = onclick
        self.hover = False
        self.small = small

    def draw(self, surf):
        base = ACCENT if self.hover else NEON
        pygame.draw.rect(surf, (18,18,20), self.rect, border_radius=8)
        pygame.draw.rect(surf, base, (self.rect.x, self.rect.y, self.rect.w, 4), border_radius=6)
        f = font_med if not self.small else font_small
        txt = f.render(self.text, True, (230,230,230))
        surf.blit(txt, txt.get_rect(center=self.rect.center))

    def handle(self, e):
        if e.type == pygame.MOUSEMOTION:
            self.hover = self.rect.collidepoint(e.pos)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            if self.rect.collidepoint(e.pos) and self.onclick:
                self.onclick()

class InputBox:
    def __init__(self, rect, text="2025"):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.active = False
        self.cursor_timer = 0

    def draw(self, surf):
        color = (30,30,40) if not self.active else (40,60,80)
        pygame.draw.rect(surf, color, self.rect, border_radius=6)
        pygame.draw.rect(surf, (60,120,180) if self.active else (40,40,40), self.rect, 2, border_radius=6)
        txt = font_mono.render(self.text, True, (200,230,255))
        surf.blit(txt, (self.rect.x + 10, self.rect.y + (self.rect.h - txt.get_height())//2))
        if self.active:
            self.cursor_timer = (self.cursor_timer + 1) % 60
            if self.cursor_timer < 30:
                cursor_x = self.rect.x + 12 + txt.get_width()
                pygame.draw.rect(surf, (200,230,255), (cursor_x, self.rect.y + 8, 2, self.rect.h - 16))

    def handle(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.active = self.rect.collidepoint(e.pos)
        if e.type == pygame.KEYDOWN and self.active:
            if e.key == pygame.K_RETURN:
                self.active = False
            elif e.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            else:
                ch = e.unicode
                if ch.isdigit() or (ch == '-' and len(self.text)==0):
                    self.text += ch

# ------------------ Particles & Vortex ------------------
class VortexParticle:
    def __init__(self, cx, cy):
        self.cx = cx; self.cy = cy
        self.reset()

    def reset(self):
        self.angle = random.uniform(0, math.tau)
        self.radius = random.uniform(60, min(WIDTH,HEIGHT)//2)
        self.speed = random.uniform(0.015, 0.08)
        self.shrink = random.uniform(0.6, 1.0)
        self.size = random.uniform(1.2, 3.8)
        self.color = (random.randint(120,255), random.randint(150,255), 255)
        self.life = random.uniform(2.5, 6.0)
        self.age = 0.0

    def update(self, dt, pull_strength=0.0):
        self.age += dt
        self.angle += self.speed * (1 + pull_strength*2)
        self.radius -= (0.5 + pull_strength*6) * dt * self.shrink
        if self.radius < 6 or self.age > self.life:
            self.reset()

    def draw(self, surf, tx=0, ty=0):
        x = tx + math.cos(self.angle) * self.radius
        y = ty + math.sin(self.angle) * self.radius * 0.7
        s = max(1, self.size * (0.6 + (1 - self.radius/300)))
        for i, scale in enumerate([3.2, 2.0, 1.0]):
            alpha = int(40 / (i+1))
            surf_alpha = pygame.Surface((int(s*6), int(s*6)), pygame.SRCALPHA)
            pygame.draw.circle(surf_alpha, (*self.color, alpha), (surf_alpha.get_width()//2, surf_alpha.get_height()//2), int(s*(3.0-scale)))
            surf.blit(surf_alpha, (x - surf_alpha.get_width()//2, y - surf_alpha.get_height()//2))

# ------------------ Year particles (text -> particles) ------------------
class YearParticle:
    def __init__(self, x,y, color):
        self.x = x; self.y = y
        self.vx = random.uniform(-120,120)
        self.vy = random.uniform(-260, -40)  # shoot upward-ish
        self.life = random.uniform(0.9, 2.2)
        self.age = 0.0
        self.color = color
        self.size = random.uniform(1.0, 3.6)

    def update(self, dt):
        self.age += dt
        self.vy += 600 * dt  # gravity
        self.x += self.vx * dt
        self.y += self.vy * dt
        # drag
        self.vx *= (1 - dt*2)
        self.size *= (1 - dt*0.3)

    def draw(self, surf):
        if self.age < self.life:
            alpha = int(255 * (1 - self.age / self.life))
            s = max(1, int(self.size))
            surf_alpha = pygame.Surface((s*3, s*3), pygame.SRCALPHA)
            pygame.draw.circle(surf_alpha, (*self.color, alpha), (s, s), s)
            surf.blit(surf_alpha, (int(self.x), int(self.y)))

# ------------------ Dashboard ------------------
class Dashboard:
    def __init__(self):
        self.cx, self.cy = WIDTH//2 + 120, HEIGHT//2 - 50
        self.particles = [VortexParticle(self.cx, self.cy) for _ in range(220)]
        self.input = InputBox((40, 120, 180, 44), text=str(datetime.now().year))
        self.traveling = False; self.travel_time = 0.0; self.travel_duration = 3.2
        self.progress = 0.0
        self.logs = deque(maxlen=12)
        self.target_year = int(datetime.now().year)
        self.timeline_offset = 0.0; self.target_offset = 0.0
        self.button = Button((40, 180, 180, 46), "TRAVEL 🚀", onclick=self.start_travel)
        # presets
        self.preset_buttons = []
        preset_years = [1969, 2001, 2125, 3025]
        for i, y in enumerate(preset_years):
            b = Button((40 + i*94, 240, 86, 36), str(y), onclick=(lambda yr=y: self.set_preset(yr)), small=True)
            self.preset_buttons.append(b)
        self.neon_text_timer = 0
        self.year_particles = []  # YearParticle list
        self.travel_sound = None
        self.sound_channel = None

    def set_preset(self, yr):
        self.input.text = str(yr)

    def add_log(self, text):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.logs.appendleft(f"[{timestamp}] {text}")

    def start_travel(self):
        txt = self.input.text.strip()
        try:
            year = int(txt)
        except:
            self.add_log("ERROR: Invalid year input.")
            return
        self.target_year = year
        self.traveling = True; self.travel_time = 0.0; self.progress = 0.0
        self.add_log(f"Initiating jump to {year}...")
        self.target_offset = clamp((year - 2000) * 6, -4000, 4000)
        # play travel sound
        self.travel_sound = make_travel_sound(duration=self.travel_duration)
        if self.travel_sound:
            # play in a non-blocking way
            try:
                self.sound_channel = self.travel_sound.play()
            except:
                self.sound_channel = None

    def update(self, dt):
        pull = 0.0
        if self.traveling:
            t = clamp(self.travel_time / self.travel_duration, 0, 1)
            pull = math.sin(t * math.pi) * 2.8
        for p in self.particles:
            p.update(dt, pull_strength=pull)
        if self.traveling:
            self.travel_time += dt
            self.progress = clamp(self.travel_time / self.travel_duration, 0, 1)
            if self.travel_time >= self.travel_duration:
                self.traveling = False; self.progress = 1.0
                # stop sound gracefully
                if self.sound_channel:
                    try:
                        self.sound_channel.fadeout(400)
                    except:
                        pass
                self.on_arrival()
        else:
            self.progress = lerp(self.progress, 0.0, dt*0.6)
        self.timeline_offset = lerp(self.timeline_offset, self.target_offset, dt * 3.0)
        self.neon_text_timer = (self.neon_text_timer + dt*6) % 6
        # update year particles
        for yp in list(self.year_particles):
            yp.update(dt)
            if yp.age > yp.life:
                try: self.year_particles.remove(yp)
                except: pass

    def on_arrival(self):
        year = self.target_year
        if year < datetime.now().year:
            event = random.choice(PAST_EVENTS)
            self.add_log(f"Arrived {year} — {event} (past)")
        elif year == datetime.now().year:
            self.add_log(f"Arrived {year} — Present stabilized.")
        else:
            event = random.choice(FUTURE_EVENTS)
            self.add_log(f"Arrived {year} — {event} (future)")
        # particle burst
        for _ in range(40):
            p = random.choice(self.particles)
            p.radius = random.uniform(6, 60); p.angle = random.uniform(0, math.tau); p.speed *= 1.8; p.life = 0.9
        # create year particle animation from rendered text
        self.spawn_year_particles(str(year))

    def spawn_year_particles(self, text):
        # render text to a surface, sample pixels and create YearParticles
        surf = font_big.render(text, True, (255,255,255))
        w,h = surf.get_size()
        # center in core area
        core_x = WIDTH//2 + 120
        core_y = HEIGHT//2 - 50
        # sample pixels every step to avoid too many particles
        step = 4
        for sx in range(0, w, step):
            for sy in range(0, h, step):
                try:
                    c = surf.get_at((sx, sy))
                except IndexError:
                    continue
                # non-transparent / bright pixel
                if c[0] > 20 or c[1] > 20 or c[2] > 20:
                    # map to world coords relative to core
                    px = core_x - w//2 + sx + random.uniform(-2,2)
                    py = core_y - h//2 + sy + random.uniform(-2,2)
                    col = (min(255, NEON[0] + random.randint(-20,20)), NEON[1], NEON[2])
                    self.year_particles.append(YearParticle(px, py, col))

    def export_logs(self, path="timecore_logs.txt"):
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write("---- Export at " + datetime.now().isoformat() + " ----\n")
                for l in reversed(self.logs):
                    f.write(l + "\n")
                f.write("\n")
            self.add_log(f"Logs exported to {path}")
        except Exception as e:
            self.add_log(f"EXPORT ERROR: {e}")

    def draw_gradient_bg(self):
        top = BG_TOP; bottom = BG_BOTTOM
        rect = pygame.Surface((WIDTH, HEIGHT))
        for y in range(HEIGHT):
            t = y / HEIGHT
            r = int(lerp(top[0], bottom[0], t))
            g = int(lerp(top[1], bottom[1], t))
            b = int(lerp(top[2], bottom[2], t))
            pygame.draw.line(rect, (r,g,b), (0,y), (WIDTH,y))
        screen.blit(rect, (0,0))

    def draw(self):
        self.draw_gradient_bg()
        # left panel
        panel = pygame.Surface((280, HEIGHT - 60), pygame.SRCALPHA)
        pygame.draw.rect(panel, (12,12,16,230), (0,0,panel.get_width(), panel.get_height()), border_radius=12)
        title_txt = font_big.render("TIMECORE • STATION", True, NEON)
        panel.blit(title_txt, (14, 16))
        subtitle = font_small.render("Quantum Interface • v1.2", True, (160,200,230))
        panel.blit(subtitle, (18, 70))
        # label + input + button
        label = font_small.render("Target Year", True, (160,200,230))
        panel.blit(label, (16, 108))
        self.input.draw(panel)
        self.button.draw(panel)
        # presets
        for b in self.preset_buttons:
            b.draw(panel)
        # logs
        log_y = 320
        log_title = font_small.render("Console (E -> export)", True, (180,220,255))
        panel.blit(log_title, (16, log_y))
        for i, l in enumerate(self.logs):
            t = font_mono.render(l, True, (190, 220, 245))
            panel.blit(t, (18, log_y + 24 + i*20))
        screen.blit(panel, (20, 30))

        # center glass area for vortex
        glass_w, glass_h = 620, 520
        glass_x, glass_y = WIDTH//2 - 40, 60
        glass = pygame.Surface((glass_w, glass_h), pygame.SRCALPHA)
        pygame.draw.rect(glass, (6,8,12,120), (0,0,glass_w,glass_h), border_radius=14)
        vortex_surf = pygame.Surface((glass_w, glass_h), pygame.SRCALPHA)
        for p in self.particles:
            p.draw(vortex_surf, tx=glass_w//2 + 20, ty=glass_h//2 + 10)
        glass.blit(vortex_surf, (0,0), special_flags=pygame.BLEND_ADD)
        screen.blit(glass, (glass_x, glass_y))

        # core circles & year
        core_x = glass_x + glass_w//2 + 20
        core_y = glass_y + glass_h//2 + 10
        for i, r in enumerate([110, 70, 40]):
            s = pygame.Surface((r*2, r*2), pygame.SRCALPHA)
            alpha = 28 if i==0 else (38 if i==1 else 220)
            color = (NEON[0], NEON[1], NEON[2], alpha)
            pygame.draw.circle(s, color, (r,r), r)
            screen.blit(s, (core_x - r, core_y - r), special_flags=pygame.BLEND_ADD)
        core_label = font_big.render(f"{self.target_year}", True, (12,14,18))
        screen.blit(core_label, core_label.get_rect(center=(core_x, core_y)))

        # progress bar
        bar_w = 480; bar_h = 14
        bx = core_x - bar_w//2; by = core_y + 100
        pygame.draw.rect(screen, (20,20,28), (bx, by, bar_w, bar_h), border_radius=8)
        pygame.draw.rect(screen, NEON, (bx, by, int(bar_w * self.progress), bar_h), border_radius=8)

        # timeline bottom
        timeline_y = HEIGHT - 86
        pygame.draw.rect(screen, (6,6,10, 200), (0, timeline_y-12, WIDTH, 120), 0)
        pygame.draw.line(screen, (40,40,50), (0, timeline_y), (WIDTH, timeline_y), 2)
        start_year = 1900; end_year = 3200
        tick_spacing = 6
        origin_x = WIDTH//2 - int(self.timeline_offset)
        for y in range(start_year, end_year+1, 25):
            x = origin_x + (y - 2000) * tick_spacing
            if -50 < x < WIDTH + 50:
                pygame.draw.line(screen, (90,90,110), (x, timeline_y - 10), (x, timeline_y + 10), 2)
                label = font_small.render(str(y), True, (200,220,255))
                screen.blit(label, (x - label.get_width()//2, timeline_y + 16))
        # marker
        pygame.draw.polygon(screen, ACCENT, [(WIDTH//2 - 8, timeline_y - 22),(WIDTH//2 + 8, timeline_y - 22),(WIDTH//2, timeline_y - 6)])

        # HUD
        time_surf = font_small.render(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), True, (210,230,240))
        screen.blit(time_surf, (WIDTH - time_surf.get_width() - 28, 22))
        hint = font_small.render("Click year box → type year → TRAVEL • E = export logs", True, (190,210,230))
        screen.blit(hint, (WIDTH - hint.get_width() - 28, 48))

        # draw year particles
        for yp in self.year_particles:
            yp.draw(screen)

        # neon title
        glow = font_big.render("⏳ TIMECORE • STATION", True, (int(lerp(NEON[0],255,abs(math.sin(self.neon_text_timer)))), NEON[1], NEON[2]))
        screen.blit(glow, glow.get_rect(center=(WIDTH//2 + 120, 34)))

# ---- main loop ----
dash = Dashboard()

def handle_events():
    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            # export logs on exit
            dash.export_logs()
            pygame.quit(); sys.exit()
        dash.input.handle(e)
        dash.button.handle(e)
        for b in dash.preset_buttons: b.handle(e)
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                dash.export_logs(); pygame.quit(); sys.exit()
            if e.key == pygame.K_RETURN:
                dash.start_travel()
            if e.key == pygame.K_e:
                dash.export_logs()

while True:
    dt = clock.tick(FPS) / 1000.0
    handle_events()
    dash.update(dt)
    screen.fill((0,0,0))
    dash.draw()
    pygame.display.flip()
