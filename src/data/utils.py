import random
import time
from typing import Iterable, List
import pandas as pd
from pathlib import Path
from data.Configs import FetchConfig
from data.TerminalUi import TerminalUI


def sleep_backoff(attempt: int, max_attempts: int, base_sleep: float, jitter: float) -> None:
    """
    Exponential backoff with jitter.
    Jitter prevents multiple instances from retrying in sync and overwhelming the API.
    """
    sleep_time = base_sleep * (2 ** attempt) + random.uniform(0, jitter)
    time.sleep(min(sleep_time, 30.0))  # Cap at 30s to avoid waiting forever



def coerce_numeric(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    """Force to numeric, converting junk to NaN. API sometimes returns "-" or "N/A" for numbers."""
    df = df.copy()
    for col in columns:
        if col in df.columns:
            try:
                df[col] = pd.to_numeric(df[col], errors="coerce")
            except Exception as error:
                raise ValueError(f"Failed to coerce column {col!r} to numeric: {error!r}") from error
    return df

def safe_select(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    """
    Select columns that exist, error if NONE exist.
    Partial matches are fine (API inconsistencies), but total failure means something's wrong.
    """
    existing_columns: List[str] = [column for column in columns if column in df.columns]
    if not existing_columns:    
        raise KeyError(f"None of requested columns found. Requested={columns}, got={list(df.columns)[:30]}...")

    return df[existing_columns].copy()

def ensure_dir_exists(path: Path) -> None:
    """Create directory if it doesn't exist."""
    path.mkdir(parents=True, exist_ok=True)

def to_snake_case(string: str) -> str:
    """Convert string to snake_case."""
    string = string.strip()
    string = string.replace(" ", "_").replace("-", "_")
    return string.lower()

def snake_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Convert column names to snake_case - NBA API returns messy formatting."""
    df = df.copy()
    df.columns = [to_snake_case(column) for column in df.columns]
    return df

def next_season_key(season: str) -> str:
    """
    "2018-19" → "2019-20"
    Needed for joining season Y stats with season Y+1 labels.
    """
    try:
        start, end = season.split("-")
        start_int = int(start)
        end_int = int(end)

        # Handle both "2018-19" and "2018-2019" formats
        if len(end) == 2:
            return f"{start_int + 1}-{(end_int + 1) % 100:02d}"
        
        return f"{start_int + 1}-{end_int + 1}"

    except Exception as error:
        raise ValueError(f"Invalid season format: {season!r} (expected 'YYYY-YY')") from error

def attach_next_season_label(df_all: pd.DataFrame, ui: TerminalUI) -> pd.DataFrame:
    """
    Self-join to get next-season PPG labels.
    Goal: season Y stats → season Y+1 PPG prediction.
    Drop players without labels (retired, injured, went overseas).
    """
    ui.section("[label] Attaching next-season labels...")
    ui.status("Creating label lookup table...")
    labels = df_all[[
        "player_id", "season", "pts_pg"
    ]].copy()
    
    labels = labels.rename(columns={"season": "season_label", "pts_pg": "label_next_pts_pg"})

    ui.status("Joining labels (season Y → season Y+1)...")
    rows_before = len(df_all)
    
    # Join each player's season Y with their season Y+1 pts_pg
    df = df_all.merge(
        labels,
        how="left",
        left_on=["player_id", "season_next"],
        right_on=["player_id", "season_label"],
    )

    df.drop(columns=["season_label"], inplace=True)
    
    # No label = no target variable = can't train on it
    rows_with_label = df["label_next_pts_pg"].notna().sum()
    ui.status(f"Rows with next-season label: {rows_with_label:,} / {rows_before:,}")
    
    df = df.loc[~df["label_next_pts_pg"].isna()].copy()
    df["label_next_pts_pg"] = pd.to_numeric(df["label_next_pts_pg"], errors="coerce")
    df = df.loc[~df["label_next_pts_pg"].isna()].copy()
    
    ui.success(f"Final labeled dataset: {len(df):,} rows")
    return df