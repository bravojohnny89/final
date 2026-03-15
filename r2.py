# integrated_r2.py
import requests
import json
import time
import csv
from datetime import datetime, timedelta
import hashlib
from pathlib import Path
from base_scraper import BaseScraper

class IntegratedResultsScraper(BaseScraper):
    """Integrated results scraper"""
    
    def __init__(self):
        super().__init__("results_scraper", "test_data")
        self.base_url = "https://odibets.com/pxy/virtuals"
        
        self.headers = {
            'authority': 'odibets.com',
            'accept': 'application/json, text/plain, */*',
            'accept-encoding': 'gzip, deflate, br, zstd',
            'accept-language': 'en-US,en;q=0.9',
            'authorization': 'Bearer',
            'content-type': 'application/json',
            'referer': 'https://odibets.com/odileague',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'x-odi-key': 'OTlMzIjM2IzN3EjK1QTMqUWbvJHaDpyc39GZul2VqATdxcWMmNTZ4ATMnp2MuN2aiF3ct9mckTE='
        }
        
        self.base_params = {
            'competition_id': '1',
            'tab': 'results',
            'level': '2',
            'platform': 'desktop',
            'view': 'odileague',
            'resource': 'virtuals'
        }
        
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        
        # Tracking
        self.tracking_file = self.dirs['admin'] / 'results_tracking.json'
        self.seen_data = self.load_seen_data()
    
    def load_seen_data(self) -> dict:
        """Load tracking data"""
        if self.tracking_file.exists():
            try:
                with open(self.tracking_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return {
                        'seen_match_ids': set(data.get('seen_match_ids', [])),
                        'seen_rounds': set(data.get('seen_rounds', [])),
                        'match_fingerprints': data.get('match_fingerprints', {}),
                        'last_period_checked': data.get('last_period_checked'),
                        'total_api_calls': data.get('total_api_calls', 0),
                        'total_cycles': data.get('total_cycles', 0)
                    }
            except Exception as e:
                self.logger.error(f"Error loading tracking: {e}")
        
        return {
            'seen_match_ids': set(),
            'seen_rounds': set(),
            'match_fingerprints': {},
            'last_period_checked': None,
            'total_api_calls': 0,
            'total_cycles': 0
        }
    
    def save_seen_data(self):
        """Save tracking data"""
        try:
            serializable = {
                'seen_match_ids': list(self.seen_data['seen_match_ids']),
                'seen_rounds': list(self.seen_data['seen_rounds']),
                'match_fingerprints': self.seen_data['match_fingerprints'],
                'last_period_checked': self.seen_data['last_period_checked'],
                'total_api_calls': self.seen_data['total_api_calls'],
                'total_cycles': self.seen_data['total_cycles']
            }
            with open(self.tracking_file, 'w', encoding='utf-8') as f:
                json.dump(serializable, f, indent=2)
        except Exception as e:
            self.logger.error(f"Error saving tracking: {e}")
    
    def create_match_fingerprint(self, match: dict, round_data: dict) -> str:
        """Create unique fingerprint for match"""
        data = f"{match.get('parent_match_id')}_{match.get('result')}_{round_data.get('start_time')}"
        return hashlib.md5(data.encode()).hexdigest()
    
    def make_api_call(self, period_time: datetime = None) -> dict:
        """Make API call"""
        params = self.base_params.copy()
        
        if period_time:
            period_str = period_time.strftime('%Y-%m-%d %H:%M:%S')
        else:
            period_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        params['period'] = period_str
        
        try:
            self.logger.info(f"Fetching results for {period_str}")
            self.seen_data['total_api_calls'] += 1
            
            response = self.session.get(
                self.base_url,
                params=params,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                self.logger.error(f"API call failed: {response.status_code}")
                return None
                
        except Exception as e:
            self.logger.error(f"Request error: {e}")
            return None
    
    def parse_result(self, result: str) -> tuple:
        """Parse result string into scores"""
        if result and '-' in result:
            parts = result.split('-')
            if len(parts) == 2:
                return parts[0].strip(), parts[1].strip()
        return None, None
    
    def extract_new_results(self, data: dict) -> tuple:
        """Extract new results from API response"""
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
        periods_set = set()
        
        for round_data in results:
            round_time = round_data.get('start_time', '')
            round_id = round_data.get('round_id', '')
            season_id = round_data.get('season_id', '')
            
            if round_time:
                periods_set.add(round_time)
            
            if 'matches' in round_data:
                for match in round_data['matches']:
                    stats['total_matches'] += 1
                    match_id = match.get('parent_match_id')
                    
                    if not match_id:
                        continue
                    
                    current_fingerprint = self.create_match_fingerprint(match, round_data)
                    
                    if match_id in self.seen_data['seen_match_ids']:
                        old_fingerprint = self.seen_data['match_fingerprints'].get(match_id)
                        if old_fingerprint != current_fingerprint:
                            stats['updated_matches'] += 1
                            enriched_match = {
                                **match,
                                'round_id': round_id,
                                'round_start_time': round_time,
                                'season_id': season_id,
                                'scraped_at': datetime.now().isoformat(),
                                'update_type': 'updated'
                            }
                            new_matches.append(enriched_match)
                            self.seen_data['match_fingerprints'][match_id] = current_fingerprint
                        else:
                            stats['skipped_duplicates'] += 1
                    else:
                        stats['new_matches'] += 1
                        enriched_match = {
                            **match,
                            'round_id': round_id,
                            'round_start_time': round_time,
                            'season_id': season_id,
                            'scraped_at': datetime.now().isoformat(),
                            'update_type': 'new'
                        }
                        new_matches.append(enriched_match)
                        self.seen_data['seen_match_ids'].add(match_id)
                        self.seen_data['match_fingerprints'][match_id] = current_fingerprint
                        self.seen_data['seen_rounds'].add(f"{season_id}_{round_id}")
        
        stats['periods_covered'] = list(periods_set)
        
        if results:
            self.seen_data['last_period_checked'] = results[0].get('start_time')
        
        return new_matches, stats
    
    def save_results(self, matches: list, stats: dict, cycle_number: int):
        """Save results to files and database"""
        if not matches:
            return
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # Save to CSV
        csv_file = self.dirs['results_csv'] / f"{timestamp}.csv"
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Match ID', 'Home Team', 'Away Team', 'Result', 
                           'Home Score', 'Away Score', 'Round ID', 'Update Type'])
            
            for match in matches:
                home_score, away_score = self.parse_result(match.get('result', ''))
                writer.writerow([
                    match.get('parent_match_id'),
                    match.get('home_team'),
                    match.get('away_team'),
                    match.get('result'),
                    home_score,
                    away_score,
                    match.get('round_id'),
                    match.get('update_type')
                ])
        
        # Save to JSON
        json_file = self.dirs['results_json'] / f"{timestamp}.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': timestamp,
                'cycle': cycle_number,
                'stats': stats,
                'matches': matches
            }, f, indent=2)
        
        # Save to database
        for match in matches:
            home_score, away_score = self.parse_result(match.get('result', ''))
            
            result_data = {
                'match_id': match.get('parent_match_id'),
                'parent_match_id': match.get('parent_match_id'),
                'home_team': match.get('home_team'),
                'away_team': match.get('away_team'),
                'result': match.get('result'),
                'home_score': home_score,
                'away_score': away_score,
                'round_id': match.get('round_id'),
                'round_start_time': match.get('round_start_time'),
                'season_id': match.get('season_id'),
                'update_type': match.get('update_type'),
                'match_status': 'completed' if match.get('result') else 'scheduled',
                'scraped_at': match.get('scraped_at')
            }
            self.db.save_result(result_data, self.session_id)
        
        # Save summary
        summary_file = self.dirs['summaries_results'] / f"cycle_{cycle_number:04d}_{timestamp}.txt"
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write(f"CYCLE #{cycle_number} SUMMARY\n")
            f.write("="*50 + "\n")
            f.write(f"Timestamp: {timestamp}\n")
            f.write(f"New Matches: {stats['new_matches']}\n")
            f.write(f"Updated Matches: {stats['updated_matches']}\n")
            f.write(f"Total Matches Processed: {stats['total_matches']}\n")
            f.write(f"Periods Covered: {len(stats['periods_covered'])}\n")
            f.write("="*50 + "\n")
        
        self.logger.info(f"Saved {len(matches)} results (New: {stats['new_matches']}, Updated: {stats['updated_matches']})")
    
    def run(self):
        """Main run loop"""
        self.print_directory_structure()
        self.start_session()
        self.running = True
        
        cycle_count = 0
        
        try:
            while self.running:
                cycle_count += 1
                self.seen_data['total_cycles'] += 1
                
                self.logger.info(f"\nCycle #{cycle_count}")
                
                data = self.make_api_call()
                
                if data:
                    new_matches, stats = self.extract_new_results(data)
                    
                    if new_matches:
                        self.save_results(new_matches, stats, cycle_count)
                    else:
                        self.logger.info("No new or updated matches")
                
                self.save_seen_data()
                
                # Wait 2 minutes
                self.logger.info("Waiting 2 minutes...")
                for _ in range(120):
                    if not self.running:
                        break
                    time.sleep(1)
                    
        except KeyboardInterrupt:
            self.stop()