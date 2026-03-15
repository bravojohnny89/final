# base_scraper.py
import logging
import sys
import signal
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any
from database import UnifiedDatabase

class BaseScraper:
    """Base class for all scrapers with common functionality"""
    
    def __init__(self, scraper_type: str, base_dir: str = "test_data"):
        self.scraper_type = scraper_type
        self.base_dir = Path(base_dir)
        self.running = False
        self.session_id = None
        self.db = UnifiedDatabase("testdb/test_data.db")
        
        # Create directory structure
        self.dirs = self._create_directories()
        
        # Setup logging
        self._setup_logging()
        
        # Setup signal handlers
        self._setup_signal_handlers()
    
    def _create_directories(self) -> Dict[str, Path]:
        """Create unified directory structure"""
        dirs = {
            'base': self.base_dir,
            'live_match': self.base_dir / 'live_match',
            'odds': self.base_dir / 'odds',
            'results': self.base_dir / 'results',
            'standings': self.base_dir / 'standings',
            'summaries': self.base_dir / 'summaries',
            'admin': self.base_dir / 'admin',
            'csv_exports': self.base_dir / 'csv_exports',
            'json_exports': self.base_dir / 'json_exports'
        }
        
        # Create subdirectories for each scraper
        dirs['live_match_csv'] = dirs['live_match'] / 'csv_exports'
        dirs['live_match_json'] = dirs['live_match'] / 'json_exports'
        dirs['odds_csv'] = dirs['odds'] / 'csv_exports'
        dirs['odds_json'] = dirs['odds'] / 'json_exports'
        dirs['results_csv'] = dirs['results'] / 'csv_exports'
        dirs['results_json'] = dirs['results'] / 'json_exports'
        dirs['standings_csv'] = dirs['standings'] / 'csv_exports'
        dirs['standings_json'] = dirs['standings'] / 'json_exports'
        dirs['summaries_live'] = dirs['summaries'] / 'live_match'
        dirs['summaries_odds'] = dirs['summaries'] / 'odds'
        dirs['summaries_results'] = dirs['summaries'] / 'results'
        dirs['summaries_standings'] = dirs['summaries'] / 'standings'
        
        # Create all directories
        for path in dirs.values():
            path.mkdir(parents=True, exist_ok=True)
        
        return dirs
    
    def _setup_logging(self):
        """Setup unified logging"""
        log_file = self.dirs['admin'] / f'{self.scraper_type}.log'
        
        # Configure logging
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setFormatter(logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        ))
        
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s'
        ))
        
        # Get or create logger
        self.logger = logging.getLogger(self.scraper_type)
        self.logger.setLevel(logging.INFO)
        
        # Remove existing handlers to avoid duplicates
        self.logger.handlers.clear()
        
        self.logger.addHandler(file_handler)
        self.logger.addHandler(console_handler)
    
    def _setup_signal_handlers(self):
        """Setup graceful shutdown handlers"""
        def signal_handler(signum, frame):
            self.logger.info("\nReceived signal to stop. Cleaning up...")
            self.stop()
            sys.exit(0)
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    def start_session(self, metadata: Optional[Dict] = None):
        """Start a new session"""
        self.session_id = self.db.start_session(self.scraper_type, metadata)
        self.logger.info(f"Started session: {self.session_id}")
        return self.session_id
    
    def stop(self):
        """Stop the scraper"""
        self.running = False
        if self.session_id:
            self.db.end_session(self.session_id)
            self.logger.info(f"Ended session: {self.session_id}")
        
        # Log statistics
        stats = self.db.get_stats()
        self.logger.info(f"Database statistics: {stats}")
    
    def print_directory_structure(self):
        """Print the unified directory structure"""
        print(f"\n{'='*60}")
        print(f"UNIFIED DIRECTORY STRUCTURE - {self.scraper_type}")
        print(f"{'='*60}")
        print(f"{self.base_dir}/")
        print(f"├── live_match/")
        print(f"│   ├── csv_exports/")
        print(f"│   ├── json_exports/")
        print(f"│   └── admin/")
        print(f"├── odds/")
        print(f"│   ├── csv_exports/")
        print(f"│   ├── json_exports/")
        print(f"│   └── admin/")
        print(f"├── results/")
        print(f"│   ├── csv_exports/")
        print(f"│   ├── json_exports/")
        print(f"│   └── admin/")
        print(f"├── standings/")
        print(f"│   ├── csv_exports/")
        print(f"│   ├── json_exports/")
        print(f"│   └── admin/")
        print(f"├── summaries/")
        print(f"│   ├── live_match/")
        print(f"│   ├── odds/")
        print(f"│   ├── results/")
        print(f"│   └── standings/")
        print(f"├── csv_exports/ (combined)")
        print(f"├── json_exports/ (combined)")
        print(f"└── admin/")
        print(f"    ├── tracking.json")
        print(f"    └── *.log files")
        print(f"\nDatabase: testdb/test_data.db")
        print(f"{'='*60}\n")