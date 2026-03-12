import requests
import time
from datetime import datetime, timedelta
import sys
import os
import json
import csv
from typing import List, Optional, Dict
from collections import defaultdict
import threading
import logging

class VirtualMatchesMonitor:
    def __init__(self, competition_id: str = "1"):
        self.base_url = "https://odibets.com/pxy/virtuals"
        self.competition_id = competition_id
        self.timestamps: List[str] = []
        self.processed_timestamps: List[str] = []
        self.current_index = 0
        self.session = requests.Session()
        self.match_duration = 35
        self.live_events = defaultdict(list)
        self.notified_goals = set()
        self.current_cycle_summary = {}
        
        # Create hybrid directory structure with summaries at root level
        self.base_data_dir = "virtual_data"
        self.live_match_dir = os.path.join(self.base_data_dir, "live_match")
        self.admin_dir = os.path.join(self.live_match_dir, "admin")
        self.csv_exports_dir = os.path.join(self.live_match_dir, "csv_exports")
        self.json_exports_dir = os.path.join(self.live_match_dir, "json_exports")
        
        # Summaries folder at root level with live_match subfolder for text files
        self.summaries_dir = os.path.join(self.base_data_dir, "summaries")
        self.live_match_summaries_dir = os.path.join(self.summaries_dir, "live_match")
        
        # Create all directories
        self.create_directories()
        
        # Setup logging
        self.setup_logging()
        
        # Initialize tracking file
        self.init_tracking_file()
        
        # Headers to mimic a browser request
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Referer': 'https://odibets.com/',
            'Origin': 'https://odibets.com'
        })

    def create_directories(self):
        """Create the complete directory structure"""
        directories = [
            self.base_data_dir,
            self.live_match_dir,
            self.admin_dir,
            self.csv_exports_dir,
            self.json_exports_dir,
            self.summaries_dir,
            self.live_match_summaries_dir  # New subfolder for live match text summaries
        ]
        
        for directory in directories:
            if not os.path.exists(directory):
                os.makedirs(directory)
                print(f"📁 Created directory: {directory}")

    def setup_logging(self):
        """Setup logging configuration"""
        log_file = os.path.join(self.admin_dir, "scraper.log")
        
        # Configure logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        self.logger.info("=" * 60)
        self.logger.info("VIRTUAL MATCHES MONITOR STARTED")
        self.logger.info(f"Session started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    def init_tracking_file(self):
        """Initialize or load the tracking JSON file"""
        self.tracking_file = os.path.join(self.admin_dir, "tracking.json")
        
        if os.path.exists(self.tracking_file):
            try:
                with open(self.tracking_file, 'r') as f:
                    self.tracking_data = json.load(f)
                    # Load processed timestamps from tracking
                    self.processed_timestamps = self.tracking_data.get("processed_timestamps", [])
            except:
                self.tracking_data = self.get_default_tracking()
        else:
            self.tracking_data = self.get_default_tracking()
            self.save_tracking_data()

    def get_default_tracking(self):
        """Get default tracking data structure"""
        return {
            "session_start": datetime.now().isoformat(),
            "last_update": datetime.now().isoformat(),
            "competition_id": self.competition_id,
            "match_duration": self.match_duration,
            "total_cycles_completed": 0,
            "current_cycle": {
                "start_time": None,
                "timestamps_found": [],
                "timestamps_processed": [],
                "exports_generated": []
            },
            "processed_timestamps": [],
            "statistics": {
                "total_exports": 0,
                "total_matches_monitored": 0,
                "total_goals_recorded": 0,
                "total_csv_files": 0,
                "total_json_files": 0,
                "total_summaries": 0
            },
            "exports_history": [],
            "timestamps_history": []
        }

    def save_tracking_data(self):
        """Save tracking data to JSON file"""
        self.tracking_data["last_update"] = datetime.now().isoformat()
        try:
            with open(self.tracking_file, 'w', encoding='utf-8') as f:
                json.dump(self.tracking_data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.logger.error(f"Error saving tracking data: {e}")

    def start_new_cycle(self):
        """Start a new monitoring cycle"""
        self.current_cycle_summary = {
            "cycle_id": datetime.now().strftime("%Y%m%d_%H%M%S"),
            "start_time": datetime.now().isoformat(),
            "timestamps_found": [],
            "timestamps_processed": [],
            "exports": [],
            "statistics": {
                "total_matches": 0,
                "total_goals": 0,
                "csv_files": 0,
                "json_files": 0,
                "text_summaries": 0
            }
        }
        
        self.tracking_data["current_cycle"] = {
            "start_time": self.current_cycle_summary["start_time"],
            "timestamps_found": [],
            "timestamps_processed": [],
            "exports_generated": []
        }
        self.save_tracking_data()
        
        return self.current_cycle_summary["cycle_id"]

    def end_current_cycle(self):
        """End the current monitoring cycle and save summary"""
        if not self.current_cycle_summary:
            return
        
        self.current_cycle_summary["end_time"] = datetime.now().isoformat()
        self.current_cycle_summary["duration_seconds"] = (
            datetime.fromisoformat(self.current_cycle_summary["end_time"]) - 
            datetime.fromisoformat(self.current_cycle_summary["start_time"])
        ).total_seconds()
        
        # Save cycle summary as JSON in summaries folder
        summary_file = f"cycle_summary_{self.current_cycle_summary['cycle_id']}.json"
        summary_path = os.path.join(self.summaries_dir, summary_file)
        
        try:
            with open(summary_path, 'w', encoding='utf-8') as f:
                json.dump(self.current_cycle_summary, f, indent=2, ensure_ascii=False)
            self.logger.info(f"✅ Cycle summary saved: {summary_file}")
        except Exception as e:
            self.logger.error(f"Error saving cycle summary: {e}")
        
        # Update tracking
        self.tracking_data["total_cycles_completed"] += 1
        self.tracking_data["statistics"]["total_summaries"] += 1
        self.tracking_data["current_cycle"] = {}
        self.save_tracking_data()
        
        return summary_file

    def update_tracking_with_timestamps(self, timestamps: List[str]):
        """Update tracking with found timestamps"""
        self.tracking_data["current_cycle"]["timestamps_found"] = timestamps
        self.tracking_data["timestamps_history"].append({
            "time": datetime.now().isoformat(),
            "timestamps": timestamps
        })
        self.save_tracking_data()
        
        # Update cycle summary
        if self.current_cycle_summary:
            self.current_cycle_summary["timestamps_found"] = timestamps

    def update_tracking_with_export(self, export_info: dict, timestamp: str):
        """Update tracking data with new export information"""
        self.tracking_data["statistics"]["total_exports"] += 1
        self.tracking_data["statistics"]["total_matches_monitored"] += export_info["statistics"]["total_matches"]
        self.tracking_data["statistics"]["total_goals_recorded"] += export_info["statistics"]["total_goals"]
        self.tracking_data["statistics"]["total_csv_files"] += 1
        self.tracking_data["statistics"]["total_json_files"] += 2  # Main JSON + Metadata
        
        # Add to exports history
        self.tracking_data["exports_history"].append(export_info)
        
        # Update current cycle
        self.tracking_data["current_cycle"]["timestamps_processed"].append(timestamp)
        self.tracking_data["current_cycle"]["exports_generated"].append(export_info["export_id"])
        
        # Add to processed timestamps
        if timestamp not in self.processed_timestamps:
            self.processed_timestamps.append(timestamp)
            self.tracking_data["processed_timestamps"] = self.processed_timestamps
        
        self.save_tracking_data()
        
        # Update cycle summary
        if self.current_cycle_summary:
            self.current_cycle_summary["timestamps_processed"].append(timestamp)
            self.current_cycle_summary["exports"].append(export_info["export_id"])
            self.current_cycle_summary["statistics"]["total_matches"] += export_info["statistics"]["total_matches"]
            self.current_cycle_summary["statistics"]["total_goals"] += export_info["statistics"]["total_goals"]
            self.current_cycle_summary["statistics"]["csv_files"] += 1
            self.current_cycle_summary["statistics"]["json_files"] += 2

    def save_text_summary(self, timestamp: str, matches: List[dict], halftime: List[dict], total_goals: int, export_ts: str):
        """Save a human-readable text summary in the live_match subfolder under summaries"""
        
        # Create filename with export timestamp
        filename = f"match_summary_{export_ts}.txt"
        file_path = os.path.join(self.live_match_summaries_dir, filename)
        
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                # Header
                f.write("=" * 60 + "\n")
                f.write("VIRTUAL MATCH SUMMARY\n".center(60))
                f.write("=" * 60 + "\n")
                f.write(f"Match Time: {timestamp}\n")
                f.write(f"Export ID: {export_ts}\n")
                f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("=" * 60 + "\n\n")
                
                # Match statistics
                f.write("📊 MATCH STATISTICS\n")
                f.write("-" * 40 + "\n")
                f.write(f"Total Matches: {len(matches)}\n")
                f.write(f"Total Goals: {total_goals}\n")
                f.write(f"Average Goals/Match: {total_goals/len(matches):.2f}\n\n")
                
                # Calculate win statistics
                home_wins = 0
                away_wins = 0
                draws = 0
                
                for match in matches:
                    result = match.get('result', '0:0')
                    try:
                        h, a = map(int, result.split(':'))
                        if h > a:
                            home_wins += 1
                        elif a > h:
                            away_wins += 1
                        else:
                            draws += 1
                    except:
                        pass
                
                f.write(f"Home Wins: {home_wins}\n")
                f.write(f"Away Wins: {away_wins}\n")
                f.write(f"Draws: {draws}\n\n")
                
                # Match details
                f.write("📋 MATCH DETAILS\n")
                f.write("-" * 40 + "\n")
                
                # Create a dictionary for quick halftime lookup
                halftime_dict = {ht.get('ParentMatchID'): ht for ht in halftime}
                
                for i, match in enumerate(matches, 1):
                    match_id = match.get('parent_match_id', '')
                    home = match.get('home_team', 'Unknown')
                    away = match.get('away_team', 'Unknown')
                    result = match.get('result', '0:0')
                    status = match.get('status', 0)
                    
                    status_text = "Finished" if status == 3 else "Live" if status == 1 else "Scheduled"
                    
                    f.write(f"\nMatch #{i}: {home} vs {away}\n")
                    f.write(f"  🏆 Final Score: {result}\n")
                    f.write(f"  📍 Status: {status_text}\n")
                    
                    # Add goal timeline if available
                    if match_id in halftime_dict:
                        ht = halftime_dict[match_id]
                        ht_score = ht.get('HtScore', 'N/A')
                        scoring_time = ht.get('ScoringTime', '')
                        
                        f.write(f"  ⚽ Half Time Score: {ht_score}\n")
                        
                        if scoring_time:
                            f.write(f"  ⏱️  Goal Timeline:\n")
                            for event in scoring_time.split(','):
                                event = event.strip()
                                if event:
                                    minute = event[:-2] if event.endswith((':h', ':a')) else event
                                    team = "HOME" if event.endswith(':h') else "AWAY" if event.endswith(':a') else "Unknown"
                                    f.write(f"     • {minute}' - {team} team\n")
                    
                    f.write("\n" + "-" * 30 + "\n")
                
                # File references
                f.write("\n📁 RELATED FILES\n")
                f.write("-" * 40 + "\n")
                f.write(f"CSV Export: {export_ts}.csv\n")
                f.write(f"JSON Export: {export_ts}.json\n")
                f.write(f"Metadata: metadata_{export_ts}.json\n")
                
                # Footer
                f.write("\n" + "=" * 60 + "\n")
                f.write("End of Match Summary\n")
                f.write("=" * 60 + "\n")
            
            self.logger.info(f"✅ Text summary saved: {filename}")
            
            # Update statistics
            self.tracking_data["statistics"]["total_summaries"] += 1
            if self.current_cycle_summary:
                self.current_cycle_summary["statistics"]["text_summaries"] += 1
            self.save_tracking_data()
            
            return filename
            
        except Exception as e:
            self.logger.error(f"Error saving text summary: {e}")
            return None

    def get_export_timestamp(self) -> str:
        """Generate timestamp for export files (YYYYMMDD_HHMMSS format)"""
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def save_csv_export(self, matches: List[dict], halftime: List[dict], export_ts: str, match_timestamp: str) -> tuple:
        """Save match data as CSV file and return filename and total goals"""
        filename = f"{export_ts}.csv"
        file_path = os.path.join(self.csv_exports_dir, filename)
        
        try:
            with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
                writer = csv.writer(csvfile)
                
                # Write metadata header
                writer.writerow(['# EXPORT_TIMESTAMP', export_ts])
                writer.writerow(['# MATCH_TIMESTAMP', match_timestamp])
                writer.writerow(['# GENERATED_AT', datetime.now().isoformat()])
                writer.writerow([])
                
                # Write header for matches section
                writer.writerow(['=== MATCHES ==='])
                writer.writerow(['Match ID', 'Home Team', 'Away Team', 'Home ID', 'Away ID', 
                               'Result', 'Status', 'Start Time', 'End Time', 'Round ID', 'Season ID'])
                
                # Write match data
                total_goals = 0
                for match in matches:
                    result = match.get('result', '0:0')
                    try:
                        h, a = map(int, result.split(':'))
                        total_goals += h + a
                    except:
                        pass
                    
                    writer.writerow([
                        match.get('parent_match_id', ''),
                        match.get('home_team', ''),
                        match.get('away_team', ''),
                        match.get('home_id', ''),
                        match.get('away_id', ''),
                        result,
                        match.get('status', ''),
                        match.get('start_time', ''),
                        match.get('end_time', ''),
                        match.get('round_id', ''),
                        match.get('season_id', '')
                    ])
                
                # Add blank row
                writer.writerow([])
                
                # Write header for halftime/goals section
                writer.writerow(['=== GOALS & HALFTIME SCORES ==='])
                writer.writerow(['Match ID', 'Half Time Score', 'Goal Timeline', 'Goal Details'])
                
                # Write halftime/goal data
                for ht in halftime:
                    match_id = ht.get('ParentMatchID', '')
                    ht_score = ht.get('HtScore', '')
                    scoring_time = ht.get('ScoringTime', '')
                    
                    # Parse goals for detailed column
                    goals_detailed = []
                    if scoring_time:
                        for event in scoring_time.split(','):
                            event = event.strip()
                            if event:
                                minute = event[:-2] if event.endswith((':h', ':a')) else event
                                team = 'HOME' if event.endswith(':h') else 'AWAY' if event.endswith(':a') else 'UNKNOWN'
                                goals_detailed.append(f"{minute}' ({team})")
                    
                    writer.writerow([
                        match_id,
                        ht_score,
                        scoring_time,
                        '; '.join(goals_detailed)
                    ])
                
                # Add summary section
                writer.writerow([])
                writer.writerow(['=== SUMMARY STATISTICS ==='])
                writer.writerow(['Total Matches', len(matches)])
                writer.writerow(['Total Goals', total_goals])
                writer.writerow(['Average Goals/Match', f"{total_goals/len(matches):.2f}" if matches else "0"])
            
            self.logger.info(f"✅ CSV export saved: {filename}")
            return filename, total_goals
            
        except Exception as e:
            self.logger.error(f"Error saving CSV: {e}")
            return None, 0

    def save_json_exports(self, live_data: dict, export_ts: str, total_goals: int, match_timestamp: str):
        """Save main JSON and metadata JSON files"""
        
        # Save main data JSON
        main_json_file = f"{export_ts}.json"
        main_json_path = os.path.join(self.json_exports_dir, main_json_file)
        
        try:
            with open(main_json_path, 'w', encoding='utf-8') as f:
                json.dump(live_data, f, indent=2, ensure_ascii=False)
            self.logger.info(f"✅ JSON export saved: {main_json_file}")
        except Exception as e:
            self.logger.error(f"Error saving main JSON: {e}")
        
        # Save metadata JSON
        metadata = {
            "export_id": export_ts,
            "match_timestamp": match_timestamp,
            "generated_at": datetime.now().isoformat(),
            "competition_id": self.competition_id,
            "match_duration": self.match_duration,
            "data_summary": {
                "total_matches": len(live_data.get('data', {}).get('matches', [])),
                "total_goals": total_goals,
                "status_code": live_data.get('status_code'),
                "message": live_data.get('message', '')
            },
            "file_references": {
                "main_json": main_json_file,
                "csv_export": f"{export_ts}.csv",
                "text_summary": f"match_summary_{export_ts}.txt"
            }
        }
        
        metadata_file = f"metadata_{export_ts}.json"
        metadata_path = os.path.join(self.json_exports_dir, metadata_file)
        
        try:
            with open(metadata_path, 'w', encoding='utf-8') as f:
                json.dump(metadata, f, indent=2, ensure_ascii=False)
            self.logger.info(f"✅ Metadata saved: {metadata_file}")
        except Exception as e:
            self.logger.error(f"Error saving metadata: {e}")
        
        return main_json_file, metadata_file

    def save_all_match_data(self, timestamp: str, live_data: dict):
        """
        Save all match data in the hybrid directory structure
        """
        if not live_data or live_data.get('status_code') != 200:
            self.logger.warning("⚠️ No valid data to save")
            return
        
        data = live_data.get('data', {})
        matches = data.get('matches', [])
        halftime = data.get('half_time', [])
        
        if not matches:
            self.logger.warning("⚠️ No matches in data")
            return
        
        # Generate export timestamp
        export_ts = self.get_export_timestamp()
        self.logger.info(f"\n💾 Saving match data with export ID: {export_ts} for match at {timestamp[11:16]}")
        
        # Save CSV export and get total goals
        csv_filename, total_goals = self.save_csv_export(matches, halftime, export_ts, timestamp)
        
        # Save JSON exports
        main_json, metadata_json = self.save_json_exports(live_data, export_ts, total_goals, timestamp)
        
        # Save text summary in the live_match subfolder under summaries
        text_summary = self.save_text_summary(timestamp, matches, halftime, total_goals, export_ts)
        
        # Create export info for tracking
        export_info = {
            "export_id": export_ts,
            "match_timestamp": timestamp,
            "export_time": datetime.now().isoformat(),
            "files": {
                "csv": csv_filename,
                "main_json": main_json,
                "metadata_json": metadata_json,
                "text_summary": text_summary
            },
            "statistics": {
                "total_matches": len(matches),
                "total_goals": total_goals
            }
        }
        
        # Update tracking
        self.update_tracking_with_export(export_info, timestamp)
        
        # Also save raw data for complete backup
        raw_backup_dir = os.path.join(self.json_exports_dir, "raw_backup")
        if not os.path.exists(raw_backup_dir):
            os.makedirs(raw_backup_dir)
        
        raw_backup_file = f"raw_{export_ts}.json"
        raw_backup_path = os.path.join(raw_backup_dir, raw_backup_file)
        
        try:
            with open(raw_backup_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "export_id": export_ts,
                    "original_timestamp": timestamp,
                    "raw_data": live_data
                }, f, indent=2, ensure_ascii=False)
            self.logger.info(f"✅ Raw backup saved: raw_backup/{raw_backup_file}")
        except Exception as e:
            self.logger.error(f"Error saving raw backup: {e}")
        
        self.logger.info(f"✅ All data saved successfully for export {export_ts}")
        
        # Print summary to console
        print(f"\n📊 EXPORT SUMMARY: {export_ts}")
        print(f"  • Match Time: {timestamp[11:16]}")
        print(f"  • Matches: {len(matches)}")
        print(f"  • Total Goals: {total_goals}")
        print(f"  • CSV: {csv_filename}")
        print(f"  • JSON: {main_json}")
        print(f"  • Metadata: {metadata_json}")
        print(f"  • Text Summary: {text_summary}")
        print(f"  • Raw Backup: raw_{export_ts}.json")

    def display_progress(self):
        """Display progress of timestamps processed"""
        total = len(self.timestamps)
        processed = len([ts for ts in self.timestamps if ts in self.processed_timestamps])
        remaining = total - processed
        
        progress_bar = "█" * processed + "░" * remaining
        percentage = (processed / total * 100) if total > 0 else 0
        
        print("\n" + "=" * 60)
        print("📊 PROGRESS TRACKING".center(60))
        print("=" * 60)
        print(f"\n🎯 Session Timestamps Found: {total}")
        print(f"\n{progress_bar}")
        print(f"✅ Processed: {processed} | ⏳ Remaining: {remaining} | {percentage:.1f}%")
        
        if self.timestamps:
            print("\n📅 Timeline:")
            for i, ts in enumerate(self.timestamps):
                status = "✅" if ts in self.processed_timestamps else "⏳"
                time_str = ts[11:16]
                if i == self.current_index and status == "⏳":
                    print(f"   {status} {time_str} (CURRENT)")
                else:
                    print(f"   {status} {time_str}")
        
        print("\n" + "-" * 60)

    def clear_screen(self):
        """Clear the terminal screen"""
        os.system('cls' if os.name == 'nt' else 'clear')

    def fetch_live_matches(self, timestamp: str) -> Optional[Dict]:
        """Fetch detailed live match data with tab=live and level=5"""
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
            response.raise_for_status()
            
            return response.json()
            
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error fetching live matches: {e}")
            return None

    def fetch_timestamps_from_api(self) -> List[str]:
        """Fetch actual timestamps by checking multiple periods"""
        timestamps = []
        current_time = datetime.now()
        
        self.logger.info("Scanning for upcoming matches...")
        print("\n🔄 Scanning for upcoming matches...")
        
        for minutes_offset in range(0, 240, 2):
            check_time = current_time + timedelta(minutes=minutes_offset)
            check_time = check_time.replace(second=0, microsecond=0)
            timestamp = check_time.strftime("%Y-%m-%d %H:%M:00")
            
            if self.check_timestamp_exists(timestamp):
                timestamps.append(timestamp)
                print(f"  ✓ Found match at {timestamp[11:16]}")
                self.logger.info(f"Found match at {timestamp[11:16]}")
        
        # Update tracking with found timestamps
        self.update_tracking_with_timestamps(timestamps)
        
        return timestamps

    def check_timestamp_exists(self, timestamp: str) -> bool:
        """Check if there are matches for a specific timestamp"""
        try:
            params = {
                'competition_id': self.competition_id,
                'tab': '',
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
        """Get the status of matches for a timestamp"""
        try:
            params = {
                'competition_id': self.competition_id,
                'tab': '',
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
                    
                    first_match = matches[0]
                    start_time = first_match.get('start_time')
                    end_time = first_match.get('end_time')
                    
                    return (any_live, all_finished, start_time, end_time, data)
            
            return (False, False, None, None, None)
            
        except Exception as e:
            self.logger.error(f"Error getting match status: {e}")
            return (False, False, None, None, None)

    def parse_goal_events(self, half_time_data: List[Dict]) -> Dict:
        """Parse goal events from half_time data"""
        goal_events = {}
        
        for ht in half_time_data:
            match_id = ht.get('ParentMatchID')
            scoring_time = ht.get('ScoringTime', '')
            
            if scoring_time:
                goals = []
                for event in scoring_time.split(','):
                    event = event.strip()
                    if event:
                        minute = event[:-2] if event.endswith((':h', ':a')) else event
                        team = 'HOME' if event.endswith(':h') else 'AWAY' if event.endswith(':a') else '?'
                        
                        goals.append({
                            'minute': minute,
                            'team': team,
                            'description': f"⚽ GOAL! {minute}' - {team} team"
                        })
                
                goal_events[match_id] = goals
        
        return goal_events

    def monitor_live_events(self, timestamp: str):
        """
        Monitor live events during a match and save the data
        """
        self.logger.info(f"Starting live event monitoring for {timestamp[11:16]}")
        print(f"\n🔴 Starting live event monitoring for {timestamp[11:16]}")
        print("=" * 60)
        
        # Clear previous notifications
        self.notified_goals.clear()
        
        live_start_time = time.time()
        last_goals_count = defaultdict(int)
        data_saved = False
        
        while time.time() - live_start_time < self.match_duration + 5:
            # Fetch detailed live data
            live_data = self.fetch_live_matches(timestamp)
            
            if live_data and live_data.get('status_code') == 200:
                data = live_data.get('data', {})
                matches = data.get('matches', [])
                half_time = data.get('half_time', [])
                
                # Save data when match is finished
                if not data_saved:
                    all_finished = all(m.get('status') == 3 for m in matches) if matches else False
                    if all_finished or (time.time() - live_start_time > self.match_duration):
                        print("\n💾 Saving match data...")
                        self.save_all_match_data(timestamp, live_data)
                        data_saved = True
                        self.logger.info(f"Match data saved for {timestamp}")
                
                # Parse goal events
                goal_events = self.parse_goal_events(half_time)
                
                # Clear screen for live updates
                self.clear_screen()
                
                # Display live match header
                print("=" * 60)
                print("🔴 LIVE MATCH EVENTS".center(60))
                print("=" * 60)
                print(f"🕐 Match Time: {timestamp[11:16]}")
                print(f"⏱️  Elapsed: {int(time.time() - live_start_time)}s / {self.match_duration}s")
                print(f"📁 Export Dir: virtual_data/live_match/")
                print(f"📁 Summaries Dir: virtual_data/summaries/live_match/")
                if data_saved:
                    print("💾 Data saved ✓")
                self.display_progress()
                
                # Display live scores and new events
                for match in matches:
                    match_id = match.get('parent_match_id')
                    home_team = match.get('home_team', 'Unknown')
                    away_team = match.get('away_team', 'Unknown')
                    result = match.get('result', '0:0')
                    status = match.get('status', 0)
                    
                    status_icon = "🔴" if status == 1 else "✅" if status == 3 else "⏳"
                    
                    print(f"\n{status_icon} {home_team} vs {away_team}")
                    print(f"   Score: {result}")
                    
                    if match_id in goal_events:
                        goals = goal_events[match_id]
                        current_goal_count = len(goals)
                        
                        if current_goal_count > last_goals_count[match_id]:
                            new_goals = goals[last_goals_count[match_id]:]
                            for goal in new_goals:
                                if goal['description'] not in self.notified_goals:
                                    print(f"   ➜ {goal['description']}")
                                    self.notified_goals.add(goal['description'])
                            
                            last_goals_count[match_id] = current_goal_count
                        
                        elif current_goal_count <= 3:
                            for goal in goals:
                                print(f"   • {goal['minute']}' ({goal['team']})")
                
                print("\n" + "-" * 60)
                print("🔄 Watching for new events...")
            
            time.sleep(1)
        
        print("\n✅ Match finished!")
        if not data_saved:
            self.logger.warning("Match finished but data not saved, attempting final save...")
            final_data = self.fetch_live_matches(timestamp)
            if final_data:
                self.save_all_match_data(timestamp, final_data)
        
        print("🔍 Check the folders for saved files:")
        print("   • CSV/JSON: virtual_data/live_match/")
        print("   • Text Summaries: virtual_data/summaries/live_match/")
        time.sleep(2)

    def display_timer(self, current_timestamp: str, next_timestamp: str, 
                     seconds_remaining: float, match_data: dict = None, 
                     is_live: bool = False, is_finished: bool = False):
        """Display timer with progress tracking"""
        self.clear_screen()
        
        print("=" * 60)
        print("🎮 VIRTUAL MATCHES TIMER & EVENT MONITOR".center(60))
        print("=" * 60)
        print()
        
        current_time = datetime.now().strftime("%H:%M:%S")
        print(f"🕐 Current Time: {current_time}")
        print(f"📁 Data Directory: virtual_data/")
        print(f"📊 Live Match Directory: virtual_data/live_match/")
        print(f"📝 Summaries Directory: virtual_data/summaries/live_match/")
        print()
        
        # Show progress
        self.display_progress()
        print()
        
        current_time_obj = datetime.strptime(current_timestamp, "%Y-%m-%d %H:%M:00")
        current_time_str = current_time_obj.strftime("%H:%M")
        
        if is_finished:
            print(f"✅ MATCH AT {current_time_str} IS FINISHED")
            print(f"⏱️  Duration: {self.match_duration} seconds")
        elif is_live:
            print(f"🔴 MATCH AT {current_time_str} IS NOW LIVE!")
            print(f"📁 Exports will be saved to:")
            print(f"   • CSV: virtual_data/live_match/csv_exports/")
            print(f"   • JSON: virtual_data/live_match/json_exports/")
            print(f"   • Text Summaries: virtual_data/summaries/live_match/")
            print(f"⚡  Starting live monitoring in 3 seconds...")
            
            time.sleep(3)
            self.monitor_live_events(current_timestamp)
            self.current_index += 1
        else:
            print(f"⏳ NEXT MATCH: {current_time_str}")
            print()
            print(f"   ⏰ TIME UNTIL MATCH: {self.format_time(seconds_remaining)}")
        
        print()
        
        if next_timestamp and not is_finished:
            next_time_obj = datetime.strptime(next_timestamp, "%Y-%m-%d %H:%M:00")
            next_time_str = next_time_obj.strftime("%H:%M")
            print(f"📅 NEXT MATCH: {next_time_str}")
        
        print()
        print("-" * 60)
        print(f"📊 SESSION: {self.current_index + 1}/{len(self.timestamps)} | "
              f"STATUS: {'LIVE' if is_live else 'FINISHED' if is_finished else 'WAITING'}")
        print(f"📈 Cycle ID: {self.current_cycle_summary.get('cycle_id', 'Not started')}")

    def format_time(self, seconds: float) -> str:
        """Format seconds into MM:SS format"""
        if seconds < 0:
            seconds = 0
        minutes = int(seconds // 60)
        seconds = int(seconds % 60)
        return f"{minutes:02d}:{seconds:02d}"

    def monitor_timestamps(self):
        """Main monitoring loop with automatic live event capture"""
        self.logger.info("Starting main monitoring loop")
        
        # Start new cycle
        cycle_id = self.start_new_cycle()
        
        print("🎮 VIRTUAL MATCHES TIMER & EVENT MONITOR")
        print("=" * 60)
        print("📁 Hybrid Directory Structure:")
        print("   virtual_data/")
        print("   ├── live_match/")
        print("   │   ├── admin/")
        print("   │   │   ├── tracking.json")
        print("   │   │   └── scraper.log")
        print("   │   ├── csv_exports/         # CSV files with session IDs")
        print("   │   └── json_exports/        # JSON files with session IDs")
        print("   │       └── raw_backup/      # Raw API data backups")
        print("   └── summaries/")
        print("       └── live_match/           # Text format match summaries")
        print("=" * 60)
        
        # Fetch timestamps
        self.timestamps = self.fetch_timestamps_from_api()
        
        if not self.timestamps:
            self.logger.error("No upcoming matches found!")
            print("❌ No upcoming matches found!")
            self.end_current_cycle()
            return
        
        # Find start index
        now = datetime.now()
        for i, ts in enumerate(self.timestamps):
            target_time = datetime.strptime(ts, "%Y-%m-%d %H:%M:00")
            if target_time >= now - timedelta(seconds=30):
                self.current_index = i
                break
        
        self.logger.info(f"Found {len(self.timestamps)} match sessions")
        self.logger.info(f"Starting with match at {self.timestamps[self.current_index][11:16]}")
        
        print(f"\n✅ Found {len(self.timestamps)} match sessions")
        print(f"🎯 Starting with match at {self.timestamps[self.current_index][11:16]}")
        print(f"📊 Cycle ID: {cycle_id}")
        print("💡 Live matches will be automatically saved with session IDs")
        time.sleep(3)
        
        try:
            while self.current_index < len(self.timestamps):
                current_timestamp = self.timestamps[self.current_index]
                next_timestamp = (self.timestamps[self.current_index + 1] 
                                if self.current_index + 1 < len(self.timestamps) 
                                else None)
                
                while True:
                    # Get current match status
                    is_live, is_finished, start_time, end_time, match_data = self.get_match_status(current_timestamp)
                    
                    if is_finished:
                        self.display_timer(current_timestamp, next_timestamp, 0, match_data, False, True)
                        time.sleep(2)
                        self.current_index += 1
                        break
                    
                    elif is_live:
                        self.display_timer(current_timestamp, next_timestamp, 0, match_data, True, False)
                        break
                    
                    else:
                        seconds_remaining = self.calculate_time_until_match(current_timestamp)
                        self.display_timer(current_timestamp, next_timestamp, seconds_remaining, None, False, False)
                    
                    time.sleep(1)
                    
        except KeyboardInterrupt:
            self.logger.info("Monitoring stopped by user")
            print("\n\n👋 Monitoring stopped")
            
            # End current cycle
            summary_file = self.end_current_cycle()
            
            print(f"📁 Final tracking data saved in: {self.admin_dir}/tracking.json")
            print(f"📊 Cycle summary saved: {summary_file}")
            print(f"\n📈 Session Statistics:")
            print(f"  • Total exports: {self.tracking_data['statistics']['total_exports']}")
            print(f"  • Total matches: {self.tracking_data['statistics']['total_matches_monitored']}")
            print(f"  • Total goals: {self.tracking_data['statistics']['total_goals_recorded']}")
            print(f"  • CSV files: {self.tracking_data['statistics']['total_csv_files']}")
            print(f"  • JSON files: {self.tracking_data['statistics']['total_json_files']}")
            print(f"  • Text summaries: {self.tracking_data['statistics']['total_summaries']}")
            sys.exit(0)
        
        # End current cycle when finished
        self.end_current_cycle()

    def calculate_time_until_match(self, target_time_str: str) -> float:
        """Calculate seconds until the target match time"""
        target_time = datetime.strptime(target_time_str, "%Y-%m-%d %H:%M:00")
        now = datetime.now()
        return (target_time - now).total_seconds()

def main():
    """Main function to run the virtual matches monitor"""
    monitor = VirtualMatchesMonitor(competition_id="1")
    monitor.monitor_timestamps()

if __name__ == "__main__":
    main()