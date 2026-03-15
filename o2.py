# integrated_o2.py
import requests
import time
import json
import csv
from datetime import datetime, timedelta
from pathlib import Path
from base_scraper import BaseScraper
import urllib3

# Disable SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class IntegratedOddsScraper(BaseScraper):
    """Integrated odds scraper with proper odds extraction"""
    
    def __init__(self):
        super().__init__("odds_scraper", "test_data")
        self.base_url = "https://odibets.com/pxy/virtuals"
        self.base_host = "odibets.com"
        
        self.headers = {
            "accept": "application/json, text/plain, */*",
            "accept-encoding": "gzip, deflate, br, zstd",
            "accept-language": "en-US,en;q=0.9",
            "authorization": "Bearer",
            "content-type": "application/json",
            "referer": "https://odibets.com/odileague",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "x-odi-key": "aWRM2EDN0IzN3EjK1QTMqUWbvJHaDpyc39GZul2VqYTZ1NWZxlDdtNWOz1GZsF2NpJzbwQXN0zc=",
        }
        
        self.markets = [
            "1X2", "GG", "DC", "TG15", "TG25", "TG35", "1X2OU15", "1X2OU25",
            "1X2OU35", "1X2OU45", "1X2OU55", "CS", "HS", "DCH", "H1X2", "1X2G",
            "DR", "FTS", "HGG", "HX1", "HX2", "MG", "T1G", "T1OU15", "T2G",
            "T2OU15", "TFG", "TG", "TGOE"
        ]
        
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        
        self.known_timestamps = set()
        self.consecutive_failures = 0
        self.max_consecutive_failures = 5
        self.last_successful_request = datetime.now()
    
    def make_request(self, params: dict) -> dict:
        """Make API request with better error handling"""
        try:
            self.logger.debug(f"Making request with params: {params}")
            
            response = self.session.get(
                self.base_url,
                params=params,
                timeout=15,
                verify=False
            )
            response.raise_for_status()
            
            self.consecutive_failures = 0
            self.last_successful_request = datetime.now()
            return response.json()
            
        except requests.exceptions.Timeout:
            self.logger.warning("Request timeout")
            self.consecutive_failures += 1
            return None
        except requests.exceptions.ConnectionError as e:
            self.logger.warning(f"Connection error: {e}")
            self.consecutive_failures += 1
            return None
        except Exception as e:
            self.logger.error(f"Request failed: {e}")
            self.consecutive_failures += 1
            return None
    
    def get_timestamps(self, start_period: str) -> list:
        """Get available timestamps from schedule"""
        params = {
            "competition_id": "1",
            "period": start_period,
            "level": "3",
            "platform": "desktop",
            "view": "odileague",
            "resource": "virtuals"
        }
        
        data = self.make_request(params)
        if data and data.get("status_code") == 200:
            periods = data.get("data", {}).get("periods", [])
            if periods:
                self.logger.info(f"Found {len(periods)} timestamps")
                return periods
        return []
    
    def fetch_market_data(self, period: str, market: str) -> dict:
        """Fetch odds for a specific market"""
        if self.consecutive_failures >= self.max_consecutive_failures:
            self.logger.warning(f"Too many failures ({self.consecutive_failures}). Waiting 30 seconds...")
            time.sleep(30)
            self.consecutive_failures = 0
        
        params = {
            "competition_id": "1",
            "period": period,
            "sub_type_id": market,
            "level": "4",
            "platform": "desktop",
            "view": "odileague",
            "resource": "virtuals"
        }
        
        return self.make_request(params)
    
    def is_valid_timestamp(self, start_time: str) -> bool:
        """Check if timestamp is valid (not too far in the past)"""
        try:
            match_time = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
            now = datetime.now()
            
            # Allow timestamps up to 5 minutes in the past
            time_diff = (match_time - now).total_seconds()
            return time_diff > -300  # 5 minutes = 300 seconds
        except:
            return False
    
    def extract_odds_values(self, market_data: dict) -> dict:
        """
        Extract actual odds values from market data
        Returns a dictionary with outcome names as keys and odds as values
        """
        odds_values = {}
        
        if not isinstance(market_data, dict):
            return odds_values
        
        # Case 1: Direct outcomes array
        if "outcomes" in market_data and isinstance(market_data["outcomes"], list):
            for outcome in market_data["outcomes"]:
                if isinstance(outcome, dict):
                    # Try different fields where odds might be stored
                    odd_value = (
                        outcome.get("odd_value") or 
                        outcome.get("odds") or 
                        outcome.get("price") or 
                        outcome.get("value")
                    )
                    
                    # Get outcome name
                    outcome_name = (
                        outcome.get("outcome_name") or 
                        outcome.get("name") or 
                        outcome.get("outcome_key") or 
                        outcome.get("key")
                    )
                    
                    if outcome_name and odd_value:
                        # Clean the name for use as a key
                        clean_name = outcome_name.lower().replace(" ", "_")
                        odds_values[clean_name] = str(odd_value)
        
        # Case 2: Markets array (nested structure)
        elif "markets" in market_data and isinstance(market_data["markets"], list):
            for market in market_data["markets"]:
                if isinstance(market, dict) and "outcomes" in market:
                    market_name = market.get("sub_type_id") or market.get("odd_type") or "unknown"
                    
                    for outcome in market["outcomes"]:
                        if isinstance(outcome, dict):
                            odd_value = (
                                outcome.get("odd_value") or 
                                outcome.get("odds") or 
                                outcome.get("price")
                            )
                            
                            outcome_name = (
                                outcome.get("outcome_name") or 
                                outcome.get("name") or 
                                outcome.get("outcome_key")
                            )
                            
                            if outcome_name and odd_value:
                                clean_name = f"{market_name}_{outcome_name}".lower().replace(" ", "_")
                                odds_values[clean_name] = str(odd_value)
        
        return odds_values
    
    def find_next_valid_period(self) -> str:
        """Find the next valid period to check"""
        now = datetime.now()
        
        # Check next 30 minutes in 2-minute increments
        for minutes in range(0, 31, 2):
            check_time = now + timedelta(minutes=minutes)
            check_time = check_time.replace(second=0, microsecond=0)
            period_str = check_time.strftime("%Y-%m-%d %H:%M:00")
            
            periods = self.get_timestamps(period_str)
            if periods:
                valid_periods = [p for p in periods if self.is_valid_timestamp(p.get("start_time", ""))]
                if valid_periods:
                    self.logger.info(f"Found valid period at {period_str}")
                    return period_str
        
        # If nothing found, return current time rounded to nearest even minute
        minute = now.minute
        if minute % 2 != 0:
            minute += 1
        base_time = now.replace(minute=minute % 60, second=0, microsecond=0)
        if minute >= 60:
            base_time += timedelta(hours=1)
            base_time = base_time.replace(minute=0)
        
        return base_time.strftime("%Y-%m-%d %H:%M:00")
    
    def save_market_specific_csv(self, market_name: str, all_matches_data: list, timestamp: str):
        """
        Save market-specific odds to a separate CSV file with actual odds values
        """
        if not all_matches_data:
            return
        
        # Create filename for this market
        safe_market = market_name.replace('/', '_').replace('\\', '_')
        csv_file = self.dirs['odds_csv'] / f"market_{safe_market}_{timestamp}.csv"
        
        # Collect all possible outcome columns
        all_outcomes = set()
        for match_data in all_matches_data:
            if match_data['odds']:
                all_outcomes.update(match_data['odds'].keys())
        
        # Sort outcomes for consistent column order
        sorted_outcomes = sorted(all_outcomes)
        
        # Define columns
        columns = ['match_id', 'home_team', 'away_team', 'start_time'] + sorted_outcomes
        
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            
            for match_data in all_matches_data:
                row = {
                    'match_id': match_data['match_id'],
                    'home_team': match_data['home_team'],
                    'away_team': match_data['away_team'],
                    'start_time': match_data['start_time']
                }
                # Add odds values
                row.update(match_data['odds'])
                writer.writerow(row)
        
        self.logger.info(f"  ✓ Saved market CSV: {csv_file.name} with {len(all_matches_data)} matches")
    
    def save_combined_csv(self, all_matches_data: list, timestamp: str):
        """
        Save a combined CSV with all markets in a flattened format
        """
        if not all_matches_data:
            return
        
        csv_file = self.dirs['csv_exports'] / f"odds_combined_{timestamp}.csv"
        
        # Collect all possible columns (match info + all odds fields)
        all_fields = set()
        for match_data in all_matches_data:
            if match_data['odds']:
                all_fields.update(match_data['odds'].keys())
        
        sorted_fields = sorted(all_fields)
        columns = ['timestamp', 'match_id', 'home_team', 'away_team', 'start_time'] + sorted_fields
        
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            
            for match_data in all_matches_data:
                row = {
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'match_id': match_data['match_id'],
                    'home_team': match_data['home_team'],
                    'away_team': match_data['away_team'],
                    'start_time': match_data['start_time']
                }
                # Add odds values
                row.update(match_data['odds'])
                writer.writerow(row)
        
        self.logger.info(f"  ✓ Saved combined CSV: {csv_file.name} with {len(all_matches_data)} matches")
    
    def save_human_readable_summary(self, all_matches_data: list, timestamp: str, period_info: dict):
        """
        Save a human-readable text summary with actual odds
        """
        if not all_matches_data:
            return
        
        summary_file = self.dirs['summaries_odds'] / f"odds_summary_{timestamp}.txt"
        
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("ODDS SCRAPER SUMMARY\n")
            f.write("="*80 + "\n\n")
            
            f.write(f"Scrape Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Period: {period_info.get('start_time', 'Unknown')}\n")
            f.write(f"Round ID: {period_info.get('round_id', 'Unknown')}\n")
            f.write(f"Total Matches: {len(all_matches_data)}\n\n")
            
            for match_data in all_matches_data:
                f.write("-"*60 + "\n")
                f.write(f"Match: {match_data['home_team']} vs {match_data['away_team']}\n")
                f.write(f"Match ID: {match_data['match_id']}\n")
                f.write(f"Start Time: {match_data['start_time']}\n")
                f.write("Odds:\n")
                
                if match_data['odds']:
                    for outcome, odds in sorted(match_data['odds'].items()):
                        f.write(f"  {outcome}: {odds}\n")
                else:
                    f.write("  No odds data available\n")
                f.write("\n")
            
            f.write("="*80 + "\n")
        
        self.logger.info(f"  ✓ Saved summary: {summary_file.name}")
    
    def process_timestamp(self, period_info: dict):
        """Process a single timestamp and extract actual odds"""
        start_time = period_info.get("start_time")
        round_id = period_info.get("round_id")
        
        if not start_time or not round_id:
            self.logger.warning(f"Invalid period info: {period_info}")
            return
        
        # Skip if too old
        if not self.is_valid_timestamp(start_time):
            self.logger.debug(f"Skipping old timestamp: {start_time}")
            return
        
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"Processing odds for timestamp: {start_time} (Round: {round_id})")
        self.logger.info(f"{'='*60}")
        
        # Store matches data with actual odds
        matches_dict = {}  # Key: match_id, Value: match info with odds
        market_specific_data = {}  # Key: market, Value: list of matches with odds for that market
        
        successful_markets = 0
        failed_markets = 0
        
        # Fetch each market
        for market in self.markets:
            if not self.running:
                break
            
            self.logger.info(f"  Fetching {market}...")
            data = self.fetch_market_data(start_time, market)
            
            if data and data.get("status_code") == 200:
                matches = data.get("data", {}).get("matches", [])
                
                if matches:
                    for match in matches:
                        match_id = match.get("parent_match_id")
                        if not match_id:
                            continue
                        
                        # Initialize match if not seen before
                        if match_id not in matches_dict:
                            matches_dict[match_id] = {
                                "match_id": match_id,
                                "round_id": match.get("round_id", round_id),
                                "home_team": match.get("home_team", ""),
                                "away_team": match.get("away_team", ""),
                                "start_time": match.get("start_time", start_time),
                                "end_time": match.get("end_time", ""),
                                "competition_id": match.get("competition_id", "1"),
                                "odds": {}  # Will store all odds for this match
                            }
                        
                        # Extract actual odds values for this market
                        odds_values = self.extract_odds_values(match)
                        
                        if odds_values:
                            # Store in main match dict
                            for outcome, value in odds_values.items():
                                # Create a unique key combining market and outcome
                                odds_key = f"{market}_{outcome}"
                                matches_dict[match_id]["odds"][odds_key] = value
                            
                            # Store in market-specific data
                            if market not in market_specific_data:
                                market_specific_data[market] = []
                            
                            # Create a simplified version for market-specific CSV
                            market_match_data = {
                                'match_id': match_id,
                                'home_team': match.get("home_team", ""),
                                'away_team': match.get("away_team", ""),
                                'start_time': match.get("start_time", start_time),
                                'odds': odds_values
                            }
                            market_specific_data[market].append(market_match_data)
                    
                    successful_markets += 1
                    self.logger.info(f"  ✓ {market}: {len(matches)} matches, odds extracted")
                else:
                    failed_markets += 1
                    self.logger.debug(f"  - {market}: No matches")
            else:
                failed_markets += 1
                self.logger.debug(f"  ✗ {market}: Failed")
            
            # Small delay between requests
            time.sleep(0.5)
        
        # Save data if we found any matches
        if matches_dict:
            timestamp_id = datetime.now().strftime("%Y%m%d_%H%M%S")
            all_matches_list = list(matches_dict.values())
            
            self.logger.info(f"\nSaving odds data for {len(all_matches_list)} matches...")
            
            # 1. Save market-specific CSVs with actual odds
            for market, matches_data in market_specific_data.items():
                if matches_data:
                    self.save_market_specific_csv(market, matches_data, timestamp_id)
            
            # 2. Save combined CSV with all odds
            self.save_combined_csv(all_matches_list, timestamp_id)
            
            # 3. Save human-readable summary
            self.save_human_readable_summary(all_matches_list, timestamp_id, period_info)
            
            # 4. Save to JSON (detailed)
            json_file = self.dirs['odds_json'] / f"odds_{timestamp_id}.json"
            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'period': period_info,
                    'scrape_time': datetime.now().isoformat(),
                    'matches': all_matches_list,
                    'statistics': {
                        'total_matches': len(all_matches_list),
                        'successful_markets': successful_markets,
                        'failed_markets': failed_markets,
                        'total_markets': len(self.markets)
                    }
                }, f, indent=2, ensure_ascii=False)
            
            # 5. Save to database
            odds_count = 0
            for match_data in all_matches_list:
                for odds_key, odds_value in match_data['odds'].items():
                    # Parse market and outcome from the key
                    parts = odds_key.split('_', 1)
                    market_name = parts[0] if parts else 'unknown'
                    
                    odds_db_data = {
                        'match_id': match_data['match_id'],
                        'round_id': match_data['round_id'],
                        'home_team': match_data['home_team'],
                        'away_team': match_data['away_team'],
                        'start_time': match_data['start_time'],
                        'market_name': market_name,
                        'odds': {odds_key: odds_value},  # Store individual odds
                        'timestamp_captured': datetime.now().isoformat()
                    }
                    self.db.save_odds(odds_db_data, self.session_id)
                    odds_count += 1
            
            self.logger.info(f"\n✓ Saved {len(all_matches_list)} matches with {odds_count} individual odds")
            self.logger.info(f"  Markets: {successful_markets} successful, {failed_markets} failed")
            self.logger.info(f"  Files saved in:")
            self.logger.info(f"    - CSV (market-specific): {self.dirs['odds_csv']}")
            self.logger.info(f"    - CSV (combined): {self.dirs['csv_exports']}")
            self.logger.info(f"    - JSON: {self.dirs['odds_json']}")
            self.logger.info(f"    - Summary: {self.dirs['summaries_odds']}")
        else:
            self.logger.info(f"No matches found for timestamp {start_time}")
    
    def run(self):
        """Main run loop"""
        self.print_directory_structure()
        self.start_session()
        self.running = True
        
        # Find initial period to check
        current_period = self.find_next_valid_period()
        self.logger.info(f"Starting with period: {current_period}")
        
        # Get initial timestamps
        periods = self.get_timestamps(current_period)
        
        if periods:
            valid_periods = [p for p in periods if self.is_valid_timestamp(p.get("start_time", ""))]
            self.logger.info(f"Found {len(valid_periods)} valid timestamps")
            
            for period in valid_periods:
                if not self.running:
                    break
                start_time = period.get("start_time")
                if start_time and start_time not in self.known_timestamps:
                    self.known_timestamps.add(start_time)
                    self.process_timestamp(period)
                    time.sleep(2)
        else:
            self.logger.warning("No timestamps found initially")
        
        # Continuous monitoring
        scan_count = 0
        while self.running:
            scan_count += 1
            self.logger.info(f"\n{'='*60}")
            self.logger.info(f"Odds Scanner - Scan #{scan_count}")
            self.logger.info(f"{'='*60}")
            self.logger.info(f"Waiting 2 minutes until next scan...")
            
            # Wait with heartbeat
            for i in range(120, 0, -1):
                if not self.running:
                    break
                if i % 30 == 0:  # Log every 30 seconds
                    self.logger.info(f"  Next scan in {i} seconds...")
                time.sleep(1)
            
            if not self.running:
                break
            
            # Check for new timestamps
            self.logger.info(f"Scan #{scan_count}: Checking for new timestamps")
            current_period = self.find_next_valid_period()
            current_periods = self.get_timestamps(current_period)
            
            if current_periods:
                new_timestamps = []
                for period in current_periods:
                    start_time = period.get("start_time")
                    if (start_time and 
                        start_time not in self.known_timestamps and 
                        self.is_valid_timestamp(start_time)):
                        new_timestamps.append(period)
                        self.known_timestamps.add(start_time)
                
                if new_timestamps:
                    self.logger.info(f"Found {len(new_timestamps)} new timestamps!")
                    for period in new_timestamps:
                        if not self.running:
                            break
                        self.process_timestamp(period)
                        time.sleep(2)
                else:
                    self.logger.info("No new timestamps found")
            else:
                self.logger.warning("No periods returned from API")