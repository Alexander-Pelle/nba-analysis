from data.Configs import FetchConfig, ColumnMapping
from data.utils import sleep_backoff, coerce_numeric, safe_select, snake_columns
import pandas as pd
from typing import Optional
from data.TerminalUi import TerminalUI
from nba_api.stats.endpoints import (
    leaguedashplayerbiostats,
    leaguedashplayerstats,
    leaguedashteamstats,
)


class DataFetcher:
    """Groups all NBA API fetch methods."""
    
    def __init__(self, config: FetchConfig, ui: TerminalUI):
        self.config = config
        self.ui = ui
    
    def fetch_endpoint_df(self, endpoint, **kwargs) -> pd.DataFrame:
        """
        Fetch with retries
        Multi-hour runs shouldn't fail because of one bad request.
        """
        last_error: Optional[Exception] = None
        for attempt in range(self.config.max_retries):
            try:
                response = endpoint(timeout=self.config.timeout, **kwargs)
                frames = response.get_data_frames()
                if not frames or frames[0] is None or frames[0].empty:
                    raise RuntimeError("Empty response from endpoint")
                
                return frames[0]
            
            except Exception as error:
                last_error = error
                self.ui.retry(attempt + 1, self.config.max_retries, str(error))
                sleep_backoff(attempt, self.config.max_retries, self.config.base_sleep, self.config.jitter)
        
        raise RuntimeError(f"Failed to fetch endpoint after {self.config.max_retries} retries.") from last_error
    
    def __process_dataframe(
        self, 
        df: pd.DataFrame, 
        column_mapping: ColumnMapping
    ) -> pd.DataFrame:
        """Apply same transformations to all endpoints: snake_case, select, rename, coerce."""
        df = snake_columns(df)
        output = safe_select(df, column_mapping.wanted)
        
        if column_mapping.rename:
            output = output.rename(
                columns={old_name: new_name for old_name, new_name in column_mapping.rename.items() if old_name in output.columns}
            )
        
        if column_mapping.numeric:
            output = coerce_numeric(output, column_mapping.numeric)
        
        return output
    
    def fetch_player_base(self, season: str) -> pd.DataFrame:
        """Fetch base player statistics."""
        self.ui.status("Fetching player base stats...", indent=1)
        
        column_mapping = ColumnMapping(
            wanted=[
                "player_id", "player_name", "team_id", "team_abbreviation",
                "gp", "min", "pts", "fga", "fta", "fg3a", "tov", "ast", 
                "reb", "stl", "blk", "plus_minus",
            ],
            rename={
                "min": "min_pg", "pts": "pts_pg", "fga": "fga_pg",
                "fta": "fta_pg", "fg3a": "3pa_pg", "tov": "tov_pg",
                "ast": "ast_pg", "reb": "reb_pg", "stl": "stl_pg",
                "blk": "blk_pg",
            },
            numeric=[
                "gp", "min_pg", "pts_pg", "fga_pg", "fta_pg", "3pa_pg",
                "tov_pg", "ast_pg", "reb_pg", "stl_pg", "blk_pg", "plus_minus"
            ]
        )
        
        df = self.fetch_endpoint_df(
            leaguedashplayerstats.LeagueDashPlayerStats,
            season=season,
            season_type_all_star=self.config.season_type,
            per_mode_detailed=self.config.per_mode,
            measure_type_detailed_defense="Base",
        )
        
        output = self.__process_dataframe(df, column_mapping)
        self.ui.success(f"Got {len(output)} player records", indent=2)
        return output
    
    def fetch_player_usage(self, season: str) -> pd.DataFrame:
        """
        Fetch usage % - API moved this between "Usage" and "Advanced" measure types over the years.
        Try both to handle all seasons consistently.
        """
        self.ui.status("Fetching player usage stats...", indent=1)
        
        column_mapping = ColumnMapping(
            wanted=["player_id", "team_id", "usg_pct"],
            numeric=["usg_pct"]
        )
        
        def _fetch_with_measure(measure_type: str) -> pd.DataFrame:
            df = self.fetch_endpoint_df(
                leaguedashplayerstats.LeagueDashPlayerStats,
                season=season,
                season_type_all_star=self.config.season_type,
                per_mode_detailed=self.config.per_mode,
                measure_type_detailed_defense=measure_type,
            )
            return snake_columns(df)
        
        df = _fetch_with_measure("Usage")
        if "usg_pct" not in df.columns:
            self.ui.warning("'usg_pct' not in Usage, trying Advanced...", indent=2)
            df = _fetch_with_measure("Advanced")
        
        output = self.__process_dataframe(df, column_mapping)
        self.ui.success(f"Got usage data for {len(output)} players", indent=2)
        return output
    
    def fetch_player_bio(self, season: str) -> pd.DataFrame:
        """Fetch player biographical data."""
        self.ui.status("Fetching player bio data (age)...", indent=1)
        
        column_mapping = ColumnMapping(
            wanted=["player_id", "age"],
            numeric=["age"]
        )
        
        df = self.fetch_endpoint_df(
            leaguedashplayerbiostats.LeagueDashPlayerBioStats,
            season=season,
            season_type_all_star=self.config.season_type,
        )
        
        output = self.__process_dataframe(df, column_mapping)
        self.ui.success(f"Got bio data for {len(output)} players", indent=2)
        return output
    
    def fetch_team_pace(self, season: str) -> pd.DataFrame:
        """Fetch team pace statistics."""
        self.ui.status("Fetching team pace data...", indent=1)
        
        column_mapping = ColumnMapping(
            wanted=["team_id", "pace"],
            rename={"pace": "team_pace"},
            numeric=["team_pace"]
        )
        
        df = self.fetch_endpoint_df(
            leaguedashteamstats.LeagueDashTeamStats,
            season=season,
            season_type_all_star=self.config.season_type,
            per_mode_detailed=self.config.per_mode,
            measure_type_detailed_defense="Advanced",
        )
        
        output = self.__process_dataframe(df, column_mapping)
        self.ui.success(f"Got pace data for {len(output)} teams", indent=2)
        return output
