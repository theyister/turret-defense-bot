"""Strategy engine - decides what actions to take."""

from typing import Optional
from collections import deque

from loguru import logger

from .constants import GRID_WIDTH, GRID_HEIGHT, CORE_X, CORE_Y
from .maze import MazeBuilder, TowerPlacement
from .models import GameState, BotAction, Action, TurretType, CellState


class StrategyEngine:
    """Decides what actions to take based on game state.

    Strategy: Slow + Damage combo
    - CRYO towers at chokepoints for crowd control
    - TEMPORAL for extreme slowdown (priority upgrade target)
    - SCATTER/LASER for DPS near slow towers
    - PLASMA for AoE when unlocked
    """

    # Turret priorities: CRYO first for slow, then damage
    # Priority order: Cryo > Temporal > Pulse Cannon (early) > Plasma Mortar (late)
    EARLY_GAME_PRIORITY = [TurretType.CRYO, TurretType.SCATTER]
    MID_GAME_PRIORITY = [TurretType.TEMPORAL, TurretType.CRYO, TurretType.LASER, TurretType.PLASMA]
    LATE_GAME_PRIORITY = [TurretType.TEMPORAL, TurretType.PLASMA, TurretType.MOAT, TurretType.CRYO]

    # Wave thresholds for game phases
    EARLY_GAME_END = 30
    MID_GAME_END = 100

    # Turret costs (actual game costs)
    TURRET_COSTS = {
        TurretType.CRYO: 25,       # Cheap slow tower
        TurretType.SCATTER: 50,    # Basic damage
        TurretType.LASER: 75,      # Range damage
        TurretType.PLASMA: 100,    # AoE damage
        TurretType.TEMPORAL: 150,  # Strong slow
        TurretType.MOAT: 200,      # Area denial
    }

    # Money reserve: don't spend below this threshold
    MONEY_RESERVE = 50

    # Build order ratios (slow : damage) for optimal combo
    SLOW_TO_DAMAGE_RATIO = 0.4  # 40% slow towers, 60% damage

    def __init__(self):
        self._maze_placements: list[TowerPlacement] = []
        self._placements_executed: set[tuple[int, int]] = set()
        self._maze_plan: Optional[list[tuple[int, int]]] = None
        self._core_pos: Optional[tuple[int, int]] = None

    def decide(self, state: GameState) -> Optional[BotAction]:
        """Decide what action to take given the current game state."""
        if state.is_game_over:
            logger.info("Game over detected")
            return None

        if state.is_paused:
            return BotAction(action=Action.RESUME)

        # Priority 1: Build initial maze if early game
        if state.wave <= 5 and not self._has_maze(state):
            return self._build_maze_action(state)

        # Priority 2: Place turrets in maze
        placement = self._find_placement_opportunity(state)
        if placement:
            return placement

        # Priority 3: Upgrade existing turrets
        upgrade = self._find_upgrade_opportunity(state)
        if upgrade:
            return upgrade

        # Priority 4: Speed up if safe
        if state.health > 80 and state.game_speed < 2:
            return BotAction(action=Action.SET_SPEED, speed=2)

        return None

    def _has_maze(self, state: GameState) -> bool:
        """Check if a maze structure exists."""
        turret_count = 0
        for row in state.cells:
            for cell in row:
                if cell.turret and cell.turret != TurretType.EMPTY:
                    turret_count += 1
        return turret_count > 10

    def _build_maze_action(self, state: GameState) -> Optional[BotAction]:
        """Generate action to build maze structure using MazeBuilder."""
        # Generate maze plan on first call
        if not self._maze_placements:
            builder = MazeBuilder(
                grid_width=state.grid_width or GRID_WIDTH,
                grid_height=state.grid_height or GRID_HEIGHT,
                core_x=state.core_x or CORE_X,
                core_y=state.core_y or CORE_Y,
            )
            self._maze_placements = builder.build_optimal_maze()
            logger.info(f"Generated maze with {len(self._maze_placements)} placements")

        # Find next unexecuted placement (sorted by priority)
        for placement in sorted(self._maze_placements):
            pos = (placement.x, placement.y)
            if pos in self._placements_executed:
                continue

            # Check if position is still empty
            if 0 <= placement.y < len(state.cells) and 0 <= placement.x < len(state.cells[placement.y]):
                cell = state.cells[placement.y][placement.x]
                if not cell.turret or cell.turret == TurretType.EMPTY:
                    if self._can_afford(state, placement.tower_type):
                        self._placements_executed.add(pos)
                        return BotAction(
                            action=Action.PLACE_TURRET,
                            x=placement.x,
                            y=placement.y,
                            turret_type=placement.tower_type,
                        )

        return None

    def _get_turret_for_phase(self, wave: int, state: GameState = None) -> TurretType:
        """Get the best turret type for current phase, considering money and composition.

        Build order strategy:
        - Early (1-30): CRYO spam for slow, SCATTER for damage
        - Mid (30-100): TEMPORAL priority, LASER for tough enemies
        - Late (100+): TEMPORAL + PLASMA combo, MOAT for path damage
        """
        if wave <= self.EARLY_GAME_END:
            priority_list = list(self.EARLY_GAME_PRIORITY)
        elif wave <= self.MID_GAME_END:
            priority_list = list(self.MID_GAME_PRIORITY)
        else:
            priority_list = list(self.LATE_GAME_PRIORITY)

        money = state.money if state else 1000

        # Check current tower composition for slow/damage balance
        if state and state.cells:
            slow_count, damage_count = self._count_tower_types(state)
            total = slow_count + damage_count
            if total > 0:
                slow_ratio = slow_count / total
                # If we have enough slow towers, prioritize damage
                if slow_ratio >= self.SLOW_TO_DAMAGE_RATIO:
                    damage_priority = [t for t in priority_list
                                       if t not in (TurretType.CRYO, TurretType.TEMPORAL)]
                    if damage_priority:
                        priority_list = damage_priority

        # Select best affordable turret from priority list (with reserve)
        for turret in priority_list:
            cost = self.TURRET_COSTS.get(turret, 100)
            if money >= cost + self.MONEY_RESERVE:
                return turret

        # Fallback to any affordable turret
        for turret in priority_list:
            cost = self.TURRET_COSTS.get(turret, 100)
            if money >= cost:
                return turret

        # Last resort: CRYO is cheapest
        return TurretType.CRYO

    def _count_tower_types(self, state: GameState) -> tuple[int, int]:
        """Count slow vs damage towers for composition balance."""
        slow_count = 0
        damage_count = 0
        slow_types = {TurretType.CRYO, TurretType.TEMPORAL}

        for row in state.cells:
            for cell in row:
                if cell.turret and cell.turret != TurretType.EMPTY:
                    if cell.turret in slow_types:
                        slow_count += 1
                    else:
                        damage_count += 1

        return slow_count, damage_count

    def _can_afford(self, state: GameState, turret: TurretType) -> bool:
        """Check if we can afford a turret while maintaining reserve."""
        cost = self.TURRET_COSTS.get(turret, 100)
        return state.money >= cost + self.MONEY_RESERVE

    def _can_afford_emergency(self, state: GameState, turret: TurretType) -> bool:
        """Check if we can afford a turret (ignoring reserve for emergencies)."""
        cost = self.TURRET_COSTS.get(turret, 100)
        return state.money >= cost

    def _find_placement_opportunity(self, state: GameState) -> Optional[BotAction]:
        """Find a good spot to place a new turret."""
        turret = self._get_turret_for_phase(state.wave, state)
        if not self._can_afford(state, turret):
            # Try emergency afford (no reserve) if health is low
            if state.health < 50 and self._can_afford_emergency(state, turret):
                pass  # Allow placement without reserve
            else:
                return None

        # Look for empty cells along enemy path
        best_cell = self._find_best_empty_cell(state)
        if best_cell:
            return BotAction(
                action=Action.PLACE_TURRET,
                x=best_cell.x,
                y=best_cell.y,
                turret_type=turret,
            )

        return None

    def _find_best_empty_cell(self, state: GameState) -> Optional[CellState]:
        """Find the best empty cell for turret placement."""
        # Prioritize cells near the path/enemies
        for row in state.cells:
            for cell in row:
                if (not cell.turret or cell.turret == TurretType.EMPTY) and cell.is_path:
                    # Check if adjacent to existing turrets (extend maze)
                    if self._has_adjacent_turret(state, cell.x, cell.y):
                        return cell
        return None

    def _has_adjacent_turret(self, state: GameState, x: int, y: int) -> bool:
        """Check if a cell has an adjacent turret."""
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nx, ny = x + dx, y + dy
            if 0 <= ny < len(state.cells) and 0 <= nx < len(state.cells[ny]):
                cell = state.cells[ny][nx]
                if cell.turret and cell.turret != TurretType.EMPTY:
                    return True
        return False

    def _find_upgrade_opportunity(self, state: GameState) -> Optional[BotAction]:
        """Find a turret worth upgrading."""
        # Upgrade cost is typically turret_cost * level
        # Prioritize upgrading MOAT and Temporal in late game
        best_turret = None
        best_priority = -1

        priority_list = self._get_upgrade_priority(state.wave)

        for row in state.cells:
            for cell in row:
                if cell.turret and cell.turret in priority_list:
                    priority = len(priority_list) - priority_list.index(cell.turret)
                    if priority > best_priority:
                        best_priority = priority
                        best_turret = cell

        if best_turret:
            return BotAction(
                action=Action.UPGRADE_TURRET,
                x=best_turret.x,
                y=best_turret.y,
            )

        return None

    def _get_upgrade_priority(self, wave: int) -> list[TurretType]:
        """Get turret upgrade priority for current wave."""
        if wave <= self.EARLY_GAME_END:
            return self.EARLY_GAME_PRIORITY
        elif wave <= self.MID_GAME_END:
            return self.MID_GAME_PRIORITY
        else:
            return self.LATE_GAME_PRIORITY

    def pathfind(
        self, state: GameState, start: tuple[int, int], end: tuple[int, int]
    ) -> Optional[list[tuple[int, int]]]:
        """BFS pathfinding to check if enemies can reach core."""
        if not state.cells:
            return None

        queue = deque([start])
        visited = {start}
        parent = {start: None}

        while queue:
            current = queue.popleft()

            if current == end:
                # Reconstruct path
                path = []
                while current:
                    path.append(current)
                    current = parent[current]
                return path[::-1]

            x, y = current
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nx, ny = x + dx, y + dy
                if (
                    0 <= ny < len(state.cells)
                    and 0 <= nx < len(state.cells[ny])
                    and (nx, ny) not in visited
                ):
                    cell = state.cells[ny][nx]
                    # Can move through if no turret
                    if not cell.turret or cell.turret == TurretType.EMPTY:
                        visited.add((nx, ny))
                        parent[(nx, ny)] = current
                        queue.append((nx, ny))

        return None  # No path found
