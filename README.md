# WeatherMind AI

WeatherMind AI is a local, weather-only chat app with a seven-day forecast, a date-selectable 16-day forecast calendar, current provider conditions, an interactive map, and an automatic city-specific weather-model learning loop. It supports English and Arabic and retrieves weather from Open-Meteo.

## Run on Windows

Python 3.10 or later is required. The Python app uses only the standard library. Internet access is needed for weather requests and the OpenStreetMap map tiles.

In PowerShell, from the project folder:

```powershell
python setup_project.py
python desktop_app.py
```

The app opens in your default browser and the server listens only on this PC (`127.0.0.1`). Ask a natural-language weather question, such as “Weather in Cairo this weekend” or “the next 10 days,” use a suggestion, click a map location, or allow browser location access. Chat forecasts can cover a requested period up to 16 days, including specific future dates. Longer-range requests are declined rather than presented as reliable weather predictions. Celsius/Fahrenheit and English/Arabic can be changed in the header.

To add a desktop shortcut:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_desktop_shortcut.ps1
```

The terminal chat is also available with `python main.py`.

## GitHub upload guide

Upload the WeatherMind source code, tests, `README.md`, `requirements.txt`, and the Windows setup/launcher scripts. The `.gitignore` file marks local or unrelated files that should not be uploaded:

- `data/` contains chat history, forecasts, training records, and other runtime data. It can grow very large and may contain private local data.
- `models/weather_model/` contains locally trained models and backups.
- Python caches, virtual environments, and local editor settings are machine-specific.
- `Anime Wallpaper Request.html`, its accompanying `_files/` folder, and `weathermind_update.zip` are unrelated local downloads/archives.

These ignored files are not needed to run a fresh copy. `setup_project.py` and the app create the required local data and model folders as needed.

## Automatic weather-model learning

While the desktop app is open, a background worker collects forecasts for registered cities, matches archived forecasts to later Open-Meteo historical weather, evaluates errors, and trains a per-city temperature correction that depends on the hour of the day (forecast error is rarely the same at night and in the afternoon). On startup it registers 12 representative Egyptian locations across the Mediterranean coast, Nile Delta, Sinai, Western Desert, Nile Valley, and Red Sea, including Cairo and Alexandria. Any new city you search is also registered. Nearby searches can use the nearest validated city model within 50 km, and the forecast identifies that regional correction; farther-away places use the provider baseline until they have local training data. Forecasts, archive values, and evaluation pairs are append-only local records; each new model is trained against the accumulated validated pairs. A candidate is promoted only when it improves on the current model on a chronological validation period, covers at least 7 distinct days, and is not worse on the newest, held-out 20% of the data. Previous models are kept as checkpoints, and a damaged active model is restored from the newest valid checkpoint when possible.

The chat answers, the dashboard's 7-day strip, its hourly chart, date-selectable calendar, and daily minimum/maximum apply active, validated models to future provider forecasts. When temperature or rain models are active, the calendar and chat show the original Open-Meteo baseline alongside WeatherMind's adjusted value; adjusted daily temperatures and hourly temperatures also retain their provider baseline in the API response. Temperature corrections are learned by hour; daily rain probabilities are calibrated against whether archived days had rain, using the daily maximum hourly rain chance as the forecast signal. Each city keeps its own rain calibration, with the same conservative 50 km nearest-model fallback where available. Models are used only after they improve Brier score on chronological validation data; rain calibration also requires at least 60 matched daily samples. Rain calibration changes daily rain chances only: hourly rain probabilities and current conditions remain unmodified, as do wind and humidity. The forecast label identifies when a local or nearby model is active; until one is validated, the app clearly shows that it is using the provider baseline. The calendar allows selection only on dates with available forecasts, up to 16 days ahead; longer-range weather cannot be predicted reliably. The provider forecast remains the baseline: these local models improve known forecast bias but are not a standalone numerical weather prediction system. Historical archive values are reanalysis/model estimates, not independent station observations, so the learner moves the provider forecast toward that reference, not toward a thermometer at your address. The app's “Train now” button requests an additional learning cycle.

Separately, WeatherMind stores chat history and preferences in `data/chat_memory.sqlite3`. Chat transcripts remain available across restarts unless you explicitly choose “New chat”; that action clears transcripts and feedback but does not erase the weather-learning datasets or trained models. Neither chat messages nor feedback are treated as verified weather observations.

## Data and privacy

- The desktop server binds to loopback and does not expose a network listener. It also refuses requests whose `Host` or `Origin` is not the local address, so other web pages cannot read your chat history or stop the app.
- Conversation memory is stored locally in SQLite; clearing a chat removes its messages and ratings but keeps preferences.
- Forecasts, historical archive data, evaluation pairs, metrics, and model checkpoints are stored under `data/` and `models/weather_model/`.
- Learning data and models stay on this PC and survive app restarts. They are not synchronized to a cloud account, so back up the `data/` and `models/weather_model/` folders if you need protection from disk loss or want to move WeatherMind to another PC. Automatic collection and training run only while the app is open.
- The map uses Leaflet and OpenStreetMap tiles from their public CDNs/services.

`setup_project.py` creates missing directories and initializes the SQLite database without overwriting existing project files or stored data.

## Tests

Run the test suite in PowerShell:

```powershell
python -m unittest discover -s tests -v
```

Weather-provider calls are mocked in tests, so the suite does not require internet access.
