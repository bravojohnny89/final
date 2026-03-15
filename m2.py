# integrated_m2.py
import requests
import time
import json
import csv
from datetime import datetime, timedelta
from collections import defaultdict
from base_scraper import BaseScraper

class IntegratedLiveMatchMonitor(BaseScraper):
    """Integrated live match monitor"""
    
    def __init__(self):
        super().__init__("live_match_monitor", "test_data")
        self.base_url = "https://odibets.com/pxy/virtuals"
        self.competition_id = "1"
        self.match_duration = 35
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Referer': 'https://odibets.com/',
            'Origin': 'https://odibets.com'
        })
        
        # Tracking
        self.notified_goals = set()
        self.current_match_data = {}
    
    def check_timestamp_exists(self, timestamp: str) -> bool:
        """Check if matches exist for timestamp"""
        try:
            params = {
                'competition_id': self.competition_id,
                'period': timestamp,
                'level': '3',
                'platform': 'desktop',
                'view': 'odileague',
                'resource': 'virtuals'
            }
            response = self.session.get(self.base_url, params=params, timeout=5)
            data = response.json()
            
            if data.get('status_code') == 200:
                matches = data.get('data', {}).get('matches', [])
                return len(matches) > 0
            return False
        except Exception as e:
            self.logger.debug(f"Error checking timestamp {timestamp}: {e}")
            return False
    
    def get_match_status(self, timestamp: str) -> tuple:
        """Get match status"""
        try:
            params = {
                'competition_id': self.competition_id,
                'period': timestamp,
                'level': '3',
                'platform': 'desktop',
                'view': 'odileague',
                'resource': 'virtuals'
            }
            response = self.session.get(self.base_url, params=params, timeout=5)
            data = response.json()
            
            if data.get('status_code') == 200:
                matches = data.get('data', {}).get('matches', [])
                if matches:
                    all_finished = all(m.get('status') == 3 for m in matches)
                    any_live = any(m.get('status') == 1 for m in matches)
                    return (any_live, all_finished, data)
            return (False, False, None)
        except Exception as e:
            self.logger.error(f"Error getting match status: {e}")
            return (False, False, None)
    
    def fetch_live_matches(self, timestamp: str):
        """Fetch detailed live match data"""
        try:
            params = {
                'competition_id': self.competition_id,
                'tab': 'live',
                'period': timestamp,
                'level': '5',
                'platform': 'desktop',
                'auto': 'true',
                'view': 'odileague',
                'resource': 'virtuals'
            }
            response = self.session.get(self.base_url, params=params, timeout=5)
            return response.json()
        except Exception as e:
            self.logger.error(f"Error fetching live matches: {e}")
            return None
    
    def find_next_match(self) -> str:
        """Find the next available match timestamp"""
        self.logger.info("Looking for next match...")
        
        for minutes in range(0, 31):
            check_time = datetime.now() + timedelta(minutes=minutes)
            check_time = check_time.replace(second=0, microsecond=0)
            timestamp = check_time.strftime("%Y-%m-%d %H:%M:00")
            
            if self.check_timestamp_exists(timestamp):
                seconds_until = (check_time - datetime.now()).total_seconds()
                self.logger.info(f"Found match at {timestamp[11:16]} (in {int(seconds_until)}s)")
                return timestamp
        
        self.logger.warning("No matches found in next 30 minutes")
        return None
    
    def save_match_data(self, timestamp: str, live_data: dict):
        """Save match data to files and database"""
        if not live_data or live_data.get('status_code') != 200:
            return
        
        data = live_data.get('data', {})
        matches = data.get('matches', [])
        halftime = data.get('half_time', [])
        
        if not matches:
            return
        
        export_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        total_goals = 0
        
        # Save to CSV
        csv_file = self.dirs['live_match_csv'] / f"{export_id}.csv"
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Match ID', 'Home Team', 'Away Team', 'Final Score', 'Half Time Score', 'Goals', 'Status'])
            
            for match in matches:
                match_id = match.get('parent_match_id', '')
                result = match.get('result', '0:0')
                
                ht_data = next((h for h in halftime if h.get('ParentMatchID') == match_id), None)
                ht_score = ht_data.get('HtScore', 'N/A') if ht_data else 'N/A'
                scoring_time = ht_data.get('ScoringTime', '') if ht_data else ''
                
                goals_list = []
                if scoring_time:
                    for event in scoring_time.split(','):
                        event = event.strip()
                        if event:
                            if event.endswith(':h'):
                                minute = event[:-2]
                                goals_list.append(f"{minute}' (Home)")
                            elif event.endswith(':a'):
                                minute = event[:-2]
                                goals_list.append(f"{minute}' (Away)")
                
                goals_str = '; '.join(goals_list) if goals_list else 'None'
                
                try:
                    h, a = map(int, result.split(':'))
                    total_goals += h + a
                except:
                    pass
                
                writer.writerow([
                    match_id, match.get('home_team', ''), match.get('away_team', ''),
                    result, ht_score, goals_str,
                    'Finished' if match.get('status') == 3 else 'Live'
                ])
        
        # Save to JSON
        json_file = self.dirs['live_match_json'] / f"{export_id}.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(live_data, f, indent=2)
        
        # Save to database
        for match in matches:
            match_id = match.get('parent_match_id')
            ht_data = next((h for h in halftime if h.get('ParentMatchID') == match_id), None)
            
            # Parse goals
            goals = []
            if ht_data and ht_data.get('ScoringTime'):
                scoring_time = ht_data.get('ScoringTime', '')
                for event in scoring_time.split(','):
                    event = event.strip()
                    if event:
                        if event.endswith(':h'):
                            minute = event[:-2]
                            goals.append({
                                'minute': minute,
                                'team_name': match.get('home_team'),
                                'team_type': 'home',
                                'goal_time': datetime.now().isoformat()
                            })
                        elif event.endswith(':a'):
                            minute = event[:-2]
                            goals.append({
                                'minute': minute,
                                'team_name': match.get('away_team'),
                                'team_type': 'away',
                                'goal_time': datetime.now().isoformat()
                            })
            
            match_data = {
                'match_id': match_id,
                'round_id': match.get('round_id'),
                'home_team': match.get('home_team'),
                'away_team': match.get('away_team'),
                'start_time': timestamp,
                'end_time': datetime.now().isoformat(),
                'competition_id': self.competition_id,
                'final_score': match.get('result'),
                'half_time_score': ht_data.get('HtScore') if ht_data else None,
                'status': 'finished' if match.get('status') == 3 else 'live',
                'goals': goals
            }
            
            self.db.save_live_match(match_data, self.session_id)
        
        self.logger.info(f"Saved match data: {export_id} - {len(matches)} matches, {total_goals} goals")
    
    def monitor_live_match(self, timestamp: str):
        """Monitor a live match"""
        self.logger.info(f"Monitoring match at {timestamp[11:16]}")
        live_start = time.time()
        data_saved = False
        
        while time.time() - live_start < self.match_duration + 5:
            live_data = self.fetch_live_matches(timestamp)
            
            if live_data and live_data.get('status_code') == 200:
                matches = live_data.get('data', {}).get('matches', [])
                
                if not data_saved:
                    all_finished = all(m.get('status') == 3 for m in matches) if matches else False
                    if all_finished or (time.time() - live_start > self.match_duration):
                        self.save_match_data(timestamp, live_data)
                        data_saved = True
            
            time.sleep(1)
        
        self.logger.info("Match finished!")
    
    def run(self):
        """Main run loop"""
        self.print_directory_structure()
        self.start_session()
        self.running = True
        
        try:
            while self.running:
                next_match = self.find_next_match()
                
                if not next_match:
                    self.logger.info("No matches found. Checking again in 60 seconds...")
                    time.sleep(60)
                    continue
                
                # Wait for match to go live
                while self.running:
                    is_live, is_finished, _ = self.get_match_status(next_match)
                    
                    if is_finished:
                        self.logger.info(f"Match at {next_match[11:16]} already finished")
                        break
                    
                    if is_live:
                        self.monitor_live_match(next_match)
                        break
                    
                    time.sleep(1)
        
        except KeyboardInterrupt:
            self.stop()