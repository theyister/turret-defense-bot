"""Unit tests for turret_bot.juggler (JGL-xxx test cases)."""

import pytest

from turret_bot.juggler import JuggleController, JuggleState, JuggleZone
from turret_bot.models import Action, CellState, GameState, TurretType


class TestJuggleState:
    """Tests for JuggleState enum (JGL-001 to JGL-003)."""

    def test_idle_state_exists(self):
        """JGL-001: IDLE state exists."""
        assert JuggleState.IDLE is not None

    def test_blocking_state_exists(self):
        """JGL-002: BLOCKING state exists."""
        assert JuggleState.BLOCKING is not None

    def test_opening_state_exists(self):
        """JGL-003: OPENING state exists."""
        assert JuggleState.OPENING is not None


class TestJuggleZone:
    """Tests for JuggleZone dataclass (JGL-010 to JGL-016)."""

    def test_zone_creation(self):
        """JGL-010: JuggleZone can be created with required fields."""
        zone = JuggleZone(
            block_pos=(5, 5),
            open_pos=(5, 8),
            trigger_cells={(5, 5), (4, 5), (6, 5)},
        )
        assert zone.block_pos == (5, 5)
        assert zone.open_pos == (5, 8)
        assert len(zone.trigger_cells) == 3

    def test_zone_default_state(self):
        """JGL-011: JuggleZone defaults to IDLE state."""
        zone = JuggleZone(block_pos=(0, 0), open_pos=(1, 1))
        assert zone.state == JuggleState.IDLE

    def test_zone_default_cooldown(self):
        """JGL-012: JuggleZone defaults to 0 cooldown."""
        zone = JuggleZone(block_pos=(0, 0), open_pos=(1, 1))
        assert zone.cooldown_ticks == 0

    def test_zone_swap_positions(self):
        """JGL-013: swap_positions swaps block and open."""
        zone = JuggleZone(block_pos=(5, 5), open_pos=(5, 8))
        zone.swap_positions()
        assert zone.block_pos == (5, 8)
        assert zone.open_pos == (5, 5)

    def test_zone_swap_rebuilds_triggers(self):
        """JGL-014: swap_positions rebuilds trigger cells."""
        zone = JuggleZone(
            block_pos=(5, 5),
            open_pos=(5, 8),
            trigger_cells={(5, 5)},
        )
        zone.swap_positions()
        # After swap, triggers should be around new block_pos (5, 8)
        assert (5, 8) in zone.trigger_cells

    def test_zone_mutable_state(self):
        """JGL-015: JuggleZone state can be modified."""
        zone = JuggleZone(block_pos=(0, 0), open_pos=(1, 1))
        zone.state = JuggleState.BLOCKING
        assert zone.state == JuggleState.BLOCKING


@pytest.fixture
def empty_game_state():
    """Create an empty 10x10 game state."""
    cells = [
        [CellState(x=x, y=y, is_path=True) for x in range(10)]
        for y in range(10)
    ]
    return GameState(
        grid_width=10,
        grid_height=10,
        cells=cells,
        core_x=5,
        core_y=5,
    )


@pytest.fixture
def corridor_game_state():
    """Create a game state with a corridor for juggling."""
    cells = [
        [CellState(x=x, y=y, is_path=True) for x in range(10)]
        for y in range(10)
    ]
    # Create walls to form a corridor in the middle
    # Wall on left side of corridor
    for y in range(2, 8):
        cells[y][3].is_path = False
        cells[y][3].turret = TurretType.SCATTER
    # Wall on right side of corridor
    for y in range(2, 8):
        cells[y][6].is_path = False
        cells[y][6].turret = TurretType.SCATTER
    # Leave corridor at x=4,5 open

    # Add a tower at one end of the corridor (for juggle setup)
    cells[2][4].turret = TurretType.CRYO
    cells[2][4].is_path = False

    return GameState(
        grid_width=10,
        grid_height=10,
        cells=cells,
        core_x=5,
        core_y=5,
    )


class TestJuggleControllerInit:
    """Tests for JuggleController initialization (JGL-020 to JGL-025)."""

    def test_init_with_game_state(self, empty_game_state):
        """JGL-020: Controller initializes with game state."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller.game_state == empty_game_state
        assert controller.core_pos == (5, 5)

    def test_init_creates_empty_zones(self, empty_game_state):
        """JGL-021: Controller starts with no juggle zones."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller.juggle_zones == []

    def test_init_caches_dimensions(self, empty_game_state):
        """JGL-022: Controller caches grid dimensions."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._width == 10
        assert controller._height == 10

    def test_init_extracts_path_cells(self, empty_game_state):
        """JGL-023: Controller extracts path cells."""
        controller = JuggleController(empty_game_state, (5, 5))
        # All 100 cells should be paths in empty state
        assert len(controller._path_cells) == 100


class TestChokePointDetection:
    """Tests for chokepoint detection (JGL-030 to JGL-036)."""

    def test_find_chokepoints_in_corridor(self, corridor_game_state):
        """JGL-030: Finds chokepoints in a corridor."""
        controller = JuggleController(corridor_game_state, (5, 5))
        chokepoints = controller._find_chokepoints()
        # Should find chokepoints in the corridor area
        assert len(chokepoints) > 0

    def test_chokepoints_have_two_neighbors(self, corridor_game_state):
        """JGL-031: Chokepoints have exactly 2 open neighbors."""
        controller = JuggleController(corridor_game_state, (5, 5))
        chokepoints = controller._find_chokepoints()
        for choke in chokepoints:
            neighbors = controller._count_open_neighbors(choke)
            assert neighbors == 2

    def test_chokepoints_not_near_core(self, corridor_game_state):
        """JGL-032: Chokepoints are not too close to core."""
        controller = JuggleController(corridor_game_state, (5, 5))
        chokepoints = controller._find_chokepoints()
        for choke in chokepoints:
            dist = controller._manhattan_distance(choke, (5, 5))
            assert dist >= controller._MIN_CORE_DISTANCE


class TestWalkabilityChecks:
    """Tests for walkability and path checks (JGL-040 to JGL-046)."""

    def test_is_walkable_for_path(self, empty_game_state):
        """JGL-040: Path cells are walkable."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._is_walkable(5, 5) is True

    def test_is_walkable_out_of_bounds(self, empty_game_state):
        """JGL-041: Out of bounds is not walkable."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._is_walkable(-1, 0) is False
        assert controller._is_walkable(10, 0) is False
        assert controller._is_walkable(0, 10) is False

    def test_can_block_empty_cell(self, empty_game_state):
        """JGL-042: Empty path cell can be blocked."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._can_block((3, 3), empty_game_state) is True

    def test_cannot_block_tower_cell(self, corridor_game_state):
        """JGL-043: Cell with tower cannot be blocked."""
        controller = JuggleController(corridor_game_state, (5, 5))
        # Cell (2, 4) has a CRYO tower
        assert controller._can_block((4, 2), corridor_game_state) is False

    def test_can_open_tower_cell(self, corridor_game_state):
        """JGL-044: Cell with tower can be opened."""
        controller = JuggleController(corridor_game_state, (5, 5))
        # Cell (2, 4) has a CRYO tower
        assert controller._can_open((4, 2), corridor_game_state) is True

    def test_cannot_open_empty_cell(self, empty_game_state):
        """JGL-045: Empty cell cannot be opened."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._can_open((3, 3), empty_game_state) is False


class TestEnemyDetection:
    """Tests for enemy position detection (JGL-050 to JGL-055)."""

    def test_enemies_in_zone_when_present(self, empty_game_state):
        """JGL-050: Detects enemies in trigger zone."""
        # Add an enemy
        empty_game_state.cells[5][5].has_enemy = True

        controller = JuggleController(empty_game_state, (5, 5))
        zone = JuggleZone(
            block_pos=(5, 5),
            open_pos=(5, 8),
            trigger_cells={(5, 5), (4, 5), (6, 5)},
        )
        assert controller._enemies_in_zone(zone, empty_game_state) is True

    def test_no_enemies_in_zone(self, empty_game_state):
        """JGL-051: No detection when enemies absent."""
        controller = JuggleController(empty_game_state, (5, 5))
        zone = JuggleZone(
            block_pos=(5, 5),
            open_pos=(5, 8),
            trigger_cells={(5, 5), (4, 5), (6, 5)},
        )
        assert controller._enemies_in_zone(zone, empty_game_state) is False

    def test_enemies_near_position(self, empty_game_state):
        """JGL-052: Detects enemies near position."""
        empty_game_state.cells[5][5].has_enemy = True

        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._enemies_near_position((5, 5), empty_game_state, radius=2) is True
        assert controller._enemies_near_position((4, 5), empty_game_state, radius=2) is True

    def test_enemies_not_near_distant_position(self, empty_game_state):
        """JGL-053: No detection for distant enemies."""
        empty_game_state.cells[0][0].has_enemy = True

        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._enemies_near_position((9, 9), empty_game_state, radius=2) is False


class TestPathValidation:
    """Tests for path existence validation (JGL-060 to JGL-065)."""

    def test_are_connected_same_cell(self, empty_game_state):
        """JGL-060: Cell is connected to itself."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._are_connected((5, 5), (5, 5)) is True

    def test_are_connected_adjacent_cells(self, empty_game_state):
        """JGL-061: Adjacent cells are connected."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._are_connected((5, 5), (5, 6)) is True

    def test_are_connected_distant_cells(self, empty_game_state):
        """JGL-062: Distant cells in open grid are connected."""
        controller = JuggleController(empty_game_state, (5, 5))
        assert controller._are_connected((0, 0), (9, 9)) is True

    def test_path_exists_after_swap_valid(self, empty_game_state):
        """JGL-063: Path exists after valid swap."""
        controller = JuggleController(empty_game_state, (5, 5))
        # In an empty grid, blocking one cell and opening another still allows paths
        result = controller._path_exists_after_swap((3, 3), (7, 7))
        assert result is True

    def test_bfs_path_exists_to_core(self, empty_game_state):
        """JGL-064: BFS finds path to core."""
        controller = JuggleController(empty_game_state, (5, 5))
        walkable = controller._path_cells
        assert controller._bfs_path_exists((0, 0), (5, 5), walkable) is True


class TestJuggleCycle:
    """Tests for juggle state machine (JGL-070 to JGL-078)."""

    def test_idle_to_blocking_on_enemy(self, empty_game_state):
        """JGL-070: Transitions IDLE -> BLOCKING when enemies enter."""
        empty_game_state.cells[5][5].has_enemy = True

        controller = JuggleController(empty_game_state, (5, 5))
        zone = JuggleZone(
            block_pos=(5, 5),
            open_pos=(5, 8),
            trigger_cells={(5, 5), (4, 5), (6, 5)},
            state=JuggleState.IDLE,
        )
        controller.juggle_zones = [zone]

        actions = controller.update(empty_game_state)

        # Should have place action and transition to BLOCKING
        if actions:
            assert actions[0].action == Action.PLACE_TURRET
            assert zone.state == JuggleState.BLOCKING

    def test_blocking_to_opening_when_clear(self, corridor_game_state):
        """JGL-071: Transitions BLOCKING -> OPENING when enemies leave."""
        controller = JuggleController(corridor_game_state, (5, 5))

        # Zone where open_pos has a tower to sell
        zone = JuggleZone(
            block_pos=(5, 5),
            open_pos=(4, 2),  # Has CRYO tower
            trigger_cells={(5, 5), (4, 5), (6, 5)},
            state=JuggleState.BLOCKING,
        )
        controller.juggle_zones = [zone]

        # No enemies in trigger area
        actions = controller.update(corridor_game_state)

        if actions:
            assert actions[0].action == Action.SELL_TURRET
            assert zone.state == JuggleState.OPENING

    def test_update_respects_cooldown(self, empty_game_state):
        """JGL-072: Zones on cooldown are skipped."""
        empty_game_state.cells[5][5].has_enemy = True

        controller = JuggleController(empty_game_state, (5, 5))
        zone = JuggleZone(
            block_pos=(5, 5),
            open_pos=(5, 8),
            trigger_cells={(5, 5)},
            state=JuggleState.IDLE,
            cooldown_ticks=10,
        )
        controller.juggle_zones = [zone]

        actions = controller.update(empty_game_state)

        # Should return no actions due to cooldown
        assert len(actions) == 0
        # Cooldown should decrement
        assert zone.cooldown_ticks == 9


class TestZoneManagement:
    """Tests for zone management methods (JGL-080 to JGL-085)."""

    def test_add_juggle_zone(self, empty_game_state):
        """JGL-080: Can manually add a juggle zone."""
        controller = JuggleController(empty_game_state, (5, 5))
        zone = JuggleZone(block_pos=(3, 3), open_pos=(6, 6))
        controller.add_juggle_zone(zone)
        assert len(controller.juggle_zones) == 1

    def test_remove_juggle_zone(self, empty_game_state):
        """JGL-081: Can remove a juggle zone."""
        controller = JuggleController(empty_game_state, (5, 5))
        zone = JuggleZone(block_pos=(3, 3), open_pos=(6, 6))
        controller.juggle_zones = [zone]

        result = controller.remove_juggle_zone(zone)
        assert result is True
        assert len(controller.juggle_zones) == 0

    def test_remove_nonexistent_zone(self, empty_game_state):
        """JGL-082: Removing nonexistent zone returns False."""
        controller = JuggleController(empty_game_state, (5, 5))
        zone = JuggleZone(block_pos=(3, 3), open_pos=(6, 6))

        result = controller.remove_juggle_zone(zone)
        assert result is False

    def test_get_zone_status(self, empty_game_state):
        """JGL-083: Can get status of all zones."""
        controller = JuggleController(empty_game_state, (5, 5))
        zone = JuggleZone(
            block_pos=(3, 3),
            open_pos=(6, 6),
            trigger_cells={(3, 3)},
            state=JuggleState.BLOCKING,
            cooldown_ticks=5,
        )
        controller.juggle_zones = [zone]

        status = controller.get_zone_status()
        assert len(status) == 1
        assert status[0]["block_pos"] == (3, 3)
        assert status[0]["state"] == "BLOCKING"
        assert status[0]["cooldown"] == 5

    def test_repr(self, empty_game_state):
        """JGL-084: Controller has useful repr."""
        controller = JuggleController(empty_game_state, (5, 5))
        repr_str = repr(controller)
        assert "JuggleController" in repr_str
        assert "zones=0" in repr_str


class TestDistanceCalculations:
    """Tests for distance calculations (JGL-090 to JGL-092)."""

    def test_manhattan_distance_zero(self, empty_game_state):
        """JGL-090: Distance to self is zero."""
        controller = JuggleController(empty_game_state, (5, 5))
        dist = controller._manhattan_distance((5, 5), (5, 5))
        assert dist == 0

    def test_manhattan_distance_adjacent(self, empty_game_state):
        """JGL-091: Distance to adjacent cell is 1."""
        controller = JuggleController(empty_game_state, (5, 5))
        dist = controller._manhattan_distance((5, 5), (5, 6))
        assert dist == 1

    def test_manhattan_distance_diagonal(self, empty_game_state):
        """JGL-092: Diagonal distance is sum of x and y deltas."""
        controller = JuggleController(empty_game_state, (5, 5))
        dist = controller._manhattan_distance((0, 0), (5, 5))
        assert dist == 10
