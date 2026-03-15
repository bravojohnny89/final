# integrated_s2.py
import requests
import json
import time
import csv
from datetime import datetime
from pathlib import Path
from base_scraper import BaseScraper
import urllib3

# Disable SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class IntegratedStandingsScraper(BaseScraper):
    """Integrated standings scraper - updates records instead of inserting new ones"""
    
    def __init__(self):
        super().__init__("standings_scraper", "test_data")
        self.base_url = "https://odibets.com/pxy/virtuals"
        
        self.headers = {
            'accept': 'application/json, text/plain, */*',
            'accept-encoding': 'gzip, deflate, br, zstd',
            'accept-language': 'en-US,en;q=0.9',
            'authorization': 'Bearer',
            'content-type': 'application/json',
            'referer': 'https://odibets.com/odileague',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'x-odi-key': 'OTlM5kTO2IzN3EjK1QTMqUWbvJHaDpyc39GZul2VqATdxcWMmNTZ4ATMnp2MuN2aiF3ct9mckTk='
        }
        
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        
        self.max_retries = 3
        self.timeout = 10
        self.previous_standings = {}  # Track previous points to detect changes
    
    def get_current_standings(self) -> dict:
        """Fetch current standings"""
        params = {
            'competition_id': '1',
            'tab': 'standings',
            'period': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'level': '2',
            'platform': 'desktop',
            'view': 'odileague',
            'resource': 'virtuals'
        }
        
        for attempt in range(self.max_retries):
            try:
                self.logger.info(f"Fetching standings (attempt {attempt + 1})")
                
                response = self.session.get(
                    self.base_url,
                    params=params,
                    timeout=self.timeout,
                    verify=False
                )
                response.raise_for_status()
                return response.json()
                
            except requests.exceptions.Timeout:
                self.logger.warning(f"Attempt {attempt + 1} timed out")
                if attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)
            except requests.exceptions.ConnectionError as e:
                self.logger.warning(f"Attempt {attempt + 1} connection error: {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)
            except Exception as e:
                self.logger.error(f"Attempt {attempt + 1} failed: {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)
        
        return None
    
    def parse_standings(self, data: dict) -> list:
        """Extract standings from API response"""
        if data and 'data' in data and 'standings' in data['data']:
            standings = data['data']['standings']
            if standings:
                return standings
        return []
    
    def detect_changes(self, new_standings: list) -> dict:
        """Detect which teams have changed points"""
        changes = {
            'updated_teams': [],
            'points_changes': []
        }
        
        for team in new_standings:
            team_id = team.get('team_id')
            new_points = int(team.get('points', 0))
            
            if team_id in self.previous_standings:
                old_points = self.previous_standings[team_id]
                if old_points != new_points:
                    changes['updated_teams'].append({
                        'team_id': team_id,
                        'team_name': team.get('team_name'),
                        'old_points': old_points,
                        'new_points': new_points,
                        'change': new_points - old_points
                    })
                    changes['points_changes'].append(new_points - old_points)
            
            # Update previous standings
            self.previous_standings[team_id] = new_points
        
        return changes
    
    def save_standings_csv(self, standings: list, timestamp: str):
        """Save current standings to CSV (overwrites previous file)"""
        csv_file = self.dirs['standings_csv'] / f"current_standings.csv"
        
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Position', 'Team ID', 'Team Name', 'Points', 'Form', 
                           'Wins', 'Draws', 'Losses', 'Matches Played', 'Last Updated'])
            
            for pos, team in enumerate(standings, start=1):
                team_form = team.get('team_form', '')
                wins = team_form.count('W')
                draws = team_form.count('D')
                losses = team_form.count('L')
                matches_played = wins + draws + losses
                
                writer.writerow([
                    pos,
                    team.get('team_id'),
                    team.get('team_name'),
                    team.get('points'),
                    team_form,
                    wins,
                    draws,
                    losses,
                    matches_played,
                    datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                ])
        
        # Also save timestamped version for history
        history_file = self.dirs['standings_csv'] / f"standings_{timestamp}.csv"
        with open(history_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Position', 'Team ID', 'Team Name', 'Points', 'Form'])
            for pos, team in enumerate(standings, start=1):
                writer.writerow([
                    pos,
                    team.get('team_id'),
                    team.get('team_name'),
                    team.get('points'),
                    team.get('team_form')
                ])
        
        return csv_file, history_file
    
    def save_standings_json(self, standings: list, data: dict, timestamp: str):
        """Save standings to JSON"""
        json_file = self.dirs['standings_json'] / f"standings_{timestamp}.json"
        
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': timestamp,
                'standings': standings,
                'metadata': data.get('data', {}).get('meta', {}),
                'export_time': datetime.now().isoformat()
            }, f, indent=2, ensure_ascii=False)
        
        return json_file
    
    def save_standings_summary(self, standings: list, changes: dict, timestamp: str):
        """Save a summary highlighting changes"""
        summary_file = self.dirs['summaries_standings'] / f"standings_summary_{timestamp}.txt"
        
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("STANDINGS UPDATE SUMMARY\n")
            f.write("="*80 + "\n\n")
            
            f.write(f"Update Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Total Teams: {len(standings)}\n\n")
            
            # Show teams that changed
            if changes['updated_teams']:
                f.write("TEAMS WITH POINTS CHANGES:\n")
                f.write("-"*60 + "\n")
                for team in changes['updated_teams']:
                    f.write(f"  {team['team_name']}: {team['old_points']} → {team['new_points']} ")
                    if team['change'] > 0:
                        f.write(f"(+{team['change']})\n")
                    else:
                        f.write(f"({team['change']})\n")
                f.write("\n")
            
            # Current Top 5
            f.write("CURRENT TOP 5:\n")
            f.write("-"*60 + "\n")
            for pos, team in enumerate(standings[:5], start=1):
                f.write(f"{pos:2}. {team['team_name']:<30} {team['points']:3} pts ({team.get('team_form', '')})\n")
            
            f.write("\n")
            
            # Bottom 5
            f.write("BOTTOM 5:\n")
            f.write("-"*60 + "\n")
            for pos, team in enumerate(standings[-5:], start=len(standings)-4):
                f.write(f"{pos:2}. {team['team_name']:<30} {team['points']:3} pts ({team.get('team_form', '')})\n")
            
            f.write("\n" + "="*80 + "\n")
        
        return summary_file
    
    def run(self):
        """Main run loop - updates standings every 2 minutes"""
        self.print_directory_structure()
        self.start_session()
        self.running = True
        
        cycle_count = 0
        
        try:
            while self.running:
                cycle_count += 1
                
                self.logger.info(f"\n{'='*60}")
                self.logger.info(f"Standings Update Cycle #{cycle_count}")
                self.logger.info(f"{'='*60}")
                
                # Fetch current standings
                data = self.get_current_standings()
                
                if data:
                    standings = self.parse_standings(data)
                    
                    if standings:
                        # Detect changes from previous fetch
                        changes = self.detect_changes(standings)
                        
                        # Save to database (this will UPDATE existing records)
                        self.db.save_standings(standings, self.session_id)
                        
                        # Save to files
                        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                        
                        # Save CSV (current standings overwritten, history saved with timestamp)
                        current_csv, history_csv = self.save_standings_csv(standings, timestamp)
                        
                        # Save JSON
                        json_file = self.save_standings_json(standings, data, timestamp)
                        
                        # Save summary with changes highlighted
                        summary_file = self.save_standings_summary(standings, changes, timestamp)
                        
                        # Log results
                        self.logger.info(f"\n✓ Standings updated successfully:")
                        self.logger.info(f"  - Teams: {len(standings)}")
                        self.logger.info(f"  - Teams changed: {len(changes['updated_teams'])}")
                        
                        if changes['updated_teams']:
                            self.logger.info("\n  Points changes:")
                            for team in changes['updated_teams'][:5]:  # Show first 5 changes
                                change_symbol = "+" if team['change'] > 0 else ""
                                self.logger.info(f"    • {team['team_name']}: {team['old_points']} → {team['new_points']} ({change_symbol}{team['change']})")
                        
                        self.logger.info(f"\n  Files saved:")
                        self.logger.info(f"    - Current CSV: {current_csv.name} (overwritten)")
                        self.logger.info(f"    - History CSV: {history_csv.name}")
                        self.logger.info(f"    - JSON: {json_file.name}")
                        self.logger.info(f"    - Summary: {summary_file.name}")
                        
                        # Show current top 5
                        self.logger.info("\n  Current Top 5:")
                        for pos, team in enumerate(standings[:5], start=1):
                            self.logger.info(f"    {pos}. {team['team_name']} - {team['points']} pts ({team.get('team_form', '')})")
                    else:
                        self.logger.warning("No standings data found in response")
                else:
                    self.logger.warning("Failed to fetch standings data")
                
                # Wait 2 minutes before next update
                if self.running:
                    self.logger.info(f"\nWaiting 2 minutes until next standings update...")
                    for i in range(120, 0, -1):
                        if not self.running:
                            break
                        if i % 30 == 0:
                            self.logger.info(f"  Next update in {i} seconds...")
                        time.sleep(1)
                    
        except KeyboardInterrupt:
            self.stop()