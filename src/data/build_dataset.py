from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

# Add parent directory to path for imports when running directly
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
import pandas as pd

from data.TerminalUi import TerminalUI
from data.utils import sleep_backoff, coerce_numeric, safe_select, ensure_dir_exists, to_snake_case, snake_columns, next_season_key, attach_next_season_label
from data.Configs import FetchConfig, ColumnMapping, ColumnSchema, EndpointConfig
from data.DataFetcher import DataFetcher

from nba_api.stats.endpoints import (
    leaguedashplayerbiostats,
    leaguedashplayerstats,
    leaguedashteamstats,
)


# Global UI instance - rather than passing it everywhere, might change this later
terminal_ui = TerminalUI()

# -- Building Season table --

def build_one_season_table(
    season: str, 
    config: FetchConfig,
    gp_min: int,
    min_pg_min: float,
    season_games: int = 82
) -> pd.DataFrame:
    """
    Fetch and merge all data for one season.
    Can't get everything from one endpoint, so we fetch separately and join.
    """
    fetcher = DataFetcher(config, terminal_ui)
    
    base = fetcher.fetch_player_base(season)
    usage = fetcher.fetch_player_usage(season)
    bio = fetcher.fetch_player_bio(season)
    pace = fetcher.fetch_team_pace(season)

    terminal_ui.status("Merging datasets...", indent=1)
    
    # Left join on player_id + team_id handles trades (players on multiple teams per season)
    df = base.merge(
        usage, 
        on=["player_id", "team_id"], 
        how="left"  # Keep all players even if usage/bio/pace missing
    )
    df  = df.merge(
        bio, 
        on="player_id",  # Bio is player-level not team-level
        how="left"
    )
    df = df.merge(
        pace,
        on="team_id",
        how="left"
    )
    terminal_ui.success(f"Merged to {len(df)} rows", indent=2)

    terminal_ui.status("Adding derived fields...", indent=1)
    df["season"] = season
    df["season_next"] = next_season_key(season)

    # Injury proxy - games missed matters for predicting next season
    df["gp_missed_est"] = season_games - df["gp"]
    df["availibility_rate"] = df["gp"] / float(season_games)

    # Composite key: handles same player on multiple teams
    df["row_id"] = (df["player_id"].astype(str) + "_" + 
                    df["season"].astype(str) + "_" + 
                    df["team_id"].astype(str))
    
    terminal_ui.status("Applying filters...", indent=1)
    rows_before_filter = len(df)
    df = df.loc[(df["gp"] >= gp_min) & (df["min_pg"] >= min_pg_min)].copy()
    terminal_ui.success(f"Filtered out {rows_before_filter - len(df):,} rows (GP < {gp_min} or Min/G < {min_pg_min})", indent=2)
    
    terminal_ui.status("Organizing columns...", indent=1)
    ordered_columns = ColumnSchema.get_ordered_columns()
    existing_ordered_columns = [col for col in ordered_columns if col in df.columns]
    df = df[existing_ordered_columns].copy()

    terminal_ui.status("Converting numeric columns...", indent=1)
    numeric_cols = ColumnSchema.get_numeric_columns()
    df = coerce_numeric(df, numeric_cols)
    terminal_ui.success(f"Season table complete: {len(df)} rows, {len(df.columns)} columns", indent=1)
    return df


# -- main --
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build season-Y -> season-(Y+1) NBA next-season PPG dataset."

    )
    parser.add_argument(
        "--seasons",
        nargs="+",
        required=True,
        help='List of seasons like "2018-19 2019-20 ...".',
    )
    parser.add_argument("--out-dir", default="data/processed", help="Output directory for processed data.")
    parser.add_argument("--save-by-season", action="store_true", help="Save per-season intermediate parquet files.")
    parser.add_argument("--gp-min", type=int, default=10, help="Minimum games played in season Y to keep row.")
    parser.add_argument("--min-pg-min", type=float, default=8.0, help="Minimum minutes per game in season Y to keep row.")
    parser.add_argument("--season-games", type=int, default=82, help="Season length for gp_missed_est/availability_rate.")
    parser.add_argument("--sleep-base", type=float, default=1.2, help="Base sleep for retry backoff.")
    parser.add_argument("--sleep-jitter", type=float, default=0.6, help="Jitter added to retry sleeps.")
    parser.add_argument("--max-retries", type=int, default=6, help="Max retries per endpoint call.")
    parser.add_argument("--timeout", type=int, default=60, help="Timeout (seconds) for nba_api requests.")

    return parser.parse_args()


def main() -> None:
    args = parse_args()
    
    terminal_ui.header("NBA Dataset Builder")
    terminal_ui.info(f"Seasons: {', '.join(args.seasons)}")
    terminal_ui.info(f"Output directory: {args.out_dir}")
    terminal_ui.info(f"Filters: GP >= {args.gp_min}, Min/G >= {args.min_pg_min}")
    
    output_dir = Path(args.out_dir)
    by_season_dir = output_dir / "by_season"
    ensure_dir_exists(output_dir)

    if args.save_by_season:
        ensure_dir_exists(by_season_dir)
    
    config = FetchConfig(
        season_type="Regular Season",
        per_mode="PerGame",
        timeout=args.timeout,
        max_retries=args.max_retries,
        base_sleep=args.sleep_base,
        jitter=args.sleep_jitter,
    )

    season_tables: List[pd.DataFrame] = []
    for season_index, season in enumerate(args.seasons, 1):
        terminal_ui.subheader(f"[build] Season {season_index}/{len(args.seasons)}: {season}")
        df_season  = build_one_season_table(
            season, config, 
            args.gp_min, 
            args.min_pg_min, 
            args.season_games
        )
        terminal_ui.success(f"Season {season} complete: {len(df_season):,} rows kept", indent=1)

        if args.save_by_season:
            season_file = by_season_dir / f"{season}.parquet"
            df_season.to_parquet(season_file, index=False)
            terminal_ui.success(f"Saved to: {season_file}", indent=1)
        
        season_tables.append(df_season)

        # Pause between seasons - even successful requests can trigger rate limits
        if season_index < len(args.seasons):
            terminal_ui.status(f"Sleeping 0.8s to avoid rate limits...", indent=1)
            time.sleep(0.8)
    
    terminal_ui.section("[combine] Combining all seasons...")
    df_all = pd.concat(season_tables, ignore_index=True)
    terminal_ui.status(f"Combined: {len(df_all):,} rows")

    # Dedupe using player + season + team (composite key handles trades)
    key_cols = [
        column for column in ["player_id", "season", "team_id"] 
        if column in df_all.columns
    ]
    if key_cols:
        rows_before = len(df_all)
        df_all = df_all.drop_duplicates(subset=key_cols)
        terminal_ui.status(f"Removed {rows_before - len(df_all):,} duplicates")

    df_final = attach_next_season_label(df_all, terminal_ui)

    terminal_ui.section("[save] Saving final dataset...")

    final_path = output_dir / "model_table.parquet"    
    df_final.to_parquet(final_path, index=False)
    
    terminal_ui.success(f"Wrote: {final_path}")
    terminal_ui.detail("Rows", f"{len(df_final):,}", indent=1)
    terminal_ui.detail("Columns", len(df_final.columns), indent=1)
    terminal_ui.detail("Size", f"{final_path.stat().st_size / 1024 / 1024:.2f} MB", indent=1)

    # Schema file helps with validation and documentation
    schema = {
        "row_count": int(len(df_final)),
        "columns": [{"name": column, "dtype": str(df_final[column].dtype)} for column in df_final.columns],
    }

    schema_path = output_dir / "model_table_schema.json"
    schema_path.write_text(json.dumps(schema, indent=2))
    
    terminal_ui.success(f"Wrote schema: {schema_path}")
    terminal_ui.completion("BUILD COMPLETE!")

if __name__ == "__main__":
    main()