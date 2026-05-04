import pygame
import random
import sys
import time
from copy import deepcopy
import math

# -------------------------
# Configuration / Constants
# -------------------------
CELL_SIZE = 30
COLUMNS = 10
ROWS = 20
WIDTH = CELL_SIZE * COLUMNS
HEIGHT = CELL_SIZE * ROWS
SIDE_PANEL = 200
WINDOW_WIDTH = WIDTH + SIDE_PANEL
WINDOW_HEIGHT = HEIGHT
FPS = 60

FALL_SPEED_START = 0.8  # seconds per cell at level 0
LOCK_DELAY = 2.0  # seconds allowed to rotate after contact

# Level progression settings
LEVEL_ROWS = 25          # rows per level
WIN_ROWS = 300           # rows required to win
FALL_SPEED_MULTIPLIER = 0.85  # applied per level

# Continuous key repeat settings
MOVE_INITIAL_DELAY = 0.14
MOVE_REPEAT_DELAY = 0.06
SOFT_DROP_SCORE = 1

# Lose animation
LOSE_ANIM_DURATION = 1.6  # seconds
PARTICLE_GRAVITY = 800.0  # pixels per second^2

# Colors
BLACK = (8, 10, 12)
PLAYFIELD_BG = (18, 20, 22)
GRID_COLOR = (50, 50, 55)
GHOST_ALPHA = 80
WHITE = (230, 230, 230)
PANEL_BG = (14, 16, 18)

COLORS = {
    'I': (0, 240, 240),
    'O': (240, 240, 0),
    'T': (160, 0, 240),
    'S': (0, 240, 0),
    'Z': (240, 0, 0),
    'J': (0, 0, 240),
    'L': (240, 160, 0),
}

# -------------------------
# Base tetromino definitions (single canonical rotation)
# -------------------------
BASE_TETROMINO = {
    'I': [[0,1],[1,1],[2,1],[3,1]],
    'O': [[1,0],[2,0],[1,1],[2,1]],
    'T': [[1,0],[0,1],[1,1],[2,1]],
    'S': [[1,0],[2,0],[0,1],[1,1]],
    'Z': [[0,0],[1,0],[1,1],[2,1]],
    'J': [[0,0],[0,1],[1,1],[2,1]],
    'L': [[2,0],[0,1],[1,1],[2,1]],
}

# -------------------------
# SRS wall-kick tables
# -------------------------
SRS_KICKS_JLSTZ = {
    (0, 1): [(0,0), (-1,0), (-1,1), (0,-2), (-1,-2)],
    (1, 0): [(0,0), (1,0), (1,-1), (0,2), (1,2)],
    (1, 2): [(0,0), (1,0), (1,-1), (0,2), (1,2)],
    (2, 1): [(0,0), (-1,0), (-1,1), (0,-2), (-1,-2)],
    (2, 3): [(0,0), (1,0), (1,1), (0,-2), (1,-2)],
    (3, 2): [(0,0), (-1,0), (-1,-1), (0,2), (-1,2)],
    (3, 0): [(0,0), (-1,0), (-1,-1), (0,2), (-1,2)],
    (0, 3): [(0,0), (1,0), (1,1), (0,-2), (1,-2)],
}

SRS_KICKS_I = {
    (0, 1): [(0,0), (-2,0), (1,0), (-2,-1), (1,2)],
    (1, 0): [(0,0), (2,0), (-1,0), (2,1), (-1,-2)],
    (1, 2): [(0,0), (-1,0), (2,0), (-1,2), (2,-1)],
    (2, 1): [(0,0), (1,0), (-2,0), (1,-2), (-2,1)],
    (2, 3): [(0,0), (2,0), (-1,0), (2,1), (-1,-2)],
    (3, 2): [(0,0), (-2,0), (1,0), (-2,-1), (1,2)],
    (3, 0): [(0,0), (1,0), (-2,0), (1,-2), (-2,1)],
    (0, 3): [(0,0), (-1,0), (2,0), (-1,2), (2,-1)],
}

SRS_KICKS_O = {}

# -------------------------
# Helper functions
# -------------------------
def rotate90(coords):
    return [[y, -x] for x, y in coords]

def normalize(coords):
    min_x = min(c[0] for c in coords)
    min_y = min(c[1] for c in coords)
    return [[c[0] - min_x, c[1] - min_y] for c in coords]

def build_states(kind):
    base = deepcopy(BASE_TETROMINO[kind])
    states = []
    cur = deepcopy(base)
    for _ in range(4):
        states.append(normalize(cur))
        cur = rotate90(cur)
    return states

TETROMINOES = {k: build_states(k) for k in BASE_TETROMINO.keys()}

def clamp(v, a, b):
    return max(a, min(b, v))

# -------------------------
# Piece class
# -------------------------
class Piece:
    def __init__(self, kind):
        self.kind = kind
        self.states = TETROMINOES[kind]
        self.rot_index = 0
        self.blocks = [list(b) for b in self.states[self.rot_index]]
        self.x = COLUMNS // 2 - 2
        self.y = -2

    def get_cells(self):
        return [(self.x + bx, self.y + by) for bx, by in self.blocks]

    def rotate_inplace(self, to_index):
        self.rot_index = to_index % len(self.states)
        self.blocks = [list(b) for b in self.states[self.rot_index]]

    def clone_with_rotation(self, to_index):
        new = Piece(self.kind)
        new.x, new.y = self.x, self.y
        new.rot_index = to_index % len(self.states)
        new.blocks = [list(b) for b in self.states[new.rot_index]]
        return new

# -------------------------
# Game class
# -------------------------


# Call this once at program start (before creating sounds)
pygame.mixer.pre_init(44100, -16, 2, 2048)
pygame.init()
pygame.mixer.init()

# Load and play (loop indefinitely)
pygame.mixer.music.load("tetris_theme.mp3")
pygame.mixer.music.set_volume(0.6)   # 0.0 to 1.0
pygame.mixer.music.play(loops=-1)

class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Tetris")
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()
        # Use Times New Roman for all UI text
        self.font_small = pygame.font.SysFont("Times New Roman", 16)
        self.font = pygame.font.SysFont("Times New Roman", 18)
        self.font_big = pygame.font.SysFont("Times New Roman", 36)
        self.prev_pieces = []
        self.reset()

    def reset(self):
        self.grid = [[None for _ in range(COLUMNS)] for _ in range(ROWS)]
        self.score = 0
        self.level = 0
        self.lines_cleared = 0
        self.game_over = False
        self.win = False
        self.paused = False
        self.fall_speed = FALL_SPEED_START
        self.last_fall_time = time.time()
        self.current = self.next_piece()
        self.next = self.next_piece()
        self.hold = None
        self.hold_used = False
        self.lock_timer = None
        self.locked = False
        self.last_move_time = time.time()
        self.move_key_held = {'left': False, 'right': False, 'down': False}
        self.move_key_time = {'left': 0.0, 'right': 0.0, 'down': 0.0}
        # lose animation state (scatter)
        self.lose_anim_playing = False
        self.lose_anim_start = None
        self.lose_anim_done = False
        self.particles = []  # for scatter animation

    # -------------------------
    # Piece generation
    # -------------------------
    def next_piece(self):
        kinds = list(TETROMINOES.keys())
        while True:
            kind = random.choice(kinds)
            if len(self.prev_pieces) >= 2 and self.prev_pieces[-1] == kind and self.prev_pieces[-2] == kind:
                continue
            self.prev_pieces.append(kind)
            if len(self.prev_pieces) > 50:
                self.prev_pieces = self.prev_pieces[-50:]
            return Piece(kind)

    # -------------------------
    # Validation / locking / clearing
    # -------------------------
    def valid(self, piece):
        for x, y in piece.get_cells():
            if x < 0 or x >= COLUMNS:
                return False
            if y >= ROWS:
                return False
            if y >= 0 and self.grid[y][x] is not None:
                return False
        return True

    def lock_piece(self):
        placed_above_top = False
        for x, y in self.current.get_cells():
            if 0 <= y < ROWS:
                self.grid[y][x] = self.current.kind
            else:
                if y < 0:
                    placed_above_top = True
        self.clear_lines()
        self.current = self.next
        self.next = self.next_piece()
        self.lock_timer = None
        self.hold_used = False
        # spawn collision or placed above top -> lose
        if not self.valid(self.current) or placed_above_top:
            self.game_over = True
            self.win = False
            self.start_scatter_lose_animation()

    def clear_lines(self):
        new_grid = []
        cleared = 0
        for row in self.grid:
            if all(cell is not None for cell in row):
                cleared += 1
            else:
                new_grid.append(row)
        for _ in range(cleared):
            new_grid.insert(0, [None for _ in range(COLUMNS)])
        self.grid = new_grid
        if cleared > 0:
            self.lines_cleared += cleared
            points = 100 * cleared * cleared
            self.score += points
            self.check_level_progression()

    # -------------------------
    # Level progression (by rows)
    # -------------------------
    def check_level_progression(self):
        new_level = self.lines_cleared // LEVEL_ROWS
        if new_level > self.level:
            self.level = new_level
            # update fall speed multiplicatively per level
            self.fall_speed = max(0.02, FALL_SPEED_START * (FALL_SPEED_MULTIPLIER ** self.level))
        # win condition by rows cleared
        if self.lines_cleared >= WIN_ROWS:
            self.win = True
            self.game_over = True
            # do not play lose animation on win

    # -------------------------
    # Movement / rotation / drop / hold (with SRS)
    # Rotation behavior: always rotate clockwise (consistent)
    # -------------------------
    def hard_drop(self):
        while True:
            self.current.y += 1
            if not self.valid(self.current):
                self.current.y -= 1
                break
        self.lock_piece()
        self.last_fall_time = time.time()

    def update(self, dt):
        if self.paused or self.game_over:
            return
        now = time.time()
        if now - self.last_fall_time >= self.fall_speed:
            self.current.y += 1
            if not self.valid(self.current):
                self.current.y -= 1
                if self.lock_timer is None:
                    self.lock_timer = now
                else:
                    if now - self.lock_timer >= LOCK_DELAY:
                        self.lock_piece()
            else:
                self.lock_timer = None
            self.last_fall_time = now

    def try_move(self, dx, dy):
        if self.game_over or self.paused:
            return False
        p = Piece(self.current.kind)
        p.x, p.y = self.current.x + dx, self.current.y + dy
        p.rot_index = self.current.rot_index
        p.blocks = [list(b) for b in self.current.blocks]
        if self.valid(p):
            self.current.x += dx
            self.current.y += dy
            if self.lock_timer is not None:
                if not self.is_contacting():
                    self.lock_timer = None
            return True
        return False

    def is_contacting(self):
        p = Piece(self.current.kind)
        p.x, p.y = self.current.x, self.current.y + 1
        p.rot_index = self.current.rot_index
        p.blocks = [list(b) for b in self.current.blocks]
        return not self.valid(p)

    def try_rotate(self):
        """
        Rotate clockwise consistently.
        Uses SRS kick tables for I and for J/L/S/T/Z. O has no kicks.
        """
        if self.game_over or self.paused:
            return False
        from_idx = self.current.rot_index
        to_idx = (from_idx + 1) % 4  # always clockwise

        # choose kick table
        if self.current.kind == 'O':
            kicks = [(0,0)]
        elif self.current.kind == 'I':
            kicks = SRS_KICKS_I.get((from_idx, to_idx), [(0,0)])
        else:
            kicks = SRS_KICKS_JLSTZ.get((from_idx, to_idx), [(0,0)])

        # try each kick offset
        for ox, oy in kicks:
            candidate = self.current.clone_with_rotation(to_idx)
            candidate.x = self.current.x + ox
            candidate.y = self.current.y + oy
            if self.valid(candidate):
                # apply rotation and offset
                self.current.x = candidate.x
                self.current.y = candidate.y
                self.current.rot_index = candidate.rot_index
                self.current.blocks = [list(b) for b in candidate.blocks]
                # manage lock timer
                if self.is_contacting():
                    if self.lock_timer is None:
                        self.lock_timer = time.time()
                else:
                    self.lock_timer = None
                return True
        return False

    def hold_piece(self):
        if self.game_over or self.paused:
            return
        if self.hold_used:
            return
        if self.hold is None:
            self.hold = Piece(self.current.kind)
            self.current = self.next
            self.next = self.next_piece()
        else:
            temp_kind = self.hold.kind
            self.hold = Piece(self.current.kind)
            self.current = Piece(temp_kind)
        self.current.x = COLUMNS // 2 - 2
        self.current.y = -2
        self.current.rot_index = 0
        self.current.blocks = [list(b) for b in self.current.states[self.current.rot_index]]
        self.hold_used = True
        if not self.valid(self.current):
            self.game_over = True
            self.win = False
            self.start_scatter_lose_animation()

    # -------------------------
    # Scatter lose animation
    # -------------------------
    def start_scatter_lose_animation(self):
        """Create particles from every placed block and the current piece, then play animation."""
        if self.win:
            return
        self.lose_anim_playing = True
        self.lose_anim_start = time.time()
        self.lose_anim_done = False
        self.particles = []

        # helper to add particle from grid cell
        for y in range(ROWS):
            for x in range(COLUMNS):
                kind = self.grid[y][x]
                if kind is not None:
                    px = x * CELL_SIZE + CELL_SIZE/2
                    py = y * CELL_SIZE + CELL_SIZE/2
                    color = COLORS[kind]
                    self._add_particle(px, py, color)

        # include current piece blocks as particles too
        for x, y in self.current.get_cells():
            # clamp to visible area for nicer effect
            px = (x * CELL_SIZE + CELL_SIZE/2)
            py = (y * CELL_SIZE + CELL_SIZE/2)
            color = COLORS[self.current.kind]
            self._add_particle(px, py, color)

        # clear the grid so pieces visually disappear and particles take over
        self.grid = [[None for _ in range(COLUMNS)] for _ in range(ROWS)]

    def _add_particle(self, px, py, color):
        # random outward velocity
        angle = random.uniform(0, 2*math.pi)
        speed = random.uniform(120, 420)  # pixels/sec
        vx = math.cos(angle) * speed
        vy = math.sin(angle) * speed * 0.6 - random.uniform(40, 160)  # bias upward
        lifetime = LOSE_ANIM_DURATION
        size = CELL_SIZE - 6
        particle = {
            'x': px,
            'y': py,
            'vx': vx,
            'vy': vy,
            'color': color,
            'alpha': 255,
            'size': size,
            'lifetime': lifetime,
        }
        self.particles.append(particle)

    def update_particles(self, dt):
        """Update particle physics and alpha over time."""
        if not self.lose_anim_playing:
            return
        elapsed = time.time() - self.lose_anim_start
        t = clamp(elapsed / LOSE_ANIM_DURATION, 0.0, 1.0)
        # update each particle
        for p in self.particles:
            # integrate velocity
            p['x'] += p['vx'] * dt
            p['y'] += p['vy'] * dt
            # gravity
            p['vy'] += PARTICLE_GRAVITY * dt
            # fade out over lifetime
            p['alpha'] = int(255 * max(0.0, 1.0 - t))
        if elapsed >= LOSE_ANIM_DURATION:
            self.lose_anim_playing = False
            self.lose_anim_done = True

    def draw_particles(self):
        """Render particles as small rectangles with alpha."""
        for p in self.particles:
            s = pygame.Surface((p['size'], p['size']), pygame.SRCALPHA)
            s.fill((*p['color'], clamp(int(p['alpha']), 0, 255)))
            self.screen.blit(s, (p['x'] - p['size']/2, p['y'] - p['size']/2))

    # -------------------------
    # Drawing helpers
    # -------------------------
    def draw_block(self, x, y, color, offset_x=0, offset_y=0, alpha=255):
        px = x * CELL_SIZE + offset_x
        py = y * CELL_SIZE + offset_y
        rect = pygame.Rect(px, py, CELL_SIZE, CELL_SIZE)
        shadow = pygame.Surface((CELL_SIZE, CELL_SIZE), pygame.SRCALPHA)
        shadow.fill((0, 0, 0, 80))
        self.screen.blit(shadow, (px + 2, py + 2))
        surf = pygame.Surface((CELL_SIZE, CELL_SIZE), pygame.SRCALPHA)
        surf.fill((*color, alpha))
        inner = surf.get_rect().inflate(-4, -4)
        s2 = pygame.Surface((inner.width, inner.height), pygame.SRCALPHA)
        s2.fill((*color, alpha))
        self.screen.blit(s2, (px + 2, py + 2))

    def draw_grid(self):
        pygame.draw.rect(self.screen, PLAYFIELD_BG, (0, 0, WIDTH, HEIGHT))
        for y in range(ROWS + 1):
            pygame.draw.line(self.screen, GRID_COLOR, (0, y*CELL_SIZE), (WIDTH, y*CELL_SIZE), 1)
        for x in range(COLUMNS + 1):
            pygame.draw.line(self.screen, GRID_COLOR, (x*CELL_SIZE, 0), (x*CELL_SIZE, HEIGHT), 1)
        for y in range(ROWS):
            for x in range(COLUMNS):
                cell = self.grid[y][x]
                if cell:
                    self.draw_block(x, y, COLORS[cell])

    def draw_piece(self, piece, alpha=255):
        for x, y in piece.get_cells():
            if y >= 0:
                self.draw_block(x, y, COLORS[piece.kind], alpha=alpha)

    def draw_next_and_hold(self):
        sx = WIDTH + 20
        sy = 20
        panel_rect = pygame.Rect(WIDTH, 0, SIDE_PANEL, HEIGHT)
        pygame.draw.rect(self.screen, PANEL_BG, panel_rect)
        label = self.font.render("Next", True, WHITE)
        self.screen.blit(label, (sx, sy))
        box_x = sx
        box_y = sy + 30
        box_w = CELL_SIZE * 4
        box_h = CELL_SIZE * 4
        pygame.draw.rect(self.screen, (28, 30, 32), (box_x, box_y, box_w, box_h))
        state = self.next.states[self.next.rot_index]
        min_x = min(b[0] for b in state)
        min_y = min(b[1] for b in state)
        center_x = box_x + (box_w - CELL_SIZE*3) // 2
        center_y = box_y + (box_h - CELL_SIZE*3) // 2
        for bx, by in state:
            draw_x = center_x + (bx - min_x) * CELL_SIZE
            draw_y = center_y + (by - min_y) * CELL_SIZE
            rect_x = int(draw_x)
            rect_y = int(draw_y)
            shadow = pygame.Surface((CELL_SIZE, CELL_SIZE), pygame.SRCALPHA)
            shadow.fill((0, 0, 0, 80))
            self.screen.blit(shadow, (rect_x + 2, rect_y + 2))
            s = pygame.Surface((CELL_SIZE - 4, CELL_SIZE - 4))
            s.fill(COLORS[self.next.kind])
            self.screen.blit(s, (rect_x + 2, rect_y + 2))

        hold_label = self.font.render("Hold", True, WHITE)
        hold_y = box_y + box_h + 20
        self.screen.blit(hold_label, (sx, hold_y))
        hold_box_y = hold_y + 30
        pygame.draw.rect(self.screen, (28, 30, 32), (box_x, hold_box_y, box_w, box_h))
        if self.hold is not None:
            state_h = self.hold.states[self.hold.rot_index]
            min_x = min(b[0] for b in state_h)
            min_y = min(b[1] for b in state_h)
            center_x = box_x + (box_w - CELL_SIZE*3) // 2
            center_y = hold_box_y + (box_h - CELL_SIZE*3) // 2
            for bx, by in state_h:
                draw_x = center_x + (bx - min_x) * CELL_SIZE
                draw_y = center_y + (by - min_y) * CELL_SIZE
                rect_x = int(draw_x)
                rect_y = int(draw_y)
                shadow = pygame.Surface((CELL_SIZE, CELL_SIZE), pygame.SRCALPHA)
                shadow.fill((0, 0, 0, 80))
                self.screen.blit(shadow, (rect_x + 2, rect_y + 2))
                s = pygame.Surface((CELL_SIZE - 4, CELL_SIZE - 4))
                s.fill(COLORS[self.hold.kind])
                self.screen.blit(s, (rect_x + 2, rect_y + 2))

    def draw_ui(self):
        sx = WIDTH + 20
        sy = 200
        lines = [
            f"Score: {self.score}",
            f"Level: {self.level}",
            f"Rows Cleared: {self.lines_cleared}",
            "",
            "Controls:",
            "← → : move (hold)",
            "↓ : soft drop (hold)",
            "Space : hard drop",
            "Up / X / Z : rotate clockwise",
            "Shift : hold/swap",
            "P : pause",
            "R : restart",
        ]
        for i, l in enumerate(lines):
            surf = self.font_small.render(l, True, WHITE)
            self.screen.blit(surf, (sx, sy + i*22))

    # -------------------------
    # Main loop
    # -------------------------
    def run(self):
        last_time = time.time()
        while True:
            now = time.time()
            dt = now - last_time
            last_time = now
            self.clock.tick(FPS)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        pygame.quit()
                        sys.exit()
                    if event.key == pygame.K_p:
                        self.paused = not self.paused
                    if event.key == pygame.K_r and (self.game_over or self.lose_anim_done):
                        self.reset()
                    if not self.paused and not self.game_over:
                        if event.key == pygame.K_LEFT:
                            self.try_move(-1, 0)
                            self.move_key_held['left'] = True
                            self.move_key_time['left'] = now
                        elif event.key == pygame.K_RIGHT:
                            self.try_move(1, 0)
                            self.move_key_held['right'] = True
                            self.move_key_time['right'] = now
                        elif event.key == pygame.K_DOWN:
                            moved = self.try_move(0, 1)
                            if moved:
                                self.score += SOFT_DROP_SCORE
                            self.move_key_held['down'] = True
                            self.move_key_time['down'] = now
                        elif event.key == pygame.K_SPACE:
                            self.hard_drop()
                        elif event.key in (pygame.K_UP, pygame.K_x, pygame.K_z):
                            # all rotate keys rotate clockwise consistently
                            self.try_rotate()
                        elif event.key == pygame.K_LSHIFT or event.key == pygame.K_RSHIFT:
                            self.hold_piece()
                elif event.type == pygame.KEYUP:
                    if event.key == pygame.K_LEFT:
                        self.move_key_held['left'] = False
                    elif event.key == pygame.K_RIGHT:
                        self.move_key_held['right'] = False
                    elif event.key == pygame.K_DOWN:
                        self.move_key_held['down'] = False

            # continuous movement handling
            if not self.paused and not self.game_over:
                if self.move_key_held['left']:
                    elapsed = now - self.move_key_time['left']
                    if elapsed >= MOVE_INITIAL_DELAY:
                        repeats = int((elapsed - MOVE_INITIAL_DELAY) / MOVE_REPEAT_DELAY)
                        last_repeat_time = self.move_key_time['left'] + MOVE_INITIAL_DELAY + repeats * MOVE_REPEAT_DELAY
                        if now - last_repeat_time < MOVE_REPEAT_DELAY + 0.001:
                            self.try_move(-1, 0)
                            self.move_key_time['left'] = last_repeat_time
                if self.move_key_held['right']:
                    elapsed = now - self.move_key_time['right']
                    if elapsed >= MOVE_INITIAL_DELAY:
                        repeats = int((elapsed - MOVE_INITIAL_DELAY) / MOVE_REPEAT_DELAY)
                        last_repeat_time = self.move_key_time['right'] + MOVE_INITIAL_DELAY + repeats * MOVE_REPEAT_DELAY
                        if now - last_repeat_time < MOVE_REPEAT_DELAY + 0.001:
                            self.try_move(1, 0)
                            self.move_key_time['right'] = last_repeat_time
                if self.move_key_held['down']:
                    elapsed = now - self.move_key_time['down']
                    if elapsed >= MOVE_INITIAL_DELAY:
                        repeats = int((elapsed - MOVE_INITIAL_DELAY) / MOVE_REPEAT_DELAY)
                        last_repeat_time = self.move_key_time['down'] + MOVE_INITIAL_DELAY + repeats * MOVE_REPEAT_DELAY
                        if now - last_repeat_time < MOVE_REPEAT_DELAY + 0.001:
                            moved = self.try_move(0, 1)
                            if moved:
                                self.score += SOFT_DROP_SCORE
                            self.move_key_time['down'] = last_repeat_time

            # update gravity and lock timer
            self.update(dt)

            # update particles if lose animation playing
            if self.lose_anim_playing:
                self.update_particles(dt)

            # draw
            self.screen.fill(BLACK)
            self.draw_grid()

            # ghost
            if not self.lose_anim_playing:
                ghost = Piece(self.current.kind)
                ghost.x, ghost.y = self.current.x, self.current.y
                ghost.rot_index = self.current.rot_index
                ghost.blocks = [list(b) for b in self.current.blocks]
                while True:
                    ghost.y += 1
                    if not self.valid(ghost):
                        ghost.y -= 1
                        break
                for x, y in ghost.get_cells():
                    if y >= 0:
                        self.draw_block(x, y, COLORS[self.current.kind], alpha=GHOST_ALPHA)

            # current piece (only if not scattering)
            if not self.lose_anim_playing:
                self.draw_piece(self.current)

            # side panel
            self.draw_next_and_hold()
            self.draw_ui()

            # draw particles if playing
            if self.lose_anim_playing:
                self.draw_particles()

            # lock timer indicator (hide during scatter)
            if self.lock_timer is not None and not self.lose_anim_playing:
                elapsed = time.time() - self.lock_timer
                remaining = max(0.0, LOCK_DELAY - elapsed)
                txt = self.font_small.render(f"Lock: {remaining:.1f}s", True, WHITE)
                self.screen.blit(txt, (WIDTH + 20, HEIGHT - 40))

            # game over / win display
            if self.game_over and (not self.lose_anim_playing):
                if self.win:
                    msg = "YOU WIN!"
                    color = (30, 200, 30)
                else:
                    msg = "GAME OVER"
                    color = (200, 30, 30)
                go = self.font_big.render(msg, True, color)
                self.screen.blit(go, (WIDTH//2 - go.get_width()//2, HEIGHT//2 - go.get_height()//2))
                sub = self.font.render("Press R to restart", True, WHITE)
                self.screen.blit(sub, (WIDTH//2 - sub.get_width()//2, HEIGHT//2 + 40))

            # after scatter animation completes, show final overlay text
            if self.lose_anim_done:
                go = self.font_big.render("GAME OVER", True, (200, 30, 30))
                self.screen.blit(go, (WIDTH//2 - go.get_width()//2, HEIGHT//2 - go.get_height()//2))
                sub = self.font.render("Press R to restart", True, WHITE)
                self.screen.blit(sub, (WIDTH//2 - sub.get_width()//2, HEIGHT//2 + 40))

            pygame.display.flip()

# -------------------------
# Entry point
# -------------------------
if __name__ == "__main__":
    random.seed()
    Game().run()