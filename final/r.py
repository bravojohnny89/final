import requests
import json
import time
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Set
import os
from pathlib import Path
import sys
import hashlib
import select
import csv
from itertools import zip_longest

class VirtualResultsScraper:
    """
    A production scraper for Odibets virtual football results with CSV export capability
    """
    
    def __init__(self, base_dir: str = "virtual_data"):
        """
        Initialize the scraper with organized directory structure
        
        Args:
            base_dir: Base directory for all scraped data (default: virtual_data)
        """
        self.base_dir = Path(base_dir)
        self.base_url = "https://odibets.com/pxy/virtuals"
        self.setup_directory_structure()
        
        # Headers from the original request
        self.headers = {
            'authority': 'odibets.com',
            'accept': 'application/json, text/plain, */*',
            'accept-encoding': 'gzip, deflate, br, zstd',
            'accept-language': 'en-US,en;q=0.9',
            'authorization': 'Bearer',
            'cache-control': 'no-cache',
            'content-type': 'application/json',
            'pragma': 'no-cache',
            'priority': 'u=1, i',
            'referer': 'https://odibets.com/odileague',
            'sec-ch-ua': '"Not:A-Brand";v="99", "Google Chrome";v="145", "Chromium";v="145"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36',
            'x-odi-key': 'OTlMzIjM2IzN3EjK1QTMqUWbvJHaDpyc39GZul2VqATdxcWMmNTZ4ATMnp2MuN2aiF3ct9mckTE='
        }
        
        # Base query parameters
        self.base_params = {
            'competition_id': '1',
            'tab': 'results',
            'level': '2',
            'platform': 'desktop',
            'view': 'odileague',
            'resource': 'virtuals',
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36'
        }
        
        # Session tracking
        self.session_id = None
        self.session_start_time = None
        self.session_end_time = None
        self.logger = None
        
        # Enhanced tracking for seen data
        self.tracking_file = self.admin_dir / 'tracking.json'
        self.seen_data = self.load_seen_data()
        
        # Scraping state
        self.scraping_active = False
        
        # Fix Windows console encoding
        if sys.platform == 'win32':
            import codecs
            sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
            sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')
        
    def setup_directory_structure(self):
        """Create the organized directory structure with nested summaries results folder"""
        # Base directory
        self.base_dir.mkdir(exist_ok=True)
        
        # Results directory - contains all data folders
        self.results_dir = self.base_dir / 'results'
        self.results_dir.mkdir(exist_ok=True)
        
        # Summaries directory - contains summary results
        self.summaries_dir = self.base_dir / 'summaries'
        self.summaries_dir.mkdir(exist_ok=True)
        
        # Summaries results directory - where actual summary files are stored
        self.summaries_results_dir = self.summaries_dir / 'results'
        self.summaries_results_dir.mkdir(exist_ok=True)
        
        # Admin directory for tracking and logs (inside results)
        self.admin_dir = self.results_dir / 'admin'
        self.admin_dir.mkdir(exist_ok=True)
        
        # CSV exports directory (inside results)
        self.csv_dir = self.results_dir / 'csv_exports'
        self.csv_dir.mkdir(exist_ok=True)
        
        # JSON exports directory (inside results)
        self.json_dir = self.results_dir / 'json_exports'
        self.json_dir.mkdir(exist_ok=True)
        
        print(f"Directory structure created under: {self.base_dir}")
        print(f"  - Results folder: {self.results_dir}")
        print(f"    ├── Admin: {self.admin_dir}")
        print(f"    ├── CSV exports: {self.csv_dir}")
        print(f"    └── JSON exports: {self.json_dir}")
        print(f"  - Summaries folder: {self.summaries_dir}")
        print(f"    └── Results: {self.summaries_results_dir}")

    def load_seen_data(self) -> Dict:
        """Load comprehensive tracking data from admin folder"""
        if self.tracking_file.exists():
            try:
                with open(self.tracking_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # Convert lists back to sets for efficient lookup
                    return {
                        'seen_match_ids': set(data.get('seen_match_ids', [])),
                        'seen_rounds': set(data.get('seen_rounds', [])),
                        'seen_timestamps': data.get('seen_timestamps', {}),
                        'match_fingerprints': data.get('match_fingerprints', {}),
                        'last_period_checked': data.get('last_period_checked'),
                        'total_matches_seen': data.get('total_matches_seen', 0),
                        'last_export_timestamp': data.get('last_export_timestamp'),
                        'total_api_calls': data.get('total_api_calls', 0),
                        'total_cycles_completed': data.get('total_cycles_completed', 0),
                        'scraper_start_date': data.get('scraper_start_date', datetime.now().isoformat()),
                        'total_summaries_created': data.get('total_summaries_created', 0)
                    }
            except Exception as e:
                print(f"Error loading tracking data: {e}")
                return self.get_empty_tracking_data()
        return self.get_empty_tracking_data()
    
    def get_empty_tracking_data(self) -> Dict:
        """Return empty tracking data structure"""
        return {
            'seen_match_ids': set(),
            'seen_rounds': set(),
            'seen_timestamps': {},
            'match_fingerprints': {},
            'last_period_checked': None,
            'total_matches_seen': 0,
            'last_export_timestamp': None,
            'total_api_calls': 0,
            'total_cycles_completed': 0,
            'scraper_start_date': datetime.now().isoformat(),
            'total_summaries_created': 0
        }
    
    def save_seen_data(self):
        """Save comprehensive tracking data to admin folder"""
        try:
            # Convert sets to lists for JSON serialization
            serializable_data = {
                'seen_match_ids': list(self.seen_data['seen_match_ids']),
                'seen_rounds': list(self.seen_data['seen_rounds']),
                'seen_timestamps': self.seen_data['seen_timestamps'],
                'match_fingerprints': self.seen_data['match_fingerprints'],
                'last_period_checked': self.seen_data['last_period_checked'],
                'total_matches_seen': len(self.seen_data['seen_match_ids']),
                'last_export_timestamp': self.seen_data.get('last_export_timestamp'),
                'total_api_calls': self.seen_data.get('total_api_calls', 0),
                'total_cycles_completed': self.seen_data.get('total_cycles_completed', 0),
                'scraper_start_date': self.seen_data.get('scraper_start_date'),
                'total_summaries_created': self.seen_data.get('total_summaries_created', 0)
            }
            
            with open(self.tracking_file, 'w', encoding='utf-8') as f:
                json.dump(serializable_data, f, indent=2)
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error saving tracking data: {e}")
    
    def create_match_fingerprint(self, match: Dict, round_data: Dict) -> str:
        """
        Create a unique fingerprint for a match to detect changes
        Combines match ID, result, and timestamp to ensure we catch updates
        """
        fingerprint_data = f"{match.get('parent_match_id')}_{match.get('result')}_{round_data.get('start_time')}"
        return hashlib.md5(fingerprint_data.encode()).hexdigest()
    
    def extract_new_results_enhanced(self, data: Dict) -> Tuple[List[Dict], Dict]:
        """
        Enhanced method to extract new results with better tracking
        
        Returns:
            Tuple of (new_matches, stats)
        """
        new_matches = []
        stats = {
            'total_rounds': 0,
            'total_matches': 0,
            'new_matches': 0,
            'updated_matches': 0,
            'skipped_duplicates': 0,
            'periods_covered': []
        }
        
        if not data or 'data' not in data or 'results' not in data['data']:
            return new_matches, stats
        
        results = data['data']['results']
        stats['total_rounds'] = len(results)
        
        # Use a temporary set for deduplication
        periods_set = set()
        
        for round_data in results:
            round_time = round_data.get('start_time', '')
            round_id = round_data.get('round_id', '')
            season_id = round_data.get('season_id', '')
            
            # Create unique round identifier
            round_key = f"{season_id}_{round_id}"
            
            # Track periods covered
            if round_time:
                periods_set.add(round_time)
            
            if 'matches' in round_data:
                for match in round_data['matches']:
                    stats['total_matches'] += 1
                    match_id = match.get('parent_match_id')
                    
                    if not match_id:
                        continue
                    
                    # Create fingerprint for this match data
                    current_fingerprint = self.create_match_fingerprint(match, round_data)
                    
                    # Check if we've seen this match before
                    if match_id in self.seen_data['seen_match_ids']:
                        # Check if the match data has changed (score update)
                        old_fingerprint = self.seen_data['match_fingerprints'].get(match_id)
                        if old_fingerprint != current_fingerprint:
                            # Match has been updated (score changed)
                            stats['updated_matches'] += 1
                            
                            # Add round context to the match
                            enriched_match = {
                                **match,
                                'round_id': round_id,
                                'round_start_time': round_time,
                                'season_id': season_id,
                                'scraped_at': datetime.now().isoformat(),
                                'update_type': 'score_updated',
                                'previous_fingerprint': old_fingerprint
                            }
                            new_matches.append(enriched_match)
                            
                            # Update fingerprint
                            self.seen_data['match_fingerprints'][match_id] = current_fingerprint
                            if self.logger:
                                self.logger.info(f"Match updated: {match['home_team']} vs {match['away_team']} - New score: {match['result']}")
                        else:
                            stats['skipped_duplicates'] += 1
                    else:
                        # New match never seen before
                        stats['new_matches'] += 1
                        
                        # Add round context to the match
                        enriched_match = {
                            **match,
                            'round_id': round_id,
                            'round_start_time': round_time,
                            'season_id': season_id,
                            'scraped_at': datetime.now().isoformat(),
                            'update_type': 'new_match'
                        }
                        new_matches.append(enriched_match)
                        
                        # Add to tracking
                        self.seen_data['seen_match_ids'].add(match_id)
                        self.seen_data['match_fingerprints'][match_id] = current_fingerprint
                        self.seen_data['seen_rounds'].add(round_key)
                        
                        if self.logger:
                            self.logger.debug(f"New match found: {match['home_team']} vs {match['away_team']} - {match['result']}")
        
        # Convert set to list for JSON serialization
        stats['periods_covered'] = list(periods_set)
        
        # Update last period checked
        if results and results[0].get('start_time'):
            self.seen_data['last_period_checked'] = results[0]['start_time']
        
        if new_matches:
            if self.logger:
                self.logger.info(f"Found {stats['new_matches']} new and {stats['updated_matches']} updated matches")
            self.save_seen_data()
        
        return new_matches, stats
    
    def get_next_period_to_check(self) -> Optional[str]:
        """
        Determine the next period to check based on previous checks
        """
        if self.seen_data['last_period_checked']:
            try:
                last_time = datetime.strptime(self.seen_data['last_period_checked'], '%Y-%m-%d %H:%M:%S')
                # Add a small increment to get newer data
                next_time = last_time + timedelta(seconds=2)
                return next_time.strftime('%Y-%m-%d %H:%M:%S')
            except:
                pass
        return None

    def setup_logging(self):
        """Setup logging to admin folder"""
        log_file = self.admin_dir / 'scraper.log'
        
        # Configure logging
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
        
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[file_handler, console_handler],
            force=True
        )
        self.logger = logging.getLogger(__name__)

    def save_to_csv(self, matches: List[Dict], timestamp: str) -> Path:
        """
        Save matches to CSV file
        
        Args:
            matches: List of match dictionaries
            timestamp: Timestamp string for filename
        
        Returns:
            Path to the saved CSV file
        """
        if not matches:
            return None
        
        # Define CSV columns (flatten the nested structure)
        csv_columns = [
            'scrape_timestamp',
            'match_id',
            'parent_match_id',
            'home_team',
            'away_team',
            'result',
            'round_id',
            'round_start_time',
            'season_id',
            'update_type',
            'home_score',
            'away_score',
            'match_status'
        ]
        
        filename = f"{timestamp}.csv"
        filepath = self.csv_dir / filename
        
        try:
            with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=csv_columns)
                writer.writeheader()
                
                for match in matches:
                    # Parse result string (e.g., "2-1") into home and away scores
                    result = match.get('result', '')
                    home_score, away_score = self.parse_result(result)
                    
                    # Flatten the match data for CSV
                    row = {
                        'scrape_timestamp': match.get('scraped_at', ''),
                        'match_id': match.get('match_id', ''),
                        'parent_match_id': match.get('parent_match_id', ''),
                        'home_team': match.get('home_team', ''),
                        'away_team': match.get('away_team', ''),
                        'result': result,
                        'round_id': match.get('round_id', ''),
                        'round_start_time': match.get('round_start_time', ''),
                        'season_id': match.get('season_id', ''),
                        'update_type': match.get('update_type', ''),
                        'home_score': home_score,
                        'away_score': away_score,
                        'match_status': self.determine_match_status(result, match.get('update_type', ''))
                    }
                    writer.writerow(row)
            
            self.logger.info(f"Saved {len(matches)} matches to CSV: {filepath}")
            return filepath
            
        except Exception as e:
            self.logger.error(f"Error saving to CSV: {e}")
            return None
    
    def parse_result(self, result: str) -> Tuple[str, str]:
        """
        Parse result string like "2-1" into home and away scores
        """
        if result and '-' in result:
            parts = result.split('-')
            if len(parts) == 2:
                return parts[0].strip(), parts[1].strip()
        return '', ''
    
    def determine_match_status(self, result: str, update_type: str) -> str:
        """
        Determine match status based on result and update type
        """
        if not result:
            return 'scheduled'
        elif update_type == 'score_updated':
            return 'live'
        elif result and '-' in result:
            return 'completed'
        else:
            return 'unknown'
    
    def save_to_json(self, matches: List[Dict], metadata: Dict, timestamp: str) -> Tuple[Path, Path]:
        """
        Save matches and metadata to JSON files
        
        Args:
            matches: List of match dictionaries
            metadata: Metadata about the scrape
            timestamp: Timestamp string for filename
        
        Returns:
            Tuple of (data_file_path, metadata_file_path)
        """
        # Save matches data
        data_filename = f"{timestamp}.json"
        data_filepath = self.json_dir / data_filename
        
        # Save metadata
        metadata_filename = f"metadata_{timestamp}.json"
        metadata_filepath = self.json_dir / metadata_filename
        
        try:
            # Save matches data
            with open(data_filepath, 'w', encoding='utf-8') as f:
                json.dump(matches, f, indent=2)
            
            # Save metadata
            with open(metadata_filepath, 'w', encoding='utf-8') as f:
                json.dump(metadata, f, indent=2)
            
            self.logger.info(f"Saved {len(matches)} matches to JSON: {data_filepath}")
            self.logger.info(f"Saved metadata to: {metadata_filepath}")
            
            return data_filepath, metadata_filepath
            
        except Exception as e:
            self.logger.error(f"Error saving to JSON: {e}")
            return None, None
    
    def save_cycle_summary(self, cycle_number: int, stats: Dict, matches: List[Dict], timestamp: str) -> Path:
        """
        Save a detailed summary of each cycle to a text file in the summaries/results folder
        
        Args:
            cycle_number: The cycle number
            stats: Statistics from the cycle
            matches: List of matches from this cycle
            timestamp: Timestamp string for filename
        
        Returns:
            Path to the saved summary file
        """
        summary_filename = f"cycle_{cycle_number:04d}_{timestamp}.txt"
        summary_filepath = self.summaries_results_dir / summary_filename
        
        try:
            with open(summary_filepath, 'w', encoding='utf-8') as f:
                f.write("="*80 + "\n")
                f.write(f"CYCLE SUMMARY - Cycle #{cycle_number}\n")
                f.write("="*80 + "\n\n")
                
                # Cycle information
                f.write("CYCLE INFORMATION:\n")
                f.write("-"*40 + "\n")
                f.write(f"Cycle Number: {cycle_number}\n")
                f.write(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"Export Timestamp: {timestamp}\n\n")
                
                # Statistics
                f.write("STATISTICS:\n")
                f.write("-"*40 + "\n")
                f.write(f"Total Rounds Processed: {stats.get('total_rounds', 0)}\n")
                f.write(f"Total Matches Processed: {stats.get('total_matches', 0)}\n")
                f.write(f"New Matches Found: {stats.get('new_matches', 0)}\n")
                f.write(f"Updated Matches: {stats.get('updated_matches', 0)}\n")
                f.write(f"Duplicates Skipped: {stats.get('skipped_duplicates', 0)}\n")
                f.write(f"Periods Covered: {len(stats.get('periods_covered', []))}\n\n")
                
                # Periods covered
                if stats.get('periods_covered'):
                    f.write("PERIODS COVERED:\n")
                    f.write("-"*40 + "\n")
                    for period in stats['periods_covered']:
                        f.write(f"  • {period}\n")
                    f.write("\n")
                
                # Export files
                f.write("EXPORT FILES:\n")
                f.write("-"*40 + "\n")
                f.write(f"CSV: {timestamp}.csv\n")
                f.write(f"JSON: {timestamp}.json\n")
                f.write(f"Metadata: metadata_{timestamp}.json\n")
                f.write(f"Summary: {summary_filename}\n\n")
                
                # Matches found
                if matches:
                    f.write("MATCHES FOUND IN THIS CYCLE:\n")
                    f.write("-"*40 + "\n")
                    for i, match in enumerate(matches, 1):
                        update_type = match.get('update_type', 'unknown')
                        type_indicator = "NEW" if update_type == 'new_match' else "UPDATED"
                        
                        f.write(f"{i:3}. [{type_indicator}] ")
                        f.write(f"{match.get('home_team', 'Unknown')} vs {match.get('away_team', 'Unknown')}: ")
                        f.write(f"{match.get('result', 'No result')} ")
                        f.write(f"(Round: {match.get('round_id', 'N/A')})\n")
                    
                    f.write("\n")
                
                # Running totals
                f.write("RUNNING TOTALS:\n")
                f.write("-"*40 + "\n")
                f.write(f"Total Unique Matches Overall: {len(self.seen_data['seen_match_ids'])}\n")
                f.write(f"Total Unique Rounds Overall: {len(self.seen_data['seen_rounds'])}\n")
                f.write(f"Total API Calls Made: {self.seen_data.get('total_api_calls', 0)}\n")
                f.write(f"Total Summaries Created: {self.seen_data.get('total_summaries_created', 0) + 1}\n\n")
                
                f.write("="*80 + "\n")
                f.write("END OF CYCLE SUMMARY\n")
                f.write("="*80 + "\n")
            
            # Update tracking
            self.seen_data['total_summaries_created'] = self.seen_data.get('total_summaries_created', 0) + 1
            self.save_seen_data()
            
            self.logger.info(f"Saved cycle summary to: {summary_filepath}")
            return summary_filepath
            
        except Exception as e:
            self.logger.error(f"Error saving cycle summary: {e}")
            return None
    
    def make_api_call(self, period_time: Optional[datetime] = None) -> Optional[Dict]:
        """
        Make the API call to fetch virtual results
        """
        params = self.base_params.copy()
        
        # Format period parameter
        if period_time:
            period_str = period_time.strftime('%Y-%m-%d %H:%M:%S')
        else:
            # Use next period to check if available
            next_period = self.get_next_period_to_check()
            if next_period:
                period_str = next_period
            else:
                period_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        params['period'] = period_str
        
        try:
            if self.logger:
                self.logger.info(f"Making API call with period: {period_str}")
            
            # Increment API call counter
            self.seen_data['total_api_calls'] = self.seen_data.get('total_api_calls', 0) + 1
            self.save_seen_data()
            
            response = requests.get(
                self.base_url,
                headers=self.headers,
                params=params,
                timeout=30
            )
            
            if response.status_code == 200:
                if self.logger:
                    self.logger.info("API call successful")
                return response.json()
            else:
                if self.logger:
                    self.logger.error(f"API call failed with status code: {response.status_code}")
                return None
                
        except requests.exceptions.RequestException as e:
            if self.logger:
                self.logger.error(f"Request exception: {e}")
            return None
        except json.JSONDecodeError as e:
            if self.logger:
                self.logger.error(f"JSON decode error: {e}")
            return None
    
    def export_results(self, matches: List[Dict], cycle_info: str = "", stats: Dict = None) -> str:
        """
        Export scraped results to both CSV and JSON formats
        
        Args:
            matches: List of match results to export
            cycle_info: Additional info for reference (e.g., cycle number)
            stats: Statistics about this scrape
        
        Returns:
            Timestamp used for the export
        """
        if not matches:
            if self.logger:
                self.logger.info("No matches to export")
            return None
        
        # Generate timestamp for filenames
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # Prepare metadata
        metadata = {
            'export_timestamp': datetime.now().isoformat(),
            'cycle_info': cycle_info,
            'total_matches': len(matches),
            'stats': stats,
            'new_matches': stats.get('new_matches', 0) if stats else 0,
            'updated_matches': stats.get('updated_matches', 0) if stats else 0,
            'periods_covered': stats.get('periods_covered', []) if stats else []
        }
        
        # Save to CSV
        csv_path = self.save_to_csv(matches, timestamp)
        
        # Save to JSON
        json_path, metadata_path = self.save_to_json(matches, metadata, timestamp)
        
        # Update tracking with last export timestamp
        self.seen_data['last_export_timestamp'] = timestamp
        self.save_seen_data()
        
        if self.logger and csv_path and json_path:
            self.logger.info(f"Successfully exported {len(matches)} matches")
        
        return timestamp
    
    def print_directory_structure(self):
        """Print the current directory structure"""
        print(f"\n  {'='*50}")
        print(f"  DIRECTORY STRUCTURE")
        print(f"  {'='*50}")
        print(f"  {self.base_dir}/")
        print(f"  ├── results/")
        print(f"  │   ├── admin/")
        print(f"  │   │   ├── tracking.json")
        print(f"  │   │   └── scraper.log")
        print(f"  │   ├── csv_exports/")
        print(f"  │   │   └── [YYYYMMDD_HHMMSS].csv files")
        print(f"  │   └── json_exports/")
        print(f"  │       ├── [YYYYMMDD_HHMMSS].json")
        print(f"  │       └── metadata_[YYYYMMDD_HHMMSS].json")
        print(f"  └── summaries/")
        print(f"      └── results/")
        print(f"          └── cycle_[NNNN]_[YYYYMMDD_HHMMSS].txt files")
    
    def print_admin_summary(self):
        """Print summary of admin data"""
        print(f"\n  {'='*50}")
        print(f"  ADMIN SUMMARY")
        print(f"  {'='*50}")
        print(f"  Admin directory: {self.admin_dir}")
        print(f"  Tracking file: {self.tracking_file.name}")
        print(f"  Log file: scraper.log")
        print(f"  Summaries directory: {self.summaries_dir}")
        print(f"  Summaries results directory: {self.summaries_results_dir}")
        print(f"  Scraper started: {self.seen_data.get('scraper_start_date', 'Unknown')}")
        print(f"  Total API calls made: {self.seen_data.get('total_api_calls', 0)}")
        print(f"  Total cycles completed: {self.seen_data.get('total_cycles_completed', 0)}")
        print(f"  Total summaries created: {self.seen_data.get('total_summaries_created', 0)}")
        print(f"  Total unique matches: {len(self.seen_data['seen_match_ids'])}")
        print(f"  Total unique rounds: {len(self.seen_data['seen_rounds'])}")
        print(f"  Last export: {self.seen_data.get('last_export_timestamp', 'Never')}")
    
    def run(self):
        """
        Production mode: Continuously scrape new results every 10 minutes
        Exports data to both CSV and JSON formats with cycle summaries
        """
        # Setup logging to admin folder
        self.setup_logging()
        
        print("\n" + "="*60)
        print(" ODIBETS VIRTUAL RESULTS SCRAPER - PRODUCTION MODE".center(60))
        print("="*60)
        
        print(f"\n  Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"  Base directory: {self.base_dir}")
        print(f"  Results directory: {self.results_dir}")
        print(f"  Summaries directory: {self.summaries_dir}")
        print(f"  Summaries results directory: {self.summaries_results_dir}")
        print(f"  Admin directory: {self.admin_dir}")
        print(f"  CSV exports: {self.csv_dir}")
        print(f"  JSON exports: {self.json_dir}")
        
        # Print directory structure
        self.print_directory_structure()
        
        print(f"\n  Total matches tracked so far: {len(self.seen_data['seen_match_ids'])}")
        print(f"  Last period checked: {self.seen_data.get('last_period_checked', 'Never')}")
        print("\n  [IMPORTANT] To stop scraping, press Ctrl+C")
        print("  The scraper will save state and exit gracefully\n")
        
        cycle_count = 0
        self.scraping_active = True
        
        # Store cumulative stats
        session_stats = {
            'total_new': 0,
            'total_updated': 0,
            'total_cycles': 0,
            'total_exports': 0,
            'total_summaries': 0
        }
        
        try:
            while self.scraping_active:
                cycle_count += 1
                session_stats['total_cycles'] += 1
                self.seen_data['total_cycles_completed'] = self.seen_data.get('total_cycles_completed', 0) + 1
                
                print(f"\n  {'='*50}")
                print(f"  Scraping Cycle #{cycle_count} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                print(f"  {'='*50}")
                
                # Make API call with intelligent period selection
                data = self.make_api_call()
                
                if data:
                    # Use enhanced extraction
                    new_matches, stats = self.extract_new_results_enhanced(data)
                    
                    session_stats['total_new'] += stats['new_matches']
                    session_stats['total_updated'] += stats['updated_matches']
                    
                    if new_matches:
                        # Export new matches to both formats
                        timestamp = self.export_results(new_matches, f"cycle{cycle_count}", stats)
                        session_stats['total_exports'] += 1
                        
                        # Save cycle summary
                        if timestamp:
                            summary_path = self.save_cycle_summary(cycle_count, stats, new_matches, timestamp)
                            if summary_path:
                                session_stats['total_summaries'] += 1
                        
                        # Print detailed summary
                        print(f"\n  Cycle {cycle_count} Summary:")
                        print(f"    [DATA] Total matches processed: {stats['total_matches']}")
                        print(f"    [NEW] New matches found: {stats['new_matches']}")
                        print(f"    [UPD] Updated matches: {stats['updated_matches']}")
                        print(f"    [SKIP] Duplicates skipped: {stats['skipped_duplicates']}")
                        print(f"    [TIME] Periods covered: {len(stats['periods_covered'])}")
                        print(f"    [TOTAL] Total unique matches overall: {len(self.seen_data['seen_match_ids'])}")
                        print(f"    [EXPORT] Files saved in CSV, JSON, and Summary formats")
                        print(f"    [SUMMARY] Summary saved to: summaries/results/")
                        
                        # Show new matches with indicators
                        if new_matches:
                            print(f"\n    Latest matches:")
                            for match in new_matches[-5:]:
                                indicator = "[NEW]" if match.get('update_type') == 'new_match' else "[UPD]"
                                print(f"      {indicator} {match['home_team']} vs {match['away_team']}: {match['result']}")
                    else:
                        print(f"\n  No new or updated matches found in cycle #{cycle_count}")
                        print(f"    [DATA] Total matches processed: {stats['total_matches']}")
                        print(f"    [SKIP] Duplicates skipped: {stats['skipped_duplicates']}")
                        
                        # Still save a summary even if no new matches
                        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                        self.save_cycle_summary(cycle_count, stats, [], timestamp)
                        session_stats['total_summaries'] += 1
                        print(f"    [SUMMARY] Summary saved to: summaries/results/ (no new matches)")
                
                self.save_seen_data()
                
                if not self.scraping_active:
                    break
                
                # Wait for 10 minutes
                print(f"\n  [WAIT] Waiting 10 minutes until next scrape...")
                print(f"  Session stats: {session_stats['total_new']} new, {session_stats['total_updated']} updated")
                print(f"  Total exports: {session_stats['total_exports']}")
                print(f"  Total summaries: {session_stats['total_summaries']}")
                print(f"  Press Ctrl+C to stop")
                
                # Wait for 10 minutes
                time.sleep(600)  # 10 minutes = 600 seconds
                
        except KeyboardInterrupt:
            print("\n\n  [STOP] Scraping interrupted by user. Saving state...")
        finally:
            self.save_seen_data()
            
            # Print final statistics
            print(f"\n  {'='*50}")
            print(f"  FINAL STATISTICS")
            print(f"  {'='*50}")
            print(f"  Total cycles: {session_stats['total_cycles']}")
            print(f"  Total new matches: {session_stats['total_new']}")
            print(f"  Total updated matches: {session_stats['total_updated']}")
            print(f"  Total exports: {session_stats['total_exports']}")
            print(f"  Total summaries: {session_stats['total_summaries']}")
            print(f"  Final unique matches count: {len(self.seen_data['seen_match_ids'])}")
            print(f"  Results directory: {self.results_dir}")
            print(f"  Summaries directory: {self.summaries_dir}")
            print(f"  Summaries results directory: {self.summaries_results_dir}")
            print(f"  CSV exports: {self.csv_dir}")
            print(f"  JSON exports: {self.json_dir}")
            
            # Print admin summary
            self.print_admin_summary()
            
            print("\n  [DONE] Production session completed successfully")

def main():
    """Main function to start the production scraper"""
    # Create scraper instance with virtual_data directory
    scraper = VirtualResultsScraper(base_dir="virtual_data")
    
    # Run the production scraper
    scraper.run()

if __name__ == "__main__":
    main()