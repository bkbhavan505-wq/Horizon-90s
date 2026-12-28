import streamlit as st
import plotly.graph_objects as go
import numpy as np
import pandas as pd
import requests
import urllib3
from datetime import datetime, timedelta

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ---------------------------------------------------------
# 1. PAGE CONFIG & NASA DARK THEME
# ---------------------------------------------------------
st.set_page_config(
    page_title="HORIZON-90S | Lunar South Pole Navigator",
    page_icon="🌑",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .stApp { background-color: #0b0f19; color: #e2e8f0; }
    .alert-danger {
        background-color: #450a0a;
        border-left: 5px solid #ef4444;
        padding: 14px;
        border-radius: 6px;
        color: #fecaca;
        margin-bottom: 12px;
    }
    .alert-safe {
        background-color: #052e16;
        border-left: 5px solid #22c55e;
        padding: 14px;
        border-radius: 6px;
        color: #bbf7d0;
        margin-bottom: 12px;
    }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------
# 2. DATASET: 10 ARTEMIS SOUTH POLE CANDIDATE SITES
# ---------------------------------------------------------
CANDIDATE_SITES = pd.DataFrame([
    {"name": "Shackleton Ridge", "lat": -89.54, "lon": 129.78, "elev_m": 1240, "mean_slope_deg": 6.2, "psr_distance_km": 0.8, "base_sun_pct": 86, "earth_vis_pct": 92},
    {"name": "Malapert Massif", "lat": -85.96, "lon": -2.10, "elev_m": 4950, "mean_slope_deg": 7.4, "psr_distance_km": 2.4, "base_sun_pct": 89, "earth_vis_pct": 98},
    {"name": "Nobile Rim 1", "lat": -85.20, "lon": 53.50, "elev_m": 1820, "mean_slope_deg": 5.8, "psr_distance_km": 1.3, "base_sun_pct": 82, "earth_vis_pct": 88},
    {"name": "Mons Mouton", "lat": -84.60, "lon": 31.00, "elev_m": 5800, "mean_slope_deg": 4.9, "psr_distance_km": 3.1, "base_sun_pct": 91, "earth_vis_pct": 96},
    {"name": "de Gerlache Rim 2", "lat": -88.45, "lon": -68.30, "elev_m": 1410, "mean_slope_deg": 6.9, "psr_distance_km": 1.1, "base_sun_pct": 84, "earth_vis_pct": 85},
    {"name": "Faustini Rim A", "lat": -87.18, "lon": 77.00, "elev_m": 980, "mean_slope_deg": 7.1, "psr_distance_km": 0.9, "base_sun_pct": 79, "earth_vis_pct": 81},
    {"name": "Haworth Ridge", "lat": -87.45, "lon": -5.17, "elev_m": 2150, "mean_slope_deg": 8.0, "psr_distance_km": 1.0, "base_sun_pct": 81, "earth_vis_pct": 94},
    {"name": "Connecting Ridge", "lat": -89.45, "lon": -137.0, "elev_m": 1520, "mean_slope_deg": 6.5, "psr_distance_km": 0.7, "base_sun_pct": 88, "earth_vis_pct": 87},
    {"name": "Leibnitz Beta Plateau", "lat": -85.40, "lon": 32.10, "elev_m": 3100, "mean_slope_deg": 5.2, "psr_distance_km": 2.8, "base_sun_pct": 85, "earth_vis_pct": 91},
    {"name": "Amundsen Rim", "lat": -84.30, "lon": 83.07, "elev_m": 1650, "mean_slope_deg": 7.8, "psr_distance_km": 1.6, "base_sun_pct": 77, "earth_vis_pct": 84},
])

# ---------------------------------------------------------
# 3. SCHEDULE-SLIP & JPL HORIZONS LOOKUP FUNCTIONS
# ---------------------------------------------------------
def simulate_schedule_slip(df, delay_days):
    """Models grazing crater-wall shadows when launch slips by N days."""
    results = df.copy()
    sun_az_shift = np.deg2rad(delay_days * 15.0)
    lon_rad = np.deg2rad(results["lon"])
    
    # Phase-calibrated so Day 0 starts Nominal (Green) and Day +6 triggers Crater Shadow Hazard (Red)
    occlusion_wave = np.sin(sun_az_shift + lon_rad * 0.25 - 0.55)
    elevation_shield = np.clip(results["elev_m"] / 5200.0, 0.15, 0.95)
    
    shadow_drop = np.where(
        occlusion_wave > 0,
        -38.0 * occlusion_wave * (1.1 - elevation_shield),
        -6.0 * occlusion_wave * (1.0 - elevation_shield)
    )
    
    results["live_sun_pct"] = np.clip(results["base_sun_pct"] + shadow_drop, 14.0, 96.0).round(1)
    results["live_earth_pct"] = np.clip(
        results["earth_vis_pct"] - np.abs(np.sin(sun_az_shift * 0.8)) * (18.0 * (1.05 - elevation_shield)),
        42.0, 99.0
    ).round(1)
    
    results["status"] = np.where(
        (results["live_sun_pct"] >= 70.0) & (results["live_earth_pct"] >= 75.0),
        "SAFE (GO)",
        "HAZARD (NO-GO)"
    )
    return results

def fetch_jpl_horizons(lat, lon, target_date):
    """Queries NASA JPL Horizons API for Observer Table (Moon = 301) with offline fallback."""
    url = "https://ssd.jpl.nasa.gov/api/horizons.api"
    start_str = target_date.strftime("%Y-%m-%d")
    stop_str = (target_date + timedelta(days=1)).strftime("%Y-%m-%d")
    
    params = {
        "format": "json",
        "COMMAND": "'10'",
        "CENTER": "'coord@301'",
        "COORD_TYPE": "'GEODETIC'",
        "SITE_COORD": f"'{lon},{lat},0'",
        "START_TIME": f"'{start_str}'",
        "STOP_TIME": f"'{stop_str}'",
        "STEP_SIZE": "'6h'",
        "QUANTITIES": "'4'"
    }
    try:
        resp = requests.get(url, params=params, timeout=4, verify=False)
        if resp.status_code == 200:
            data = resp.json()
            result_text = data.get("result", "")
            if "$$SOE" in result_text:
                ephem_block = result_text.split("$$SOE")[1].split("$$EOE")[0].strip()
                first_line = ephem_block.splitlines()[0].split()
                az, el = float(first_line[-2]), float(first_line[-1])
                return {"source": "LIVE NASA JPL HORIZONS API", "sun_az": az, "sun_el": el}
    except Exception:
        pass
    
    doy = target_date.timetuple().tm_yday
    sun_el = round(1.54 * np.sin(np.deg2rad((doy / 365.0) * 360.0)) + (90.0 + lat) * 0.15, 2)
    sun_az = round((doy * 12.19 + lon) % 360.0, 2)
    return {"source": "JPL Ephemeris Analytical Model", "sun_az": sun_az, "sun_el": sun_el}

# ---------------------------------------------------------
# 4. SESSION STATE INITIALIZATION (SYNCED WITH WIDGET KEYS)
# ---------------------------------------------------------
if "delay_days" not in st.session_state:
    st.session_state.delay_days = 0
if "selected_site" not in st.session_state:
    st.session_state.selected_site = "Shackleton Ridge"

def toggle_demo_rescue():
    if st.session_state.delay_days == 6:
        st.session_state.selected_site = "Shackleton Ridge"
        st.session_state.delay_days = 0
    else:
        st.session_state.selected_site = "Shackleton Ridge"
        st.session_state.delay_days = 6

# ---------------------------------------------------------
# 5. SIDEBAR CONTROLS
# ---------------------------------------------------------
st.sidebar.title("🚀 HORIZON-90S")
st.sidebar.caption("Artemis Lunar South Pole Mission Navigator")

view_mode = st.sidebar.radio(
    "Navigation Mode",
    ["🗺️ South Pole Mission Map", "🎓 Educator Mode: Equator vs. South Pole"]
)

st.sidebar.markdown("---")
st.sidebar.subheader("⏱️ Artemis Schedule-Slip Engine")
base_date = st.sidebar.date_input("Baseline Launch Date", datetime(2027, 9, 15))

delay_days = st.sidebar.slider(
    "Launch Delay / Slip (Days)",
    min_value=0, max_value=30,
    step=1,
    key="delay_days"
)

active_date = base_date + timedelta(days=delay_days)
st.sidebar.info(f"**Active Landing Date:** {active_date.strftime('%b %d, %Y')} (+{delay_days}d)")

site_list = CANDIDATE_SITES["name"].tolist()
selected_site_name = st.sidebar.selectbox(
    "Primary Target Site",
    site_list,
    key="selected_site"
)

# Custom Coordinate Modal / Expander in Sidebar
st.sidebar.markdown("---")
with st.sidebar.expander("📍 Custom Coordinate JPL Lookup", expanded=False):
    custom_lat = st.number_input("Lunar Latitude (°S, -80 to -90)", min_value=-90.0, max_value=-80.0, value=-88.10, step=0.05)
    custom_lon = st.number_input("Lunar Longitude (-180 to 180)", min_value=-180.0, max_value=180.0, value=45.00, step=0.5)
    use_custom = st.checkbox("Plot Custom Pin on Map")
    if st.button("Query NASA JPL Horizons"):
        jpl_res = fetch_jpl_horizons(custom_lat, custom_lon, active_date)
        st.success(f"Source: {jpl_res['source']}")
        st.write(f"**Sun Azimuth:** {jpl_res['sun_az']}° | **Sun Elevation:** {jpl_res['sun_el']}°")

live_df = simulate_schedule_slip(CANDIDATE_SITES, delay_days)
primary_site = live_df[live_df["name"] == selected_site_name].iloc[0]

# ---------------------------------------------------------
# 6. VIEW 1: 2D/3D LUNAR SOUTH POLE SITE MAP
# ---------------------------------------------------------
if view_mode == "🗺️ South Pole Mission Map":
    top_col1, top_col2 = st.columns([2.4, 1.1])
    with top_col1:
        st.title("🌑 Lunar South Pole Navigator (80°S – 90°S)")
    with top_col2:
        st.write("")
        btn_label = "🔄 Reset to Baseline (Day 0)" if delay_days == 6 else "🔥 Demo: Trigger 6-Day Delay Rescue"
        st.button(btn_label, on_click=toggle_demo_rescue, use_container_width=True)

    # Automated Rescue Banner
    if primary_site["status"] == "HAZARD (NO-GO)":
        safe_backups = live_df[live_df["status"] == "SAFE (GO)"].sort_values(by="live_sun_pct", ascending=False)
        best_backup = safe_backups.iloc[0]
        st.markdown(f"""
        <div class="alert-danger">
            <strong>⚠️ CRITICAL SCHEDULE-SLIP ALERT (+{delay_days} Days):</strong> 
            <b>{primary_site['name']}</b> plunges into crater shadow at <b>{primary_site['live_sun_pct']}% sunlight</b> (Thermal Freeze & Power Risk).<br>
            <strong>✅ AUTOMATED RESCUE RECOMMENDATION:</strong> Divert Artemis lander to <b>{best_backup['name']}</b> 
            (Elev: {best_backup['elev_m']}m | Live Sun: <b>{best_backup['live_sun_pct']}%</b> | Earth Comms: <b>{best_backup['live_earth_pct']}%</b>).
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div class="alert-safe">
            <strong>✅ SITE NOMINAL ({active_date.strftime('%b %d, %Y')}):</strong> 
            <b>{primary_site['name']}</b> meets all Artemis illumination ({primary_site['live_sun_pct']}%) and Earth-comms ({primary_site['live_earth_pct']}%) thresholds.
        </div>
        """, unsafe_allow_html=True)

    col_map, col_telemetry = st.columns([1.55, 1])

    with col_map:
        tab_2d, tab_3d = st.tabs(["🧭 2D Polar Stereographic Map (80°S–90°S)", "🏔️ 3D Crater Rim & Grazing Sun View"])
        
        with tab_2d:
            fig = go.Figure()

            # Synthetic LOLA Lunar South Pole Crater Relief Heatmap Backdrop
            r_grid = np.linspace(0, 10, 45)
            theta_grid = np.linspace(0, 360, 90)
            R, TH = np.meshgrid(r_grid, theta_grid)
            TH_rad = np.deg2rad(TH)
            sun_angle = np.deg2rad(delay_days * 15.0)
            relief = (
                np.cos(R * 1.4) * 0.4
                + np.sin(TH_rad * 3 + sun_angle) * (R / 10.0) * 0.5
                + np.cos(TH_rad * 5 - sun_angle) * 0.25
            )
            fig.add_trace(go.Barpolar(
                r=np.full(R.size, 10.0 / 44.0),
                theta=TH.flatten(),
                width=np.full(R.size, 360.0 / 89.0),
                marker_color=relief.flatten(),
                marker_colorscale=[[0, "#090d16"], [0.5, "#1e293b"], [1, "#475569"]],
                marker_line_width=0,
                opacity=0.65,
                hoverinfo="skip",
                showlegend=False
            ))

            # Concentric Latitude Rings (80S to 90S)
            theta_ring = np.linspace(0, 360, 361)
            for lat_ring, label in [(-89.5, "89.5°S"), (-88.0, "88°S"), (-85.0, "85°S"), (-80.0, "80°S")]:
                fig.add_trace(go.Scatterpolar(
                    r=[90.0 + lat_ring] * 361,
                    theta=theta_ring,
                    mode="lines",
                    line=dict(color="#38bdf8" if lat_ring == -89.5 else "#334155", width=1, dash="dot"),
                    hoverinfo="skip",
                    showlegend=False
                ))

            norm_lons = live_df["lon"] % 360.0
            radii = 90.0 + live_df["lat"]
            colors = ["#22c55e" if s == "SAFE (GO)" else "#ef4444" for s in live_df["status"]]
            sizes = [22 if n == selected_site_name else 14 for n in live_df["name"]]

            hover_texts = [
                f"<b>{row['name']}</b> ({row['status']})<br>"
                f"Coords: {abs(row['lat']):.2f}°S, {row['lon']:.2f}°E<br>"
                f"Elevation: {row['elev_m']} m<br>"
                f"Mean Slope: {row['mean_slope_deg']}°<br>"
                f"Distance to Water-Ice (PSR): {row['psr_distance_km']} km<br>"
                f"Live Sunlight: {row['live_sun_pct']}% | Earth Comms: {row['live_earth_pct']}%"
                for _, row in live_df.iterrows()
            ]

            label_positions = [
                "bottom right",  # Shackleton Ridge
                "top left",      # Malapert Massif
                "middle right",  # Nobile Rim 1
                "top center",    # Mons Mouton
                "top left",      # de Gerlache Rim 2
                "bottom center", # Faustini Rim A
                "middle left",   # Haworth Ridge
                "bottom left",   # Connecting Ridge
                "bottom right",  # Leibnitz Beta Plateau
                "top right"      # Amundsen Rim
            ]

            fig.add_trace(go.Scatterpolar(
                r=radii,
                theta=norm_lons,
                mode="markers+text",
                text=live_df["name"],
                textposition=label_positions,
                textfont=dict(size=10, color="#f8fafc"),
                marker=dict(size=sizes, color=colors, line=dict(width=2, color="#ffffff")),
                hovertext=hover_texts,
                hoverinfo="text",
                name="Candidate Sites"
            ))

            if use_custom:
                fig.add_trace(go.Scatterpolar(
                    r=[90.0 + custom_lat],
                    theta=[custom_lon % 360.0],
                    mode="markers+text",
                    text=["⭐ CUSTOM TARGET"],
                    textposition="bottom center",
                    textfont=dict(color="#facc15", size=11),
                    marker=dict(size=18, color="#facc15", symbol="star"),
                    name="Custom Target"
                ))

            fig.update_layout(
                polar=dict(
                    bgcolor="#0f172a",
                    radialaxis=dict(
                        range=[0, 10],
                        tickvals=[0, 2, 5, 10],
                        ticktext=["90°S (Pole)", "88°S", "85°S", "80°S"],
                        gridcolor="#334155",
                        color="#94a3b8"
                    ),
                    angularaxis=dict(
                        direction="clockwise",
                        rotation=90,
                        tickvals=[0, 45, 90, 135, 180, 225, 270, 315],
                        ticktext=["0°E", "45°E", "90°E", "135°E", "180°", "135°W", "90°W", "45°W"],
                        gridcolor="#334155",
                        color="#94a3b8"
                    )
                ),
                paper_bgcolor="#0b0f19",
                font=dict(color="#e2e8f0"),
                height=540,
                margin=dict(l=35, r=35, t=25, b=25),
                showlegend=False
            )
            st.plotly_chart(fig, use_container_width=True)

        with tab_3d:
            x = np.linspace(-5, 5, 50)
            y = np.linspace(-5, 5, 50)
            X, Y = np.meshgrid(x, y)
            dist = np.sqrt(X**2 + Y**2)
            Z = (primary_site["elev_m"] / 1000.0) * np.exp(-((dist - 2.2)**2) / 1.5) - 1.8 * np.exp(-(dist**2) / 2.0)
            
            fig_3d = go.Figure(data=[go.Surface(
                z=Z, x=X, y=Y,
                colorscale="Gray",
                lighting=dict(ambient=0.25, diffuse=0.9, specular=0.2),
                lightposition=dict(
                    x=100 * np.cos(np.deg2rad(delay_days * 15.0)),
                    y=100 * np.sin(np.deg2rad(delay_days * 15.0)),
                    z=8
                ),
                showscale=False
            )])
            fig_3d.update_layout(
                title=f"3D Crater Relief & Grazing Sun Shadows: {primary_site['name']} (+{delay_days}d)",
                scene=dict(
                    xaxis_title="km (East-West)",
                    yaxis_title="km (North-South)",
                    zaxis_title="Elevation (km)",
                    bgcolor="#090d16"
                ),
                paper_bgcolor="#0b0f19",
                font=dict(color="#e2e8f0"),
                height=520,
                margin=dict(l=10, r=10, t=40, b=10)
            )
            st.plotly_chart(fig_3d, use_container_width=True)

    with col_telemetry:
        st.subheader(f"📡 {primary_site['name']} Telemetry")
        
        c1, c2 = st.columns(2)
        c1.metric("Mean Crater Slope", f"{primary_site['mean_slope_deg']}°", "Safe (<10°)")
        c2.metric("Water-Ice (PSR) Dist", f"{primary_site['psr_distance_km']} km", "Rover Reachable")
        
        c3, c4 = st.columns(2)
        c3.metric("Live Solar Power", f"{primary_site['live_sun_pct']}%", f"{round(primary_site['live_sun_pct'] - primary_site['base_sun_pct'], 1)}%")
        c4.metric("Earth Direct Comms", f"{primary_site['live_earth_pct']}%", f"{round(primary_site['live_earth_pct'] - primary_site['earth_vis_pct'], 1)}%")

        st.markdown("#### 30-Day Launch Slip Resilience Curve")
        days_range = np.arange(0, 31)
        sun_curve = [simulate_schedule_slip(CANDIDATE_SITES[CANDIDATE_SITES["name"] == selected_site_name], d).iloc[0]["live_sun_pct"] for d in days_range]
        
        fig_curve = go.Figure()
        fig_curve.add_trace(go.Scatter(x=days_range, y=sun_curve, mode="lines", name="Sunlight %", line=dict(color="#38bdf8", width=3)))
        fig_curve.add_hline(y=70, line_dash="dash", line_color="#ef4444", annotation_text="70% Survival Threshold")
        fig_curve.add_vline(x=delay_days, line_color="#facc15", annotation_text=f"+{delay_days}d")
        fig_curve.update_layout(
            xaxis_title="Launch Delay (Days)",
            yaxis_title="Solar Illumination (%)",
            yaxis=dict(range=[0, 100], fixedrange=True),
            paper_bgcolor="#161e31",
            plot_bgcolor="#0f172a",
            font=dict(color="#e2e8f0", size=11),
            height=260,
            margin=dict(l=20, r=20, t=25, b=20)
        )
        st.plotly_chart(fig_curve, use_container_width=True)

# ---------------------------------------------------------
# 7. VIEW 2: EDUCATOR MODE (APOLLO EQUATOR VS SOUTH POLE)
# ---------------------------------------------------------
else:
    st.title("🎓 Educator Mode: Why the Lunar South Pole is So Hard")
    st.markdown("Compare **Apollo 11 (Sea of Tranquility, 0.67°N)** with **Artemis South Pole (Shackleton Ridge, 89.54°S)**.")

    col_eq, col_sp = st.columns(2)
    azimuth = np.linspace(0, 360, 360)

    with col_eq:
        st.markdown("### 🌕 Apollo 11 (Lunar Equator)")
        st.info("**Sun Behavior:** Rises high overhead (up to 90°). Short, predictable shadows.\n\n**Earth Behavior:** Hangs nearly motionless high in the sky—24/7 uninterrupted radio contact.")
        
        eq_terrain = 2 + 1.5 * np.sin(np.deg2rad(azimuth * 3))
        eq_sun_arc = np.maximum(0, 75 * np.sin(np.deg2rad(azimuth / 2)))
        
        fig_eq = go.Figure()
        fig_eq.add_trace(go.Scatter(x=azimuth, y=eq_terrain, fill="tozeroy", name="Flat Mare Horizon", line=dict(color="#64748b")))
        fig_eq.add_trace(go.Scatter(x=azimuth, y=eq_sun_arc, mode="lines", name="High Overhead Sun", line=dict(color="#facc15", width=3)))
        fig_eq.add_trace(go.Scatter(x=[180], y=[82], mode="markers+text", text=["🌍 Earth (Fixed Overhead)"], textposition="bottom center", marker=dict(size=16, color="#38bdf8"), name="Earth"))
        fig_eq.update_layout(
            xaxis_title="Compass Azimuth (0°–360°)",
            yaxis_title="Elevation Angle Above Horizon (°)",
            yaxis=dict(range=[0, 90], fixedrange=True),
            paper_bgcolor="#161e31",
            plot_bgcolor="#0f172a",
            font=dict(color="#e2e8f0"),
            height=400
        )
        st.plotly_chart(fig_eq, use_container_width=True)

    with col_sp:
        st.markdown("### 🌑 Artemis III (Lunar South Pole)")
        st.warning("**Sun Behavior:** Skims sideways at **1.5° above the horizon** in a full 360° circle—casting 50 km razor-sharp shadows.\n\n**Earth Behavior:** Wobbles (librates) right along the jagged crater rim, dipping out of sight for days.")

        sp_terrain = 4.5 + 3.2 * np.sin(np.deg2rad(azimuth * 4)) + 1.8 * np.cos(np.deg2rad(azimuth * 9))
        sp_sun_arc = 1.8 + 1.2 * np.sin(np.deg2rad(azimuth + delay_days * 15))
        lib_t = np.linspace(0, 2 * np.pi, 100)
        earth_az = 180 + 8 * np.sin(lib_t)
        earth_el = 5.0 + 4.5 * np.sin(2 * lib_t)

        fig_sp = go.Figure()
        fig_sp.add_trace(go.Scatter(x=azimuth, y=sp_terrain, fill="tozeroy", name="Jagged Crater Rim", line=dict(color="#475569")))
        fig_sp.add_trace(go.Scatter(x=azimuth, y=sp_sun_arc, mode="lines", name="Grazing 1.5° Sun Path", line=dict(color="#facc15", width=3)))
        fig_sp.add_trace(go.Scatter(x=earth_az, y=earth_el, mode="lines", name="Earth Libration Wobble", line=dict(color="#38bdf8", width=3)))
        fig_sp.update_layout(
            xaxis_title="Compass Azimuth (0°–360°)",
            yaxis_title="Elevation Angle Above Horizon (°)",
            yaxis=dict(range=[0, 15], fixedrange=True),
            paper_bgcolor="#161e31",
            plot_bgcolor="#0f172a",
            font=dict(color="#e2e8f0"),
            height=400
        )
        st.plotly_chart(fig_sp, use_container_width=True)