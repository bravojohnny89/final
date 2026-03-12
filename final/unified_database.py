# query_unified_data.py
#!/usr/bin/env python3
"""
Query and display data from the unified Odibets database.
"""

import sys
import json
from unified_database import UnifiedOdibetsDatabase
from datetime import datetime, timedelta
from tabulate import tabulate

def print_section(title):
    """Print a formatted section title"""
    print("\n" + "="*80)
    print(f" {title}")
    print("="*80)

def main():
    """Main function to query and display database data"""
    
    # Initialize database
    db = UnifiedOdibetsDatabase()
    
    # Get database stats
    stats = db.get_database_stats()
    
    print_section("UNIFIED DATABASE STATISTICS")
    print(f"Database Size: {stats['database_size_mb']} MB")
    print(f"Matches: {stats['matches_count']}")
    print(f"Odds Records: {stats['odds_count']}")
    print(f"Results: {stats['results_count']}")
    print(f"Standings Records: {stats['standings_count']}")
    print(f"Unique Teams: {stats['unique_teams']}")
    print(f"Unique Markets: {stats['unique_markets']}")
    print(f"Date Range: {stats['matches_date_range']}")
    print(f"Latest Odds: {stats['latest_odds']}")
    print(f"Latest Results: {stats['latest_results']}")
    
    # Get today's matches
    today = datetime.now().strftime('%Y-%m-%d')
    today_matches = db.get_matches_by_date(today, limit=20)
    
    if today_matches:
        print_section(f"TODAY'S MATCHES ({today})")
        
        table_data = []
        for match in today_matches:
            table_data.append([
                match['start_time'][11:16],
                f"{match['home_team']} vs {match['away_team']}",
                match.get('result', 'N/A'),
                '✅' if match.get('status') == 3 else '🔴' if match.get('status') == 1 else '⏳'
            ])
        
        print(tabulate(table_data, 
                      headers=['Time', 'Match', 'Result', 'Status'],
                      tablefmt='grid'))
    
    # Get current standings
    standings = db.get_current_standings(limit=10)
    
    if standings:
        print_section("CURRENT TOP 10 STANDINGS")
        
        table_data = []
        for team in standings:
            table_data.append([
                team['position'],
                team['team_name'][:25],
                team['points'],
                team['team_form']
            ])
        
        print(tabulate(table_data,
                      headers=['Pos', 'Team', 'Pts', 'Form'],
                      tablefmt='grid'))
    
    # Get recent matches with odds
    print_section("RECENT MATCHES WITH ODDS")
    
    with sqlite3.connect(db.db_path) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT m.start_time, m.home_team, m.away_team, m.result,
                   o.odds_home, o.odds_draw, o.odds_away
            FROM matches m
            LEFT JOIN odds o ON m.match_id = o.match_id
            WHERE o.market_name = '1X2' OR o.market_name IS NULL
            ORDER BY m.start_time DESC
            LIMIT 10
        """)
        
        rows = cursor.fetchall()
        
        if rows:
            table_data = []
            for row in rows:
                table_data.append([
                    row['start_time'][11:16],
                    f"{row['home_team']} vs {row['away_team']}",
                    row['result'] or 'N/A',
                    row['odds_home'] or '-',
                    row['odds_draw'] or '-',
                    row['odds_away'] or '-'
                ])
            
            print(tabulate(table_data,
                          headers=['Time', 'Match', 'Result', '1', 'X', '2'],
                          tablefmt='grid'))
    
    # Scraper session summary
    print_section("SCRAPER SESSIONS")
    
    with sqlite3.connect(db.db_path) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT scraper_name, COUNT(*) as sessions,
                   SUM(matches_processed) as total_matches,
                   SUM(odds_inserted) as total_odds,
                   MAX(end_time) as last_run
            FROM scraper_sessions
            GROUP BY scraper_name
        """)
        
        rows = cursor.fetchall()
        
        if rows:
            table_data = []
            for row in rows:
                table_data.append([
                    row['scraper_name'],
                    row['sessions'],
                    row['total_matches'] or 0,
                    row['total_odds'] or 0,
                    row['last_run'] or 'N/A'
                ])
            
            print(tabulate(table_data,
                          headers=['Scraper', 'Sessions', 'Matches', 'Odds', 'Last Run'],
                          tablefmt='grid'))
    
    # Interactive query option
    print_section("INTERACTIVE QUERY")
    print("Options:")
    print("  1. Search for a team")
    print("  2. View match details by ID")
    print("  3. Export database to JSON")
    print("  4. Exit")
    
    choice = input("\nEnter choice (1-4): ").strip()
    
    if choice == '1':
        team = input("Enter team name: ").strip()
        if team:
            matches = db.get_team_history(team, limit=20)
            if matches:
                print_section(f"MATCHES FOR {team.upper()}")
                table_data = []
                for match in matches:
                    result = match.get('result', 'N/A')
                    opponent = match['away_team'] if match['home_team'].lower() == team.lower() else match['home_team']
                    score = result
                    if match['home_team'].lower() == team.lower():
                        # Team is home
                        if ':' in result:
                            h, a = result.split(':')
                            score = f"{h}-{a}"
                    else:
                        # Team is away
                        if ':' in result:
                            h, a = result.split(':')
                            score = f"{a}-{h}"
                    
                    table_data.append([
                        match['start_time'][:16],
                        f"{match['home_team']} vs {match['away_team']}",
                        score,
                        '✅' if match.get('status') == 3 else '🔴' if match.get('status') == 1 else '⏳'
                    ])
                
                print(tabulate(table_data,
                              headers=['Date', 'Match', 'Score', 'Status'],
                              tablefmt='grid'))
    
    elif choice == '2':
        match_id = input("Enter match ID: ").strip()
        if match_id:
            match = db.get_match_with_details(match_id)
            if match:
                print_section(f"MATCH DETAILS: {match_id}")
                print(json.dumps(match, indent=2, default=str))
    
    elif choice == '3':
        output_file = input("Enter output filename (or press Enter for auto): ").strip()
        if output_file:
            db.export_to_json(output_file)
        else:
            db.export_to_json()

if __name__ == "__main__":
    import sqlite3
    main()