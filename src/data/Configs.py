from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass(frozen=True)
class FetchConfig:
    """
    NBA API config - frozen because these shouldn't change during execution.
    
    Defaults tuned for NBA API's quirks:
    - 60s timeout: API is slow
    - 6 retries with backoff: ~63 seconds of retry time for failures
    - jitter: prevents retry storms if multiple instances hit same failure
    """
    season_type: str = "Regular Season"
    per_mode: str = "PerGame"
    timeout: int = 60
    max_retries: int = 6
    base_sleep: float = 1.2
    jitter: float = 0.6


@dataclass
class ColumnMapping:
    """What columns we want, how to rename them."""
    wanted: List[str]
    rename: Dict[str, str] = field(default_factory=dict)
    numeric: List[str] = field(default_factory=list)


@dataclass
class EndpointConfig:
    """Configuration for an NBA API endpoint."""
    endpoint_class: type
    params: Dict[str, Any]
    column_mapping: ColumnMapping
    
    def build_params(self, season: str, config: FetchConfig) -> Dict[str, Any]:
        """Build parameters for the endpoint call."""
        return {
            "season": season,
            **self.params,
            **{attr_name: getattr(config, attr_name) for attr_name in ["timeout"] if hasattr(config, attr_name)}
        }


class ColumnSchema:
    """
    Column name constants 
    
    """
    
    # Core identifiers
    ROW_ID: str = "row_id"
    PLAYER_ID: str = "player_id"
    PLAYER_NAME: str = "player_name"
    TEAM_ID: str = "team_id"
    TEAM_ABBREVIATION: str = "team_abbreviation"
    
    # Season info
    SEASON: str = "season"
    SEASON_NEXT: str = "season_next"
    
    # Player attributes
    AGE: str = "age"
    GP: str = "gp"
    GP_MISSED_EST: str = "gp_missed_est"
    AVAILABILITY_RATE: str = "availability_rate"
    
    # Per-game stats
    MIN_PG: str = "min_pg"
    PTS_PG: str = "pts_pg"
    USG_PCT: str = "usg_pct"
    
    # Team stats
    TEAM_PACE: str = "team_pace"
    
    # Additional stats
    FGA_PG: str = "fga_pg"
    FTA_PG: str = "fta_pg"
    THREE_PA_PG: str = "3pa_pg"
    TOV_PG: str = "tov_pg"
    AST_PG: str = "ast_pg"
    REB_PG: str = "reb_pg"
    STL_PG: str = "stl_pg"
    BLK_PG: str = "blk_pg"
    PLUS_MINUS: str = "plus_minus"
    
    @classmethod
    def get_ordered_columns(cls) -> List[str]:
        
        return [
            cls.ROW_ID,
            cls.SEASON,
            cls.SEASON_NEXT,
            cls.PLAYER_ID,
            cls.PLAYER_NAME,
            cls.TEAM_ID,
            cls.TEAM_ABBREVIATION,
            cls.AGE,
            cls.GP,
            cls.GP_MISSED_EST,
            cls.AVAILABILITY_RATE,
            cls.MIN_PG,
            cls.PTS_PG,
            cls.USG_PCT,
            cls.TEAM_PACE,
        ]
    
    @classmethod
    def get_numeric_columns(cls) -> List[str]:
        """Columns that should be coerced to numeric."""
        return [
            cls.AGE, cls.GP, cls.GP_MISSED_EST, cls.AVAILABILITY_RATE,
            cls.MIN_PG, cls.PTS_PG, cls.USG_PCT, cls.TEAM_PACE,
            cls.FGA_PG, cls.FTA_PG, cls.THREE_PA_PG, cls.TOV_PG,
            cls.AST_PG, cls.REB_PG, cls.STL_PG, cls.BLK_PG, cls.PLUS_MINUS,
        ]