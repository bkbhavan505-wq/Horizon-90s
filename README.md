# HORIZON-90S — Lunar South Pole Mission Navigator
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Streamlit-FF4B4B?logo=streamlit&logoColor=white)](https://horizon-90s-6ioruxphktrvhr8zqzsb8e.streamlit.app/)

An interactive Artemis Lunar South Pole mission-planning dashboard built with **Python, Streamlit, Plotly, NumPy, Pandas**, and the **NASA JPL Horizons API**.

## Features
- **10 Artemis South Pole Candidate Sites:** Evaluate Shackleton Ridge, Malapert Massif, Nobile Rim 1, Mons Mouton, de Gerlache Rim 2, Faustini Rim A, Haworth Ridge, Connecting Ridge, Leibnitz Beta Plateau, and Amundsen Rim.
- **Schedule-Slip & Rescue Engine:** Adjust launch delays (0–30 days) to model crater-wall shadow occlusion, solar power drop, and Earth direct-to-Earth (DTE) visibility. Includes a one-click **6-Day Delay Rescue** demo trigger that flags hazards and recommends the best safe backup site.
- **2D Polar & 3D Crater Relief Views:** Switch between a polar stereographic map (80°S–90°S) with synthetic LOLA crater relief shading and an interactive 3D surface plot showing grazing sun shadows.
- **Live NASA JPL Horizons Lookup:** Query Sun azimuth and elevation for any custom lunar coordinate (80°S–90°S) via the JPL Horizons API, with an analytical ephemeris fallback when offline.
- **Educator Mode:** Side-by-side horizon comparison of **Apollo 11 (Lunar Equator)** vs. **Artemis III (Lunar South Pole)** explaining grazing 1.5° sunlight and Earth libration wobble.

## Run Locally
```bash
git clone [https://github.com/bkbhavan505-wq/horizon-90s.git](https://github.com/bkbhavan505-wq/horizon-90s.git)
cd horizon-90s
pip install -r requirements.txt
streamlit run app.py
