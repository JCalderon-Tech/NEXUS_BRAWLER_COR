"""Pure 2.5D combat simulation rules for Pantalla_Nivel."""

from nexus_brawler.domain.entities import (
    MAX_DT_SECONDS,
    ArchetypeSpec,
    EnemyEntity,
    FighterState,
    LevelSnapshot,
    SectorDefinition,
)
from nexus_brawler.domain.states import InputAction, LevelOutcome

GRAVITY = 1450.0
JUMP_VELOCITY = 520.0
LIGHT_ATTACK_RANGE_X = 92.0
HEAVY_ATTACK_RANGE_X = 112.0
LANE_TOLERANCE_Y = 48.0
ENEMY_ATTACK_RANGE_X = 64.0


def _spawn_wave(
    wave_number: int,
    enemies_per_wave: int,
    arena_width: float,
    y_min: float,
    y_max: float,
    start_seq: int,
) -> tuple[list[EnemyEntity], int]:
    enemies: list[EnemyEntity] = []
    seq = start_seq
    y_span = max(40.0, y_max - y_min)
    for idx in range(enemies_per_wave):
        y_pos = y_min + ((idx + 1) / (enemies_per_wave + 1)) * y_span
        x_pos = arena_width - 130.0 - (idx % 2) * 85.0
        hp = 45 + (wave_number - 1) * 12
        enemies.append(
            EnemyEntity(
                enemy_id=seq,
                kind="DRONE-MK1" if idx % 2 == 0 else "STRIKER-BOT",
                x=x_pos,
                y=y_pos,
                hp=hp,
                max_hp=hp,
                speed=92.0 + wave_number * 8.0,
                attack_damage=8 + wave_number * 2,
                attack_cooldown=0.9,
            )
        )
        seq += 1
    return enemies, seq


def create_level_snapshot(sector: SectorDefinition, archetype: ArchetypeSpec) -> LevelSnapshot:
    """Create the initial deterministic combat state for a selected sector and archetype."""
    start_y = (sector.arena_y_min + sector.arena_y_max) / 2.0
    fighter = FighterState(
        archetype_id=archetype.archetype_id,
        x=160.0,
        y=start_y,
        hp=archetype.max_hp,
        max_hp=archetype.max_hp,
        move_speed=archetype.move_speed,
        light_damage=archetype.light_damage,
        heavy_damage=archetype.heavy_damage,
    )
    enemies, next_seq = _spawn_wave(
        wave_number=1,
        enemies_per_wave=sector.enemies_per_wave,
        arena_width=sector.arena_width,
        y_min=sector.arena_y_min,
        y_max=sector.arena_y_max,
        start_seq=1,
    )
    return LevelSnapshot(
        sector_id=sector.sector_id,
        arena_width=sector.arena_width,
        arena_y_min=sector.arena_y_min,
        arena_y_max=sector.arena_y_max,
        fighter=fighter,
        enemies=enemies,
        current_wave=1,
        total_waves=sector.wave_count,
        enemies_per_wave=sector.enemies_per_wave,
        score=0,
        elapsed_seconds=0.0,
        outcome=LevelOutcome.IN_PROGRESS,
        next_enemy_seq=next_seq,
    )


def _apply_fighter_movement(fighter: FighterState, actions: set[InputAction], dt: float, snapshot: LevelSnapshot) -> None:
    dx = 0.0
    dy = 0.0
    if InputAction.MOVE_LEFT in actions or InputAction.NAV_LEFT in actions:
        dx -= 1.0
        fighter.facing = -1
    if InputAction.MOVE_RIGHT in actions or InputAction.NAV_RIGHT in actions:
        dx += 1.0
        fighter.facing = 1
    if InputAction.MOVE_UP in actions or InputAction.NAV_UP in actions:
        dy -= 1.0
    if InputAction.MOVE_DOWN in actions or InputAction.NAV_DOWN in actions:
        dy += 1.0

    if dx != 0.0 and dy != 0.0:
        inv_diag = 0.70710678
        dx *= inv_diag
        dy *= inv_diag

    speed_factor = 0.45 if fighter.guarding else 1.0
    fighter.x += dx * fighter.move_speed * speed_factor * dt
    fighter.y += dy * (fighter.move_speed * 0.72) * speed_factor * dt

    fighter.x = max(48.0, min(snapshot.arena_width - 48.0, fighter.x))
    fighter.y = max(snapshot.arena_y_min, min(snapshot.arena_y_max, fighter.y))

    if fighter.z > 0.0 or fighter.vz != 0.0:
        fighter.z += fighter.vz * dt
        fighter.vz -= GRAVITY * dt
        if fighter.z <= 0.0:
            fighter.z = 0.0
            fighter.vz = 0.0


def _resolve_fighter_attack(
    snapshot: LevelSnapshot,
    kind: str,
    events: list[str],
) -> None:
    fighter = snapshot.fighter
    is_heavy = kind == "HEAVY"
    damage = fighter.heavy_damage if is_heavy else fighter.light_damage
    reach_x = HEAVY_ATTACK_RANGE_X if is_heavy else LIGHT_ATTACK_RANGE_X
    fighter.attack_cooldown = 0.42 if is_heavy else 0.24
    fighter.active_attack_timer = 0.16 if is_heavy else 0.11
    fighter.active_attack_kind = kind
    events.append("PLAYER_ATTACK_HEAVY" if is_heavy else "PLAYER_ATTACK_LIGHT")

    surviving: list[EnemyEntity] = []
    hit_any = False
    for enemy in snapshot.enemies:
        delta_x = (enemy.x - fighter.x) * fighter.facing
        delta_y = abs(enemy.y - fighter.y)
        if -18.0 <= delta_x <= reach_x and delta_y <= LANE_TOLERANCE_Y:
            enemy.hp -= damage
            enemy.hit_flash_timer = 0.14
            enemy.x = max(48.0, min(snapshot.arena_width - 48.0, enemy.x + fighter.facing * 22.0))
            hit_any = True
            events.append("ENEMY_HIT")
            if enemy.hp <= 0:
                snapshot.score += 150 if is_heavy else 100
                events.append("ENEMY_DEFEATED")
                continue
        surviving.append(enemy)

    snapshot.enemies = surviving
    if hit_any:
        fighter.combo_count += 1
    else:
        fighter.combo_count = 0


def step_level(snapshot: LevelSnapshot, actions: set[InputAction], dt: float) -> list[str]:
    """Advance combat simulation by bounded dt and return domain events."""
    if snapshot.outcome != LevelOutcome.IN_PROGRESS:
        return []

    bounded_dt = max(0.0, min(MAX_DT_SECONDS, dt))
    snapshot.elapsed_seconds += bounded_dt
    events: list[str] = []
    fighter = snapshot.fighter

    fighter.attack_cooldown = max(0.0, fighter.attack_cooldown - bounded_dt)
    fighter.active_attack_timer = max(0.0, fighter.active_attack_timer - bounded_dt)
    if fighter.active_attack_timer == 0.0:
        fighter.active_attack_kind = None
    fighter.invuln_timer = max(0.0, fighter.invuln_timer - bounded_dt)

    fighter.guarding = InputAction.GUARD in actions and fighter.z == 0.0

    if InputAction.JUMP in actions and fighter.z == 0.0 and not fighter.guarding:
        fighter.vz = JUMP_VELOCITY
        events.append("PLAYER_JUMP")

    _apply_fighter_movement(fighter, actions, bounded_dt, snapshot)

    if fighter.attack_cooldown == 0.0 and not fighter.guarding:
        if InputAction.ATTACK_HEAVY in actions:
            _resolve_fighter_attack(snapshot, "HEAVY", events)
        elif InputAction.ATTACK_LIGHT in actions:
            _resolve_fighter_attack(snapshot, "LIGHT", events)

    for enemy in snapshot.enemies:
        enemy.hit_flash_timer = max(0.0, enemy.hit_flash_timer - bounded_dt)
        enemy.attack_cooldown = max(0.0, enemy.attack_cooldown - bounded_dt)
        dx = fighter.x - enemy.x
        dy = fighter.y - enemy.y
        dist_x = abs(dx)
        dist_y = abs(dy)

        if dist_x > ENEMY_ATTACK_RANGE_X * 0.78 or dist_y > 24.0:
            if dist_x > 1.0:
                enemy.x += (1.0 if dx > 0 else -1.0) * enemy.speed * bounded_dt
            if dist_y > 1.0:
                enemy.y += (1.0 if dy > 0 else -1.0) * (enemy.speed * 0.65) * bounded_dt
            enemy.x = max(48.0, min(snapshot.arena_width - 48.0, enemy.x))
            enemy.y = max(snapshot.arena_y_min, min(snapshot.arena_y_max, enemy.y))
        elif enemy.attack_cooldown == 0.0 and fighter.z < 28.0 and fighter.invuln_timer == 0.0:
            enemy.attack_cooldown = 1.25
            if fighter.guarding:
                reduced = max(1, enemy.attack_damage // 4)
                fighter.hp = max(0, fighter.hp - reduced)
                events.append("PLAYER_BLOCK")
            else:
                fighter.hp = max(0, fighter.hp - enemy.attack_damage)
                fighter.invuln_timer = 0.35
                fighter.combo_count = 0
                events.append("PLAYER_HIT")

    if fighter.hp <= 0:
        snapshot.outcome = LevelOutcome.DEFEAT
        events.append("SECTOR_DEFEAT")
        return events

    if not snapshot.enemies:
        if snapshot.current_wave < snapshot.total_waves:
            snapshot.current_wave += 1
            new_enemies, next_seq = _spawn_wave(
                wave_number=snapshot.current_wave,
                enemies_per_wave=snapshot.enemies_per_wave,
                arena_width=snapshot.arena_width,
                y_min=snapshot.arena_y_min,
                y_max=snapshot.arena_y_max,
                start_seq=snapshot.next_enemy_seq,
            )
            snapshot.enemies = new_enemies
            snapshot.next_enemy_seq = next_seq
            events.append("WAVE_SPAWNED")
        else:
            snapshot.score += 500
            snapshot.outcome = LevelOutcome.VICTORY
            events.append("SECTOR_VICTORY")

    return events
