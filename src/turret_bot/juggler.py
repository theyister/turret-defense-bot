"""Juggling exploit controller for tower defense.

Juggling is a TD exploit where enemies are trapped by dynamically swapping maze walls:
1. Enemies walk toward an exit
2. Just before they reach it, PLACE a tower to block the exit
3. REMOVE a tower behind them to create a new path/exit
4. Enemies turn around and walk toward the new exit
5. Repeat indefinitely - enemies walk back and forth taking infinite damage

This module provides the JuggleController class which identifies suitable juggle
zones (narrow corridors) and orchestrates the block/open cycle to trap enemies.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING

from turret_bot.models import Action, BotAction, CellState, GameState, TurretType

if TYPE_CHECKING:
    pass


class JuggleState(Enum):
    """Current phase of a juggle cycle.

    The juggle cycle progresses: IDLE -> BLOCKING -> OPENING -> IDLE
    """

    IDLE = auto()
    """Waiting for enemies to approach the block position."""

    BLOCKING = auto()
    """Tower placed at block position, waiting for enemies to turn around."""

    OPENING = auto()
    """Tower removed from open position, waiting for enemies to approach new exit."""


@dataclass
class JuggleZone:
    """Defines a juggle zone - a corridor where enemies can be trapped.

    A juggle zone consists of two alternating positions:
    - block_pos: Where we place a tower to block the current exit
    - open_pos: Where we remove a tower to create a new exit

    When enemies enter the trigger cells near block_pos, we execute the swap.
    After the swap completes, block_pos and open_pos are exchanged for the next cycle.

    Attributes:
        block_pos: Position to place tower (blocks current exit).
        open_pos: Position to remove tower (creates new exit).
        trigger_cells: Cells that trigger the swap when an enemy enters.
        state: Current phase of this zone's juggle cycle.
        cooldown_ticks: Ticks remaining before zone can activate again.
    """

    block_pos: tuple[int, int]
    open_pos: tuple[int, int]
    trigger_cells: set[tuple[int, int]] = field(default_factory=set)
    state: JuggleState = JuggleState.IDLE
    cooldown_ticks: int = 0

    def swap_positions(self) -> None:
        """Swap block and open positions for the next juggle cycle."""
        self.block_pos, self.open_pos = self.open_pos, self.block_pos
        # Rebuild trigger cells for the new block position
        self._rebuild_trigger_cells()

    def _rebuild_trigger_cells(self) -> None:
        """Rebuild trigger cells based on current block position.

        Trigger cells are the block position itself plus adjacent cells
        in the corridor direction.
        """
        bx, by = self.block_pos
        # Include block position and immediate neighbors as triggers
        self.trigger_cells = {
            self.block_pos,
            (bx - 1, by),
            (bx + 1, by),
            (bx, by - 1),
            (bx, by + 1),
        }


# Cardinal directions for neighbor checking
_DIRECTIONS: list[tuple[int, int]] = [(0, 1), (0, -1), (1, 0), (-1, 0)]


class JuggleController:
    """Controls the juggling exploit to trap enemies in corridors.

    The controller identifies chokepoints (narrow corridors) in the map,
    sets up juggle zones, and orchestrates the block/open cycle to trap
    enemies indefinitely.

    Example:
        >>> controller = JuggleController(game_state, (10, 10))
        >>> zones = controller.setup_juggle_zones()
        >>> # Each game tick:
        >>> actions = controller.update(new_game_state)
        >>> for action in actions:
        ...     execute(action)

    Attributes:
        game_state: Current game state with grid and enemy positions.
        core_pos: Position of the core to defend.
        juggle_zones: Active juggle zones being managed.
    """

    # Tower type used for blocking (cheap and disposable)
    _BLOCK_TOWER_TYPE: TurretType = TurretType.CRYO

    # Minimum distance from core for juggle zones (safety margin)
    _MIN_CORE_DISTANCE: int = 3

    # Cooldown ticks between juggle activations (prevent rapid toggling)
    _JUGGLE_COOLDOWN: int = 5

    def __init__(self, game_state: GameState, core_pos: tuple[int, int]) -> None:
        """Initialize the JuggleController.

        Args:
            game_state: Initial game state containing grid layout.
            core_pos: Position of the core (x, y) to defend.
        """
        self.game_state = game_state
        self.core_pos = core_pos
        self.juggle_zones: list[JuggleZone] = []

        # Cache grid dimensions
        self._width = game_state.grid_width
        self._height = game_state.grid_height

        # Build path cell cache for pathfinding
        self._path_cells: set[tuple[int, int]] = self._extract_path_cells(game_state)

        # Track which cells currently have towers
        self._tower_cells: set[tuple[int, int]] = self._extract_tower_cells(game_state)

    def _extract_path_cells(self, game_state: GameState) -> set[tuple[int, int]]:
        """Extract all walkable path cells from game state.

        Args:
            game_state: Game state to extract from.

        Returns:
            Set of (x, y) positions that are walkable paths.
        """
        path_cells: set[tuple[int, int]] = set()
        for row in game_state.cells:
            for cell in row:
                if cell.is_path and cell.turret in (None, TurretType.EMPTY):
                    path_cells.add((cell.x, cell.y))
        return path_cells

    def _extract_tower_cells(self, game_state: GameState) -> set[tuple[int, int]]:
        """Extract all cells containing towers from game state.

        Args:
            game_state: Game state to extract from.

        Returns:
            Set of (x, y) positions that have towers.
        """
        tower_cells: set[tuple[int, int]] = set()
        for row in game_state.cells:
            for cell in row:
                if cell.turret is not None and cell.turret not in (
                    TurretType.EMPTY,
                    TurretType.UNKNOWN,
                ):
                    tower_cells.add((cell.x, cell.y))
        return tower_cells

    def update(self, game_state: GameState) -> list[BotAction]:
        """Main update loop - check enemies and return juggle actions.

        This method should be called each game tick. It updates internal state,
        checks enemy positions against trigger zones, and returns any actions
        needed to execute the juggle cycle.

        Args:
            game_state: Current game state with updated enemy positions.

        Returns:
            List of BotActions to execute (place or sell turrets).
        """
        self.game_state = game_state
        self._path_cells = self._extract_path_cells(game_state)
        self._tower_cells = self._extract_tower_cells(game_state)

        actions: list[BotAction] = []

        for zone in self.juggle_zones:
            # Decrement cooldown
            if zone.cooldown_ticks > 0:
                zone.cooldown_ticks -= 1
                continue

            zone_actions = self._process_zone(zone, game_state)
            actions.extend(zone_actions)

        return actions

    def _process_zone(
        self, zone: JuggleZone, game_state: GameState
    ) -> list[BotAction]:
        """Process a single juggle zone and return any required actions.

        Args:
            zone: The juggle zone to process.
            game_state: Current game state.

        Returns:
            List of actions for this zone (0-1 actions typically).
        """
        actions: list[BotAction] = []
        enemies_in_trigger = self._enemies_in_zone(zone, game_state)

        if zone.state == JuggleState.IDLE:
            # Wait for enemies to approach the block position
            if enemies_in_trigger and self._can_block(zone.block_pos, game_state):
                # Verify path will still exist after we block
                if self._path_exists_after_swap(zone.block_pos, zone.open_pos):
                    actions.append(
                        BotAction(
                            action=Action.PLACE_TURRET,
                            x=zone.block_pos[0],
                            y=zone.block_pos[1],
                            turret_type=self._BLOCK_TOWER_TYPE,
                        )
                    )
                    zone.state = JuggleState.BLOCKING
                    zone.cooldown_ticks = self._JUGGLE_COOLDOWN

        elif zone.state == JuggleState.BLOCKING:
            # Enemies should now be turning around - wait then open the exit
            if not enemies_in_trigger:
                # Enemies have moved away from trigger, now open the other side
                if self._can_open(zone.open_pos, game_state):
                    actions.append(
                        BotAction(
                            action=Action.SELL_TURRET,
                            x=zone.open_pos[0],
                            y=zone.open_pos[1],
                        )
                    )
                    zone.state = JuggleState.OPENING
                    zone.cooldown_ticks = self._JUGGLE_COOLDOWN

        elif zone.state == JuggleState.OPENING:
            # Wait for enemies to approach the new exit (now open_pos)
            # Check if enemies are moving toward what was open_pos
            enemies_near_open = self._enemies_near_position(
                zone.open_pos, game_state, radius=2
            )
            if enemies_near_open:
                # Swap positions for next cycle and reset to IDLE
                zone.swap_positions()
                zone.state = JuggleState.IDLE
                zone.cooldown_ticks = self._JUGGLE_COOLDOWN

        return actions

    def setup_juggle_zones(self) -> list[JuggleZone]:
        """Find and configure juggle zones based on map layout.

        Analyzes the map to find suitable corridors for juggling.
        A good juggle zone is a narrow corridor (chokepoint) where
        blocking one end forces enemies to reroute through the other.

        Returns:
            List of configured JuggleZone objects ready for use.
        """
        self.juggle_zones = []
        chokepoints = self._find_chokepoints()

        # Try to pair chokepoints into juggle zones
        used_chokepoints: set[tuple[int, int]] = set()

        for choke in chokepoints:
            if choke in used_chokepoints:
                continue

            # Find a partner chokepoint to form a juggle corridor
            partner = self._find_juggle_partner(choke, chokepoints, used_chokepoints)
            if partner is not None:
                zone = self._create_juggle_zone(choke, partner)
                if zone is not None:
                    self.juggle_zones.append(zone)
                    used_chokepoints.add(choke)
                    used_chokepoints.add(partner)

        return self.juggle_zones

    def _find_chokepoints(self) -> list[tuple[int, int]]:
        """Find narrow corridor cells suitable for juggling.

        A chokepoint is a path cell with exactly 2 open neighbors,
        forming a corridor. These are ideal for juggling because
        blocking them forces enemies to reroute.

        Returns:
            List of (x, y) positions that are chokepoints.
        """
        chokepoints: list[tuple[int, int]] = []

        for row in self.game_state.cells:
            for cell in row:
                if not cell.is_path:
                    continue

                pos = (cell.x, cell.y)

                # Skip cells too close to core (safety)
                if self._manhattan_distance(pos, self.core_pos) < self._MIN_CORE_DISTANCE:
                    continue

                # Count open (walkable) neighbors
                open_neighbors = self._count_open_neighbors(pos)

                # Exactly 2 open neighbors = corridor
                if open_neighbors == 2:
                    chokepoints.append(pos)

        return chokepoints

    def _count_open_neighbors(self, pos: tuple[int, int]) -> int:
        """Count walkable neighbor cells.

        Args:
            pos: Position to check neighbors of.

        Returns:
            Number of adjacent cells that are walkable paths.
        """
        x, y = pos
        count = 0
        for dx, dy in _DIRECTIONS:
            nx, ny = x + dx, y + dy
            if self._is_walkable(nx, ny):
                count += 1
        return count

    def _is_walkable(self, x: int, y: int) -> bool:
        """Check if a cell is walkable.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True if cell exists and is a walkable path without a tower.
        """
        if x < 0 or x >= self._width or y < 0 or y >= self._height:
            return False
        return (x, y) in self._path_cells

    def _find_juggle_partner(
        self,
        choke: tuple[int, int],
        all_chokepoints: list[tuple[int, int]],
        used: set[tuple[int, int]],
    ) -> tuple[int, int] | None:
        """Find a partner chokepoint to form a juggle corridor.

        The partner should be:
        - Not already used
        - Within reasonable distance (2-6 cells)
        - Connected by a path through the corridor
        - Blocking one should allow pathing through the other

        Args:
            choke: Starting chokepoint position.
            all_chokepoints: All identified chokepoints.
            used: Set of already-used chokepoints.

        Returns:
            Partner position if found, None otherwise.
        """
        candidates: list[tuple[tuple[int, int], int]] = []

        for other in all_chokepoints:
            if other == choke or other in used:
                continue

            distance = self._manhattan_distance(choke, other)

            # Partner should be 2-6 cells away (reasonable corridor length)
            if 2 <= distance <= 6:
                # Check if they're connected (path exists between them)
                if self._are_connected(choke, other):
                    candidates.append((other, distance))

        if not candidates:
            return None

        # Prefer closer partners
        candidates.sort(key=lambda x: x[1])
        return candidates[0][0]

    def _are_connected(
        self, pos_a: tuple[int, int], pos_b: tuple[int, int]
    ) -> bool:
        """Check if two positions are connected by a walkable path.

        Uses BFS to find a path between the positions.

        Args:
            pos_a: First position.
            pos_b: Second position.

        Returns:
            True if a walkable path exists between them.
        """
        if pos_a == pos_b:
            return True

        visited: set[tuple[int, int]] = {pos_a}
        queue: deque[tuple[int, int]] = deque([pos_a])

        while queue:
            current = queue.popleft()
            x, y = current

            for dx, dy in _DIRECTIONS:
                neighbor = (x + dx, y + dy)

                if neighbor == pos_b:
                    return True

                if neighbor in visited:
                    continue

                if self._is_walkable(neighbor[0], neighbor[1]):
                    visited.add(neighbor)
                    queue.append(neighbor)

        return False

    def _create_juggle_zone(
        self, pos_a: tuple[int, int], pos_b: tuple[int, int]
    ) -> JuggleZone | None:
        """Create a juggle zone from two chokepoint positions.

        Determines which position should start as block vs open based on
        current tower placement and path configuration.

        Args:
            pos_a: First chokepoint position.
            pos_b: Second chokepoint position.

        Returns:
            Configured JuggleZone or None if zone is invalid.
        """
        # Determine initial block/open based on current state
        # Prefer to start blocking the position without a tower
        a_has_tower = (pos_a[0], pos_a[1]) in self._tower_cells
        b_has_tower = (pos_b[0], pos_b[1]) in self._tower_cells

        if a_has_tower and not b_has_tower:
            block_pos, open_pos = pos_b, pos_a
        elif b_has_tower and not a_has_tower:
            block_pos, open_pos = pos_a, pos_b
        elif not a_has_tower and not b_has_tower:
            # Neither has tower - we need one to have a tower to sell
            # This zone won't work without setup
            return None
        else:
            # Both have towers - pick arbitrarily
            block_pos, open_pos = pos_a, pos_b

        # Build trigger cells around the block position
        bx, by = block_pos
        trigger_cells = {
            block_pos,
            (bx - 1, by),
            (bx + 1, by),
            (bx, by - 1),
            (bx, by + 1),
        }

        # Verify the zone is valid (path exists when we swap)
        if not self._path_exists_after_swap(block_pos, open_pos):
            return None

        return JuggleZone(
            block_pos=block_pos,
            open_pos=open_pos,
            trigger_cells=trigger_cells,
            state=JuggleState.IDLE,
            cooldown_ticks=0,
        )

    def _enemies_in_zone(self, zone: JuggleZone, game_state: GameState) -> bool:
        """Check if any enemies are in the zone's trigger area.

        Args:
            zone: Juggle zone to check.
            game_state: Current game state.

        Returns:
            True if at least one enemy is in the trigger cells.
        """
        for row in game_state.cells:
            for cell in row:
                if cell.has_enemy and (cell.x, cell.y) in zone.trigger_cells:
                    return True
        return False

    def _enemies_near_position(
        self, pos: tuple[int, int], game_state: GameState, radius: int = 2
    ) -> bool:
        """Check if any enemies are near a specific position.

        Args:
            pos: Center position to check.
            game_state: Current game state.
            radius: Manhattan distance radius to check.

        Returns:
            True if at least one enemy is within radius.
        """
        px, py = pos
        for row in game_state.cells:
            for cell in row:
                if cell.has_enemy:
                    if self._manhattan_distance((cell.x, cell.y), pos) <= radius:
                        return True
        return False

    def _can_block(self, pos: tuple[int, int], game_state: GameState) -> bool:
        """Check if a position can have a tower placed (is empty).

        Args:
            pos: Position to check.
            game_state: Current game state.

        Returns:
            True if position is empty and can receive a tower.
        """
        x, y = pos

        # Bounds check
        if x < 0 or x >= self._width or y < 0 or y >= self._height:
            return False

        # Check cell state
        try:
            cell = game_state.cells[y][x]
        except IndexError:
            return False

        # Must be a path cell with no tower
        return cell.is_path and cell.turret in (None, TurretType.EMPTY)

    def _can_open(self, pos: tuple[int, int], game_state: GameState) -> bool:
        """Check if a position has a removable tower.

        Args:
            pos: Position to check.
            game_state: Current game state.

        Returns:
            True if position has a tower that can be sold.
        """
        x, y = pos

        # Bounds check
        if x < 0 or x >= self._width or y < 0 or y >= self._height:
            return False

        # Check cell state
        try:
            cell = game_state.cells[y][x]
        except IndexError:
            return False

        # Must have a tower to sell
        return cell.turret is not None and cell.turret not in (
            TurretType.EMPTY,
            TurretType.UNKNOWN,
        )

    def _path_exists_after_swap(
        self, block: tuple[int, int], open_pos: tuple[int, int]
    ) -> bool:
        """Verify a valid path to core exists after the swap.

        Simulates blocking `block` and opening `open_pos`, then checks
        if enemies can still reach the core via BFS.

        Args:
            block: Position that will be blocked.
            open_pos: Position that will be opened.

        Returns:
            True if a valid path to core exists after the swap.
        """
        # Create temporary path set simulating the swap
        temp_path = self._path_cells.copy()

        # Block removes the cell from walkable paths
        temp_path.discard(block)

        # Open adds the cell to walkable paths
        temp_path.add(open_pos)

        # Find any spawn point (edge cells that are paths)
        spawn_points = self._find_spawn_points(temp_path)

        if not spawn_points:
            return False

        # BFS from any spawn point to core
        for spawn in spawn_points:
            if self._bfs_path_exists(spawn, self.core_pos, temp_path):
                return True

        return False

    def _find_spawn_points(
        self, path_cells: set[tuple[int, int]]
    ) -> list[tuple[int, int]]:
        """Find potential enemy spawn points (edge cells).

        Args:
            path_cells: Set of walkable cells.

        Returns:
            List of edge cells that could be spawn points.
        """
        spawns: list[tuple[int, int]] = []

        for x, y in path_cells:
            # Check if on edge of grid
            if x == 0 or x == self._width - 1 or y == 0 or y == self._height - 1:
                spawns.append((x, y))

        return spawns

    def _bfs_path_exists(
        self,
        start: tuple[int, int],
        end: tuple[int, int],
        walkable: set[tuple[int, int]],
    ) -> bool:
        """Check if path exists between two points using BFS.

        Args:
            start: Starting position.
            end: Target position.
            walkable: Set of walkable cells.

        Returns:
            True if a path exists from start to end.
        """
        if start == end:
            return True

        visited: set[tuple[int, int]] = {start}
        queue: deque[tuple[int, int]] = deque([start])

        while queue:
            current = queue.popleft()
            x, y = current

            for dx, dy in _DIRECTIONS:
                neighbor = (x + dx, y + dy)

                if neighbor == end:
                    return True

                if neighbor in visited:
                    continue

                if neighbor in walkable:
                    visited.add(neighbor)
                    queue.append(neighbor)

        return False

    def _manhattan_distance(
        self, pos_a: tuple[int, int], pos_b: tuple[int, int]
    ) -> int:
        """Calculate Manhattan distance between two positions.

        Args:
            pos_a: First position.
            pos_b: Second position.

        Returns:
            Manhattan distance (|x1-x2| + |y1-y2|).
        """
        return abs(pos_a[0] - pos_b[0]) + abs(pos_a[1] - pos_b[1])

    def get_cell(self, x: int, y: int) -> CellState | None:
        """Get cell state at a position.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            CellState at position or None if out of bounds.
        """
        if x < 0 or x >= self._width or y < 0 or y >= self._height:
            return None
        try:
            return self.game_state.cells[y][x]
        except IndexError:
            return None

    def add_juggle_zone(self, zone: JuggleZone) -> None:
        """Manually add a juggle zone.

        Useful for testing or when automatic detection misses good zones.

        Args:
            zone: Pre-configured JuggleZone to add.
        """
        self.juggle_zones.append(zone)

    def remove_juggle_zone(self, zone: JuggleZone) -> bool:
        """Remove a juggle zone from management.

        Args:
            zone: Zone to remove.

        Returns:
            True if zone was found and removed, False otherwise.
        """
        try:
            self.juggle_zones.remove(zone)
            return True
        except ValueError:
            return False

    def get_zone_status(self) -> list[dict[str, object]]:
        """Get status of all juggle zones for debugging/display.

        Returns:
            List of dictionaries with zone information.
        """
        return [
            {
                "block_pos": zone.block_pos,
                "open_pos": zone.open_pos,
                "state": zone.state.name,
                "cooldown": zone.cooldown_ticks,
                "trigger_cells": list(zone.trigger_cells),
            }
            for zone in self.juggle_zones
        ]

    def __repr__(self) -> str:
        return (
            f"JuggleController(zones={len(self.juggle_zones)}, "
            f"core={self.core_pos}, grid={self._width}x{self._height})"
        )
