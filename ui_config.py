"""User-editable visual settings for the Streamlit market dashboard."""

import streamlit as st


DEFAULT_THEME = {
    "buy_color": "#20C997",
    "sell_color": "#FF6B6B",
    "chart_buy_color": "#37FC65",
    "chart_sell_color": "#FF2424",
    "button_color": "#FF4B4B",
    "button_hover_color": "#FFFCFC",
}


def apply_theme(theme):
    """Apply dashboard colors and button hover styling."""
    st.markdown(
        f"""
        <style>
        :root {{
            --buy-color: {theme['buy_color']};
            --sell-color: {theme['sell_color']};
            --button-color: {theme['button_color']};
            --button-hover-color: {theme['button_hover_color']};
        }}
        [data-testid="stMetricValue"] {{
            font-variant-numeric: tabular-nums;
        }}
        .rate-card {{
            border-left: 4px solid;
            border-radius: 8px;
            padding: 0.8rem 1rem;
            background: rgba(255, 255, 255, 0.04);
            transition: transform 160ms ease, box-shadow 160ms ease;
        }}
        .rate-card:hover {{
            transform: translateY(-3px);
            box-shadow: 0 10px 24px rgba(0, 0, 0, 0.18);
        }}
        .buy-card {{ border-color: var(--buy-color); }}
        .sell-card {{ border-color: var(--sell-color); }}
        .rate-label {{ font-size: 0.9rem; opacity: 0.75; }}
        .rate-value {{ font-size: 1.75rem; font-weight: 700; margin-top: 0.2rem; }}
        .buy-card .rate-value {{ color: var(--buy-color); }}
        .sell-card .rate-value {{ color: var(--sell-color); }}
        [data-testid="stButton"] button[kind="primary"] {{
            background: var(--button-color);
            border-color: var(--button-color);
            transition: transform 160ms ease, box-shadow 160ms ease, background 160ms ease;
        }}
        [data-testid="stButton"] button:hover {{
            border-color: var(--button-hover-color);
            color: var(--button-hover-color);
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(255, 107, 107, 0.22);
        }}
        [data-testid="stDownloadButton"] button:hover {{
            border-color: var(--button-hover-color);
            color: var(--button-hover-color);
            transform: translateY(-2px);
            transition: transform 160ms ease, box-shadow 160ms ease;
            box-shadow: 0 8px 20px rgba(255, 107, 107, 0.18);
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_theme_controls():
    """Render optional theme controls and return the selected theme."""
    theme = {}
    with st.expander("Customize appearance"):
        columns = st.columns(3)
        fields = [
            ("buy_color", "Buy metric color"),
            ("sell_color", "Sell metric color"),
            ("chart_buy_color", "Buy chart line"),
            ("chart_sell_color", "Sell chart line"),
            ("button_color", "Primary button"),
            ("button_hover_color", "Button hover"),
        ]
        for index, (key, label) in enumerate(fields):
            with columns[index % 3]:
                theme[key] = st.color_picker(label, DEFAULT_THEME[key], key=f"theme_{key}")
    return {**DEFAULT_THEME, **theme}
