.PHONY: up down restart update weekly dry-run logs shell status report build

# === Container Lifecycle ===

up: ## Build and start the container
	docker compose up -d --build

down: ## Stop and remove the container
	docker compose down

restart: ## Restart the container
	docker compose restart

build: ## Rebuild without starting
	docker compose build

# === Pipeline Runs ===

update: ## Run daily pipeline now (manual data refresh)
	docker compose exec -T volatility-agent /app/run_pipeline.sh --type daily

weekly: ## Run weekly deep-dive now
	docker compose exec -T volatility-agent /app/run_pipeline.sh --type weekly

dry-run: ## Test run without LLM call
	docker compose exec -T volatility-agent /app/run_pipeline.sh --dry-run

ticker: ## Run for a single ticker (usage: make ticker T=SPY)
	docker compose exec -T volatility-agent /app/run_pipeline.sh --ticker $(T)

# === Monitoring ===

logs: ## Tail container logs (live)
	docker compose logs -f --tail=100

cron-logs: ## View cron execution logs
	docker compose exec -T volatility-agent tail -f /app/logs/cron.log

status: ## Show container status
	docker compose ps

# === Development / Debug ===

shell: ## Open bash inside running container
	docker compose exec volatility-agent bash

report: ## Open the latest report (macOS)
	@latest=$$(ls -t output/vol_report_*.html 2>/dev/null | head -1) && \
	if [ -n "$$latest" ]; then \
		echo "Opening $$latest"; \
		open "$$latest" 2>/dev/null || xdg-open "$$latest" 2>/dev/null || echo "Report: $$latest"; \
	else \
		echo "No reports found in output/"; \
	fi

help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-15s\033[0m %s\n", $$1, $$2}'

.DEFAULT_GOAL := help
