# db.py
from unified_database import UnifiedOdibetsDatabase
from datetime import datetime
import json

def main():
    """Simple script to test the unified database"""
    
    # Initialize database
    db = UnifiedOdibetsDatabase()
    
    # Get database statistics
    stats = db.get_database_stats()
    
    print("\n" + "="*60)
    print("UNIFIED DATABASE TEST")
    print("="*60)
    
    print(f"\nDatabase Location: {db.db_path}")
    print(f"Database Size: {stats.get('database_size_mb', 0)} MB")
    print(f"Matches: {stats.get('matches_count', 0)}")
    print(f"Odds Records: {stats.get('odds_count', 0)}")
    print(f"Results: {stats.get('results_count', 0)}")
    print(f"Standings Records: {stats.get('standings_count', 0)}")
    print(f"Unique Teams: {stats.get('unique_teams', 0)}")
    print(f"Unique Markets: {stats.get('unique_markets', 0)}")
    
    print("\n" + "="*60)
    print("Database initialized successfully!")
    print("="*60)

if __name__ == "__main__":
    main()