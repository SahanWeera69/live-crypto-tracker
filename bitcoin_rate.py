"""Streamlit application for live Bitcoin buy and sell rates."""

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from time import monotonic
from zoneinfo import ZoneInfo, available_timezones

import altair as alt
import streamlit as st

from export_utils import csv_bytes, docx_bytes, pdf_bytes, png_bytes, report_details, xlsx_bytes
from ui_config import apply_theme, render_theme_controls


EXCHANGE_INFO_URL = "https://api.binance.com/api/v3/exchangeInfo"
TICKER_URL = "https://api.binance.com/api/v3/ticker/bookTicker?symbol={}"
FIAT_RATES_URL = "https://open.er-api.com/v6/latest/USD"
OLLAMA_CHAT_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/api") + "/chat"
OLLAMA_MODELS = ["qwen3.5:4b", "llama3.2:3b", "qwen2.5:0.5b"]
CUSTOM_OLLAMA_MODEL = "Other (enter model name)"
UI_TICK_SECONDS = 1
MAX_HISTORY_ROWS = 100
REFRESH_OPTIONS = [1, 2, 5, 10, 30, 40]
TIME_ZONE_OPTIONS = sorted(available_timezones())
ZOOM_OPTIONS = [10, 25, 50, 100]


@st.cache_data(ttl=3600)
def get_market_assets():
    """Discover active crypto assets and their direct Binance quote assets."""
    request = urllib.request.Request(
        EXCHANGE_INFO_URL,
        headers={"User-Agent": "bitcoin-rate-streamlit/1.0"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        data = json.load(response)

    markets = {}
    for symbol in data["symbols"]:
        if symbol["status"] == "TRADING":
            markets.setdefault(symbol["baseAsset"], set()).add(symbol["quoteAsset"])
    return {asset: sorted(quotes) for asset, quotes in markets.items()}


@st.cache_data(ttl=3600)
def get_fiat_rates():
    """Load live USD conversion rates, including currencies such as LKR."""
    request = urllib.request.Request(
        FIAT_RATES_URL,
        headers={"User-Agent": "bitcoin-rate-streamlit/1.0"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        data = json.load(response)
    return data["rates"]


def summary_prompt(history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors):
    history_text = "\n".join(
        f"{row['Date']} {row['Time']}: buy {row['Buy']}, sell {row['Sell']}"
        for row in history[-MAX_HISTORY_ROWS:]
    )
    chart_details = "\n".join(
        f"{label}: {value}"
        for label, value in report_details(
            history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors
        )
    )
    return (
        f"Analyze the recorded {asset}/{quote_asset} ratings and the chart details below. "
        "Use only this data; do not claim external market knowledge. Return these sections: "
        "Quick observations; What happened in the recorded ratings; Summary; "
        "Cautious short-term scenario. Compare the first and last observations, "
        "describe buy/sell spread behavior, and distinguish observed facts from any uncertain "
        "future scenario. Do not present this as financial advice.\n\n"
        f"Chart generation details:\n{chart_details}\n\n"
        f"Recorded ratings, oldest first:\n{history_text}"
    )


def request_ollama_summary(
    history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors, model
):
    """Generate feedback through a local Ollama model without an API key."""
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": summary_prompt(
                    history, chart_history, asset, quote_asset, time_zone, refresh_seconds, chart_colors
                ),
            }
        ],
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 300},
    }
    request = urllib.request.Request(
        OLLAMA_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        data = json.load(response)
    return data.get("message", {}).get("content", "").strip()


def read_market_rates(asset, quote_asset, markets, fiat_rates):
    """Return the best buy and sell rates for a crypto/quote pair."""
    direct_quote_assets = markets.get(asset, [])
    if quote_asset in direct_quote_assets:
        symbol = f"{asset}{quote_asset}"
        conversion_rate = 1.0
    else:
        fallback_quote = "USDT" if "USDT" in direct_quote_assets else "USD"
        symbol = f"{asset}{fallback_quote}"
        conversion_rate = float(fiat_rates[quote_asset])
    request = urllib.request.Request(
        TICKER_URL.format(symbol),
        headers={"User-Agent": "bitcoin-rate-streamlit/1.0"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        data = json.load(response)

    sell_rate = float(data["bidPrice"])
    buy_rate = float(data["askPrice"])
    return buy_rate * conversion_rate, sell_rate * conversion_rate


def fetch_rates():
    """Fetch rates and store the latest result in the Streamlit session."""
    try:
        buy_rate, sell_rate = read_market_rates(
            st.session_state.asset,
            st.session_state.quote_asset,
            st.session_state.markets,
            st.session_state.fiat_rates,
        )
        updated_at = datetime.now(timezone.utc)
        st.session_state.buy_rate = buy_rate
        st.session_state.sell_rate = sell_rate
        time_zone = ZoneInfo(st.session_state.time_zone)
        local_updated_at = updated_at.astimezone(time_zone)
        st.session_state.last_updated = local_updated_at
        st.session_state.history.append(
            {
                "Date": local_updated_at.strftime("%Y-%m-%d"),
                "Time": local_updated_at.strftime("%H:%M:%S"),
                "Buy": format_rate(buy_rate, st.session_state.quote_asset),
                "Sell": format_rate(sell_rate, st.session_state.quote_asset),
            }
        )
        st.session_state.chart_history.append(
            {
                "Time": local_updated_at.strftime("%H:%M:%S"),
                "Timestamp": local_updated_at,
                "Buy": buy_rate,
                "Sell": sell_rate,
            }
        )
        st.session_state.history = st.session_state.history[-MAX_HISTORY_ROWS:]
        st.session_state.chart_history = st.session_state.chart_history[-MAX_HISTORY_ROWS:]
        st.session_state.last_fetch = monotonic()
        st.session_state.error = None
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as error:
        st.session_state.error = f"Could not fetch the market rates: {error}"


def initialize_state():
    defaults = {
        "running": False,
        "buy_rate": None,
        "sell_rate": None,
        "last_updated": None,
        "error": None,
        "history": [],
        "chart_history": [],
        "quote_asset": "USDT",
        "asset": "BTC",
        "time_zone": "UTC",
        "refresh_seconds": 1,
        "last_fetch": 0.0,
        "markets": {},
        "fiat_rates": {},
        "zoom_window": 100,
        "theme": {},
        "ai_summary": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def format_rate(rate, quote_asset):
    return f"{rate:,.2f} {quote_asset}" if rate is not None else "--"


def build_rate_chart(chart_history, quote_asset, zoom_window, theme):
    visible_history = chart_history[-zoom_window:]
    chart_data = []
    for point in visible_history:
        chart_data.extend(
            [
                {
                    "Timestamp": point["Timestamp"].isoformat(),
                    "Side": "Buy",
                    "Rate": point["Buy"],
                },
                {
                    "Timestamp": point["Timestamp"].isoformat(),
                    "Side": "Sell",
                    "Rate": point["Sell"],
                },
            ]
        )

    zoom_selection = alt.selection_interval(bind="scales")
    return (
        alt.Chart(alt.Data(values=chart_data))
        .mark_line(point=True)
        .encode(
            x=alt.X("Timestamp:T", title="Time"),
            y=alt.Y("Rate:Q", title=f"Price ({quote_asset})", scale=alt.Scale(zero=False)),
            color=alt.Color(
                "Side:N",
                title="Rate type",
                scale=alt.Scale(
                    domain=["Buy", "Sell"],
                    range=[theme["chart_buy_color"], theme["chart_sell_color"]],
                ),
            ),
            tooltip=[
                alt.Tooltip("Timestamp:T", title="Time"),
                alt.Tooltip("Side:N", title="Type"),
                alt.Tooltip("Rate:Q", title=f"Price ({quote_asset})", format=",.2f"),
            ],
        )
        .add_params(zoom_selection)
        .properties(height=360)
    )


def render_ai_summary():
    """Render the opt-in local Ollama feedback control for past ratings."""
    if not st.session_state.history:
        return
    st.subheader("AI Feedback on Past Ratings")
    with st.expander("Generate a summary with Ollama"):
        configured_model = os.getenv("OLLAMA_MODEL", OLLAMA_MODELS[-1]).strip()
        if not configured_model:
            configured_model = OLLAMA_MODELS[-1]
        model_options = [*OLLAMA_MODELS, CUSTOM_OLLAMA_MODEL]
        default_model = configured_model if configured_model in OLLAMA_MODELS else CUSTOM_OLLAMA_MODEL
        model_choice = st.selectbox(
            "Ollama model",
            model_options,
            index=model_options.index(default_model),
        )
        model = model_choice
        if model_choice == CUSTOM_OLLAMA_MODEL:
            model = st.text_input(
                "Other Ollama model",
                value=configured_model if configured_model not in OLLAMA_MODELS else "",
                placeholder="e.g. gemma3:4b",
                help="Enter an installed Ollama model tag, such as gemma3:4b.",
            )
        st.caption("Runs locally through Ollama at http://localhost:11434. No API key required.")
        button_disabled = st.session_state.running or not model.strip()

        if st.button("Generate feedback", disabled=button_disabled, use_container_width=True):
            with st.spinner("Reviewing the past ratings..."):
                try:
                    st.session_state.ai_summary = request_ollama_summary(
                        st.session_state.history,
                        st.session_state.chart_history,
                        st.session_state.asset,
                        st.session_state.quote_asset,
                        st.session_state.time_zone,
                        st.session_state.refresh_seconds,
                        st.session_state.theme,
                        model.strip(),
                    )
                except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, ValueError) as error:
                    st.session_state.ai_summary = f"Ollama could not generate feedback: {error}"
        if st.session_state.ai_summary:
            st.markdown(st.session_state.ai_summary)


@st.fragment(run_every=UI_TICK_SECONDS)
def live_rate_panel():
    should_fetch = (
        st.session_state.running
        and monotonic() - st.session_state.last_fetch
        >= st.session_state.refresh_seconds
    )
    if should_fetch:
        fetch_rates()

    if st.session_state.error:
        st.error(st.session_state.error)

    buy_column, sell_column = st.columns(2)
    with buy_column:
        st.markdown(
            f'<div class="rate-card buy-card"><div class="rate-label">Buy {st.session_state.asset}</div>'
            f'<div class="rate-value">{format_rate(st.session_state.buy_rate, st.session_state.quote_asset)}</div></div>',
            unsafe_allow_html=True,
        )
    with sell_column:
        st.markdown(
            f'<div class="rate-card sell-card"><div class="rate-label">Sell {st.session_state.asset}</div>'
            f'<div class="rate-value">{format_rate(st.session_state.sell_rate, st.session_state.quote_asset)}</div></div>',
            unsafe_allow_html=True,
        )

    if st.session_state.last_updated:
        updated = st.session_state.last_updated.strftime("%Y-%m-%d %H:%M:%S")
        st.caption(
            f"{st.session_state.asset}/{st.session_state.quote_asset} | {st.session_state.time_zone} "
            f"| Last updated: {updated}"
        )
    else:
        st.info("Press Start to begin receiving live rates.")

    st.subheader("Live Rate Chart")
    if st.session_state.chart_history:
        zoom_in, zoom_out, reset_zoom = st.columns(3)
        with zoom_in:
            if st.button("Zoom In", use_container_width=True):
                current_index = ZOOM_OPTIONS.index(st.session_state.zoom_window)
                st.session_state.zoom_window = ZOOM_OPTIONS[max(current_index - 1, 0)]
        with zoom_out:
            if st.button("Zoom Out", use_container_width=True):
                current_index = ZOOM_OPTIONS.index(st.session_state.zoom_window)
                st.session_state.zoom_window = ZOOM_OPTIONS[min(current_index + 1, len(ZOOM_OPTIONS) - 1)]
        with reset_zoom:
            if st.button("Reset Zoom", use_container_width=True):
                st.session_state.zoom_window = MAX_HISTORY_ROWS

        st.caption(f"Showing the latest {st.session_state.zoom_window} points. Use drag or scroll on the chart for finer zooming.")
        st.altair_chart(
            build_rate_chart(
                st.session_state.chart_history,
                st.session_state.quote_asset,
                st.session_state.zoom_window,
                st.session_state.theme,
            ),
            use_container_width=True,
        )
    else:
        st.caption("The chart will appear after the first live update.")

    st.subheader("Past Ratings")
    if st.session_state.history:
        st.dataframe(
            list(reversed(st.session_state.history)),
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.caption("Past buy and sell rates will appear here after the first update.")


def render_exports():
    if not st.session_state.history:
        return

    export_columns = st.columns(5)
    report_args = (
        st.session_state.history,
        st.session_state.chart_history,
        st.session_state.asset,
        st.session_state.quote_asset,
        st.session_state.time_zone,
        st.session_state.refresh_seconds,
        st.session_state.theme,
    )
    ai_summary = st.session_state.ai_summary
    if ai_summary.startswith("Ollama could not generate feedback:"):
        ai_summary = ""
    asset_file = st.session_state.asset.lower()
    exports = [
        (
            "PDF",
            pdf_bytes(*report_args, ai_summary),
            f"{asset_file}_report.pdf",
            "application/pdf",
        ),
        (
            "CSV",
            csv_bytes(*report_args, ai_summary),
            f"{asset_file}_report.csv",
            "text/csv",
        ),
        (
            "PNG",
            png_bytes(*report_args),
            f"{asset_file}_report.png",
            "image/png",
        ),
        (
            "DOCX",
            docx_bytes(*report_args, ai_summary),
            f"{asset_file}_report.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        (
            "Excel",
            xlsx_bytes(*report_args, ai_summary),
            f"{asset_file}_report.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
    ]
    for column, (label, data, filename, mime_type) in zip(export_columns, exports):
        with column:
            st.download_button(
                label,
                data,
                filename,
                mime_type,
                use_container_width=True,
                disabled=st.session_state.running,
                on_click="ignore",
            )


def main():
    st.set_page_config(page_title="Bitcoin Rates", page_icon="₿", layout="centered")
    initialize_state()
    theme = render_theme_controls()
    st.session_state.theme = theme
    apply_theme(theme)

    st.title("Crypto Buy and Sell Rates")
    try:
        markets = get_market_assets()
        fiat_rates = get_fiat_rates()
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as error:
        st.error(f"Could not load available currencies: {error}")
        return

    st.session_state.markets = markets
    st.session_state.fiat_rates = fiat_rates
    asset_options = sorted(
        asset
        for asset, quotes in markets.items()
        if "USDT" in quotes or "USD" in quotes
    )
    if st.session_state.asset not in asset_options:
        st.session_state.asset = "BTC" if "BTC" in asset_options else asset_options[0]
    direct_quote_assets = markets[st.session_state.asset]
    quote_assets = sorted(set(direct_quote_assets) | set(fiat_rates))

    if st.session_state.quote_asset not in quote_assets:
        st.session_state.quote_asset = quote_assets[0]

    st.caption("Live crypto order-book rates from Binance")
    crypto_column, settings_column, timezone_column, interval_column = st.columns(4)
    with crypto_column:
        selected_asset = st.selectbox(
            "Crypto asset",
            asset_options,
            index=asset_options.index(st.session_state.asset),
        )
    with settings_column:
        selected_quote = st.selectbox(
            "Quote currency",
            quote_assets,
            index=quote_assets.index(st.session_state.quote_asset),
        )
    with timezone_column:
        selected_time_zone = st.selectbox(
            "Time zone",
            TIME_ZONE_OPTIONS,
            index=TIME_ZONE_OPTIONS.index(st.session_state.time_zone),
        )
    with interval_column:
        selected_interval = st.selectbox(
            "Update interval",
            REFRESH_OPTIONS,
            index=REFRESH_OPTIONS.index(st.session_state.refresh_seconds),
            format_func=lambda seconds: f"Every {seconds} second(s)",
        )

    if (
        selected_asset != st.session_state.asset
        or selected_quote != st.session_state.quote_asset
        or selected_time_zone != st.session_state.time_zone
    ):
        st.session_state.asset = selected_asset
        st.session_state.quote_asset = selected_quote
        st.session_state.time_zone = selected_time_zone
        st.session_state.buy_rate = None
        st.session_state.sell_rate = None
        st.session_state.last_updated = None
        st.session_state.history = []
        st.session_state.chart_history = []
        st.session_state.ai_summary = ""
        st.session_state.last_fetch = 0.0
        st.session_state.zoom_window = MAX_HISTORY_ROWS
    st.session_state.refresh_seconds = selected_interval

    start_column, pause_column, end_column, refresh_column = st.columns(4)
    with start_column:
        if st.button("Start", type="primary", use_container_width=True):
            st.session_state.running = True
            fetch_rates()
    with pause_column:
        if st.button("Pause", use_container_width=True):
            st.session_state.running = False
    with end_column:
        if st.button("End", use_container_width=True):
            st.session_state.running = False
            st.session_state.buy_rate = None
            st.session_state.sell_rate = None
            st.session_state.last_updated = None
            st.session_state.error = None
            st.session_state.history = []
            st.session_state.chart_history = []
            st.session_state.ai_summary = ""
            st.session_state.last_fetch = 0.0
            st.session_state.zoom_window = MAX_HISTORY_ROWS
    with refresh_column:
        if st.button("Refresh", use_container_width=True):
            fetch_rates()

    st.divider()
    live_rate_panel()
    render_ai_summary()
    render_exports()


if __name__ == "__main__":
    main()
