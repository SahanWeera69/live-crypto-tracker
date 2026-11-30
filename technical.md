# Technical Guide

This guide describes the current implementation and points to the exact places to customize it. The main entry point is [bitcoin_rate.py](bitcoin_rate.py#L429). Export generation lives in [export_utils.py](export_utils.py#L24), and dashboard styling lives in [ui_config.py](ui_config.py#L16).

## Project Map

| File | Responsibility |
| --- | --- |
| [bitcoin_rate.py](bitcoin_rate.py) | Streamlit page, market/fiat API calls, session state, live updates, chart, AI feedback, and export controls |
| [export_utils.py](export_utils.py) | Shared report details, chart images, and CSV/XLSX/DOCX/PDF/PNG output |
| [ui_config.py](ui_config.py) | Default theme colors, color-picker controls, and dashboard CSS |
| [requirements.txt](requirements.txt) | Python package dependencies |
| [README.md](README.md) | Setup and user instructions |

## Runtime Flow

1. `main()` initializes session state and theme controls, then loads Binance markets and fiat rates.
2. The user selects a crypto asset, quote currency, time zone, and refresh interval.
3. Start sets `running=True` and immediately requests a rate. The live fragment continues polling while `running` is true.
4. Each successful rate fetch appends one display-formatted row to `history` and one numeric timestamped point to `chart_history`.
5. Pause sets `running=False`. The fragment stops polling. AI feedback and export controls are rendered outside the timed fragment, so they remain stable while paused.
6. End stops the tracker and clears current rates, history, chart data, and AI feedback.

Changing the asset, quote currency, or time zone clears the current history and AI summary so the report does not mix different settings. History is held in Streamlit session state and capped by `MAX_HISTORY_ROWS` (currently 100); it is not saved to a database.

## Main App Functions

### Data and AI — `bitcoin_rate.py`

| Function | Behavior / customization |
| --- | --- |
| [`get_market_assets()`](bitcoin_rate.py#L32) | Reads active Binance trading pairs and returns base assets with their supported quote assets. Cached for one hour. Change `EXCHANGE_INFO_URL` to change the market metadata source. |
| [`get_fiat_rates()`](bitcoin_rate.py#L49) | Reads USD-based conversion rates from the configured fiat-rate endpoint. Cached for one hour. |
| [`summary_prompt()`](bitcoin_rate.py#L60) | Builds the prompt sent to the local Ollama model. It includes chart metadata and recorded rates and requests chart details, quick observations, what happened, a summary, and a cautious short-term scenario. Edit this to change summary instructions. |
| [`request_ollama_summary()`](bitcoin_rate.py#L83) | Sends one non-streaming request to the local Ollama `/api/chat` endpoint. Defaults are configured through `OLLAMA_BASE_URL` and `OLLAMA_MODEL`. |
| [`read_market_rates()`](bitcoin_rate.py#L111) | Gets bid/ask prices. It uses a direct Binance quote pair when available; otherwise it uses a USDT/USD pair and converts with the fiat-rate table. |
| [`fetch_rates()`](bitcoin_rate.py#L133) | Updates the latest rates, timestamp, `history`, `chart_history`, `last_fetch`, and error state. Change here if the shape or frequency of a recorded sample changes. |
| [`initialize_state()`](bitcoin_rate.py#L172) | Sets default Streamlit session-state values. Add new persistent-per-session UI state here. |
| [`format_rate()`](bitcoin_rate.py#L196) | Formats displayed and tabular prices with the quote currency. |
| [`build_rate_chart()`](bitcoin_rate.py#L200) | Builds the live Altair chart from numeric chart history and the selected theme colors. |
| [`render_ai_summary()`](bitcoin_rate.py#L245) | Displays the Ollama model selector, custom model input, and summary generation. Summary generation is disabled while live rating is running. |
| [`live_rate_panel()`](bitcoin_rate.py#L292) | One-second Streamlit fragment for current values, chart, zoom controls, and ratings table. Keep slow API calls and export generation out of this function. |
| [`render_exports()`](bitcoin_rate.py#L366) | Creates report payloads and five download buttons. Buttons are disabled while `running` is true. `on_click="ignore"` prevents downloads from triggering an app rerun. |
| [`main()`](bitcoin_rate.py#L429) | Page composition and top-level controls. Start/Pause/End behavior and settings-change resets are controlled here. |

## Session-State Data

| Key | Contents |
| --- | --- |
| `running` | Whether automatic rate collection is active |
| `asset`, `quote_asset` | Selected base and quote assets |
| `time_zone`, `refresh_seconds` | Display time zone and requested polling interval |
| `buy_rate`, `sell_rate` | Latest numeric ask and bid values |
| `last_updated`, `last_fetch` | Last successful timestamp and monotonic polling time |
| `history` | Rows for export/table display: `Date`, `Time`, formatted `Buy`, formatted `Sell` |
| `chart_history` | Numeric chart points: `Timestamp`, `Buy`, `Sell` |
| `markets`, `fiat_rates` | Loaded API metadata used by the rate lookup |
| `zoom_window` | Number of newest chart points shown |
| `theme` | Current colors used by the dashboard and report images |
| `ai_summary` | Most recent AI response or visible provider error; provider errors are excluded from exported reports |

`history` and `chart_history` are appended together in `fetch_rates()`. If you change one schema, update the chart builder and the export helpers that consume it.

## Export Functions

All report formats use the same market details and chart colors. The shared detail list is produced by [`report_details()`](export_utils.py#L36).

| Function | Output |
| --- | --- |
| [`history_dataframe()`](export_utils.py#L24) | Pandas table in the standard `Date`, `Time`, `Buy`, `Sell` column order |
| [`report_details()`](export_utils.py#L36) | Pair, data source, ask/bid meanings, axes, point/record counts, time range, interval, and buy/sell line colors |
| [`_chart_png()`](export_utils.py#L61) | Shared chart-only PNG used as the embedded chart in document exports |
| [`_report_png()`](export_utils.py#L82) | Full PNG report image: details, chart, and the 20 newest ratings; it intentionally omits AI text |
| [`_add_docx_table()`](export_utils.py#L139) | Adds the recorded-ratings table to a Word report |
| [`_report_text_rows()`](export_utils.py#L150) | Shared text/detail rows for CSV and Excel, including AI text when available |
| [`csv_bytes()`](export_utils.py#L158) | Details, chart image as a PNG data URI, optional AI summary, and all recorded ratings. CSV cannot store a native image, so the chart data URI is a text field. |
| [`xlsx_bytes()`](export_utils.py#L177) | Details, embedded chart image, optional AI summary, and all ratings on the Market Report sheet |
| [`docx_bytes()`](export_utils.py#L207) | Details, embedded chart, optional AI summary, and all ratings |
| [`png_bytes()`](export_utils.py#L227) | Report-style PNG with details, chart, and the latest 20 ratings; no AI summary |
| [`pdf_bytes()`](export_utils.py#L231) | Details, embedded chart, optional AI summary, and all ratings |

The user-facing export buttons are built in [`render_exports()`](bitcoin_rate.py#L366). To add a format, create a bytes-returning helper in `export_utils.py`, then add its label, payload, filename, and MIME type to that function's `exports` list.

## Theme Configuration

In [ui_config.py](ui_config.py#L6), `DEFAULT_THEME` contains buy/sell metric colors, buy/sell chart colors, and button colors. [`render_theme_controls()`](ui_config.py#L71) provides the color pickers. [`apply_theme()`](ui_config.py#L16) applies CSS variables and widget styling.

For export charts, the relevant keys are `chart_buy_color` and `chart_sell_color`. The helper [`_chart_colors()`](export_utils.py#L28) also accepts a compact `buy`/`sell` mapping.

## API and Environment Configuration

| Setting / endpoint | Purpose |
| --- | --- |
| `EXCHANGE_INFO_URL` | Binance exchange metadata used to populate crypto asset and quote selectors |
| `TICKER_URL` | Binance book ticker used for bid/ask prices |
| `FIAT_RATES_URL` | USD-based fiat conversion table |
| `OLLAMA_BASE_URL` | Optional Ollama API base; defaults to `http://localhost:11434/api`. The app appends `/chat`. |
| `OLLAMA_MODEL` | Optional local model name; defaults to `qwen2.5:0.5b` |

External references: [Binance Spot market data endpoints](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints), [Ollama chat API](https://docs.ollama.com/api/chat), and [Streamlit fragments](https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment).

## Where to Make Common Changes

| Change wanted | Start here |
| --- | --- |
| Add or change top-level UI controls | [`main()`](bitcoin_rate.py#L429) |
| Change asset discovery or supported markets | [`get_market_assets()`](bitcoin_rate.py#L32) |
| Change rate fallback/conversion behavior | [`read_market_rates()`](bitcoin_rate.py#L111) |
| Change how often automatic samples are collected | `UI_TICK_SECONDS`, `REFRESH_OPTIONS`, and [`live_rate_panel()`](bitcoin_rate.py#L292) |
| Change how each rating row is stored | [`fetch_rates()`](bitcoin_rate.py#L133) |
| Change chart fields, labels, colors, or zoom | [`build_rate_chart()`](bitcoin_rate.py#L200) and [`report_details()`](export_utils.py#L36) |
| Change AI instructions | [`summary_prompt()`](bitcoin_rate.py#L60) |
| Change AI request payload or available Ollama models | [`request_ollama_summary()`](bitcoin_rate.py#L83) or `OLLAMA_MODELS` |
| Change exported report layout or fields | The relevant bytes helper in [export_utils.py](export_utils.py) |
| Change download availability or filenames | [`render_exports()`](bitcoin_rate.py#L366) |
| Change the default appearance | [`DEFAULT_THEME`](ui_config.py#L6) and [`apply_theme()`](ui_config.py#L16) |
| Add a setting that survives reruns in the current session | [`initialize_state()`](bitcoin_rate.py#L172) |

## Run and Validate

From the project directory:

```powershell
.\.venv\Scripts\streamlit.exe run bitcoin_rate.py
```

Compile the Python modules after code changes:

```powershell
.\.venv\Scripts\python.exe -m py_compile bitcoin_rate.py export_utils.py ui_config.py
```

Install Python dependencies with `pip install -r requirements.txt`. For local AI summaries, keep Ollama running and make sure the selected model is installed.
