# main.py
from fastapi import FastAPI, Request, BackgroundTasks, HTTPException, Query
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from datetime import datetime, timedelta
from typing import Optional, List, Dict
import asyncio
import json
import os
from pathlib import Path
import uvicorn
import logging

app = FastAPI(title="Odibets Professional Odds Collection Platform", 
              description="Comprehensive virtual sports odds collection and monitoring system",
              version="1.0.0")

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Import scrapers
from scrapers.virtual_matches import VirtualMatchesMonitor
from scrapers.odds_scraper import SimpleScraper
from scrapers.results_scraper import VirtualResultsScraper
from scrapers.standings_scraper import OdibetsStandingsScraper

# Background task manager
class ScraperManager:
    def __init__(self):
        self.active_scrapers = {}
        self.scraper_status = {}
        self.scraper_stats = {}
        self.logs = []
        
    async def start_scraper(self, scraper_type: str, config: dict):
        """Start a scraper in background"""
        if scraper_type in self.active_scrapers:
            return {"error": f"{scraper_type} scraper already running"}
        
        scraper_id = f"{scraper_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # Initialize appropriate scraper
        if scraper_type == "matches":
            scraper = VirtualMatchesMonitor(competition_id=config.get("competition_id", "1"))
        elif scraper_type == "odds":
            scraper = SimpleScraper()
        elif scraper_type == "results":
            scraper = VirtualResultsScraper(base_dir="virtual_data")
        elif scraper_type == "standings":
            scraper = OdibetsStandingsScraper()
        else:
            return {"error": f"Unknown scraper type: {scraper_type}"}
        
        # Store scraper instance
        self.active_scrapers[scraper_type] = {
            "id": scraper_id,
            "instance": scraper,
            "started_at": datetime.now(),
            "config": config
        }
        
        self.scraper_status[scraper_type] = {
            "status": "running",
            "started_at": datetime.now().isoformat(),
            "last_update": datetime.now().isoformat(),
            "stats": {}
        }
        
        # Start the scraper in background
        asyncio.create_task(self._run_scraper(scraper_type, scraper))
        
        return {"success": True, "scraper_id": scraper_id}
    
    async def _run_scraper(self, scraper_type: str, scraper):
        """Run scraper in background"""
        try:
            if scraper_type == "matches":
                await asyncio.to_thread(scraper.monitor_timestamps)
            elif scraper_type == "odds":
                await asyncio.to_thread(scraper.run)
            elif scraper_type == "results":
                await asyncio.to_thread(scraper.run)
            elif scraper_type == "standings":
                await asyncio.to_thread(scraper.run_continuous, 2)
        except Exception as e:
            self.scraper_status[scraper_type]["status"] = "error"
            self.scraper_status[scraper_type]["error"] = str(e)
            self.logs.append({
                "timestamp": datetime.now().isoformat(),
                "type": scraper_type,
                "level": "ERROR",
                "message": str(e)
            })
        finally:
            if scraper_type in self.active_scrapers:
                del self.active_scrapers[scraper_type]
            self.scraper_status[scraper_type]["status"] = "stopped"
    
    def stop_scraper(self, scraper_type: str):
        """Stop a running scraper"""
        if scraper_type in self.active_scrapers:
            scraper_info = self.active_scrapers[scraper_type]
            # Implement graceful shutdown
            if hasattr(scraper_info["instance"], 'running'):
                scraper_info["instance"].running = False
            elif hasattr(scraper_info["instance"], 'scraping_active'):
                scraper_info["instance"].scraping_active = False
            
            del self.active_scrapers[scraper_type]
            self.scraper_status[scraper_type]["status"] = "stopped"
            return {"success": True}
        return {"error": f"{scraper_type} scraper not running"}
    
    def get_status(self):
        """Get status of all scrapers"""
        # Update stats for running scrapers
        for scraper_type, status in self.scraper_status.items():
            if scraper_type in self.active_scrapers:
                status["status"] = "running"
                status["last_update"] = datetime.now().isoformat()
                
                # Get stats from data directory
                status["stats"] = self._get_scraper_stats(scraper_type)
        
        return self.scraper_status
    
    def _get_scraper_stats(self, scraper_type: str) -> dict:
        """Get statistics for a scraper type"""
        base_dir = Path("virtual_data")
        stats = {
            "total_files": 0,
            "last_export": None,
            "total_matches": 0,
            "total_goals": 0
        }
        
        try:
            if scraper_type == "matches":
                csv_dir = base_dir / "live_match" / "csv_exports"
                if csv_dir.exists():
                    stats["total_files"] = len(list(csv_dir.glob("*.csv")))
                    
            elif scraper_type == "odds":
                json_dir = base_dir / "odds" / "json_exports"
                if json_dir.exists():
                    stats["total_files"] = len(list(json_dir.glob("*.json")))
                    
            elif scraper_type == "results":
                csv_dir = base_dir / "results" / "csv_exports"
                if csv_dir.exists():
                    stats["total_files"] = len(list(csv_dir.glob("*.csv")))
                    
            elif scraper_type == "standings":
                csv_dir = base_dir / "standings" / "csv_exports"
                if csv_dir.exists():
                    stats["total_files"] = len(list(csv_dir.glob("*.csv")))
            
            # Get last export time
            tracking_file = base_dir / scraper_type / "admin" / "tracking.json"
            if tracking_file.exists():
                with open(tracking_file, 'r') as f:
                    tracking = json.load(f)
                    stats["last_export"] = tracking.get("last_update")
                    if "statistics" in tracking:
                        stats.update(tracking["statistics"])
                        
        except Exception as e:
            logging.error(f"Error getting stats for {scraper_type}: {e}")
            
        return stats

# Initialize manager
scraper_manager = ScraperManager()

@app.on_event("startup")
async def startup_event():
    """Initialize on startup"""
    # Create necessary directories
    Path("static/css").mkdir(parents=True, exist_ok=True)
    Path("static/js").mkdir(parents=True, exist_ok=True)
    Path("templates").mkdir(exist_ok=True)
    
    # Create CSS file
    create_css_file()
    
    # Create JS file
    create_js_file()

def create_css_file():
    """Create CSS file with professional styling"""
    css_content = """
/* Professional Odds Collection Platform CSS */
:root {
    --primary-color: #1a73e8;
    --secondary-color: #34a853;
    --danger-color: #ea4335;
    --warning-color: #fbbc04;
    --dark-bg: #202124;
    --light-bg: #f8f9fa;
    --card-bg: #ffffff;
    --text-primary: #3c4043;
    --text-secondary: #5f6368;
    --border-color: #dadce0;
}

* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background-color: var(--light-bg);
    color: var(--text-primary);
    line-height: 1.6;
}

/* Navigation */
.navbar {
    background-color: var(--dark-bg);
    color: white;
    padding: 1rem 2rem;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.navbar-brand {
    font-size: 1.5rem;
    font-weight: 600;
    color: white;
    text-decoration: none;
}

.navbar-nav {
    display: flex;
    gap: 1.5rem;
    list-style: none;
}

.nav-link {
    color: rgba(255,255,255,0.8);
    text-decoration: none;
    padding: 0.5rem 1rem;
    border-radius: 4px;
    transition: all 0.3s;
}

.nav-link:hover, .nav-link.active {
    color: white;
    background-color: rgba(255,255,255,0.1);
}

/* Dashboard */
.dashboard {
    padding: 2rem;
    max-width: 1400px;
    margin: 0 auto;
}

.stats-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
    gap: 1.5rem;
    margin-bottom: 2rem;
}

.stat-card {
    background: var(--card-bg);
    border-radius: 8px;
    padding: 1.5rem;
    box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    border: 1px solid var(--border-color);
}

.stat-card h3 {
    color: var(--text-secondary);
    font-size: 0.875rem;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-bottom: 0.5rem;
}

.stat-value {
    font-size: 2rem;
    font-weight: 600;
    color: var(--text-primary);
}

.stat-change {
    font-size: 0.875rem;
    margin-top: 0.5rem;
}

.stat-change.positive { color: var(--secondary-color); }
.stat-change.negative { color: var(--danger-color); }

/* Cards */
.card {
    background: var(--card-bg);
    border-radius: 8px;
    padding: 1.5rem;
    margin-bottom: 1.5rem;
    box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    border: 1px solid var(--border-color);
}

.card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 1rem;
}

.card-title {
    font-size: 1.25rem;
    font-weight: 600;
    color: var(--text-primary);
}

/* Tables */
.table-container {
    overflow-x: auto;
}

table {
    width: 100%;
    border-collapse: collapse;
}

th {
    text-align: left;
    padding: 0.75rem;
    background-color: var(--light-bg);
    color: var(--text-secondary);
    font-weight: 500;
    font-size: 0.875rem;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

td {
    padding: 0.75rem;
    border-bottom: 1px solid var(--border-color);
}

tr:hover {
    background-color: rgba(0,0,0,0.02);
}

/* Buttons */
.btn {
    display: inline-block;
    padding: 0.5rem 1rem;
    border-radius: 4px;
    border: none;
    font-size: 0.875rem;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.3s;
    text-decoration: none;
}

.btn-primary {
    background-color: var(--primary-color);
    color: white;
}

.btn-primary:hover {
    background-color: #1557b0;
}

.btn-secondary {
    background-color: var(--secondary-color);
    color: white;
}

.btn-danger {
    background-color: var(--danger-color);
    color: white;
}

.btn-warning {
    background-color: var(--warning-color);
    color: black;
}

/* Status badges */
.badge {
    display: inline-block;
    padding: 0.25rem 0.5rem;
    border-radius: 12px;
    font-size: 0.75rem;
    font-weight: 500;
}

.badge-success {
    background-color: #e6f4ea;
    color: var(--secondary-color);
}

.badge-danger {
    background-color: #fce8e6;
    color: var(--danger-color);
}

.badge-warning {
    background-color: #fef7e0;
    color: var(--warning-color);
}

/* Progress bar */
.progress {
    width: 100%;
    height: 8px;
    background-color: var(--border-color);
    border-radius: 4px;
    overflow: hidden;
}

.progress-bar {
    height: 100%;
    background-color: var(--primary-color);
    transition: width 0.3s;
}

/* Modal */
.modal {
    display: none;
    position: fixed;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background-color: rgba(0,0,0,0.5);
    z-index: 1000;
}

.modal-content {
    position: relative;
    background-color: white;
    margin: 50px auto;
    padding: 2rem;
    width: 90%;
    max-width: 500px;
    border-radius: 8px;
    box-shadow: 0 4px 6px rgba(0,0,0,0.1);
}

.modal-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 1rem;
}

.close {
    font-size: 1.5rem;
    cursor: pointer;
}

/* Forms */
.form-group {
    margin-bottom: 1rem;
}

.form-label {
    display: block;
    margin-bottom: 0.5rem;
    font-weight: 500;
}

.form-control {
    width: 100%;
    padding: 0.5rem;
    border: 1px solid var(--border-color);
    border-radius: 4px;
    font-size: 1rem;
}

.form-control:focus {
    outline: none;
    border-color: var(--primary-color);
    box-shadow: 0 0 0 2px rgba(26,115,232,0.2);
}

/* Log viewer */
.log-container {
    background-color: var(--dark-bg);
    color: #e8eaed;
    padding: 1rem;
    border-radius: 4px;
    font-family: 'Monaco', 'Menlo', monospace;
    font-size: 0.875rem;
    height: 400px;
    overflow-y: auto;
}

.log-entry {
    margin-bottom: 0.25rem;
    white-space: pre-wrap;
}

.log-info { color: #8ab4f8; }
.log-success { color: #81c995; }
.log-warning { color: #fdd663; }
.log-error { color: #f28b82; }

/* Responsive */
@media (max-width: 768px) {
    .dashboard {
        padding: 1rem;
    }
    
    .stats-grid {
        grid-template-columns: 1fr;
    }
    
    .navbar-nav {
        flex-direction: column;
        gap: 0.5rem;
    }
}
"""
    
    with open("static/css/style.css", "w") as f:
        f.write(css_content)

def create_js_file():
    """Create JavaScript file for dashboard functionality"""
    js_content = """
// Professional Odds Collection Platform JavaScript

class Dashboard {
    constructor() {
        this.initEventListeners();
        this.startAutoRefresh();
    }
    
    initEventListeners() {
        // Scraper control buttons
        document.querySelectorAll('.start-scraper').forEach(btn => {
            btn.addEventListener('click', (e) => this.startScraper(e));
        });
        
        document.querySelectorAll('.stop-scraper').forEach(btn => {
            btn.addEventListener('click', (e) => this.stopScraper(e));
        });
        
        // Modal handling
        document.querySelectorAll('.close').forEach(btn => {
            btn.addEventListener('click', () => this.closeModal());
        });
        
        window.addEventListener('click', (e) => {
            const modal = document.getElementById('configModal');
            if (e.target === modal) this.closeModal();
        });
    }
    
    startAutoRefresh() {
        // Refresh data every 10 seconds
        setInterval(() => this.refreshData(), 10000);
    }
    
    async refreshData() {
        try {
            const response = await fetch('/api/status');
            const data = await response.json();
            this.updateDashboard(data);
        } catch (error) {
            console.error('Error refreshing data:', error);
        }
    }
    
    updateDashboard(data) {
        // Update scraper statuses
        for (const [type, status] of Object.entries(data)) {
            const statusElement = document.getElementById(`status-${type}`);
            if (statusElement) {
                statusElement.textContent = status.status;
                statusElement.className = `badge badge-${status.status === 'running' ? 'success' : 
                                                           status.status === 'error' ? 'danger' : 'warning'}`;
            }
            
            // Update stats
            if (status.stats) {
                const statsElement = document.getElementById(`stats-${type}`);
                if (statsElement) {
                    statsElement.innerHTML = `
                        <div>Files: ${status.stats.total_files || 0}</div>
                        <div>Last: ${status.stats.last_export || 'Never'}</div>
                    `;
                }
            }
        }
    }
    
    async startScraper(event) {
        const btn = event.target;
        const scraperType = btn.dataset.scraper;
        
        // Show configuration modal for scrapers that need config
        if (scraperType === 'matches') {
            this.showConfigModal(scraperType);
        } else {
            await this.executeStart(scraperType, {});
        }
    }
    
    showConfigModal(scraperType) {
        const modal = document.getElementById('configModal');
        const form = document.getElementById('configForm');
        
        // Set up form based on scraper type
        if (scraperType === 'matches') {
            form.innerHTML = `
                <div class="form-group">
                    <label class="form-label">Competition ID</label>
                    <input type="text" class="form-control" id="competitionId" value="1">
                </div>
            `;
        }
        
        modal.style.display = 'block';
        
        // Handle form submission
        document.getElementById('saveConfig').onclick = async () => {
            const config = {};
            if (scraperType === 'matches') {
                config.competition_id = document.getElementById('competitionId').value;
            }
            await this.executeStart(scraperType, config);
            this.closeModal();
        };
    }
    
    async executeStart(scraperType, config) {
        try {
            const response = await fetch('/api/start', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ scraper_type: scraperType, config })
            });
            
            const result = await response.json();
            if (result.success) {
                this.showNotification(`Started ${scraperType} scraper`, 'success');
                await this.refreshData();
            } else {
                this.showNotification(`Error: ${result.error}`, 'error');
            }
        } catch (error) {
            this.showNotification('Error starting scraper', 'error');
        }
    }
    
    async stopScraper(event) {
        const btn = event.target;
        const scraperType = btn.dataset.scraper;
        
        if (!confirm(`Are you sure you want to stop the ${scraperType} scraper?`)) {
            return;
        }
        
        try {
            const response = await fetch('/api/stop', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ scraper_type: scraperType })
            });
            
            const result = await response.json();
            if (result.success) {
                this.showNotification(`Stopped ${scraperType} scraper`, 'success');
                await this.refreshData();
            } else {
                this.showNotification(`Error: ${result.error}`, 'error');
            }
        } catch (error) {
            this.showNotification('Error stopping scraper', 'error');
        }
    }
    
    closeModal() {
        document.getElementById('configModal').style.display = 'none';
    }
    
    showNotification(message, type = 'info') {
        // Create notification element
        const notification = document.createElement('div');
        notification.className = `notification notification-${type}`;
        notification.textContent = message;
        notification.style.cssText = `
            position: fixed;
            top: 20px;
            right: 20px;
            padding: 1rem;
            background-color: ${type === 'success' ? '#34a853' : type === 'error' ? '#ea4335' : '#1a73e8'};
            color: white;
            border-radius: 4px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.2);
            z-index: 1001;
        `;
        
        document.body.appendChild(notification);
        
        // Remove after 3 seconds
        setTimeout(() => {
            notification.remove();
        }, 3000);
    }
}

// Initialize dashboard when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.dashboard = new Dashboard();
});

// Data visualization
class Charts {
    constructor() {
        this.charts = {};
    }
    
    createMatchChart(data) {
        const ctx = document.getElementById('matchChart')?.getContext('2d');
        if (!ctx) return;
        
        this.charts.matches = new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.labels,
                datasets: [{
                    label: 'Matches Processed',
                    data: data.values,
                    borderColor: '#1a73e8',
                    backgroundColor: 'rgba(26,115,232,0.1)',
                    tension: 0.4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: false
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        grid: {
                            color: 'rgba(0,0,0,0.05)'
                        }
                    },
                    x: {
                        grid: {
                            display: false
                        }
                    }
                }
            }
        });
    }
    
    updateChart(chartId, newData) {
        if (this.charts[chartId]) {
            this.charts[chartId].data = newData;
            this.charts[chartId].update();
        }
    }
}
"""
    
    with open("static/js/dashboard.js", "w") as f:
        f.write(js_content)

# Create HTML templates
def create_templates():
    """Create HTML templates"""
    
    # Base template
    base_template = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Odibets Professional Odds Collection Platform</title>
    <link rel="stylesheet" href="/static/css/style.css">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
</head>
<body>
    <nav class="navbar">
        <div class="navbar-brand">🎮 Odibets Pro Odds Collection</div>
        <ul class="navbar-nav">
            <li><a href="/" class="nav-link active">Dashboard</a></li>
            <li><a href="/matches" class="nav-link">Matches</a></li>
            <li><a href="/odds" class="nav-link">Odds</a></li>
            <li><a href="/results" class="nav-link">Results</a></li>
            <li><a href="/standings" class="nav-link">Standings</a></li>
            <li><a href="/logs" class="nav-link">Logs</a></li>
            <li><a href="/exports" class="nav-link">Exports</a></li>
        </ul>
    </nav>
    
    <div class="dashboard">
        {% block content %}{% endblock %}
    </div>
    
    <!-- Configuration Modal -->
    <div id="configModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h2>Scraper Configuration</h2>
                <span class="close">&times;</span>
            </div>
            <form id="configForm">
                <!-- Dynamic form content -->
            </form>
            <div style="margin-top: 1rem; text-align: right;">
                <button class="btn btn-secondary" onclick="dashboard.closeModal()">Cancel</button>
                <button class="btn btn-primary" id="saveConfig">Start Scraper</button>
            </div>
        </div>
    </div>
    
    <script src="/static/js/dashboard.js"></script>
</body>
</html>
"""
    
    # Dashboard template
    dashboard_template = """
{% extends "base.html" %}

{% block content %}
<div class="stats-grid">
    <div class="stat-card">
        <h3>Live Matches</h3>
        <div class="stat-value" id="stats-matches-total">{{ stats.matches.total_files|default(0) }}</div>
        <div class="stat-change positive">+{{ stats.matches.new_today|default(0) }} today</div>
    </div>
    
    <div class="stat-card">
        <h3>Odds Records</h3>
        <div class="stat-value" id="stats-odds-total">{{ stats.odds.total_files|default(0) }}</div>
        <div class="stat-change positive">{{ stats.odds.unique_markets|default(0) }} markets</div>
    </div>
    
    <div class="stat-card">
        <h3>Results</h3>
        <div class="stat-value" id="stats-results-total">{{ stats.results.total_files|default(0) }}</div>
        <div class="stat-change">{{ stats.results.total_matches|default(0) }} matches</div>
    </div>
    
    <div class="stat-card">
        <h3>Standings</h3>
        <div class="stat-value" id="stats-standings-total">{{ stats.standings.total_files|default(0) }}</div>
        <div class="stat-change">{{ stats.standings.total_teams|default(0) }} teams</div>
    </div>
</div>

<div class="card">
    <div class="card-header">
        <h2 class="card-title">Scraper Control Panel</h2>
    </div>
    
    <div class="table-container">
        <table>
            <thead>
                <tr>
                    <th>Scraper</th>
                    <th>Status</th>
                    <th>Last Run</th>
                    <th>Statistics</th>
                    <th>Actions</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td><strong>Live Matches</strong><br><small>Tracks virtual matches in real-time</small></td>
                    <td><span id="status-matches" class="badge badge-{{ 'success' if scrapers.matches.status == 'running' else 'warning' }}">{{ scrapers.matches.status|default('stopped') }}</span></td>
                    <td>{{ scrapers.matches.last_update|default('Never') }}</td>
                    <td id="stats-matches">{{ scrapers.matches.stats|tojson }}</td>
                    <td>
                        <button class="btn btn-primary start-scraper" data-scraper="matches">Start</button>
                        <button class="btn btn-danger stop-scraper" data-scraper="matches">Stop</button>
                    </td>
                </tr>
                <tr>
                    <td><strong>Odds Collector</strong><br><small>Collects odds for all markets</small></td>
                    <td><span id="status-odds" class="badge badge-{{ 'success' if scrapers.odds.status == 'running' else 'warning' }}">{{ scrapers.odds.status|default('stopped') }}</span></td>
                    <td>{{ scrapers.odds.last_update|default('Never') }}</td>
                    <td id="stats-odds">{{ scrapers.odds.stats|tojson }}</td>
                    <td>
                        <button class="btn btn-primary start-scraper" data-scraper="odds">Start</button>
                        <button class="btn btn-danger stop-scraper" data-scraper="odds">Stop</button>
                    </td>
                </tr>
                <tr>
                    <td><strong>Results Scraper</strong><br><small>Fetches completed match results</small></td>
                    <td><span id="status-results" class="badge badge-{{ 'success' if scrapers.results.status == 'running' else 'warning' }}">{{ scrapers.results.status|default('stopped') }}</span></td>
                    <td>{{ scrapers.results.last_update|default('Never') }}</td>
                    <td id="stats-results">{{ scrapers.results.stats|tojson }}</td>
                    <td>
                        <button class="btn btn-primary start-scraper" data-scraper="results">Start</button>
                        <button class="btn btn-danger stop-scraper" data-scraper="results">Stop</button>
                    </td>
                </tr>
                <tr>
                    <td><strong>Standings Tracker</strong><br><small>Monitors league standings</small></td>
                    <td><span id="status-standings" class="badge badge-{{ 'success' if scrapers.standings.status == 'running' else 'warning' }}">{{ scrapers.standings.status|default('stopped') }}</span></td>
                    <td>{{ scrapers.standings.last_update|default('Never') }}</td>
                    <td id="stats-standings">{{ scrapers.standings.stats|tojson }}</td>
                    <td>
                        <button class="btn btn-primary start-scraper" data-scraper="standings">Start</button>
                        <button class="btn btn-danger stop-scraper" data-scraper="standings">Stop</button>
                    </td>
                </tr>
            </tbody>
        </table>
    </div>
</div>

<div class="card">
    <div class="card-header">
        <h2 class="card-title">Recent Activity</h2>
    </div>
    
    <div class="log-container" id="activityLog">
        {% for log in logs %}
        <div class="log-entry log-{{ log.level|lower }}">[{{ log.timestamp }}] {{ log.message }}</div>
        {% endfor %}
    </div>
</div>

<div class="card">
    <div class="card-header">
        <h2 class="card-title">Performance Metrics</h2>
    </div>
    <div style="height: 300px;">
        <canvas id="matchChart"></canvas>
    </div>
</div>

<script>
    // Initialize charts with data
    document.addEventListener('DOMContentLoaded', function() {
        const charts = new Charts();
        charts.createMatchChart({
            labels: {{ chart_labels|tojson }},
            values: {{ chart_values|tojson }}
        });
    });
</script>
{% endblock %}
"""
    
    # Exports template
    exports_template = """
{% extends "base.html" %}

{% block content %}
<div class="card">
    <div class="card-header">
        <h2 class="card-title">Data Exports</h2>
    </div>
    
    <div class="table-container">
        <table>
            <thead>
                <tr>
                    <th>Type</th>
                    <th>Filename</th>
                    <th>Date</th>
                    <th>Size</th>
                    <th>Actions</th>
                </tr>
            </thead>
            <tbody>
                {% for export in exports %}
                <tr>
                    <td><span class="badge badge-{{ export.type }}">{{ export.type|upper }}</span></td>
                    <td>{{ export.filename }}</td>
                    <td>{{ export.date }}</td>
                    <td>{{ export.size }}</td>
                    <td>
                        <a href="/download/{{ export.path }}" class="btn btn-primary">Download</a>
                    </td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>
</div>
{% endblock %}
"""
    
    # Save templates
    Path("templates").mkdir(exist_ok=True)
    
    with open("templates/base.html", "w") as f:
        f.write(base_template)
    
    with open("templates/dashboard.html", "w") as f:
        f.write(dashboard_template)
    
    with open("templates/exports.html", "w") as f:
        f.write(exports_template)

# Create templates on startup
create_templates()

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Main dashboard"""
    # Get scraper status
    scrapers = scraper_manager.get_status()
    
    # Get recent logs
    logs = scraper_manager.logs[-50:]  # Last 50 logs
    
    # Get statistics
    stats = {}
    for scraper_type in ["matches", "odds", "results", "standings"]:
        stats[scraper_type] = scraper_manager._get_scraper_stats(scraper_type)
    
    # Chart data
    chart_labels = []
    chart_values = []
    
    # Get last 10 exports
    base_dir = Path("virtual_data")
    if base_dir.exists():
        # Find all CSV files across directories
        csv_files = list(base_dir.rglob("*.csv"))
        csv_files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        
        for i, csv_file in enumerate(csv_files[:10]):
            chart_labels.append(csv_file.stem)
            chart_values.append(csv_file.stat().st_size // 1024)  # Size in KB
    
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "scrapers": scrapers,
        "logs": logs,
        "stats": stats,
        "chart_labels": chart_labels,
        "chart_values": chart_values
    })

@app.get("/matches", response_class=HTMLResponse)
async def matches_page(request: Request):
    """Live matches page"""
    return templates.TemplateResponse("matches.html", {"request": request})

@app.get("/odds", response_class=HTMLResponse)
async def odds_page(request: Request):
    """Odds collection page"""
    return templates.TemplateResponse("odds.html", {"request": request})

@app.get("/results", response_class=HTMLResponse)
async def results_page(request: Request):
    """Results page"""
    return templates.TemplateResponse("results.html", {"request": request})

@app.get("/standings", response_class=HTMLResponse)
async def standings_page(request: Request):
    """Standings page"""
    return templates.TemplateResponse("standings.html", {"request": request})

@app.get("/logs", response_class=HTMLResponse)
async def logs_page(request: Request):
    """Logs viewer page"""
    return templates.TemplateResponse("logs.html", {"request": request})

@app.get("/exports", response_class=HTMLResponse)
async def exports_page(request: Request):
    """Exports management page"""
    exports = []
    
    base_dir = Path("virtual_data")
    if base_dir.exists():
        # Find all export files
        for file_type in ["csv_exports", "json_exports"]:
            for file_path in base_dir.rglob(f"*{file_type}/*"):
                if file_path.is_file():
                    exports.append({
                        "type": file_path.suffix[1:],
                        "filename": file_path.name,
                        "date": datetime.fromtimestamp(file_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                        "size": f"{file_path.stat().st_size / 1024:.1f} KB",
                        "path": str(file_path.relative_to(base_dir))
                    })
    
    # Sort by date
    exports.sort(key=lambda x: x["date"], reverse=True)
    
    return templates.TemplateResponse("exports.html", {
        "request": request,
        "exports": exports[:100]  # Last 100 exports
    })

@app.get("/api/status")
async def api_status():
    """API endpoint for scraper status"""
    return scraper_manager.get_status()

@app.post("/api/start")
async def api_start_scraper(request: Request):
    """API endpoint to start a scraper"""
    data = await request.json()
    scraper_type = data.get("scraper_type")
    config = data.get("config", {})
    
    result = await scraper_manager.start_scraper(scraper_type, config)
    return result

@app.post("/api/stop")
async def api_stop_scraper(request: Request):
    """API endpoint to stop a scraper"""
    data = await request.json()
    scraper_type = data.get("scraper_type")
    
    result = scraper_manager.stop_scraper(scraper_type)
    return result

@app.get("/api/stats/{scraper_type}")
async def api_scraper_stats(scraper_type: str):
    """Get statistics for a specific scraper"""
    return scraper_manager._get_scraper_stats(scraper_type)

@app.get("/api/logs")
async def api_logs(limit: int = Query(100, ge=1, le=1000)):
    """Get recent logs"""
    return scraper_manager.logs[-limit:]

@app.get("/api/export/list")
async def api_export_list(type: Optional[str] = None):
    """List available exports"""
    exports = []
    
    base_dir = Path("virtual_data")
    if base_dir.exists():
        search_pattern = f"*{type}*" if type else "*"
        for file_path in base_dir.rglob(search_pattern):
            if file_path.is_file() and file_path.suffix in ['.csv', '.json', '.txt']:
                exports.append({
                    "name": file_path.name,
                    "path": str(file_path),
                    "size": file_path.stat().st_size,
                    "modified": datetime.fromtimestamp(file_path.stat().st_mtime).isoformat()
                })
    
    return exports

@app.get("/download/{file_path:path}")
async def download_file(file_path: str):
    """Download a file"""
    full_path = Path("virtual_data") / file_path
    if full_path.exists() and full_path.is_file():
        return FileResponse(
            path=full_path,
            filename=full_path.name,
            media_type='application/octet-stream'
        )
    raise HTTPException(status_code=404, detail="File not found")

@app.get("/api/search")
async def search_data(
    query: str,
    scraper_type: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200)
):
    """Search across all collected data"""
    results = []
    
    base_dir = Path("virtual_data")
    if not base_dir.exists():
        return results
    
    # Determine which directories to search
    if scraper_type:
        search_dirs = [base_dir / scraper_type]
    else:
        search_dirs = [base_dir / d for d in ["live_match", "odds", "results", "standings"] if (base_dir / d).exists()]
    
    for search_dir in search_dirs:
        # Search in JSON files
        for json_file in search_dir.rglob("*.json"):
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    
                # Simple text search in JSON data
                if query.lower() in json_file.name.lower() or \
                   query.lower() in str(data).lower():
                    results.append({
                        "type": "json",
                        "file": str(json_file.relative_to(base_dir)),
                        "modified": datetime.fromtimestamp(json_file.stat().st_mtime).isoformat()
                    })
                    
                    if len(results) >= limit:
                        break
            except:
                continue
    
    return results[:limit]

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )