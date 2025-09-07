import pygame, sys, math, random
from datetime import datetime

# ---------------- CONFIG ----------------
WINDOW_W, WINDOW_H = 1000, 320
BG_COLOR = (0, 0, 0)
FPS = 60

PIXEL_SIZE = 10
PIXEL_SPACING = 2
DIGIT_W = 6
DIGIT_H = 8
DIGIT_SCALE = 1
DIGIT_PADDING = 22

MORPH_DURATION = 0.46   # seconds for morph (gather) movement
FADE_DURATION = 0.30    # fade in/out time for newly created / removed pixels

USE_12H = True

PIXEL_COLOR_MAIN = (40, 225, 255)   # cyan
PIXEL_COLOR_ACC = (40, 225, 255)    # magenta
COLON_COLOR = (255, 220, 120)

# ---------------- DIGIT PATTERNS (6x8) ----------------
DIGIT_MAP_RAW = {
    '0': ["011110","100001","100011","100101","101001","110001","100001","011110"],
    '1': ["001100","011100","001100","001100","001100","001100","001100","011110"],
    '2': ["011110","100001","000001","000010","000100","001000","010000","111111"],
    '3': ["011110","100001","000001","001110","000001","000001","100001","011110"],
    '4': ["000100","001100","010100","100100","111111","000100","000100","001110"],
    '5': ["111111","100000","100000","111110","000001","000001","100001","011110"],
    '6': ["001110","010000","100000","111110","100001","100001","100001","011110"],
    '7': ["111111","000001","000010","000100","001000","010000","010000","010000"],
    '8': ["011110","100001","100001","011110","100001","100001","100001","011110"],
    '9': ["011110","100001","100001","100001","011111","000001","000010","011100"],
    ':': ["000000","000000","001100","001100","000000","001100","001100","000000"],
    ' ': ["000000"] * DIGIT_H,
}

# Precompute coords per digit
DIGIT_COORDS = {}
for ch, rows in DIGIT_MAP_RAW.items():
    coords = []
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == '1':
                coords.append((x, y))
    DIGIT_COORDS[ch] = coords

# ---------------- LAYOUT ----------------
def compute_layout(surface_w, surface_h):
    # We will display: H H : M M : S S  => 8 slots
    pixel_total_w = DIGIT_W * (PIXEL_SIZE + PIXEL_SPACING) - PIXEL_SPACING
    digit_visual_w = int(pixel_total_w * DIGIT_SCALE)
    colon_w = int(PIXEL_SIZE * 1.2)
    total_w = digit_visual_w * 6 + colon_w * 2 + DIGIT_PADDING * 7
    start_x = (surface_w - total_w) // 2
    y_center = surface_h // 2
    positions = []
    x = start_x
    for i in range(8):
        # slots: 0,1 digits, 2 colon, 3,4 digits, 5 colon, 6,7 digits
        if i in (2, 5):
            positions.append((x + colon_w//2, y_center))
            x += colon_w + DIGIT_PADDING
        else:
            positions.append((x + digit_visual_w//2, y_center))
            x += digit_visual_w + DIGIT_PADDING
    return positions, digit_visual_w, colon_w

# ---------------- PARTICLE CLASS ----------------
class Particle:
    def __init__(self, x, y, color):
        # floating positions
        self.x = float(x)
        self.y = float(y)
        # motion target
        self.tx = float(x)
        self.ty = float(y)
        # start for easing
        self.sx = float(x)
        self.sy = float(y)
        self.start_time = 0.0
        self.duration = 0.0
        # alpha for fade in/out (0..255)
        self.alpha = 255
        self.target_alpha = 255
        self.alpha_start = 255
        self.alpha_start_time = 0.0
        self.alpha_dur = 0.0
        # color
        self.color = color

    def set_move(self, tx, ty, now, dur=MORPH_DURATION):
        self.sx, self.sy = self.x, self.y
        self.tx, self.ty = float(tx), float(ty)
        self.start_time = now
        self.duration = dur

    def set_fade(self, to_alpha, now, dur=FADE_DURATION):
        self.alpha_start = self.alpha
        self.target_alpha = to_alpha
        self.alpha_start_time = now
        self.alpha_dur = dur

    def update(self, now):
        # update position easing (ease in-out)
        if self.duration > 0:
            t = (now - self.start_time) / self.duration
            if t >= 1.0:
                self.x, self.y = self.tx, self.ty
                self.duration = 0.0
            else:
                eased = (1 - math.cos(math.pi * t)) / 2
                self.x = self.sx + (self.tx - self.sx) * eased
                self.y = self.sy + (self.ty - self.sy) * eased
        # update alpha
        if self.alpha_dur > 0:
            ta = (now - self.alpha_start_time) / self.alpha_dur
            if ta >= 1.0:
                self.alpha = self.target_alpha
                self.alpha_dur = 0.0
            else:
                self.alpha = int(self.alpha_start + (self.target_alpha - self.alpha_start) * ta)

# ---------------- UTIL: greedy nearest assignment ----------------
def nearest_assign(particles, targets):
    # particles: list of Particle objects
    # targets: list of (x,y)
    # Returns pairs list (particle, target), remaining_particles, remaining_targets
    remaining_p = particles[:]
    remaining_t = targets[:]
    pairs = []
    # greedy: pick smallest distance pair repeatedly
    while remaining_p and remaining_t:
        best = None
        best_dist = None
        for p in remaining_p:
            for t in remaining_t:
                dx = p.x - t[0]; dy = p.y - t[1]
                d = dx*dx + dy*dy
                if best_dist is None or d < best_dist:
                    best = (p, t)
                    best_dist = d
        if best is None:
            break
        p_chosen, t_chosen = best
        pairs.append((p_chosen, t_chosen))
        remaining_p.remove(p_chosen)
        remaining_t.remove(t_chosen)
    return pairs, remaining_p, remaining_t

# ---------------- BUILD absolute pixel target positions for a char and slot ----------------
def build_targets_for_char(ch, slot_pos):
    cx, cy = slot_pos
    pixel_total_w = DIGIT_W * (PIXEL_SIZE + PIXEL_SPACING) - PIXEL_SPACING
    pixel_total_h = DIGIT_H * (PIXEL_SIZE + PIXEL_SPACING) - PIXEL_SPACING
    top_left_x = cx - pixel_total_w // 2
    top_left_y = cy - pixel_total_h // 2
    targets = []
    for gx, gy in DIGIT_COORDS.get(ch, []):
        px = top_left_x + gx * (PIXEL_SIZE + PIXEL_SPACING) * DIGIT_SCALE + PIXEL_SIZE/2
        py = top_left_y + gy * (PIXEL_SIZE + PIXEL_SPACING) * DIGIT_SCALE + PIXEL_SIZE/2
        targets.append((px, py))
    return targets

# ---------------- MAIN ----------------
def main():
    global USE_12H
    pygame.init()
    screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
    pygame.display.set_caption("Pixel Morph Clock")
    clock = pygame.time.Clock()
    positions, slot_w, colon_w = compute_layout(WINDOW_W, WINDOW_H)

    # per-slot particle lists
    slot_particles = [[] for _ in range(8)]

    last_display = None
    use_12h = USE_12H

    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0
        now = pygame.time.get_ticks() / 1000.0

        # events
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    running = False
                elif ev.key == pygame.K_t:
                    use_12h = not use_12h

        # current time slots
        dt_now = datetime.now()
        hour = dt_now.hour
        if use_12h:
            hour = hour % 12
            if hour == 0:
                hour = 12
        time_digits = f"{hour:02d}{dt_now.minute:02d}{dt_now.second:02d}"
        display_chars = [time_digits[0], time_digits[1], ':',
                         time_digits[2], time_digits[3], ':',
                         time_digits[4], time_digits[5]]
        display_str = ''.join(display_chars)

        # When time changes, compute transitions slot-by-slot
        if display_str != last_display:
            # For each slot compute targets
            for idx, ch in enumerate(display_chars):
                targets = build_targets_for_char(ch, positions[idx])
                particles = slot_particles[idx]

                # Greedy assignment existing -> targets
                pairs, remaining_particles, remaining_targets = nearest_assign(particles, targets)

                now_time = pygame.time.get_ticks() / 1000.0

                # Assigned pairs: move assigned particles to their targets (morph)
                for p, t in pairs:
                    p.set_move(t[0], t[1], now_time, dur=MORPH_DURATION)
                    p.set_fade(255, now_time, dur=FADE_DURATION)  # ensure visible
                # Remaining targets: need new particles (create them)
                for t in remaining_targets:
                    # create new particle at a sensible start: choose random existing particle pos if exists,
                    # otherwise at target (will fade in)
                    if particles:
                        src = random.choice(particles)
                        px, py = src.x + random.uniform(-8, 8), src.y + random.uniform(-8, 8)
                    else:
                        # start at target but alpha 0 (fade in)
                        px, py = t
                        px += random.uniform(-20, 20)
                        py += random.uniform(-20, 20)
                    new_p = Particle(px, py, PIXEL_COLOR_MAIN if random.random() < 0.7 else PIXEL_COLOR_ACC)
                    new_p.alpha = 0
                    new_p.set_fade(255, now_time, dur=FADE_DURATION)
                    new_p.set_move(t[0], t[1], now_time, dur=MORPH_DURATION)
                    particles.append(new_p)

                # Remaining particles: surplus old particles not mapped to any target
                # We'll fade them out gracefully while moving them slightly toward center of slot
                if remaining_particles:
                    # compute slot center as attractor to avoid random wandering
                    slot_cx, slot_cy = positions[idx]
                    for p in remaining_particles:
                        # move slightly toward center and fade out
                        tx = slot_cx + random.uniform(-8, 8)
                        ty = slot_cy + random.uniform(-8, 8)
                        p.set_move(tx, ty, now_time, dur=MORPH_DURATION * 0.6)
                        p.set_fade(0, now_time, dur=FADE_DURATION)
                    # After fade completes we'll remove them in update/cleanup below

            last_display = display_str

        # Update particles and cleanup faded ones
        for idx in range(len(slot_particles)):
            new_list = []
            for p in slot_particles[idx]:
                p.update(now)
                # keep particle if alpha > 0 or it's moving to reappear (alpha==0 but fade-in pending)
                if p.alpha > 0 or p.alpha_dur > 0:
                    new_list.append(p)
            slot_particles[idx] = new_list

        # draw
        screen.fill(BG_COLOR)

        # draw each slot's pixels
        for idx, plist in enumerate(slot_particles):
            for p in plist:
                a = max(0, min(255, int(p.alpha)))
                # composite color with alpha
                col = p.color + (a,)
                # Pygame doesn't take RGBA directly in draw, so use a small surface
                rect = pygame.Rect(int(p.x - PIXEL_SIZE/2), int(p.y - PIXEL_SIZE/2), PIXEL_SIZE, PIXEL_SIZE)
                s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                s.fill(col)
                screen.blit(s, rect.topleft)

        # draw colons separately as small pixel groups (they are also managed in slot_particles but ensure blinking)
        # For blinking effect map colon visibility to seconds parity
        sec = dt_now.second
        colon_visible = (sec % 2 == 0)
        if not colon_visible:
            # dim colon particles (if any) by multiplying alpha
            # (they are already in slot_particles; nothing additional required)
            pass

        # HUD small
        font = pygame.font.SysFont("Consolas", 14)
        hud = f"Mode: {'12H' if use_12h else '24H'} T to toggle"
        surf = font.render(hud, True, (180, 180, 180))
        screen.blit(surf, (12, WINDOW_H - 22))

        pygame.display.flip()

    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()