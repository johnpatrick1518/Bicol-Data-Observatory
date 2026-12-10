# Deployment checklist — owner action only

**Public release authorized by the owner; publish and deploy only a commit that has passed Linux CI.**

1. Follow the approved [distribution scope](DATA_TERMS.md). Keep software and synthetic data terms separate and preserve upstream notices.
2. On an authorized Linux x86-64 host, run:

   ```sh
   python3.11 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   .venv/bin/python -m pip check
   .venv/bin/python -m streamlit run streamlit_app.py --server.address 127.0.0.1
   ```

   Check the 14 routes in dark and light, including map opt-in, both forecast horizons on all seven areas, scenario and generator Apply/Reset, CSV/JSON/HTML and browser PNG export, and isolation of two sessions. Confirm that frozen forecast metrics reproduce across the Linux BLAS build. Verify the staged manifest again after any corrections, and regenerate it after owner-approved license additions.
3. Release the exact verified commit from `johnpatrick1518/Bicol-Data-Observatory`, branch `main`, as `v1.0.0`. Do not publish the development kit, `.venv`, QA data, raw geometry, or credentials.
4. In Streamlit Community Cloud select `johnpatrick1518/Bicol-Data-Observatory`, `main`, `streamlit_app.py`, and Python 3.11 in Advanced settings. Request `bicol-data-observatory` as the app URL prefix, subject to availability. No app secrets are required. The host manages its bind and port; do not pass the local loopback override on Cloud. Repeat smoke checks before announcing the public URL.
