#!/bin/bash
set -e

echo "=== Volatility Agent Container Starting ==="

# Initialize the database on first run
python setup_db.py

# If a command was passed (e.g., docker exec ... python main.py), run it directly
if [ "$1" = "run" ]; then
    shift
    exec python main.py "$@"
fi

# Otherwise, set up cron and run in daemon mode
echo "Setting up cron schedules..."

# Build environment export block for cron (cron doesn't inherit env vars)
ENV_FILE="/app/.cronenv"
env | grep -E '^(FRED_API_KEY|CF_ACCESS_CLIENT_ID|CF_ACCESS_CLIENT_SECRET|OLLAMA_URL|OLLAMA_MODEL|TZ|PATH|HOME|PYTHONPATH)=' > "$ENV_FILE" 2>/dev/null || true

# Cron wrapper script that sources environment
cat > /app/run_pipeline.sh << 'SCRIPT'
#!/bin/bash
set -a
source /app/.cronenv
set +a
cd /app
python main.py "$@" >> /app/logs/cron.log 2>&1
SCRIPT
chmod +x /app/run_pipeline.sh

# Configure cron schedules from environment variables
CRON_DAILY="${CRON_DAILY:-30 16 * * 1-5}"
CRON_WEEKLY="${CRON_WEEKLY:-0 18 * * 5}"

cat > /etc/cron.d/volatility-agent << EOF
# Daily post-close report
${CRON_DAILY} root /app/run_pipeline.sh --type daily

# Weekly deep-dive report (Friday)
${CRON_WEEKLY} root /app/run_pipeline.sh --type weekly

# Empty line required by cron
EOF

chmod 0644 /etc/cron.d/volatility-agent
crontab /etc/cron.d/volatility-agent

echo "Cron schedules configured:"
echo "  Daily:  ${CRON_DAILY}"
echo "  Weekly: ${CRON_WEEKLY}"
echo ""
echo "Container ready. Cron is running in foreground."
echo "Use 'make update' or 'docker exec' to trigger manual runs."
echo "=== Watching for scheduled runs ==="

# Start cron in foreground (keeps container alive)
exec cron -f
