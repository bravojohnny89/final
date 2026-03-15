# orchestrator.py
import threading
import time
import signal
import sys
from pathlib import Path
from database import UnifiedDatabase
from m2 import IntegratedLiveMatchMonitor
from o2 import IntegratedOddsScraper
from r2 import IntegratedResultsScraper
from s2 import IntegratedStandingsScraper

class UnifiedScraperOrchestrator:
    """Orchestrates all scrapers to run concurrently"""
    
    def __init__(self):
        self.base_dir = Path("test_data")
        self.db = UnifiedDatabase("testdb/test_data.db")
        
        # Create base directories
        self.base_dir.mkdir(exist_ok=True)
        (self.base_dir / "admin").mkdir(exist_ok=True)
        
        # Initialize scrapers
        self.scrapers = {
            'live_match': IntegratedLiveMatchMonitor(),
            'odds': IntegratedOddsScraper(),
            'results': IntegratedResultsScraper(),
            'standings': IntegratedStandingsScraper()
        }
        
        self.threads = {}
        self.running = False
    
    def run_scraper(self, name: str):
        """Run a specific scraper in a thread"""
        try:
            self.scrapers[name].run()
        except Exception as e:
            print(f"Error in {name} scraper: {e}")
    
    def start(self):
        """Start all scrapers in separate threads"""
        self.running = True
        
        print("\n" + "="*60)
        print("UNIFIED SCRAPER ORCHESTRATOR")
        print("="*60)
        print(f"Base Directory: {self.base_dir.absolute()}")
        print(f"Database: testdb/test_data.db")
        print("\nStarting all scrapers...\n")
        
        # Start each scraper in its own thread
        for name, scraper in self.scrapers.items():
            thread = threading.Thread(target=self.run_scraper, args=(name,))
            thread.daemon = True
            self.threads[name] = thread
            thread.start()
            print(f"✓ Started {name} scraper")
            time.sleep(1)  # Stagger starts
        
        print("\n" + "="*60)
        print("All scrapers are running. Press Ctrl+C to stop all.")
        print("="*60)
        
        # Keep main thread alive
        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            self.stop()
    
    def stop(self):
        """Stop all scrapers gracefully"""
        print("\n\nStopping all scrapers...")
        self.running = False
        
        for name, scraper in self.scrapers.items():
            try:
                scraper.stop()
                print(f"✓ Stopped {name} scraper")
            except:
                pass
        
        # Show database statistics
        stats = self.db.get_stats()
        print("\n" + "="*60)
        print("FINAL DATABASE STATISTICS")
        print("="*60)
        for key, value in stats.items():
            print(f"  {key}: {value}")
        print("="*60)
        
        sys.exit(0)

def main():
    """Main entry point"""
    orchestrator = UnifiedScraperOrchestrator()
    
    # Setup signal handlers
    def signal_handler(signum, frame):
        orchestrator.stop()
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Start orchestrator
    orchestrator.start()

if __name__ == "__main__":
    main()