# Live Crypto Tracker

A Streamlit dashboard for monitoring cryptocurrency bid and ask prices from Binance. Explore recent price movements, configure the display, and export market reports in several formats.

> **Disclaimer:** Market data is informational only and is not financial advice. Prices may be delayed, unavailable, or different from prices available when you trade.

## Features

- Discover available Binance spot markets and select a crypto asset and quote currency.
- View live best bid/ask prices and a recent-history chart.
- Choose a refresh interval and display time zone.
- Customize dashboard and chart colors.
- Export a report as PDF, CSV, PNG, DOCX, or XLSX.
- Optionally generate a summary of recorded observations using a local Ollama model.

Price history is held in Streamlit session state and is not persisted between sessions. The tracker keeps at most 100 observations per session. Market data comes from Binance; fiat conversion rates are retrieved from the public ExchangeRate-API endpoint.

## Requirements

- Python 3.10 or newer
- pip
- Internet access for the market and fiat-rate data sources
- Optional: [Ollama](https://ollama.com/) for local AI summaries

## Installation

Clone the repository, change to its directory, then create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the application dependencies:

```bash
python -m pip install -r requirements.txt
```

## Run

Start the dashboard from the project directory:

```bash
python -m streamlit run bitcoin_rate.py
```

Streamlit opens the app at [http://localhost:8501](http://localhost:8501) by default.

## Usage

1. Select a crypto asset, quote currency, time zone, and update interval.
2. Select **Start** to fetch an initial rate and begin periodic updates.
3. Use the chart controls to zoom in, zoom out, or reset the displayed history.
4. Select **Pause** before downloading a report; downloads are disabled while tracking is active.
5. Select **End** to stop tracking and clear the current session's rates and history.

## Optional: Local Ollama summaries

Install and start Ollama, then download one of the supported default models:

```bash
ollama pull qwen2.5:0.5b
```

The app connects to `http://localhost:11434/api` by default and offers `qwen3.5:4b`, `llama3.2:3b`, and `qwen2.5:0.5b`. The selected model must be installed locally. To choose another installed model, use **Other (enter model name)** in the app.

Optional environment variables:

| Variable | Purpose | Default |
| --- | --- | --- |
| `OLLAMA_MODEL` | Default model selection | `qwen2.5:0.5b` |
| `OLLAMA_BASE_URL` | Ollama API base URL; the app appends `/chat` | `http://localhost:11434/api` |

Set either variable before starting Streamlit. For example, in PowerShell:

```powershell
$env:OLLAMA_MODEL = "llama3.2:3b"
python -m streamlit run bitcoin_rate.py
```

The summary feature sends the selected market observations to the configured Ollama endpoint. With the default configuration, processing is local to your machine.

## Project structure

| File | Description |
| --- | --- |
| `bitcoin_rate.py` | Streamlit application, market data retrieval, chart, and controls |
| `export_utils.py` | Shared report and file-export generation |
| `ui_config.py` | Dashboard theme and styling |
| `requirements.txt` | Python runtime dependencies |
| `technical.md` | Implementation notes and customization guide |

## Troubleshooting

- **Market data cannot be loaded:** Check internet access and try again later; the app depends on public API availability.
- **A quote currency is unavailable for a market:** The app may use a USDT or USD market and convert using the fiat-rate data source.
- **Ollama feedback fails:** Ensure Ollama is running, the configured base URL is reachable, and the selected model has been pulled.

## License

This project is licensed under the [MIT License](LICENSE).
