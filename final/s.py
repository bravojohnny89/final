import requests
import json
import csv
import os
from datetime import datetime
import time
import schedule
from pathlib import Path

class OdibetsStandingsScraper:
    def __init__(self, base_url="https://odibets.com/pxy/virtuals"):
        self.base_url = base_url
        self.headers = {
            'accept': 'application/json, text/plain, */*',
            'accept-encoding': 'gzip, deflate, br, zstd',
            'accept-language': 'en-US,en;q=0.9',
            'authorization': 'Bearer',
            'content-type': 'application/json',
            'referer': 'https://odibets.com/odileague',
            'sec-ch-ua': '"Not:A-Brand";v="99", "Google Chrome";v="145", "Chromium";v="145"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36',
            'x-odi-key': 'OTlM5kTO2IzN3EjK1QTMqUWbvJHaDpyc39GZul2VqATdxcWMmNTZ4ATMnp2MuN2aiF3ct9mckTk='
        }
        
    def get_current_standings(self):
        """Fetch current standings from the API"""
        # Fix the datetime formatting - use %S for seconds instead of %00
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        params = {
            'competition_id': '1',
            'tab': 'standings',
            'period': current_time,
            'level': '2',
            'platform': 'desktop',
            'view': 'odileague',
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36',
            'resource': 'virtuals'
        }
        
        try:
            print(f"Fetching data for period: {current_time}")
            response = requests.get(self.base_url, headers=self.headers, params=params, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.Timeout:
            print("Error: Request timed out")
            return None
        except requests.exceptions.RequestException as e:
            print(f"Error fetching data: {e}")
            return None
        except json.JSONDecodeError as e:
            print(f"Error parsing JSON response: {e}")
            return None
    
    def parse_standings(self, data):
        """Extract standings data from API response"""
        if data and 'data' in data and 'standings' in data['data']:
            return data['data']['standings']
        print("No standings data found in response")
        return []
    
    def save_to_csv(self, standings, filepath):
        """Save standings to CSV file"""
        if not standings:
            print("No standings to save to CSV")
            return False
        
        # Define CSV columns
        fieldnames = ['position', 'team_id', 'team_name', 'team_form', 'points', 'competition_id', 'season']
        
        try:
            with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                writer.writeheader()
                
                # Add position number to each team
                for idx, team in enumerate(standings, start=1):
                    team_data = {
                        'position': idx,
                        'team_id': team.get('team_id', ''),
                        'team_name': team.get('team_name', ''),
                        'team_form': team.get('team_form', ''),
                        'points': team.get('points', ''),
                        'competition_id': team.get('competition_id', ''),
                        'season': team.get('season', '')
                    }
                    writer.writerow(team_data)
            print(f"✓ CSV saved with {len(standings)} teams")
            return True
        except Exception as e:
            print(f"Error saving CSV: {e}")
            return False
    
    def save_to_json(self, data, filepath):
        """Save complete data to JSON file"""
        try:
            with open(filepath, 'w', encoding='utf-8') as jsonfile:
                json.dump(data, jsonfile, indent=2, ensure_ascii=False)
            print(f"✓ JSON saved")
            return True
        except Exception as e:
            print(f"Error saving JSON: {e}")
            return False
    
    def save_summary(self, standings, session_id, json_folder, csv_folder, summaries_standings_folder, data):
        """Save a summary text file for the cycle"""
        try:
            summary_file = summaries_standings_folder / f"summary_{session_id}.txt"
            
            with open(summary_file, 'w', encoding='utf-8') as f:
                f.write("=" * 60 + "\n")
                f.write("ODIBETS VIRTUAL LEAGUE STANDINGS SUMMARY\n")
                f.write("=" * 60 + "\n\n")
                
                # Session information
                f.write(f"SESSION ID: {session_id}\n")
                f.write(f"DATE & TIME: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"TOTAL TEAMS: {len(standings)}\n\n")
                
                # Competition info
                competition_id = data['data'].get('meta', {}).get('competition_id', 'N/A')
                season_id = data['data'].get('meta', {}).get('season_id', 'N/A')
                period = data['data'].get('meta', {}).get('period', 'N/A')
                
                f.write(f"COMPETITION ID: {competition_id}\n")
                f.write(f"SEASON ID: {season_id}\n")
                f.write(f"PERIOD: {period}\n\n")
                
                # File locations
                f.write("FILE LOCATIONS:\n")
                f.write(f"  - JSON: {json_folder / f'{session_id}.json'}\n")
                f.write(f"  - CSV: {csv_folder / f'{session_id}.csv'}\n")
                f.write(f"  - Summary: {summary_file}\n\n")
                
                # Top 10 teams
                f.write("=" * 60 + "\n")
                f.write("TOP 10 TEAMS\n")
                f.write("=" * 60 + "\n")
                f.write(f"{'Pos':<5} {'Team Name':<30} {'Points':<8} {'Form':<10}\n")
                f.write("-" * 60 + "\n")
                
                for idx, team in enumerate(standings[:10], start=1):
                    team_name = team.get('team_name', 'Unknown')[:30]  # Truncate if too long
                    points = team.get('points', '0')
                    form = team.get('team_form', '')
                    f.write(f"{idx:<5} {team_name:<30} {points:<8} {form:<10}\n")
                
                # Bottom 5 teams
                f.write("\n" + "=" * 60 + "\n")
                f.write("BOTTOM 5 TEAMS\n")
                f.write("=" * 60 + "\n")
                f.write(f"{'Pos':<5} {'Team Name':<30} {'Points':<8} {'Form':<10}\n")
                f.write("-" * 60 + "\n")
                
                for idx, team in enumerate(standings[-5:], start=len(standings)-4):
                    team_name = team.get('team_name', 'Unknown')[:30]  # Truncate if too long
                    points = team.get('points', '0')
                    form = team.get('team_form', '')
                    f.write(f"{idx:<5} {team_name:<30} {points:<8} {form:<10}\n")
                
                # Summary statistics
                f.write("\n" + "=" * 60 + "\n")
                f.write("SUMMARY STATISTICS\n")
                f.write("=" * 60 + "\n")
                
                # Calculate some basic stats
                total_points = sum(int(team.get('points', 0)) for team in standings if team.get('points', '').isdigit())
                avg_points = total_points / len(standings) if standings else 0
                
                f.write(f"Total Points in League: {total_points}\n")
                f.write(f"Average Points per Team: {avg_points:.2f}\n")
                
                # Count teams by form (simplified)
                good_form = sum(1 for team in standings if team.get('team_form', '').count('W') >= 3)
                f.write(f"Teams with 3+ Wins in last 5: {good_form}\n\n")
                
                f.write("=" * 60 + "\n")
                f.write("END OF SUMMARY\n")
                f.write("=" * 60 + "\n")
            
            print(f"✓ Summary saved: {summary_file}")
            return True
        except Exception as e:
            print(f"Error saving summary: {e}")
            return False
    
    def create_directories(self):
        """Create the required directory structure"""
        # Create main virtual_data folder
        virtual_data_folder = Path("virtual_data")
        virtual_data_folder.mkdir(exist_ok=True)
        
        # Create standings folder inside virtual_data
        standings_folder = virtual_data_folder / "standings"
        standings_folder.mkdir(exist_ok=True)
        
        # Create csv_exports folder inside standings
        csv_folder = standings_folder / "csv_exports"
        csv_folder.mkdir(exist_ok=True)
        
        # Create json_exports folder inside standings
        json_folder = standings_folder / "json_exports"
        json_folder.mkdir(exist_ok=True)
        
        # Create summaries folder inside virtual_data
        summaries_folder = virtual_data_folder / "summaries"
        summaries_folder.mkdir(exist_ok=True)
        
        # Create standings folder inside summaries
        summaries_standings_folder = summaries_folder / "standings"
        summaries_standings_folder.mkdir(exist_ok=True)
        
        # Generate session ID
        session_id = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        return json_folder, csv_folder, summaries_standings_folder, session_id, standings_folder, summaries_folder
    
    def scrape_and_save(self):
        """Main function to scrape and save standings"""
        print(f"\n{'='*50}")
        print(f"Starting scrape at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*50}")
        
        # Fetch current standings
        data = self.get_current_standings()
        
        if data:
            standings = self.parse_standings(data)
            
            if standings:
                # Create directories
                json_folder, csv_folder, summaries_standings_folder, session_id, standings_folder, summaries_folder = self.create_directories()
                
                # Save JSON file in json_exports folder
                json_file = json_folder / f"{session_id}.json"
                
                # Save CSV file in csv_exports folder with just the session ID as filename
                csv_file = csv_folder / f"{session_id}.csv"
                
                # Save JSON (full response)
                if self.save_to_json(data, json_file):
                    print(f"  JSON Location: {json_file}")
                
                # Save CSV (standings only)
                if self.save_to_csv(standings, csv_file):
                    print(f"  CSV Location: {csv_file}")
                
                # Save summary text file in summaries/standings folder
                self.save_summary(standings, session_id, json_folder, csv_folder, summaries_standings_folder, data)
                
                # Display current top 5
                print(f"\nCurrent Top 5 - Session: {session_id}")
                print("-" * 40)
                for idx, team in enumerate(standings[:5], start=1):
                    print(f"{idx}. {team['team_name']} - {team['points']} pts ({team['team_form']})")
                
                # Save metadata in json_exports folder
                metadata = {
                    'session_id': session_id,
                    'scrape_time': datetime.now().isoformat(),
                    'total_teams': len(standings),
                    'competition_id': data['data'].get('meta', {}).get('competition_id'),
                    'season_id': data['data'].get('meta', {}).get('season_id'),
                    'period': data['data'].get('meta', {}).get('period'),
                    'csv_file': str(csv_file),
                    'json_file': str(json_file),
                    'summary_file': str(summaries_standings_folder / f"summary_{session_id}.txt")
                }
                
                metadata_file = json_folder / f"metadata_{session_id}.json"
                with open(metadata_file, 'w', encoding='utf-8') as f:
                    json.dump(metadata, f, indent=2)
                
                print(f"\n✓ All files saved:")
                print(f"  - JSON in: {json_folder}")
                print(f"  - CSV in: {csv_folder}")
                print(f"  - Summary in: {summaries_standings_folder}")
                print(f"  - Metadata in: {json_folder}")
                print(f"  - Base standings folder: {standings_folder}")
                print(f"  - Base summaries folder: {summaries_folder}")
                print(f"{'='*50}\n")
            else:
                print("✗ No standings data found in response")
        else:
            print("✗ Failed to fetch data")
    
    def run_continuous(self, interval_minutes=2):
        """Run the scraper continuously at specified intervals"""
        print(f"Starting continuous scraping every {interval_minutes} minutes")
        print("Press Ctrl+C to stop\n")
        
        # Run immediately
        self.scrape_and_save()
        
        # Schedule subsequent runs
        schedule.every(interval_minutes).minutes.do(self.scrape_and_save)
        
        try:
            while True:
                schedule.run_pending()
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n\nScraping stopped by user")
            print(f"Total runs completed")

def main():
    # Initialize scraper
    scraper = OdibetsStandingsScraper()
    
    # Run continuously every 2 minutes
    scraper.run_continuous(interval_minutes=2)

if __name__ == "__main__":
    main()