import requests
import time
import json
import csv
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Any
import logging
import os
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import signal
import sys
import sqlite3
from contextlib import contextmanager
import hashlib
from pathlib import Path

# Configure logging with admin folder
log_dir = Path("virtual_data/odds/admin")
log_dir.mkdir(parents=True, exist_ok=True)
log_file = log_dir / 'scraper.log'

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class MatchData:
    """Simple data container for match information"""
    def __init__(self, match_id: str, round_id: str, home_team: str, away_team: str,
                 start_time: str, end_time: str, competition_id: str, 
                 odds: Dict, timestamp_captured: str):
        self.match_id = match_id
        self.round_id = round_id
        self.home_team = home_team
        self.away_team = away_team
        self.start_time = start_time
        self.end_time = end_time
        self.competition_id = competition_id
        self.odds = odds
        self.timestamp_captured = timestamp_captured


class DataExporter:
    """Handles all data export functionality with simplified directory structure"""
    
    def __init__(self, base_dir: str = "virtual_data"):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(exist_ok=True)
        
        # Create subdirectories for different export formats
        self.odds_dir = self.base_dir / "odds"
        self.json_dir = self.odds_dir / "json_exports"
        self.csv_dir = self.odds_dir / "csv_exports"
        self.admin_dir = self.odds_dir / "admin"
        self.summaries_dir = self.base_dir / "summaries"
        self.odds_summaries_dir = self.summaries_dir / "odds"
        self.db_path = self.base_dir / "odds_data.db"
        
        # Create all directories
        self.odds_dir.mkdir(exist_ok=True)
        self.json_dir.mkdir(exist_ok=True)
        self.csv_dir.mkdir(exist_ok=True)
        self.admin_dir.mkdir(exist_ok=True)
        self.summaries_dir.mkdir(exist_ok=True)
        self.odds_summaries_dir.mkdir(exist_ok=True)
        
        # Track current session (no session directory created)
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.session_start_time = datetime.now()
        
        # For tracking current timestamp being processed
        self.current_timestamp = None
        self.current_round_id = None
        self.timestamp_matches = []
        
        # Batch tracking for database
        self.batch_size = 100
        self.match_batch = []
        self.odds_batch = []
        
        # Initialize database
        self._init_database()
        
        logger.info(f"Data exporter initialized. Session ID: {self.session_id}")
        logger.info(f"  Odds directory: {self.odds_dir}")
        logger.info(f"  JSON exports: {self.json_dir}")
        logger.info(f"  CSV exports: {self.csv_dir}")
        logger.info(f"  Admin: {self.admin_dir}")
        logger.info(f"  Summaries: {self.odds_summaries_dir}")
        logger.info(f"  Database: {self.db_path}")
    
    def _init_database(self):
        """Initialize SQLite database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode = WAL")
            
            # Matches table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id TEXT NOT NULL,
                    round_id TEXT NOT NULL,
                    home_team TEXT NOT NULL,
                    away_team TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT,
                    competition_id TEXT,
                    first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
                    last_updated TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(match_id, start_time)
                )
            """)
            
            # Odds table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS odds (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id TEXT NOT NULL,
                    market_name TEXT NOT NULL,
                    odds_data TEXT NOT NULL,
                    timestamp_captured TEXT NOT NULL,
                    data_hash TEXT UNIQUE NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Sessions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT,
                    timestamps_processed INTEGER DEFAULT 0,
                    matches_processed INTEGER DEFAULT 0,
                    odds_inserted INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'running'
                )
            """)
            
            conn.commit()
            
            # Record session start
            cursor.execute("""
                INSERT INTO sessions (session_id, start_time)
                VALUES (?, ?)
            """, (self.session_id, datetime.now().isoformat()))
            self.db_session_id = cursor.lastrowid
            conn.commit()
    
    def start_timestamp(self, timestamp_info: Dict):
        """
        Start processing a new timestamp
        Args:
            timestamp_info: Dictionary with timestamp information (start_time, round_id)
        """
        self.current_timestamp = timestamp_info.get("start_time")
        self.current_round_id = timestamp_info.get("round_id")
        self.timestamp_matches = []
        logger.info(f"Started processing timestamp: {self.current_timestamp}")
    
    def finish_timestamp(self):
        """Finish processing current timestamp and save summary"""
        if self.current_timestamp and self.timestamp_matches:
            # Save timestamp summary to text file
            safe_timestamp = self.current_timestamp.replace(':', '-').replace(' ', '_')
            summary_file = self.odds_summaries_dir / f"timestamp_{safe_timestamp}.txt"
            
            with open(summary_file, 'w', encoding='utf-8') as f:
                f.write("=" * 60 + "\n")
                f.write(f"TIMESTAMP SUMMARY\n")
                f.write("=" * 60 + "\n")
                f.write(f"Timestamp: {self.current_timestamp}\n")
                f.write(f"Round ID: {self.current_round_id}\n")
                f.write(f"Capture Time: {datetime.now().isoformat()}\n")
                f.write(f"Matches Processed: {len(self.timestamp_matches)}\n")
                f.write("-" * 60 + "\n\n")
                
                for i, match in enumerate(self.timestamp_matches, 1):
                    f.write(f"Match {i}: {match['home_team']} vs {match['away_team']}\n")
                    f.write(f"  Match ID: {match['match_id']}\n")
                    f.write(f"  Start Time: {match['start_time']}\n")
                    f.write(f"  Markets: {len(match['markets'])}\n")
                    f.write(f"  Markets List: {', '.join(match['markets'])}\n")
                    f.write(f"  JSON File: {match['json_file']}\n\n")
            
            logger.info(f"Timestamp summary saved: {summary_file}")
        
        self.current_timestamp = None
        self.current_round_id = None
        self.timestamp_matches = []
    
    def _extract_market_odds(self, market_data: Dict) -> Dict:
        """
        Extract odds from the market structure
        Returns a dictionary with outcome names as keys and odds as values
        """
        clean_odds = {}
        
        try:
            if not isinstance(market_data, dict):
                return {"error": "Invalid market data"}
            
            # Check if this is a market object with outcomes
            if "outcomes" in market_data and isinstance(market_data["outcomes"], list):
                market_name = market_data.get("sub_type_id", market_data.get("odd_type", "unknown"))
                clean_odds["market_type"] = market_name
                
                # Extract each outcome
                for outcome in market_data["outcomes"]:
                    if isinstance(outcome, dict):
                        # Get the outcome identifier
                        outcome_id = outcome.get("outcome_id", "")
                        outcome_key = outcome.get("outcome_key", "")
                        outcome_name = outcome.get("outcome_name", "")
                        odd_value = outcome.get("odd_value", "")
                        
                        # Use the most descriptive identifier available
                        if outcome_name:
                            label = outcome_name.lower().replace(" ", "_")
                        elif outcome_key:
                            label = outcome_key.lower()
                        elif outcome_id:
                            label = outcome_id.lower()
                        else:
                            label = f"outcome_{len(clean_odds)}"
                        
                        clean_odds[label] = odd_value
            
            # Check for match-level data containing multiple markets
            elif "markets" in market_data and isinstance(market_data["markets"], list):
                for market in market_data["markets"]:
                    if isinstance(market, dict):
                        market_name = market.get("sub_type_id", market.get("odd_type", "unknown"))
                        if "outcomes" in market:
                            for outcome in market["outcomes"]:
                                if isinstance(outcome, dict):
                                    outcome_name = outcome.get("outcome_name", "").lower().replace(" ", "_")
                                    if not outcome_name:
                                        outcome_name = outcome.get("outcome_key", "").lower()
                                    odd_value = outcome.get("odd_value", "")
                                    if outcome_name and odd_value:
                                        clean_odds[f"{market_name}_{outcome_name}"] = odd_value
            
        except Exception as e:
            logger.error(f"Error extracting odds: {e}")
            clean_odds["error"] = str(e)
        
        return clean_odds
    
    def save_match_data(self, match_data: MatchData):
        """Save match data to all configured outputs"""
        
        # 1. Save to JSON (organized by date in json_exports)
        match_date = match_data.start_time[:10]  # YYYY-MM-DD
        date_dir = self.json_dir / match_date
        date_dir.mkdir(exist_ok=True)
        
        # Process all markets for this match
        all_markets_data = {}
        for market_name, market_data in match_data.odds.items():
            if isinstance(market_data, dict):
                all_markets_data[market_name] = self._extract_market_odds(market_data)
        
        # Create JSON filename
        safe_start_time = match_data.start_time.replace(':', '-').replace(' ', '_')
        json_filename = f"match_{match_data.match_id}_{safe_start_time}.json"
        json_filepath = date_dir / json_filename
        
        with open(json_filepath, 'w', encoding='utf-8') as f:
            json.dump({
                'match_info': {
                    'match_id': match_data.match_id,
                    'round_id': match_data.round_id,
                    'home_team': match_data.home_team,
                    'away_team': match_data.away_team,
                    'start_time': match_data.start_time,
                    'end_time': match_data.end_time,
                    'competition_id': match_data.competition_id,
                    'timestamp_captured': match_data.timestamp_captured
                },
                'markets': all_markets_data
            }, f, indent=2, ensure_ascii=False)
        
        # Track this match for timestamp summary
        if self.current_timestamp:
            self.timestamp_matches.append({
                'match_id': match_data.match_id,
                'home_team': match_data.home_team,
                'away_team': match_data.away_team,
                'start_time': match_data.start_time,
                'markets': list(match_data.odds.keys()),
                'json_file': str(json_filepath)
            })
        
        # 2. Save to CSV (append to match summary in csv_exports)
        self._append_to_match_csv(match_data)
        
        # 3. Save market-specific CSVs with clean data
        for market_name, market_data in match_data.odds.items():
            self._append_to_market_csv(match_data, market_name, market_data)
        
        # 4. Add to database batch
        self._add_to_database_batch(match_data)
    
    def _append_to_match_csv(self, match_data: MatchData):
        """Append match summary to CSV"""
        csv_file = self.csv_dir / "all_matches.csv"
        file_exists = csv_file.exists()
        
        with open(csv_file, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow([
                    'timestamp_captured', 'match_id', 'round_id', 
                    'home_team', 'away_team', 'start_time', 'end_time', 
                    'competition_id', 'markets_count', 'markets_list'
                ])
            
            writer.writerow([
                match_data.timestamp_captured,
                match_data.match_id,
                match_data.round_id,
                match_data.home_team,
                match_data.away_team,
                match_data.start_time,
                match_data.end_time,
                match_data.competition_id,
                len(match_data.odds),
                '|'.join(match_data.odds.keys())
            ])
    
    def _append_to_market_csv(self, match_data: MatchData, market_name: str, market_data: Any):
        """
        Append market-specific data to CSV with clean, readable format
        Each market gets its own CSV with columns for each outcome
        """
        # Sanitize market name for filename
        safe_market = market_name.replace('/', '_').replace('\\', '_').replace('|', '_')
        csv_file = self.csv_dir / f"market_{safe_market}.csv"
        file_exists = csv_file.exists()
        
        # Extract clean odds data based on the actual structure
        clean_odds = {}
        
        if isinstance(market_data, dict):
            # Check if this is the match-level data containing multiple markets
            if "markets" in market_data and isinstance(market_data["markets"], list):
                # Find the specific market we're interested in
                for m in market_data["markets"]:
                    if m.get("sub_type_id") == market_name or m.get("odd_type") == market_name:
                        if "outcomes" in m:
                            for outcome in m["outcomes"]:
                                if isinstance(outcome, dict):
                                    outcome_name = outcome.get("outcome_name", "").lower().replace(" ", "_")
                                    if not outcome_name:
                                        outcome_name = outcome.get("outcome_key", "").lower()
                                    odd_value = outcome.get("odd_value", "")
                                    if outcome_name:
                                        clean_odds[outcome_name] = odd_value
                        break
            
            # Check if this is directly a market object
            elif "outcomes" in market_data:
                for outcome in market_data["outcomes"]:
                    if isinstance(outcome, dict):
                        outcome_name = outcome.get("outcome_name", "").lower().replace(" ", "_")
                        if not outcome_name:
                            outcome_name = outcome.get("outcome_key", "").lower()
                        odd_value = outcome.get("odd_value", "")
                        if outcome_name:
                            clean_odds[outcome_name] = odd_value
        
        # Define base columns
        base_columns = ['timestamp_captured', 'match_id', 'start_time', 'home_team', 'away_team']
        
        # Add outcome columns
        outcome_columns = sorted(clean_odds.keys())
        all_columns = base_columns + outcome_columns
        
        # Prepare the row data
        row_data = {
            'timestamp_captured': match_data.timestamp_captured,
            'match_id': match_data.match_id,
            'start_time': match_data.start_time,
            'home_team': match_data.home_team,
            'away_team': match_data.away_team,
            **clean_odds  # Add all odds values
        }
        
        # Write to CSV
        with open(csv_file, 'a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=all_columns)
            if not file_exists:
                writer.writeheader()
            
            # Create row with values in correct column order
            row = {}
            for col in all_columns:
                row[col] = row_data.get(col, '')
            
            writer.writerow(row)
    
    def _add_to_database_batch(self, match_data: MatchData):
        """Add match data to database batch"""
        self.match_batch.append(match_data)
        
        for market_name, market_data in match_data.odds.items():
            # Clean the data for database storage
            clean_odds = self._extract_market_odds(market_data)
            
            self.odds_batch.append({
                'match_id': match_data.match_id,
                'market_name': market_name,
                'odds_data': json.dumps(clean_odds, ensure_ascii=False),
                'timestamp_captured': match_data.timestamp_captured,
                'data_hash': hashlib.md5(
                    f"{match_data.match_id}_{market_name}_{match_data.timestamp_captured}".encode()
                ).hexdigest()
            })
        
        if len(self.match_batch) >= self.batch_size:
            self.flush_database_batch()
    
    def flush_database_batch(self):
        """Write batched data to database"""
        if not self.match_batch and not self.odds_batch:
            return
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            try:
                cursor.execute("BEGIN TRANSACTION")
                
                # Insert matches
                for match in self.match_batch:
                    cursor.execute("""
                        INSERT INTO matches (match_id, round_id, home_team, away_team, 
                                           start_time, end_time, competition_id, last_updated)
                        VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                        ON CONFLICT(match_id, start_time) DO UPDATE SET
                            round_id = excluded.round_id,
                            home_team = excluded.home_team,
                            away_team = excluded.away_team,
                            end_time = excluded.end_time,
                            competition_id = excluded.competition_id,
                            last_updated = CURRENT_TIMESTAMP
                    """, (
                        match.match_id, match.round_id, match.home_team, match.away_team,
                        match.start_time, match.end_time, match.competition_id
                    ))
                
                # Insert odds
                for odds in self.odds_batch:
                    try:
                        cursor.execute("""
                            INSERT INTO odds (match_id, market_name, odds_data, 
                                            timestamp_captured, data_hash)
                            VALUES (?, ?, ?, ?, ?)
                        """, (
                            odds['match_id'], odds['market_name'], odds['odds_data'],
                            odds['timestamp_captured'], odds['data_hash']
                        ))
                    except sqlite3.IntegrityError:
                        continue
                
                conn.commit()
                
            except Exception as e:
                conn.rollback()
                logger.error(f"Database error: {e}")
            finally:
                self.match_batch.clear()
                self.odds_batch.clear()
    
    def update_session_stats(self, timestamps: int, matches: int, odds: int):
        """Update session statistics"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE sessions
                SET timestamps_processed = timestamps_processed + ?,
                    matches_processed = matches_processed + ?,
                    odds_inserted = odds_inserted + ?
                WHERE id = ?
            """, (timestamps, matches, odds, self.db_session_id))
            conn.commit()
    
    def finalize_session(self):
        """Mark session as completed and save session summary"""
        self.flush_database_batch()
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE sessions
                SET end_time = ?, status = 'completed'
                WHERE id = ?
            """, (datetime.now().isoformat(), self.db_session_id))
            conn.commit()
        
        # Save session summary to text file in summaries/odds/
        summary_file = self.odds_summaries_dir / f"session_{self.session_id}.txt"
        
        # Get database stats
        db_stats = self.get_database_stats()
        
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write("SESSION SUMMARY\n")
            f.write("=" * 60 + "\n")
            f.write(f"Session ID: {self.session_id}\n")
            f.write(f"Start Time: {self.session_start_time.isoformat()}\n")
            f.write(f"End Time: {datetime.now().isoformat()}\n")
            f.write(f"Duration: {datetime.now() - self.session_start_time}\n")
            f.write("-" * 60 + "\n")
            f.write("DIRECTORY STRUCTURE\n")
            f.write("-" * 60 + "\n")
            f.write(f"Base Directory: virtual_data/\n")
            f.write(f"  ├── odds/\n")
            f.write(f"  │   ├── json_exports/  → JSON files by date\n")
            f.write(f"  │   ├── csv_exports/   → CSV files by market\n")
            f.write(f"  │   └── admin/         → Log files\n")
            f.write(f"  ├── summaries/\n")
            f.write(f"  │   └── odds/          → Timestamp & session summaries\n")
            f.write(f"  └── odds_data.db        → SQLite database\n")
            f.write("-" * 60 + "\n")
            f.write("DATABASE STATISTICS\n")
            f.write("-" * 60 + "\n")
            f.write(f"Total Matches: {db_stats['total_matches']}\n")
            f.write(f"Total Odds Records: {db_stats['total_odds']}\n")
            f.write(f"Unique Markets: {db_stats['unique_markets']}\n")
            f.write(f"Date Range: {db_stats['date_range']}\n")
            f.write(f"Database Size: {db_stats['database_size_mb']} MB\n")
            f.write("=" * 60 + "\n")
        
        logger.info(f"Session summary saved: {summary_file}")
    
    def get_database_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            stats = {}
            
            # Total matches
            cursor.execute("SELECT COUNT(*) FROM matches")
            stats['total_matches'] = cursor.fetchone()[0]
            
            # Total odds records
            cursor.execute("SELECT COUNT(*) FROM odds")
            stats['total_odds'] = cursor.fetchone()[0]
            
            # Unique markets
            cursor.execute("SELECT COUNT(DISTINCT market_name) FROM odds")
            stats['unique_markets'] = cursor.fetchone()[0]
            
            # Date range
            cursor.execute("""
                SELECT MIN(start_time), MAX(start_time) 
                FROM matches
            """)
            min_date, max_date = cursor.fetchone()
            stats['date_range'] = f"{min_date} to {max_date}" if min_date and max_date else "No data"
            
            # Database size
            db_size = os.path.getsize(self.db_path) if os.path.exists(self.db_path) else 0
            stats['database_size_mb'] = round(db_size / (1024 * 1024), 2)
            
            return stats
    
    def get_statistics(self):
        """Get export statistics"""
        stats = {
            'session_id': self.session_id,
            'json_files': len(list(self.json_dir.rglob('*.json'))),
            'csv_files': len(list(self.csv_dir.glob('*.csv'))),
            'summary_files': len(list(self.odds_summaries_dir.glob('*.txt'))),
            'log_file': str(self.admin_dir / 'scraper.log'),
            'database_size_mb': 0
        }
        
        if self.db_path.exists():
            stats['database_size_mb'] = round(self.db_path.stat().st_size / (1024 * 1024), 2)
        
        return stats


class SimpleScraper:
    """Simplified scraper that just works"""
    
    def __init__(self):
        # API configuration
        self.base_url = "https://odibets.com/pxy/virtuals"
        self.headers = {
            "accept": "application/json, text/plain, */*",
            "accept-encoding": "gzip, deflate, br, zstd",
            "accept-language": "en-US,en;q=0.9",
            "authorization": "Bearer",
            "content-type": "application/json",
            "referer": "https://odibets.com/odileague",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "x-odi-key": "aWRM2EDN0IzN3EjK1QTMqUWbvJHaDpyc39GZul2VqYTZ1NWZxlDdtNWOz1GZsF2NpJzbwQXN0zc="
        }
        
        # Markets to scrape
        self.markets = [
            "1X2", "GG", "DC", "TG15", "TG25", "TG35", "1X2OU15", "1X2OU25",
            "1X2OU35", "1X2OU45", "1X2OU55", "CS", "HS", "DCH", "H1X2", "1X2G",
            "DR", "FTS", "HGG", "HX1", "HX2", "MG", "T1G", "T1OU15", "T2G",
            "T2OU15", "TFG", "TG", "TGOE"
        ]
        
        # Create HTTP session
        self.session = requests.Session()
        retry = Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
        self.session.mount("https://", HTTPAdapter(max_retries=retry, pool_connections=10))
        
        # Initialize exporter
        self.exporter = DataExporter()
        
        # State
        self.running = True
        self.known_timestamps = set()
        self.processed_markets = set()
        
        # Statistics
        self.stats = {
            'timestamps_processed': 0,
            'matches_processed': 0,
            'odds_inserted': 0,
            'api_calls': 0,
            'failed_requests': 0,
            'new_timestamps_found': 0
        }
        
        logger.info("Simplified scraper initialized")
    
    def _make_request(self, params: Dict) -> Optional[Dict]:
        """Make API request with error handling"""
        self.stats['api_calls'] += 1
        
        try:
            response = self.session.get(self.base_url, headers=self.headers, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.warning(f"Request failed: {e}")
            self.stats['failed_requests'] += 1
            return None
    
    def get_timestamps(self, start_period: str) -> List[Dict]:
        """Get available timestamps from schedule"""
        params = {
            "competition_id": "1",
            "period": start_period,
            "level": "3",
            "platform": "desktop",
            "view": "odileague",
            "resource": "virtuals"
        }
        
        data = self._make_request(params)
        if data and data.get("status_code") == 200:
            periods = data.get("data", {}).get("periods", [])
            if periods:
                logger.info(f"Found {len(periods)} timestamps")
                return periods
        return []
    
    def is_valid_timestamp(self, start_time: str) -> bool:
        """Check if timestamp is in the future"""
        try:
            match_time = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
            return (match_time - datetime.now()).total_seconds() > 0
        except:
            return False
    
    def fetch_market_data(self, period: str, market: str) -> Optional[Dict]:
        """Fetch odds for a specific market"""
        params = {
            "competition_id": "1",
            "period": period,
            "sub_type_id": market,
            "level": "4",
            "platform": "desktop",
            "view": "odileague",
            "resource": "virtuals"
        }
        
        return self._make_request(params)
    
    def process_timestamp(self, period_info: Dict):
        """Process a single timestamp"""
        start_time = period_info.get("start_time")
        round_id = period_info.get("round_id")
        
        if not start_time or not round_id:
            return
        
        logger.info(f"\n📅 Processing: {start_time}")
        
        # Start timestamp tracking in exporter
        self.exporter.start_timestamp(period_info)
        
        # Track matches for this timestamp
        matches_dict = {}
        successful_markets = 0
        
        # Fetch each market
        for market in self.markets:
            if not self.running:
                break
            
            logger.debug(f"  Fetching {market}...")
            data = self.fetch_market_data(start_time, market)
            
            if data and data.get("status_code") == 200:
                matches = data.get("data", {}).get("matches", [])
                
                if matches:
                    for match in matches:
                        match_id = match.get("parent_match_id")
                        if not match_id:
                            continue
                        
                        if match_id not in matches_dict:
                            matches_dict[match_id] = {
                                "match_id": match_id,
                                "round_id": match.get("round_id", round_id),
                                "home_team": match.get("home_team", ""),
                                "away_team": match.get("away_team", ""),
                                "start_time": match.get("start_time", start_time),
                                "end_time": match.get("end_time", ""),
                                "competition_id": match.get("competition_id", "1"),
                                "odds": {}
                            }
                        
                        matches_dict[match_id]["odds"][market] = match
                    
                    successful_markets += 1
                    logger.info(f"  ✅ {market}: {len(matches)} matches")
            
            time.sleep(0.2)  # Be nice to the server
        
        # Save all matches
        if matches_dict:
            for match_info in matches_dict.values():
                match_data = MatchData(
                    match_id=match_info["match_id"],
                    round_id=match_info["round_id"],
                    home_team=match_info["home_team"],
                    away_team=match_info["away_team"],
                    start_time=match_info["start_time"],
                    end_time=match_info["end_time"],
                    competition_id=match_info["competition_id"],
                    odds=match_info["odds"],
                    timestamp_captured=datetime.now().isoformat()
                )
                
                # Save to all outputs
                self.exporter.save_match_data(match_data)
                
                self.stats['matches_processed'] += 1
                self.stats['odds_inserted'] += len(match_info["odds"])
            
            self.stats['timestamps_processed'] += 1
            logger.info(f"  📊 Saved {len(matches_dict)} matches with {successful_markets}/{len(self.markets)} markets")
        
        # Finish timestamp tracking
        self.exporter.finish_timestamp()
    
    def find_start_time(self) -> str:
        """Find a valid start time"""
        now = datetime.now()
        
        # Round to nearest even minute
        minute = now.minute
        if minute % 2 != 0:
            minute += 1
        
        base_time = now.replace(minute=minute % 60, second=0)
        if minute >= 60:
            base_time += timedelta(hours=1)
            base_time = base_time.replace(minute=0)
        
        # Try to find valid timestamps
        for minutes_ahead in range(0, 30, 2):
            test_time = (base_time + timedelta(minutes=minutes_ahead)).strftime("%Y-%m-%d %H:%M:%S")
            periods = self.get_timestamps(test_time)
            if periods:
                valid = [p for p in periods if self.is_valid_timestamp(p.get("start_time"))]
                if valid:
                    logger.info(f"Found valid timestamps at {test_time}")
                    return test_time
        
        return base_time.strftime("%Y-%m-%d %H:%M:%S")
    
    def run(self):
        """Main run loop"""
        logger.info("=" * 60)
        logger.info("STARTING SIMPLIFIED SCRAPER")
        logger.info("=" * 60)
        
        # Find initial timestamps
        start_period = self.find_start_time()
        logger.info(f"Starting with period: {start_period}")
        
        # Phase 1: Initial scrape
        logger.info("\n📋 PHASE 1: Initial scrape")
        periods = self.get_timestamps(start_period)
        
        if not periods:
            logger.error("No timestamps found. Exiting.")
            return
        
        # Filter valid timestamps
        valid_periods = [p for p in periods if self.is_valid_timestamp(p.get("start_time"))]
        logger.info(f"Found {len(valid_periods)} valid timestamps")
        
        # Process each timestamp
        for i, period in enumerate(valid_periods, 1):
            if not self.running:
                break
            
            start_time = period.get("start_time")
            self.known_timestamps.add(start_time)
            
            logger.info(f"\n[{i}/{len(valid_periods)}]")
            self.process_timestamp(period)
            
            if i < len(valid_periods):
                time.sleep(2)
        
        # Update session stats
        self.exporter.update_session_stats(
            self.stats['timestamps_processed'],
            self.stats['matches_processed'],
            self.stats['odds_inserted']
        )
        
        # Phase 2: Continuous monitoring
        logger.info("\n" + "=" * 60)
        logger.info("📋 PHASE 2: Continuous monitoring (checking every 2 minutes)")
        logger.info("=" * 60)
        
        scan_count = 0
        
        while self.running:
            scan_count += 1
            
            # Wait 2 minutes
            logger.info(f"\n⏳ Waiting 2 minutes before scan #{scan_count}...")
            for i in range(120, 0, -1):
                if not self.running:
                    break
                if i % 30 == 0:
                    logger.info(f"  Next scan in {i} seconds...")
                time.sleep(1)
            
            if not self.running:
                break
            
            logger.info(f"\n🔍 Scan #{scan_count}")
            
            # Check for new timestamps
            current_periods = self.get_timestamps(start_period)
            
            if current_periods:
                new_timestamps = []
                for period in current_periods:
                    start_time = period.get("start_time")
                    if (start_time and 
                        start_time not in self.known_timestamps and 
                        self.is_valid_timestamp(start_time)):
                        new_timestamps.append(period)
                        self.known_timestamps.add(start_time)
                        self.stats['new_timestamps_found'] += 1
                
                if new_timestamps:
                    logger.info(f"Found {len(new_timestamps)} new timestamps!")
                    
                    for period in new_timestamps:
                        if not self.running:
                            break
                        self.process_timestamp(period)
                        time.sleep(2)
                    
                    # Update stats
                    self.exporter.update_session_stats(
                        len(new_timestamps),
                        self.stats['matches_processed'],
                        self.stats['odds_inserted']
                    )
                else:
                    logger.info("No new timestamps found")
            
            # Update start period for next scan
            start_period = (datetime.now() + timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:00")
            
            # Show stats every 5 scans
            if scan_count % 5 == 0:
                self.show_stats()
    
    def show_stats(self):
        """Display current statistics"""
        logger.info("\n" + "=" * 60)
        logger.info("CURRENT STATISTICS")
        logger.info("=" * 60)
        logger.info(f"Timestamps processed: {self.stats['timestamps_processed']}")
        logger.info(f"Matches processed: {self.stats['matches_processed']}")
        logger.info(f"Odds records: {self.stats['odds_inserted']}")
        logger.info(f"API calls: {self.stats['api_calls']}")
        logger.info(f"Failed requests: {self.stats['failed_requests']}")
        logger.info(f"New timestamps found: {self.stats['new_timestamps_found']}")
        
        # Export stats
        export_stats = self.exporter.get_statistics()
        logger.info("\n📁 EXPORT STATISTICS")
        logger.info(f"JSON files: {export_stats['json_files']}")
        logger.info(f"CSV files: {export_stats['csv_files']}")
        logger.info(f"Summary files: {export_stats['summary_files']}")
        logger.info(f"Log file: {export_stats['log_file']}")
        logger.info(f"Database size: {export_stats['database_size_mb']} MB")
        logger.info("=" * 60)
    
    def stop(self):
        """Graceful shutdown"""
        logger.info("\n🛑 Shutting down...")
        self.running = False
        self.exporter.finalize_session()
        self.show_stats()


def main():
    scraper = None
    
    def signal_handler(sig, frame):
        logger.info("\nReceived interrupt signal")
        if scraper:
            scraper.stop()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        scraper = SimpleScraper()
        scraper.run()
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
    finally:
        if scraper:
            scraper.stop()
        logger.info("Scraper terminated")


if __name__ == "__main__":
    main()