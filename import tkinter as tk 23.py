import pygame
import sys
import random
import math
from collections import namedtuple

pygame.init()
WIDTH, HEIGHT = 1000, 600
WIN = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Mini DLS-like Football (11v11)")

FPS = 60

# Colors
GREEN = (28, 140, 60)
WHITE = (255, 255, 255)
BLUE = (20, 90, 200)
RED = (200, 30, 30)
YELLOW = (240, 220, 60)
BLACK = (0, 0, 0)
GRAY = (120, 120, 120)

# Sizes
PLAYER_R = 12
BALL_R = 8

# Speeds
PLAYER_SPEED = 3.2
AI_SPEED = 2.3
BALL_FRICTION = 0.995

# Teams forward direction: blue -> +x, red -> -x
TeamConfig = namedtuple("TeamConfig", ["color", "forward_dir", "home_x_offsets"])
BLUE_CFG = TeamConfig(color=BLUE, forward_dir=1, home_x_offsets=[80, 220, 360, 520])
RED_CFG  = TeamConfig(color=RED,  forward_dir=-1, home_x_offsets=[WIDTH-80, WIDTH-220, WIDTH-360, WIDTH-520])

font = pygame.font.SysFont("arial", 20)
bigfont = pygame.font.SysFont("arial", 48)

def normalize(vx, vy):
    d = math.hypot(vx, vy)
    if d == 0:
        return 0, 0
    return vx / d, vy / d

def distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])

class Player:
    def _init_(self, idx, team, pos, home_pos):
        self.idx = idx
        self.team = team  # "blue" or "red"
        self.pos = list(pos)
        self.home_pos = list(home_pos)
        self.rect = pygame.Rect(0, 0, PLAYER_R*2, PLAYER_R*2)
        self.update_rect()
        self.has_ball = False
        self.last_kick = 0.0
        self.role = "field"  # could tag GK/DEF/MID/FWD if needed

    def update_rect(self):
        self.rect.center = (int(self.pos[0]), int(self.pos[1]))

    def draw(self, surf, highlight=False):
        color = BLUE if self.team == "blue" else RED
        pygame.draw.circle(surf, color, (int(self.pos[0]), int(self.pos[1])), PLAYER_R)
        if highlight:
            pygame.draw.circle(surf, YELLOW, (int(self.pos[0]), int(self.pos[1])), PLAYER_R+4, 2)
        # number
        num_surf = font.render(str(self.idx+1), True, WHITE)
        surf.blit(num_surf, (self.pos[0]-num_surf.get_width()/2, self.pos[1]-num_surf.get_height()/2))

class Ball:
    def _init_(self, pos):
        self.pos = list(pos)
        self.vx = 0.0
        self.vy = 0.0
        self.owner = None  # Player who currently controls the ball

    def update(self, dt):
        if self.owner is not None:
            # Stick to owner's position (in front of player towards opponent goal)
            owner = self.owner
            forward = 1 if owner.team == "blue" else -1
            # offset slightly ahead depending on team forward
            offset_x = 10 * forward
            self.pos[0] = owner.pos[0] + offset_x
            self.pos[1] = owner.pos[1]
            self.vx = 0
            self.vy = 0
        else:
            # move ball by velocity and apply friction
            self.pos[0] += self.vx * dt
            self.pos[1] += self.vy * dt
            self.vx *= BALL_FRICTION
            self.vy *= BALL_FRICTION
            if math.hypot(self.vx, self.vy) < 0.02:
                self.vx = self.vy = 0.0
            # keep within bounds
            if self.pos[0] < 0: 
                self.pos[0] = 0; self.vx *= -0.5
            if self.pos[0] > WIDTH:
                self.pos[0] = WIDTH; self.vx *= -0.5
            if self.pos[1] < 0:
                self.pos[1] = 0; self.vy *= -0.5
            if self.pos[1] > HEIGHT:
                self.pos[1] = HEIGHT; self.vy *= -0.5

    def draw(self, surf):
        pygame.draw.circle(surf, WHITE, (int(self.pos[0]), int(self.pos[1])), BALL_R)

    def kick(self, vx, vy):
        # remove ownership and set velocity
        if self.owner:
            self.owner.has_ball = False
            self.owner.last_kick = pygame.time.get_ticks() / 1000.0
        self.owner = None
        self.vx = vx
        self.vy = vy

# Create formations (simple 4-4-2 symmetrical)
def make_team(team_name, cfg):
    players = []
    # goalkeeper
    gk_y = HEIGHT // 2
    gk_x = cfg.home_x_offsets[0]
    players.append(Player(0, team_name, (gk_x, gk_y), (gk_x, gk_y)))
    # defenders (4)
    def_ys = [HEIGHT*0.2, HEIGHT*0.35, HEIGHT*0.65, HEIGHT*0.8]
    for i in range(4):
        idx = len(players)
        players.append(Player(idx, team_name, (cfg.home_x_offsets[1], def_ys[i]), (cfg.home_x_offsets[1], def_ys[i])))
    # midfielders (4)
    mid_ys = [HEIGHT*0.15, HEIGHT*0.4, HEIGHT*0.6, HEIGHT*0.85]
    for i in range(4):
        idx = len(players)
        players.append(Player(idx, team_name, (cfg.home_x_offsets[2], mid_ys[i]), (cfg.home_x_offsets[2], mid_ys[i])))
    # forwards (2)
    f_ys = [HEIGHT*0.38, HEIGHT*0.62]
    for i in range(2):
        idx = len(players)
        players.append(Player(idx, team_name, (cfg.home_x_offsets[3], f_ys[i]), (cfg.home_x_offsets[3], f_ys[i])))
    # ensure 11
    assert len(players) == 11
    return players

# Initialize teams
blue_players = make_team("blue", BLUE_CFG)
red_players  = make_team("red", RED_CFG)
all_players = blue_players + red_players

# Ball starts center
ball = Ball((WIDTH/2, HEIGHT/2))

# Scoreboard
score_blue = 0
score_red = 0

# Controlled player (index in blue_players)
selected_idx = 6  # default pick a midfielder/forward
selected_player = blue_players[selected_idx]

# simple cooldown for AI kicks and humans
AI_KICK_COOLDOWN = 0.8
PLAYER_KICK_COOLDOWN = 0.2

def reset_positions():
    global blue_players, red_players, all_players, ball, selected_player
    blue_players = make_team("blue", BLUE_CFG)
    red_players  = make_team("red", RED_CFG)
    all_players = blue_players + red_players
    ball.pos = [WIDTH/2, HEIGHT/2]
    ball.vx = ball.vy = 0
    ball.owner = None
    # choose a reasonable selected player again
    selected_player = blue_players[selected_idx]

def attempt_take_possession(player):
    # if ball is free or near, this player takes it
    d = distance(player.pos, ball.pos)
    if d < PLAYER_R + BALL_R + 4:
        # if last kick recently, maybe not immediate take
        now = pygame.time.get_ticks() / 1000.0
        if ball.owner is None or (ball.owner is not None and ball.owner.team != player.team):
            ball.owner = player
            player.has_ball = True
            ball.vx = ball.vy = 0
            return True
    return False

def pass_ball_to(position, speed):
    # compute vector from ball to position and kick
    vx = position[0] - ball.pos[0]
    vy = position[1] - ball.pos[1]
    nx, ny = normalize(vx, vy)
    ball.kick(nx * speed, ny * speed)

def get_team_players(team):
    return blue_players if team == "blue" else red_players

# Find teammate with max forward x (for long pass)
def select_long_target(player):
    teammates = [p for p in get_team_players(player.team) if p is not player]
    # choose the teammate who is most forward relative to player's team direction
    if player.team == "blue":
        target = max(teammates, key=lambda t: t.pos[0])
    else:
        target = min(teammates, key=lambda t: t.pos[0])
    return target

# Find nearest teammate (short pass)
def select_short_target(player, maxdist=200):
    teammates = [p for p in get_team_players(player.team) if p is not player]
    teammates.sort(key=lambda t: distance(t.pos, player.pos))
    if teammates and distance(teammates[0].pos, player.pos) <= maxdist:
        return teammates[0]
    return teammates[0] if teammates else None

# Choose cross target (random inside opponent penalty box)
def select_cross_target(player):
    if player.team == "blue":
        box_x1 = WIDTH - 160
        box_x2 = WIDTH - 10
    else:
        box_x1 = 10
        box_x2 = 160
    ty = random.uniform(HEIGHT*0.35, HEIGHT*0.65)
    tx = random.uniform(box_x1, box_x2)
    return (tx, ty)

# AI simple behavior for red team
def ai_update(player, dt):
    # If ball owner is player, try to shoot or pass depending on location
    now = pygame.time.get_ticks() / 1000.0
    d_to_ball = distance(player.pos, ball.pos)
    if player.has_ball and ball.owner == player:
        # If near opponent goal -> shoot
        if player.team == "red":
            goal_x = 10  # left goal
        else:
            goal_x = WIDTH - 10
        if abs(player.pos[0] - goal_x) < 160:
            # shoot toward goal
            nx, ny = normalize(goal_x - ball.pos[0], (HEIGHT/2) - ball.pos[1])
            speed = 10.5
            if now - player.last_kick > AI_KICK_COOLDOWN:
                pass_ball_to((goal_x, HEIGHT/2), speed)
        else:
            # pass to a forward teammate
            if now - player.last_kick > AI_KICK_COOLDOWN:
                target = select_long_target(player)
                if target:
                    pass_ball_to(target.pos, 8.5)
    else:
        # no possession: chase ball if near otherwise go home
        if d_to_ball < 180:
            # move towards ball
            nx, ny = normalize(ball.pos[0] - player.pos[0], ball.pos[1] - player.pos[1])
            player.pos[0] += nx * AI_SPEED
            player.pos[1] += ny * AI_SPEED
        else:
            # drift to home
            nx, ny = normalize(player.home_pos[0] - player.pos[0], player.home_pos[1] - player.pos[1])
            player.pos[0] += nx * (AI_SPEED * 0.6)
            player.pos[1] += ny * (AI_SPEED * 0.6)

# Helper: detect goal
def check_goal():
    global score_blue, score_red
    # left goal area (x<=0..10 and within vertical bounds)
    if ball.pos[0] <= 5 and HEIGHT*0.35 < ball.pos[1] < HEIGHT*0.65:
        # red scored (red on right attacking left)
        score_red += 1
        reset_positions()
        return True
    # right goal
    if ball.pos[0] >= WIDTH-5 and HEIGHT*0.35 < ball.pos[1] < HEIGHT*0.65:
        score_blue += 1
        reset_positions()
        return True
    return False

# Controls text
controls_text = [
    "Controls:",
    "WASD - move selected blue player",
    "TAB - switch selected blue player",
    "A - Long pass",
    "B - Attack / Short pass (or shoot if in range)",
    "C - Across (cross into box)",
]

clock = pygame.time.Clock()
running = True

# Main loop
while running:
    dt = clock.tick(FPS) / 16.0  # tweak delta for smoothness (~1 at 60fps)
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.KEYDOWN:
            # switch player
            if event.key == pygame.K_TAB:
                selected_idx = (selected_idx + 1) % len(blue_players)
                selected_player = blue_players[selected_idx]
            # Action keys A/B/C
            elif event.key == pygame.K_a:
                # Long pass from selected player (if has ball)
                if selected_player.has_ball and ball.owner == selected_player:
                    target = select_long_target(selected_player)
                    if target:
                        pass_ball_to(target.pos, speed=11.0)
            elif event.key == pygame.K_b:
                # Attack / short pass or shoot
                if selected_player.has_ball and ball.owner == selected_player:
                    # determine if in shooting range (near opponent goal)
                    if selected_player.pos[0] > WIDTH - 200:
                        # shoot to goal
                        pass_ball_to((WIDTH-5, HEIGHT/2), speed=12.0)
                    else:
                        target = select_short_target(selected_player, maxdist=180)
                        if target:
                            pass_ball_to(target.pos, speed=7.5)
            elif event.key == pygame.K_c:
                # Across (cross) - if on wings: pass into box
                if selected_player.has_ball and ball.owner == selected_player:
                    tx, ty = select_cross_target(selected_player)
                    pass_ball_to((tx, ty), speed=9.0)

    # Player movement input (WASD for selected blue player)
    keys = pygame.key.get_pressed()
    if keys[pygame.K_w]:
        selected_player.pos[1] -= PLAYER_SPEED
    if keys[pygame.K_s]:
        selected_player.pos[1] += PLAYER_SPEED
    if keys[pygame.K_a]:
        selected_player.pos[0] -= PLAYER_SPEED
    if keys[pygame.K_d]:
        selected_player.pos[0] += PLAYER_SPEED
    # keep selected player on own half roughly
    selected_player.pos[0] = max(10, min(WIDTH-10, selected_player.pos[0]))
    selected_player.pos[1] = max(10, min(HEIGHT-10, selected_player.pos[1]))
    selected_player.update_rect()

    # Update AI for red players
    for rp in red_players:
        ai_update(rp, dt)
        rp.update_rect()

    # Update blue players (non-selected) drift to home
    for bp in blue_players:
        if bp is not selected_player:
            # simple drift to home if not near home
            if distance(bp.pos, bp.home_pos) > 8:
                nx, ny = normalize(bp.home_pos[0] - bp.pos[0], bp.home_pos[1] - bp.pos[1])
                bp.pos[0] += nx * (PLAYER_SPEED*0.6)
                bp.pos[1] += ny * (PLAYER_SPEED*0.6)
            bp.update_rect()

    # Ball-player interactions
    # If ball has no owner, check collisions for possession
    if ball.owner is None:
        # check nearest player (regardless of team)
        for p in all_players:
            if attempt_take_possession(p):
                break
    else:
        # if owner moved away, ownership maintained until they kick; but if another player collides and stronger -> steal
        for p in all_players:
            if p is ball.owner:
                continue
            if distance(p.pos, ball.pos) < PLAYER_R + BALL_R + 2:
                # steal
                ball.owner.has_ball = False
                ball.owner = p
                p.has_ball = True
                ball.vx = ball.vy = 0

    # Update ball physics
    ball.update(dt)

    # If a moving ball collides with player, hand possession
    if ball.owner is None:
        for p in all_players:
            if distance(p.pos, ball.pos) < PLAYER_R + BALL_R + 2:
                # only allow takeover if recent kicker was not this player's teammate recently (simplified)
                ball.owner = p
                p.has_ball = True
                ball.vx = ball.vy = 0
                break

    # Check goals
    scored = check_goal()
    if scored:
        # small pause handled by resetting positions already
        pass

    # If selected player moved and has ball, ensure ball sticks
    if selected_player.has_ball and ball.owner == selected_player:
        ball.owner = selected_player

    # update player rects
    for p in all_players:
        p.update_rect()

    # AI kicking behavior (if red has ball and close to ball and cooldown expired)
    now = pygame.time.get_ticks() / 1000.0
    for rp in red_players:
        if rp.has_ball and ball.owner == rp and now - rp.last_kick > AI_KICK_COOLDOWN:
            # decide action: if near blue goal shoot, else short pass to nearby
            if rp.pos[0] < WIDTH*0.35:
                pass_ball_to((5, HEIGHT/2), speed=11.0)
            else:
                tgt = select_short_target(rp, maxdist=160)
                if tgt:
                    pass_ball_to(tgt.pos, speed=7.0)

    # If humans press pass keys, last_kick set by ball.kick call (within ball.kick we set last_kick on owner)
    # Drawing
    WIN.fill(GREEN)
    # field lines
    pygame.draw.rect(WIN, (20, 100, 40), (0, 0, WIDTH, HEIGHT), 6)
    pygame.draw.line(WIN, WHITE, (WIDTH//2, 0), (WIDTH//2, HEIGHT), 2)
    pygame.draw.circle(WIN, WHITE, (WIDTH//2, HEIGHT//2), 70, 2)
    # goals
    pygame.draw.rect(WIN, YELLOW, (0, HEIGHT*0.35, 6, HEIGHT*0.3))
    pygame.draw.rect(WIN, YELLOW, (WIDTH-6, HEIGHT*0.35, 6, HEIGHT*0.3))

    # draw players
    for p in red_players:
        p.draw(WIN)
    for i, p in enumerate(blue_players):
        highlight = (p is selected_player)
        p.draw(WIN, highlight=highlight)

    # draw ball
    ball.draw(WIN)

    # scoreboard
    score_s = bigfont.render(f"{score_blue}  -  {score_red}", True, WHITE)
    WIN.blit(score_s, (WIDTH//2 - score_s.get_width()//2, 10))

    # instructions
    for i, line in enumerate(controls_text):
        txt = font.render(line, True, BLACK)
        WIN.blit(txt, (8, 8 + 22*i))

    # show which player selected
    sel_text = font.render(f"Selected: #{selected_player.idx+1}", True, BLACK)
    WIN.blit(sel_text, (8, HEIGHT - 28))

    pygame.display.flip()

pygame.quit()
sys.exit()