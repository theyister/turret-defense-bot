"""Statistics tracking for game runs and sessions."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
import json

from loguru import logger

from .models import PrestigeUpgrade


@dataclass
class RunStats:
    """Statistics for a single game run."""

    run_number: int
    start_time: datetime
    end_time: Optional[datetime] = None

    # Performance metrics
    waves_reached: int = 0
    final_score: int = 0
    max_money: int = 0
    turrets_placed: int = 0
    turrets_upgraded: int = 0

    # Prestige
    prestige_earned: int = 0

    # Timing
    duration_seconds: float = 0.0

    def complete(self, waves: int, score: int, prestige: int) -> None:
        """Mark the run as complete with final stats."""
        self.end_time = datetime.now()
        self.waves_reached = waves
        self.final_score = score
        self.prestige_earned = prestige
        if self.start_time:
            self.duration_seconds = (self.end_time - self.start_time).total_seconds()

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "run_number": self.run_number,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "waves_reached": self.waves_reached,
            "final_score": self.final_score,
            "max_money": self.max_money,
            "turrets_placed": self.turrets_placed,
            "turrets_upgraded": self.turrets_upgraded,
            "prestige_earned": self.prestige_earned,
            "duration_seconds": self.duration_seconds,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "RunStats":
        """Create from dictionary."""
        run = cls(
            run_number=data.get("run_number", 0),
            start_time=datetime.fromisoformat(data["start_time"]) if data.get("start_time") else datetime.now(),
        )
        if data.get("end_time"):
            run.end_time = datetime.fromisoformat(data["end_time"])
        run.waves_reached = data.get("waves_reached", 0)
        run.final_score = data.get("final_score", 0)
        run.max_money = data.get("max_money", 0)
        run.turrets_placed = data.get("turrets_placed", 0)
        run.turrets_upgraded = data.get("turrets_upgraded", 0)
        run.prestige_earned = data.get("prestige_earned", 0)
        run.duration_seconds = data.get("duration_seconds", 0.0)
        return run


@dataclass
class SessionStats:
    """Statistics for a bot session (multiple runs)."""

    # Run history
    runs: list[RunStats] = field(default_factory=list)

    # Prestige tracking
    total_prestige_earned: int = 0
    total_prestige_spent: int = 0
    current_prestige: int = 0

    # Upgrade tracking
    purchased_upgrades: list[str] = field(default_factory=list)

    # Session metadata
    session_start: datetime = field(default_factory=datetime.now)
    last_update: datetime = field(default_factory=datetime.now)

    # Aggregate stats
    best_wave: int = 0
    best_score: int = 0
    total_waves: int = 0
    total_score: int = 0

    def add_run(self, run: RunStats) -> None:
        """Add a completed run to the session."""
        self.runs.append(run)
        self.total_prestige_earned += run.prestige_earned
        self.current_prestige += run.prestige_earned
        self.total_waves += run.waves_reached
        self.total_score += run.final_score

        if run.waves_reached > self.best_wave:
            self.best_wave = run.waves_reached
        if run.final_score > self.best_score:
            self.best_score = run.final_score

        self.last_update = datetime.now()

    def record_upgrade_purchase(self, upgrade: PrestigeUpgrade, cost: int) -> None:
        """Record a prestige upgrade purchase."""
        self.total_prestige_spent += cost
        self.current_prestige -= cost
        if upgrade.value not in self.purchased_upgrades:
            self.purchased_upgrades.append(upgrade.value)
        self.last_update = datetime.now()

    def get_run_count(self) -> int:
        """Get total number of completed runs."""
        return len(self.runs)

    def get_average_waves(self) -> float:
        """Get average waves reached per run."""
        if not self.runs:
            return 0.0
        return sum(r.waves_reached for r in self.runs) / len(self.runs)

    def get_average_prestige(self) -> float:
        """Get average prestige earned per run."""
        if not self.runs:
            return 0.0
        return sum(r.prestige_earned for r in self.runs) / len(self.runs)

    def get_total_playtime(self) -> float:
        """Get total playtime in seconds."""
        return sum(r.duration_seconds for r in self.runs)

    def get_summary(self) -> str:
        """Get a human-readable summary of session stats."""
        playtime_mins = self.get_total_playtime() / 60
        return (
            f"Session Summary:\n"
            f"  Runs: {self.get_run_count()}\n"
            f"  Best Wave: {self.best_wave}\n"
            f"  Best Score: {self.best_score:,}\n"
            f"  Avg Waves: {self.get_average_waves():.1f}\n"
            f"  Total Prestige Earned: {self.total_prestige_earned:,}\n"
            f"  Total Prestige Spent: {self.total_prestige_spent:,}\n"
            f"  Current Prestige: {self.current_prestige:,}\n"
            f"  Playtime: {playtime_mins:.1f} minutes\n"
            f"  Upgrades Purchased: {len(self.purchased_upgrades)}"
        )

    def save(self, path: Path) -> None:
        """Save session stats to JSON file."""
        path.parent.mkdir(parents=True, exist_ok=True)

        data = {
            "runs": [r.to_dict() for r in self.runs],
            "total_prestige_earned": self.total_prestige_earned,
            "total_prestige_spent": self.total_prestige_spent,
            "current_prestige": self.current_prestige,
            "purchased_upgrades": self.purchased_upgrades,
            "session_start": self.session_start.isoformat(),
            "last_update": self.last_update.isoformat(),
            "best_wave": self.best_wave,
            "best_score": self.best_score,
            "total_waves": self.total_waves,
            "total_score": self.total_score,
        }

        with open(path, "w") as f:
            json.dump(data, f, indent=2)

        logger.debug(f"Saved session stats to {path}")

    @classmethod
    def load(cls, path: Path) -> "SessionStats":
        """Load session stats from JSON file."""
        if not path.exists():
            logger.info(f"No existing stats file at {path}, starting fresh")
            return cls()

        try:
            with open(path) as f:
                data = json.load(f)

            stats = cls()
            stats.runs = [RunStats.from_dict(r) for r in data.get("runs", [])]
            stats.total_prestige_earned = data.get("total_prestige_earned", 0)
            stats.total_prestige_spent = data.get("total_prestige_spent", 0)
            stats.current_prestige = data.get("current_prestige", 0)
            stats.purchased_upgrades = data.get("purchased_upgrades", [])
            if data.get("session_start"):
                stats.session_start = datetime.fromisoformat(data["session_start"])
            if data.get("last_update"):
                stats.last_update = datetime.fromisoformat(data["last_update"])
            stats.best_wave = data.get("best_wave", 0)
            stats.best_score = data.get("best_score", 0)
            stats.total_waves = data.get("total_waves", 0)
            stats.total_score = data.get("total_score", 0)

            logger.info(f"Loaded session stats from {path}: {stats.get_run_count()} runs")
            return stats

        except Exception as e:
            logger.warning(f"Failed to load stats from {path}: {e}")
            return cls()


# Prestige upgrade costs (need calibration from actual game)
UPGRADE_COSTS: dict[PrestigeUpgrade, int] = {
    PrestigeUpgrade.PLASMA_MORTAR: 100,
    PrestigeUpgrade.DAMAGE_1: 50,
    PrestigeUpgrade.DAMAGE_2: 100,
    PrestigeUpgrade.DAMAGE_3: 200,
    PrestigeUpgrade.SLOW_1: 50,
    PrestigeUpgrade.SLOW_2: 100,
    PrestigeUpgrade.SLOW_3: 200,
    PrestigeUpgrade.RANGE_1: 75,
    PrestigeUpgrade.RANGE_2: 150,
    PrestigeUpgrade.INCOME_1: 100,
    PrestigeUpgrade.INCOME_2: 200,
    PrestigeUpgrade.HEALTH_1: 50,
    PrestigeUpgrade.HEALTH_2: 100,
}

# Upgrade priority order: Plasma Mortars > Cryo/Slow > Damage
UPGRADE_PRIORITIES: list[PrestigeUpgrade] = [
    PrestigeUpgrade.PLASMA_MORTAR,  # TOP PRIORITY: Unlocks powerful AoE turret
    PrestigeUpgrade.SLOW_1,         # Cryo upgrades for longer slow effects
    PrestigeUpgrade.SLOW_2,
    PrestigeUpgrade.DAMAGE_1,       # Then damage upgrades
    PrestigeUpgrade.DAMAGE_2,
    PrestigeUpgrade.SLOW_3,         # Max cryo
    PrestigeUpgrade.DAMAGE_3,       # Max damage
    PrestigeUpgrade.INCOME_1,       # Economy for faster turret purchases
    PrestigeUpgrade.RANGE_1,
    PrestigeUpgrade.HEALTH_1,       # Survivability
    PrestigeUpgrade.INCOME_2,
    PrestigeUpgrade.RANGE_2,
    PrestigeUpgrade.HEALTH_2,
]


def get_next_affordable_upgrade(
    current_prestige: int,
    purchased_upgrades: list[str],
) -> Optional[PrestigeUpgrade]:
    """Get the next upgrade to purchase based on priority and affordability.

    Args:
        current_prestige: Current prestige points available
        purchased_upgrades: List of already purchased upgrade names

    Returns:
        The next upgrade to buy, or None if nothing is affordable or all are purchased.
    """
    for upgrade in UPGRADE_PRIORITIES:
        # Skip if already purchased
        if upgrade.value in purchased_upgrades:
            continue

        # Check if affordable
        cost = UPGRADE_COSTS.get(upgrade, 999999)
        if current_prestige >= cost:
            return upgrade

    return None
