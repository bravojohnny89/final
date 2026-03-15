# database.py (updated standings table)
import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List, Any
import logging

class UnifiedDatabase:
    """Unified database for all scrapers"""
    
    def __init__(self, db_path: str = "testdb/test_data.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger(__name__)
        self._init_database()
    
    def _init_database(self):
        """Initialize all database tables"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            cursor = conn.cursor()
            
            # Sessions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    scraper_type TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT,
                    status TEXT DEFAULT 'running',
                    metadata TEXT
                )
            """)
            
            # Live matches table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS live_matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id TEXT NOT NULL,
                    round_id TEXT,
                    home_team TEXT NOT NULL,
                    away_team TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT,
                    competition_id TEXT,
                    final_score TEXT,
                    half_time_score TEXT,
                    status TEXT,
                    session_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                )
            """)
            
            # Goals timeline table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS goals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id TEXT NOT NULL,
                    minute TEXT,
                    team_name TEXT,
                    team_type TEXT,
                    goal_time TEXT,
                    session_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (match_id) REFERENCES live_matches(match_id),
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                )
            """)
            
            # Odds data table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS odds (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id TEXT NOT NULL,
                    round_id TEXT,
                    home_team TEXT NOT NULL,
                    away_team TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    market_name TEXT NOT NULL,
                    odds_data TEXT NOT NULL,
                    data_hash TEXT UNIQUE,
                    timestamp_captured TEXT NOT NULL,
                    session_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                )
            """)
            
            # Results table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id TEXT NOT NULL,
                    parent_match_id TEXT,
                    home_team TEXT NOT NULL,
                    away_team TEXT NOT NULL,
                    result TEXT,
                    home_score INTEGER,
                    away_score INTEGER,
                    round_id TEXT,
                    round_start_time TEXT,
                    season_id TEXT,
                    update_type TEXT,
                    match_status TEXT,
                    scraped_at TEXT,
                    session_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                )
            """)
            
            # Standings table - UPDATED DESIGN
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS standings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    team_id TEXT NOT NULL,
                    team_name TEXT NOT NULL,
                    position INTEGER,
                    points INTEGER,
                    team_form TEXT,
                    competition_id TEXT,
                    season TEXT,
                    matches_played INTEGER DEFAULT 0,
                    wins INTEGER DEFAULT 0,
                    draws INTEGER DEFAULT 0,
                    losses INTEGER DEFAULT 0,
                    goals_for INTEGER DEFAULT 0,
                    goals_against INTEGER DEFAULT 0,
                    goal_difference INTEGER DEFAULT 0,
                    last_updated TEXT NOT NULL,
                    session_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(team_id, competition_id, season) ON CONFLICT REPLACE,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                )
            """)
            
            # Standings history table - for tracking changes over time
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS standings_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    team_id TEXT NOT NULL,
                    team_name TEXT NOT NULL,
                    position INTEGER,
                    points INTEGER,
                    team_form TEXT,
                    competition_id TEXT,
                    season TEXT,
                    matches_played INTEGER,
                    wins INTEGER,
                    draws INTEGER,
                    losses INTEGER,
                    goals_for INTEGER,
                    goals_against INTEGER,
                    goal_difference INTEGER,
                    snapshot_time TEXT NOT NULL,
                    session_id TEXT,
                    change_type TEXT,  -- 'initial', 'update', 'final'
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                )
            """)
            
            # Create indexes
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_live_matches_match_id ON live_matches(match_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_odds_match_id ON odds(match_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_results_match_id ON results(match_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_standings_team_id ON standings(team_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_standings_competition ON standings(competition_id, season)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_standings_history_team ON standings_history(team_id, snapshot_time)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_type ON sessions(scraper_type)")
            
            conn.commit()
    
    def start_session(self, scraper_type: str, metadata: Optional[Dict] = None) -> str:
        """Start a new session and return session_id"""
        session_id = f"{scraper_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO sessions (session_id, scraper_type, start_time, metadata)
                VALUES (?, ?, ?, ?)
            """, (session_id, scraper_type, datetime.now().isoformat(), 
                  json.dumps(metadata) if metadata else None))
            conn.commit()
        
        return session_id
    
    def end_session(self, session_id: str, status: str = 'completed'):
        """End a session"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                UPDATE sessions 
                SET end_time = ?, status = ? 
                WHERE session_id = ?
            """, (datetime.now().isoformat(), status, session_id))
            conn.commit()
    
    def save_live_match(self, match_data: Dict, session_id: str):
        """Save live match data"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT OR REPLACE INTO live_matches 
                (match_id, round_id, home_team, away_team, start_time, end_time, 
                 competition_id, final_score, half_time_score, status, session_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                match_data.get('match_id'),
                match_data.get('round_id'),
                match_data.get('home_team'),
                match_data.get('away_team'),
                match_data.get('start_time'),
                match_data.get('end_time'),
                match_data.get('competition_id'),
                match_data.get('final_score'),
                match_data.get('half_time_score'),
                match_data.get('status'),
                session_id
            ))
            
            goals = match_data.get('goals', [])
            for goal in goals:
                cursor.execute("""
                    INSERT INTO goals (match_id, minute, team_name, team_type, goal_time, session_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    match_data.get('match_id'),
                    goal.get('minute'),
                    goal.get('team_name'),
                    goal.get('team_type'),
                    goal.get('goal_time'),
                    session_id
                ))
            
            conn.commit()
    
    def save_odds(self, odds_data: Dict, session_id: str):
        """Save odds data"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            import hashlib
            data_hash = hashlib.md5(
                f"{odds_data['match_id']}_{odds_data['market_name']}_{odds_data['timestamp_captured']}".encode()
            ).hexdigest()
            
            cursor.execute("""
                INSERT OR IGNORE INTO odds 
                (match_id, round_id, home_team, away_team, start_time, 
                 market_name, odds_data, data_hash, timestamp_captured, session_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                odds_data.get('match_id'),
                odds_data.get('round_id'),
                odds_data.get('home_team'),
                odds_data.get('away_team'),
                odds_data.get('start_time'),
                odds_data.get('market_name'),
                json.dumps(odds_data.get('odds', {})),
                data_hash,
                odds_data.get('timestamp_captured', datetime.now().isoformat()),
                session_id
            ))
            
            conn.commit()
    
    def save_result(self, result_data: Dict, session_id: str):
        """Save result data"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            result = result_data.get('result', '')
            home_score, away_score = self._parse_result(result)
            
            cursor.execute("""
                INSERT OR REPLACE INTO results 
                (match_id, parent_match_id, home_team, away_team, result, 
                 home_score, away_score, round_id, round_start_time, season_id,
                 update_type, match_status, scraped_at, session_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                result_data.get('match_id'),
                result_data.get('parent_match_id'),
                result_data.get('home_team'),
                result_data.get('away_team'),
                result,
                home_score,
                away_score,
                result_data.get('round_id'),
                result_data.get('round_start_time'),
                result_data.get('season_id'),
                result_data.get('update_type'),
                result_data.get('match_status'),
                result_data.get('scraped_at', datetime.now().isoformat()),
                session_id
            ))
            
            conn.commit()
    
    def save_standings(self, standings_data: List[Dict], session_id: str):
        """
        Save standings data - UPDATES existing records instead of inserting new ones
        Also saves a snapshot to history for tracking changes
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            now = datetime.now().isoformat()
            
            for position, team in enumerate(standings_data, start=1):
                team_id = team.get('team_id')
                team_name = team.get('team_name')
                points = int(team.get('points', 0))
                team_form = team.get('team_form', '')
                competition_id = team.get('competition_id', '1')
                season = team.get('season', '')
                
                # Parse form to get detailed stats (optional)
                wins = team_form.count('W') if team_form else 0
                draws = team_form.count('D') if team_form else 0
                losses = team_form.count('L') if team_form else 0
                matches_played = wins + draws + losses
                
                # First, save current state to history BEFORE updating
                cursor.execute("""
                    SELECT points, team_form FROM standings 
                    WHERE team_id = ? AND competition_id = ? AND season = ?
                """, (team_id, competition_id, season))
                
                existing = cursor.fetchone()
                change_type = 'update' if existing else 'initial'
                
                if existing:
                    old_points, old_form = existing
                    if old_points != points or old_form != team_form:
                        # Save the old state to history
                        cursor.execute("""
                            INSERT INTO standings_history 
                            (team_id, team_name, position, points, team_form, 
                             competition_id, season, matches_played, wins, draws, losses,
                             snapshot_time, session_id, change_type)
                            SELECT team_id, team_name, position, points, team_form,
                                   competition_id, season, matches_played, wins, draws, losses,
                                   ?, ?, 'before_update'
                            FROM standings 
                            WHERE team_id = ? AND competition_id = ? AND season = ?
                        """, (now, session_id, team_id, competition_id, season))
                
                # UPDATE the standings table (this replaces the old record)
                cursor.execute("""
                    INSERT OR REPLACE INTO standings 
                    (team_id, team_name, position, points, team_form, 
                     competition_id, season, matches_played, wins, draws, losses,
                     last_updated, session_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    team_id,
                    team_name,
                    position,
                    points,
                    team_form,
                    competition_id,
                    season,
                    matches_played,
                    wins,
                    draws,
                    losses,
                    now,
                    session_id
                ))
                
                # Save the new state to history as well
                cursor.execute("""
                    INSERT INTO standings_history 
                    (team_id, team_name, position, points, team_form, 
                     competition_id, season, matches_played, wins, draws, losses,
                     snapshot_time, session_id, change_type)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    team_id,
                    team_name,
                    position,
                    points,
                    team_form,
                    competition_id,
                    season,
                    matches_played,
                    wins,
                    draws,
                    losses,
                    now,
                    session_id,
                    change_type
                ))
            
            conn.commit()
    
    def get_current_standings(self, competition_id: str = "1", season: str = None) -> List[Dict]:
        """Get current standings (always returns the latest data)"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            query = """
                SELECT * FROM standings 
                WHERE competition_id = ?
            """
            params = [competition_id]
            
            if season:
                query += " AND season = ?"
                params.append(season)
            
            query += " ORDER BY position"
            
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]
    
    def get_standings_history(self, team_id: str = None, limit: int = 10) -> List[Dict]:
        """Get standings history to track changes over time"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            if team_id:
                cursor.execute("""
                    SELECT * FROM standings_history 
                    WHERE team_id = ?
                    ORDER BY snapshot_time DESC
                    LIMIT ?
                """, (team_id, limit))
            else:
                cursor.execute("""
                    SELECT * FROM standings_history 
                    ORDER BY snapshot_time DESC
                    LIMIT ?
                """, (limit,))
            
            return [dict(row) for row in cursor.fetchall()]
    
    def get_standings_changes(self, team_id: str, from_time: str, to_time: str) -> Dict:
        """Get points changes for a team between two times"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT points FROM standings_history 
                WHERE team_id = ? AND snapshot_time <= ?
                ORDER BY snapshot_time DESC
                LIMIT 1
            """, (team_id, from_time))
            old_points = cursor.fetchone()
            
            cursor.execute("""
                SELECT points FROM standings_history 
                WHERE team_id = ? AND snapshot_time <= ?
                ORDER BY snapshot_time DESC
                LIMIT 1
            """, (team_id, to_time))
            new_points = cursor.fetchone()
            
            return {
                'team_id': team_id,
                'old_points': old_points[0] if old_points else None,
                'new_points': new_points[0] if new_points else None,
                'change': (new_points[0] - old_points[0]) if old_points and new_points else None
            }
    
    def _parse_result(self, result: str) -> tuple:
        """Parse result string like '2-1' into home and away scores"""
        if result and '-' in result:
            parts = result.split('-')
            if len(parts) == 2:
                return parts[0].strip(), parts[1].strip()
        return None, None
    
    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            stats = {}
            
            tables = ['live_matches', 'goals', 'odds', 'results', 'standings', 'standings_history', 'sessions']
            for table in tables:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                stats[f'total_{table}'] = cursor.fetchone()[0]
            
            cursor.execute("SELECT MIN(created_at), MAX(created_at) FROM sessions")
            min_date, max_date = cursor.fetchone()
            stats['date_range'] = f"{min_date} to {max_date}" if min_date and max_date else "No data"
            
            import os
            stats['database_size_mb'] = round(os.path.getsize(self.db_path) / (1024 * 1024), 2)
            
            # Add standings-specific stats
            cursor.execute("SELECT COUNT(DISTINCT team_id) FROM standings")
            stats['unique_teams'] = cursor.fetchone()[0]
            
            cursor.execute("SELECT MAX(points) FROM standings")
            stats['max_points'] = cursor.fetchone()[0]
            
            return stats