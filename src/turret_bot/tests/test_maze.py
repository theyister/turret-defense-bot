"""Unit tests for turret_bot.maze (MZB-xxx test cases)."""

import pytest

from turret_bot.maze import MazeBuilder, TowerPlacement
from turret_bot.models import TurretType


class TestTowerPlacement:
    """Tests for TowerPlacement dataclass (MZB-001 to MZB-005)."""

    def test_tower_placement_creation(self):
        """MZB-001: TowerPlacement can be created with required fields."""
        placement = TowerPlacement(x=5, y=10, tower_type=TurretType.CRYO, priority=0)
        assert placement.x == 5
        assert placement.y == 10
        assert placement.tower_type == TurretType.CRYO
        assert placement.priority == 0

    def test_tower_placement_is_frozen(self):
        """MZB-002: TowerPlacement is immutable."""
        placement = TowerPlacement(x=5, y=10, tower_type=TurretType.CRYO, priority=0)
        with pytest.raises(AttributeError):
            placement.x = 6

    def test_tower_placement_sorting(self):
        """MZB-003: TowerPlacements sort by priority."""
        p1 = TowerPlacement(x=0, y=0, tower_type=TurretType.CRYO, priority=2)
        p2 = TowerPlacement(x=1, y=1, tower_type=TurretType.PLASMA, priority=0)
        p3 = TowerPlacement(x=2, y=2, tower_type=TurretType.SCATTER, priority=1)

        sorted_placements = sorted([p1, p2, p3])
        assert sorted_placements[0].priority == 0
        assert sorted_placements[1].priority == 1
        assert sorted_placements[2].priority == 2

    def test_tower_placement_hashable(self):
        """MZB-004: TowerPlacement is hashable (frozen dataclass)."""
        p1 = TowerPlacement(x=5, y=10, tower_type=TurretType.CRYO, priority=0)
        p2 = TowerPlacement(x=5, y=10, tower_type=TurretType.CRYO, priority=0)

        # Can be used in set
        placement_set = {p1, p2}
        assert len(placement_set) == 1

    def test_tower_placement_equality(self):
        """MZB-005: TowerPlacements with same values are equal."""
        p1 = TowerPlacement(x=5, y=10, tower_type=TurretType.CRYO, priority=0)
        p2 = TowerPlacement(x=5, y=10, tower_type=TurretType.CRYO, priority=0)
        assert p1 == p2


class TestMazeBuilderInit:
    """Tests for MazeBuilder initialization (MZB-010 to MZB-015)."""

    def test_init_with_all_params(self):
        """MZB-010: MazeBuilder initializes with all parameters."""
        spawns = [(0, 0), (15, 0)]
        builder = MazeBuilder(
            grid_width=16,
            grid_height=16,
            core_x=8,
            core_y=8,
            spawn_points=spawns,
        )
        assert builder.grid_width == 16
        assert builder.grid_height == 16
        assert builder.core_x == 8
        assert builder.core_y == 8
        assert builder.spawn_points == spawns

    def test_init_default_spawn_points(self):
        """MZB-011: MazeBuilder generates default spawn points at edges."""
        builder = MazeBuilder(
            grid_width=5,
            grid_height=5,
            core_x=2,
            core_y=2,
        )
        # 5x5 grid: 5+5+3+3 = 16 edge cells
        assert len(builder.spawn_points) == 16

    def test_spawn_points_are_edges(self):
        """MZB-012: Default spawn points are on grid edges."""
        builder = MazeBuilder(
            grid_width=10,
            grid_height=10,
            core_x=5,
            core_y=5,
        )
        for x, y in builder.spawn_points:
            is_edge = x == 0 or x == 9 or y == 0 or y == 9
            assert is_edge, f"({x}, {y}) is not on edge"

    def test_custom_spawn_points(self):
        """MZB-013: Custom spawn points override defaults."""
        custom_spawns = [(0, 5), (15, 10)]
        builder = MazeBuilder(
            grid_width=16,
            grid_height=16,
            core_x=8,
            core_y=8,
            spawn_points=custom_spawns,
        )
        assert builder.spawn_points == custom_spawns

    def test_small_grid(self):
        """MZB-014: MazeBuilder works with small grid."""
        builder = MazeBuilder(
            grid_width=3,
            grid_height=3,
            core_x=1,
            core_y=1,
        )
        assert builder.grid_width == 3
        assert len(builder.spawn_points) == 8  # All edge cells of 3x3


class TestBFSPathfinding:
    """Tests for BFS pathfinding (MZB-020 to MZB-027)."""

    @pytest.fixture
    def builder_5x5(self):
        """5x5 grid with core at center."""
        return MazeBuilder(
            grid_width=5,
            grid_height=5,
            core_x=2,
            core_y=2,
            spawn_points=[(0, 0)],
        )

    def test_path_exists_empty_grid(self, builder_5x5):
        """MZB-020: Path exists on empty grid."""
        path = builder_5x5._bfs_path((0, 0), set())
        assert path is not None
        assert path[0] == (0, 0)
        assert path[-1] == (2, 2)

    def test_path_length_manhattan(self, builder_5x5):
        """MZB-021: Path length equals Manhattan distance on empty grid."""
        path = builder_5x5._bfs_path((0, 0), set())
        # Manhattan distance from (0,0) to (2,2) is 4, path has 5 nodes
        assert len(path) == 5

    def test_path_blocked_returns_none(self, builder_5x5):
        """MZB-022: No path when blocked returns None."""
        # Block entire row 1
        blocked = {(0, 1), (1, 1), (2, 1), (3, 1), (4, 1)}
        path = builder_5x5._bfs_path((0, 0), blocked)
        assert path is None

    def test_path_around_obstacle(self, builder_5x5):
        """MZB-023: Path navigates around partial obstacle."""
        # Block (1, 1) only
        blocked = {(1, 1)}
        path = builder_5x5._bfs_path((0, 0), blocked)
        assert path is not None
        assert (1, 1) not in path

    def test_start_equals_target(self, builder_5x5):
        """MZB-024: Path when start equals core."""
        path = builder_5x5._bfs_path((2, 2), set())
        assert path == [(2, 2)]

    def test_blocked_start_returns_none(self, builder_5x5):
        """MZB-025: Returns None if start is blocked."""
        path = builder_5x5._bfs_path((0, 0), {(0, 0)})
        assert path is None

    def test_path_stays_in_bounds(self):
        """MZB-026: Path never goes out of grid bounds."""
        builder = MazeBuilder(
            grid_width=3,
            grid_height=3,
            core_x=1,
            core_y=1,
            spawn_points=[(0, 0)],
        )
        path = builder._bfs_path((0, 0), set())
        assert path is not None
        for x, y in path:
            assert 0 <= x < 3
            assert 0 <= y < 3


class TestPathLengthCalculation:
    """Tests for path length calculation (MZB-030 to MZB-035)."""

    @pytest.fixture
    def builder_10x10(self):
        """10x10 grid with spawns at corners."""
        return MazeBuilder(
            grid_width=10,
            grid_height=10,
            core_x=5,
            core_y=5,
            spawn_points=[(0, 0), (9, 9)],
        )

    def test_path_length_sum(self, builder_10x10):
        """MZB-030: Path length is sum of all spawn paths."""
        length = builder_10x10._calculate_path_length(set())
        # (0,0) to (5,5) = 11 nodes, (9,9) to (5,5) = 9 nodes
        assert length == 11 + 9

    def test_path_length_zero_when_blocked(self, builder_10x10):
        """MZB-031: Returns 0 when any spawn is blocked from core."""
        # Block entire row to cut off (0, 0)
        blocked = {(x, 2) for x in range(10)}
        length = builder_10x10._calculate_path_length(blocked)
        assert length == 0

    def test_path_length_increases_with_maze(self, builder_10x10):
        """MZB-032: Path length increases when obstacles force longer route."""
        baseline = builder_10x10._calculate_path_length(set())

        # Add obstacle that forces detour
        blocked = {(3, 3), (4, 3), (5, 3)}
        length_with_obstacle = builder_10x10._calculate_path_length(blocked)

        # Should be at least as long (may be same if doesn't affect paths)
        assert length_with_obstacle >= baseline or length_with_obstacle == 0


class TestValidPlacement:
    """Tests for placement validation (MZB-040 to MZB-047)."""

    @pytest.fixture
    def builder_5x5(self):
        """5x5 grid with single spawn."""
        return MazeBuilder(
            grid_width=5,
            grid_height=5,
            core_x=2,
            core_y=2,
            spawn_points=[(0, 0)],
        )

    def test_valid_placement_empty_grid(self, builder_5x5):
        """MZB-040: Position is valid on empty grid."""
        assert builder_5x5._is_valid_placement((1, 1), set()) is True

    def test_invalid_placement_on_core(self, builder_5x5):
        """MZB-041: Cannot place on core."""
        assert builder_5x5._is_valid_placement((2, 2), set()) is False

    def test_invalid_placement_on_spawn(self, builder_5x5):
        """MZB-042: Cannot place on spawn point."""
        assert builder_5x5._is_valid_placement((0, 0), set()) is False

    def test_invalid_placement_outside_grid(self, builder_5x5):
        """MZB-043: Cannot place outside grid."""
        assert builder_5x5._is_valid_placement((-1, 0), set()) is False
        assert builder_5x5._is_valid_placement((0, 5), set()) is False
        assert builder_5x5._is_valid_placement((5, 0), set()) is False

    def test_invalid_placement_blocks_path(self, builder_5x5):
        """MZB-044: Cannot place if it blocks all paths."""
        # Create a corridor: block row 1 except (2, 1) which is the only path
        blocked = {(0, 1), (1, 1), (3, 1), (4, 1)}
        # Verify current state allows path through (2, 1)
        assert builder_5x5._bfs_path((0, 0), blocked) is not None
        # Now blocking (2, 1) would cut off spawn from core
        assert builder_5x5._is_valid_placement((2, 1), blocked) is False


class TestPatternGeneration:
    """Tests for pattern generation (MZB-050 to MZB-058)."""

    @pytest.fixture
    def builder_10x10(self):
        """10x10 grid."""
        return MazeBuilder(
            grid_width=10,
            grid_height=10,
            core_x=5,
            core_y=5,
        )

    def test_spiral_pattern_generated(self, builder_10x10):
        """MZB-050: Spiral pattern generates positions."""
        spiral = builder_10x10._generate_spiral_pattern()
        assert len(spiral) > 0

    def test_spiral_excludes_core(self, builder_10x10):
        """MZB-051: Spiral pattern doesn't include core."""
        spiral = builder_10x10._generate_spiral_pattern()
        assert (5, 5) not in spiral

    def test_spiral_within_bounds(self, builder_10x10):
        """MZB-052: Spiral positions are within grid."""
        spiral = builder_10x10._generate_spiral_pattern()
        for x, y in spiral:
            assert 0 <= x < 10
            assert 0 <= y < 10

    def test_zigzag_pattern_generated(self, builder_10x10):
        """MZB-053: Zigzag pattern generates positions."""
        zigzag = builder_10x10._generate_zigzag_pattern()
        assert len(zigzag) > 0

    def test_zigzag_within_bounds(self, builder_10x10):
        """MZB-054: Zigzag positions are within grid."""
        zigzag = builder_10x10._generate_zigzag_pattern()
        for x, y in zigzag:
            assert 0 <= x < 10
            assert 0 <= y < 10

    def test_combined_candidates_deduplicated(self, builder_10x10):
        """MZB-055: Combined candidates have no duplicates."""
        candidates = builder_10x10._generate_combined_candidates()
        assert len(candidates) == len(set(candidates))

    def test_combined_candidates_not_empty(self, builder_10x10):
        """MZB-056: Combined candidates has positions."""
        candidates = builder_10x10._generate_combined_candidates()
        assert len(candidates) > 0


class TestTowerTypeAssignment:
    """Tests for tower type assignment (MZB-060 to MZB-068)."""

    @pytest.fixture
    def builder_16x16(self):
        """16x16 grid (standard game size)."""
        return MazeBuilder(
            grid_width=16,
            grid_height=16,
            core_x=8,
            core_y=8,
        )

    def test_assign_returns_placements(self, builder_16x16):
        """MZB-060: Assignment returns TowerPlacement list."""
        positions = [(5, 5), (6, 6), (10, 10)]
        path_cells = {(4, 5), (5, 5), (6, 5)}

        placements = builder_16x16._assign_tower_types(positions, path_cells)
        assert len(placements) == 3
        assert all(isinstance(p, TowerPlacement) for p in placements)

    def test_assign_preserves_positions(self, builder_16x16):
        """MZB-061: Assigned placements have correct positions."""
        positions = [(5, 5), (10, 10)]
        path_cells = set()

        placements = builder_16x16._assign_tower_types(positions, path_cells)
        assert placements[0].x == 5 and placements[0].y == 5
        assert placements[1].x == 10 and placements[1].y == 10

    def test_priority_matches_order(self, builder_16x16):
        """MZB-062: Priority matches input position order."""
        positions = [(1, 1), (2, 2), (3, 3)]
        path_cells = set()

        placements = builder_16x16._assign_tower_types(positions, path_cells)
        assert placements[0].priority == 0
        assert placements[1].priority == 1
        assert placements[2].priority == 2

    def test_assigns_valid_turret_types(self, builder_16x16):
        """MZB-063: All assigned types are valid TurretTypes."""
        positions = [(5, 5), (6, 6), (10, 10), (12, 12)]
        path_cells = {(4, 5), (5, 5), (6, 5), (7, 5)}

        placements = builder_16x16._assign_tower_types(positions, path_cells)
        valid_types = {
            TurretType.CRYO,
            TurretType.SCATTER,
            TurretType.LASER,
            TurretType.PLASMA,
            TurretType.TEMPORAL,
            TurretType.MOAT,
        }
        for p in placements:
            assert p.tower_type in valid_types

    def test_path_exposure_calculation(self, builder_16x16):
        """MZB-064: Path exposure counts nearby path cells."""
        path_cells = {(5, 5), (5, 6), (5, 7)}
        exposure = builder_16x16._calculate_path_exposure((6, 6), path_cells)
        # (6,6) is within range 2 of (5,5), (5,6), (5,7)
        assert exposure >= 2

    def test_distance_to_core(self, builder_16x16):
        """MZB-065: Distance to core is euclidean."""
        # Core at (8, 8)
        dist = builder_16x16._distance_to_core((8, 8))
        assert dist == 0.0

        dist = builder_16x16._distance_to_core((5, 8))
        assert dist == 3.0  # 3 cells away horizontally


class TestBuildOptimalMaze:
    """Tests for full maze building (MZB-070 to MZB-078)."""

    @pytest.fixture
    def builder_10x10(self):
        """10x10 grid with single spawn."""
        return MazeBuilder(
            grid_width=10,
            grid_height=10,
            core_x=5,
            core_y=5,
            spawn_points=[(0, 5)],
        )

    def test_build_returns_placements(self, builder_10x10):
        """MZB-070: build_optimal_maze returns list of TowerPlacements."""
        result = builder_10x10.build_optimal_maze()
        assert isinstance(result, list)
        assert all(isinstance(p, TowerPlacement) for p in result)

    def test_placements_dont_include_core(self, builder_10x10):
        """MZB-071: No placement on core position."""
        result = builder_10x10.build_optimal_maze()
        for p in result:
            assert not (p.x == 5 and p.y == 5)

    def test_placements_dont_include_spawn(self, builder_10x10):
        """MZB-072: No placement on spawn points."""
        result = builder_10x10.build_optimal_maze()
        for p in result:
            assert not (p.x == 0 and p.y == 5)

    def test_placements_maintain_valid_path(self, builder_10x10):
        """MZB-073: All placements together still allow path to core."""
        result = builder_10x10.build_optimal_maze()
        blocked = {(p.x, p.y) for p in result}

        path = builder_10x10._bfs_path((0, 5), blocked)
        assert path is not None

    def test_placements_within_grid(self, builder_10x10):
        """MZB-074: All placements within grid bounds."""
        result = builder_10x10.build_optimal_maze()
        for p in result:
            assert 0 <= p.x < 10
            assert 0 <= p.y < 10

    def test_no_duplicate_positions(self, builder_10x10):
        """MZB-075: No duplicate placement positions."""
        result = builder_10x10.build_optimal_maze()
        positions = [(p.x, p.y) for p in result]
        assert len(positions) == len(set(positions))

    def test_placements_sorted_by_priority(self, builder_10x10):
        """MZB-076: Placements are returned in priority order."""
        result = builder_10x10.build_optimal_maze()
        priorities = [p.priority for p in result]
        assert priorities == sorted(priorities)


class TestMazeBuilderEdgeCases:
    """Edge case tests (MZB-080 to MZB-085)."""

    def test_tiny_grid_2x2(self):
        """MZB-080: Handles 2x2 grid."""
        builder = MazeBuilder(
            grid_width=2,
            grid_height=2,
            core_x=1,
            core_y=1,
            spawn_points=[(0, 0)],
        )
        result = builder.build_optimal_maze()
        assert isinstance(result, list)

    def test_large_grid_32x32(self):
        """MZB-081: Handles 32x32 grid."""
        builder = MazeBuilder(
            grid_width=32,
            grid_height=32,
            core_x=16,
            core_y=16,
            spawn_points=[(0, 16)],
        )
        result = builder.build_optimal_maze()
        assert isinstance(result, list)

    def test_multiple_spawn_points(self):
        """MZB-082: Handles multiple spawn points."""
        builder = MazeBuilder(
            grid_width=10,
            grid_height=10,
            core_x=5,
            core_y=5,
            spawn_points=[(0, 5), (9, 5), (5, 0), (5, 9)],
        )
        result = builder.build_optimal_maze()

        # All spawns should still have valid paths
        blocked = {(p.x, p.y) for p in result}
        for spawn in builder.spawn_points:
            path = builder._bfs_path(spawn, blocked)
            assert path is not None

    def test_core_at_corner(self):
        """MZB-083: Handles core at corner."""
        builder = MazeBuilder(
            grid_width=10,
            grid_height=10,
            core_x=0,
            core_y=0,
            spawn_points=[(9, 9)],
        )
        result = builder.build_optimal_maze()
        assert isinstance(result, list)

    def test_asymmetric_grid(self):
        """MZB-084: Handles non-square grid."""
        builder = MazeBuilder(
            grid_width=20,
            grid_height=10,
            core_x=10,
            core_y=5,
            spawn_points=[(0, 5)],
        )
        result = builder.build_optimal_maze()
        assert isinstance(result, list)

        # Verify path still works
        blocked = {(p.x, p.y) for p in result}
        path = builder._bfs_path((0, 5), blocked)
        assert path is not None
