"use strict";

const words = {
  en: {
    workspace: "WEATHER DESK", chat: "Weather chat", forecast: "Forecast", weatherMap: "Weather map",
    memory: "Model training", localMemory: "Self-learning weather model", breadcrumb: "Weather chat",
    noLocation: "Choose a location", localTime: "LOCAL TIME", weatherIntelligence: "PERSONAL WEATHER INTELLIGENCE",
    youLabel: "You", justNow: "now", helpful: "Helpful response", notHelpful: "Not helpful",
    weatherChat: "YOUR PERSONAL WEATHER CHAT", headline: "Ask the sky.<br><span>Get a clear answer.</span>",
    subheadline: "A weather-only conversation that remembers your preferences on this PC.",
    localWeatherChat: "LOCAL WEATHER CHAT", chatTitle: "Chat with WeatherMind",
    memoryPrivate: "Memory stays on this PC", newChat: "New chat",
    suggestToday: "Weather in Alexandria", suggestRain: "Will it rain tomorrow in Alexandria?",
    suggestCompare: "Compare Cairo and Alexandria",
    chatPlaceholder: "Ask about weather, forecasts, rain, wind…",
    chatDisclaimer: "Weather facts come from the provider. Your conversation teaches preferences, not meteorological facts.",
    memoryLabel: "AUTOMATIC MODEL TRAINING", memoryTitle: "Learning from past weather.",
    learningDescription: "WeatherMind learns temperature corrections and calibrates rain probabilities from archived forecasts for each city. Models must improve on held-out data before use; provider forecasts remain the baseline.",
    trackedLocations: "LOCATIONS", matchedSamples: "VALIDATED PAIRS", localModel: "ACTIVE CITY MODELS",
    memoryActive: "LEARNING ON", learningStarting: "Automatic training runs while this app is open.",
    baseline: "Provider baseline", correction: "Correction active", starting: "STARTING",
    learningOn: "LEARNING ON", waiting: "WAITING FOR WEATHER DATA", needsNetwork: "NETWORK ISSUE",
    checked: "Last checked", trainNow: "Train now", training: "Training…",
    syncStarted: "Training started. Results update when the cycle finishes.",
    welcome: "Ask me about weather anywhere. I’ll remember the city you use and keep your language and units on this PC.",
    statusWelcome: "Your forecast will appear after the app retrieves weather data.",
    search: "Search",
    useLocation: "Use my location", currentConditions: "CURRENT CONDITIONS", waitingData: "WAITING FOR DATA",
    yourWeather: "Your weather", selectCity: "Search for a city to begin", awaitingForecast: "Awaiting forecast",
    humidity: "HUMIDITY", wind: "WIND", precipitation: "PRECIPITATION", sourceLabel: "SOURCE",
    liveMap: "LIVE LOCATION MAP", mapTitle: "Your place in the world", interactive: "INTERACTIVE",
    mapPrompt: "Your forecast appears here", mapPromptSub: "Search for a location to pin it on the map.",
    noPinnedLocation: "NO LOCATION PINNED", sevenDay: "7-DAY OUTLOOK", forecastTitle: "The week, at a glance",
    providerForecast: "Open-Meteo baseline", forecastPrompt: "Your 7-day forecast will appear after you search a location.",
    schedule: "Forecast calendar", scheduleKicker: "PLAN A DAY", scheduleTitle: "Forecast calendar",
    scheduleDescription: "Choose a date to see its forecast. Weather forecasts are available up to 16 days ahead; farther dates cannot be predicted reliably.",
    previousMonth: "Previous month", nextMonth: "Next month", calendarPrompt: "Search for a location to load forecast dates.",
    selectedForecast: "SELECTED DAY FORECAST", chooseForecastDate: "Choose a highlighted date",
    highLow: "HIGH / LOW", rainChance: "RAIN CHANCE", rainTotal: "PRECIPITATION",
    maxWind: "MAX WIND", selectCalendarDay: "Select an available date in the calendar to see the prediction.",
    selectedDayHours: "SELECTED DAY HOURS",
    nextHours: "NEXT 24 HOURS", hourlyTitle: "Temperature trend", chartPrompt: "Hourly predictions appear with your forecast.",
    footerNote: "Weather comes from Open-Meteo. Chat memory stays on this PC; user statements are never promoted to verified weather facts.",
    searchPlaceholder: "Search a city…", mapClick: "Click the map to forecast a location.",
    loading: "Retrieving verified forecast…", errorPrefix: "Weather data unavailable: ",
    current: "Current provider conditions", forecast: "Provider forecast", correctedForecast: "Provider forecast · local correction",
    nearbyCorrection: "nearby temperature model from", temperatureCorrection: "local temperature correction",
    rainCalibration: "rain chance calibrated", nearbyRainCalibration: "rain chance calibrated using",
    providerBaseline: "Provider baseline", weatherMindAdjusted: "WeatherMind-adjusted",
    weatherMindLabel: "WeatherMind", providerBaselineOnly: "No validated temperature model yet; showing the provider baseline.",
    mapPinned: "LOCATION PINNED",
    humidityValue: "Humidity", windValue: "Wind", rainValue: "Precipitation", sunny: "Clear sky",
    mainlyClear: "Mainly clear", partlyCloudy: "Partly cloudy", overcast: "Overcast", fog: "Fog",
    drizzle: "Drizzle", rain: "Rain", snow: "Snow", showers: "Rain showers", thunderstorm: "Thunderstorm",
    today: "Today", tomorrow: "Tomorrow", dayNames: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
    noDataForChart: "No hourly values available.", sendError: "I couldn't send that message.",
    feedbackSaved: "Thanks. I’ll remember your feedback.", clearConfirm: "Clear this chat? Your saved preferences will stay.",
    exitConfirm: "Stop WeatherMind? You can then close this tab.",
    exiting: "WeatherMind has stopped. You can close this tab.", mapError: "Map tiles could not load. Check your internet connection."
  },
  ar: {
    workspace: "مكتب الطقس", chat: "محادثة الطقس", forecast: "التوقعات", weatherMap: "خريطة الطقس",
    memory: "تدريب النموذج", localMemory: "نموذج طقس يتعلم تلقائيًا", breadcrumb: "محادثة الطقس",
    noLocation: "اختر موقعًا", localTime: "التوقيت المحلي", weatherIntelligence: "ذكاء الطقس الشخصي",
    youLabel: "أنت", justNow: "الآن", helpful: "إجابة مفيدة", notHelpful: "إجابة غير مفيدة",
    weatherChat: "محادثة الطقس الشخصية", headline: "اسأل عن الطقس.<br><span>واحصل على إجابة واضحة.</span>",
    subheadline: "محادثة متخصصة في الطقس تتذكر تفضيلاتك على هذا الكمبيوتر.",
    localWeatherChat: "محادثة طقس محلية", chatTitle: "تحدث مع WeatherMind",
    memoryPrivate: "تبقى الذاكرة على هذا الكمبيوتر", newChat: "محادثة جديدة",
    suggestToday: "كيف الطقس في الإسكندرية؟", suggestRain: "هل ستمطر غدًا في الإسكندرية؟",
    suggestCompare: "قارن الطقس بين القاهرة والإسكندرية",
    chatPlaceholder: "اسأل عن الطقس أو التوقعات أو المطر أو الرياح…",
    chatDisclaimer: "معلومات الطقس من المزود. تتعلم المحادثة تفضيلاتك لا الحقائق الجوية.",
    memoryLabel: "تدريب النموذج تلقائيًا", memoryTitle: "يتعلم من الطقس السابق.",
    learningDescription: "يتعلم WeatherMind تصحيح درجات الحرارة ومعايرة احتمالات المطر من التوقعات المؤرشفة لكل مدينة. لا يستخدم النماذج إلا بعد تحسنها على بيانات تحقق مستقلة، وتظل توقعات المزود هي الأساس.",
    trackedLocations: "المواقع", matchedSamples: "عينات متحقق منها", localModel: "نماذج المدن النشطة",
    memoryActive: "التعلم يعمل", learningStarting: "يعمل التدريب التلقائي ما دام التطبيق مفتوحًا.",
    baseline: "خط أساس المزود", correction: "التصحيح المحلي نشط", starting: "يبدأ",
    learningOn: "التعلم يعمل", waiting: "بانتظار بيانات الطقس", needsNetwork: "مشكلة في الشبكة",
    checked: "آخر فحص", trainNow: "درّب الآن", training: "جارٍ التدريب…",
    syncStarted: "بدأ التدريب. ستظهر النتائج عند اكتمال الدورة.",
    welcome: "اسألني عن الطقس في أي مكان. سأتذكر المدينة ولغتك ووحداتك على هذا الكمبيوتر.",
    statusWelcome: "ستظهر توقعاتك بعد جلب بيانات الطقس.",
    search: "بحث",
    useLocation: "استخدم موقعي", currentConditions: "الحالة الحالية", waitingData: "بانتظار البيانات",
    yourWeather: "طقسك", selectCity: "ابحث عن مدينة للبدء", awaitingForecast: "بانتظار التوقعات",
    humidity: "الرطوبة", wind: "الرياح", precipitation: "الهطول", sourceLabel: "المصدر",
    liveMap: "خريطة الموقع المباشرة", mapTitle: "موقعك حول العالم", interactive: "تفاعلية",
    mapPrompt: "ستظهر توقعاتك هنا", mapPromptSub: "ابحث عن موقع لتثبيته على الخريطة.",
    noPinnedLocation: "لا يوجد موقع مثبت", sevenDay: "نظرة أسبوعية", forecastTitle: "الأسبوع في لمحة",
    providerForecast: "خط أساس Open-Meteo", forecastPrompt: "ستظهر توقعات الأيام السبعة بعد البحث عن موقع.",
    schedule: "تقويم التوقعات", scheduleKicker: "خطط ليومك", scheduleTitle: "تقويم التوقعات",
    scheduleDescription: "اختر تاريخًا لعرض توقعاته. تتوفر توقعات الطقس حتى ١٦ يومًا فقط؛ ولا يمكن التنبؤ بالتواريخ الأبعد بموثوقية.",
    previousMonth: "الشهر السابق", nextMonth: "الشهر التالي", calendarPrompt: "ابحث عن موقع لتحميل تواريخ التوقعات.",
    selectedForecast: "توقعات اليوم المحدد", chooseForecastDate: "اختر تاريخًا مميزًا",
    highLow: "العظمى / الصغرى", rainChance: "احتمال المطر", rainTotal: "الهطول",
    maxWind: "أقصى سرعة للرياح", selectCalendarDay: "اختر تاريخًا متاحًا في التقويم لعرض التوقعات.",
    selectedDayHours: "ساعات اليوم المحدد",
    nextHours: "الساعات الـ٢٤ القادمة", hourlyTitle: "اتجاه درجات الحرارة", chartPrompt: "ستظهر التوقعات بالساعة بعد جلب البيانات.",
    footerNote: "بيانات الطقس من Open-Meteo. تبقى ذاكرة المحادثة على هذا الكمبيوتر، ولا تتحول أقوال المستخدم إلى حقائق جوية موثقة.",
    searchPlaceholder: "ابحث عن مدينة…", mapClick: "انقر على الخريطة للتنبؤ لموقع.",
    loading: "جارٍ جلب توقعات موثوقة…", errorPrefix: "بيانات الطقس غير متاحة: ",
    current: "الحالة الحالية حسب المزود", forecast: "توقعات المزود", correctedForecast: "توقعات المزود · تصحيح محلي",
    nearbyCorrection: "نموذج حرارة قريب من", temperatureCorrection: "تصحيح حرارة محلي",
    rainCalibration: "احتمال المطر معاير", nearbyRainCalibration: "احتمال المطر معاير باستخدام نموذج",
    providerBaseline: "خط أساس المزود", weatherMindAdjusted: "توقع WeatherMind المعدل",
    weatherMindLabel: "WeatherMind", providerBaselineOnly: "لا يوجد نموذج حرارة محلي متحقق منه بعد؛ المعروض هو خط أساس المزود.",
    mapPinned: "الموقع مثبت",
    humidityValue: "الرطوبة", windValue: "الرياح", rainValue: "الهطول", sunny: "سماء صافية",
    mainlyClear: "صحو غالبًا", partlyCloudy: "غائم جزئيًا", overcast: "غائم", fog: "ضباب",
    drizzle: "رذاذ", rain: "مطر", snow: "ثلج", showers: "زخات مطر", thunderstorm: "عاصفة رعدية",
    today: "اليوم", tomorrow: "غدًا", dayNames: ["الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"],
    noDataForChart: "لا تتوفر قيم ساعية.", sendError: "تعذر إرسال الرسالة.",
    feedbackSaved: "شكرًا، سأحفظ تقييمك.", clearConfirm: "مسح هذه المحادثة؟ ستبقى تفضيلاتك محفوظة.",
    exitConfirm: "إيقاف WeatherMind؟ يمكنك إغلاق علامة التبويب بعد ذلك.",
    exiting: "توقف WeatherMind. يمكنك إغلاق علامة التبويب.", mapError: "تعذر تحميل الخريطة. تحقق من اتصال الإنترنت."
  }
};

const state = {
  language: "en",
  unit: "C",
  forecast: null,
  chatHistory: [],
  memory: null,
  learningStatus: null,
  selectedDate: null,
  calendarMonth: null,
  sending: false,
  map: null,
  marker: null,
  toastTimer: null
};

const $ = (id) => document.getElementById(id);

function tr(key) {
  return words[state.language][key] || words.en[key] || key;
}

function setLanguage(language, persist = true) {
  state.language = language;
  document.documentElement.lang = language;
  document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
  document.body.dir = document.documentElement.dir;
  document.querySelectorAll("[data-i18n]").forEach((element) => {
    const value = tr(element.dataset.i18n);
    if (value.includes("<br>") || value.includes("<span>")) element.innerHTML = value;
    else element.textContent = value;
  });
  document.querySelectorAll("[data-i18n-aria]").forEach((element) => {
    element.setAttribute("aria-label", tr(element.dataset.i18nAria));
  });
  $("chat-input").placeholder = tr("chatPlaceholder");
  $("language-toggle").textContent = language === "en" ? "عربي" : "English";
  if (state.forecast) renderForecast(state.forecast);
  renderCalendarWeekdays();
  renderChat(state.chatHistory);
  renderLearningStatus(state.learningStatus);
  updateClock();
  if (persist) saveChatPreferences({ language });
}

function weatherName(code) {
  const c = Number(code);
  if (c === 0) return tr("sunny");
  if (c === 1) return tr("mainlyClear");
  if (c === 2) return tr("partlyCloudy");
  if (c === 3) return tr("overcast");
  if (c === 45 || c === 48) return tr("fog");
  if (c >= 51 && c <= 57) return tr("drizzle");
  if (c >= 61 && c <= 67) return tr("rain");
  if (c >= 71 && c <= 77) return tr("snow");
  if (c >= 80 && c <= 82) return tr("showers");
  if (c >= 95) return tr("thunderstorm");
  return state.language === "ar" ? "حالة جوية" : "Weather conditions";
}

function weatherIcon(code, large = false) {
  const c = Number(code);
  let type = "sun";
  if (c === 2 || c === 3 || c === 45 || c === 48) type = "cloud";
  if ((c >= 51 && c <= 67) || (c >= 80 && c <= 82)) type = "rain";
  if (c >= 71 && c <= 77) type = "snow";
  if (c >= 95) type = "storm";
  if (type === "sun") {
    return `<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="7"/><path d="M20 3v5m0 24v5M3 20h5m24 0h5M8 8l4 4m16 16 4 4m0-24-4 4M12 28l-4 4"/></svg>`;
  }
  const cloud = `<path class="cloud" d="M11 28h19a7 7 0 0 0 .4-14A10 10 0 0 0 11 17a5.5 5.5 0 0 0 0 11Z"/>`;
  if (type === "cloud") return `<svg viewBox="0 0 40 40" aria-hidden="true">${cloud}</svg>`;
  if (type === "snow") return `<svg viewBox="0 0 40 40" aria-hidden="true">${cloud}<path d="M15 32v5m-2-3 4 3m0-5-4 3m12-3v5m-2-3 4 3m0-5-4 3"/></svg>`;
  if (type === "storm") return `<svg viewBox="0 0 40 40" aria-hidden="true">${cloud}<path d="m22 27-5 7h5l-2 5 7-9h-5l2-3"/></svg>`;
  return `<svg viewBox="0 0 40 40" aria-hidden="true">${cloud}<path d="m15 31-2 5m10-5-2 5m10-5-2 5"/></svg>`;
}

function temperature(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  const celsius = Number(value);
  return Math.round(state.unit === "F" ? celsius * 9 / 5 + 32 : celsius);
}

function setNotice(text, error = false) {
  $("notice-text").textContent = text;
  $("notice").classList.toggle("error", error);
  $("notice").style.display = "flex";
}

function toast(text, error = false) {
  const element = $("toast");
  element.textContent = text;
  element.classList.toggle("error", error);
  element.classList.add("show");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => element.classList.remove("show"), 3600);
}

async function fetchWeather(params) {
  const button = $("search-button");
  $("notice-close").click();
  setNotice(tr("loading"));
  if (button) button.disabled = true;
  try {
    const query = new URLSearchParams(params);
    const response = await fetch(`/api/weather?${query.toString()}`, { cache: "no-store" });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Weather request failed");
    state.forecast = result;
    state.selectedDate = null;
    state.calendarMonth = null;
    renderForecast(result);
    setNotice(`${result.source} · ${state.language === "ar" ? "تم التحديث" : "Updated"} ${formatTime(result.retrieved_at)}`);
  } catch (error) {
    setNotice(`${tr("errorPrefix")}${error.message}`, true);
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

function renderForecast(data) {
  const current = data.current;
  const daily = data.daily || [];
  const currentCode = current.weather_code;
  $("top-location").textContent = data.location.name;
  $("city-name").textContent = data.location.name;
  $("city-meta").textContent = [data.location.country, data.timezone].filter(Boolean).join(" · ") || `${Number(data.location.latitude).toFixed(2)}, ${Number(data.location.longitude).toFixed(2)}`;
  $("temperature").textContent = temperature(current.temperature_2m);
  $("temperature-unit").textContent = `°${state.unit}`;
  $("chart-unit").textContent = `°${state.unit}`;
  $("condition").textContent = weatherName(currentCode);
  $("current-glyph").innerHTML = weatherIcon(currentCode, true);
  $("current-glyph").classList.remove("empty-glyph");
  const today = daily[0];
  $("temp-range").textContent = today
    ? `${temperature(today.temperature_2m_min)}° / ${temperature(today.temperature_2m_max)}°`
    : "—";
  $("humidity").textContent = current.relative_humidity_2m == null ? "—" : `${current.relative_humidity_2m}%`;
  $("wind").textContent = current.wind_speed_10m == null ? "—" : `${Math.round(current.wind_speed_10m)} km/h`;
  $("precipitation").textContent = current.precipitation == null ? "—" : `${current.precipitation} mm`;
  $("source-name").textContent = data.source;
  $("updated-at").textContent = formatTime(data.retrieved_at);
  const forecastLabels = [tr("providerForecast")];
  if (data.model_version) {
    forecastLabels.push(data.model_source
      ? `${tr("nearbyCorrection")} ${data.model_source} (${data.model_distance_km} km)`
      : tr("temperatureCorrection"));
  }
  if (data.precipitation_model_version) {
    forecastLabels.push(data.precipitation_model_source
      ? `${tr("nearbyRainCalibration")} ${data.precipitation_model_source} (${data.precipitation_model_distance_km} km)`
      : tr("rainCalibration"));
  }
  $("forecast-source-label").textContent = forecastLabels.join(" · ");
  $("forecast-time").textContent = formatTime(data.retrieved_at);
  $("freshness-label").textContent = tr("current").toUpperCase();
  $("freshness-label").parentElement.classList.add("loaded");
  $("map-location").textContent = tr("mapPinned");
  renderDays(daily, Boolean(data.model_version));
  const availableDates = new Set(daily.map((day) => day.date));
  if (!availableDates.has(state.selectedDate)) state.selectedDate = daily[0] && daily[0].date;
  if (!state.calendarMonth && state.selectedDate) state.calendarMonth = state.selectedDate.slice(0, 7);
  renderCalendar(data);
  updateMap(data.location);
  updateClock();
}

function dayName(value, index) {
  const todayText = new Date().toISOString().slice(0, 10);
  if (value === todayText) return tr("today");
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (value === tomorrow.toISOString().slice(0, 10)) return tr("tomorrow");
  const date = new Date(`${value}T12:00:00`);
  if (Number.isNaN(date.getTime())) return String(index + 1);
  if (state.language === "ar") return words.ar.dayNames[date.getDay()];
  return words.en.dayNames[date.getDay()];
}

function renderDays(days, temperatureModelActive) {
  const strip = $("forecast-strip");
  if (!days.length) {
    strip.innerHTML = `<div class="empty-forecast">${tr("forecastPrompt")}</div>`;
    return;
  }
  strip.innerHTML = days.slice(0, 7).map((day, index) => {
    const rain = day.precipitation_probability_max;
    return `<article class="forecast-day ${index === 0 ? "today" : ""}">
      <div class="day-name">${dayName(day.date, index)}</div>
      <div class="day-icon ${Number(day.weather_code) >= 51 ? "rainy" : Number(day.weather_code) >= 2 ? "cloudy" : ""}">${weatherIcon(day.weather_code)}</div>
      <div class="day-temps"><span>${temperatureModelActive ? `${tr("weatherMindLabel")}: ` : ""}${temperature(day.temperature_2m_max)}° / ${temperature(day.temperature_2m_min)}°</span></div>
      ${temperatureModelActive && day.provider_temperature_2m_max != null && day.provider_temperature_2m_min != null
    ? `<div class="day-provider">${tr("providerBaseline")}: ${temperature(day.provider_temperature_2m_max)}° / ${temperature(day.provider_temperature_2m_min)}°</div>`
    : ""}
      <div class="day-rain">${rain == null ? "—" : `↘ ${rain}%`}</div>
    </article>`;
  }).join("");
}

function isoDate(year, month, day) {
  return new Date(Date.UTC(year, month, day)).toISOString().slice(0, 10);
}

function renderCalendarWeekdays() {
  const weekdays = $("calendar-weekdays");
  if (!weekdays) return;
  const names = state.language === "ar"
    ? ["الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"]
    : ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  weekdays.innerHTML = names.map((name) => `<span>${name}</span>`).join("");
}

function renderCalendar(data) {
  const dates = new Map((data.daily || []).map((day) => [day.date, day]));
  const reference = state.calendarMonth || state.selectedDate || data.daily[0]?.date;
  if (!reference) return;
  const [year, month] = reference.split("-").map(Number);
  const monthDate = new Date(Date.UTC(year, month - 1, 1, 12));
  $("calendar-month").textContent = new Intl.DateTimeFormat(state.language === "ar" ? "ar" : "en", {
    month: "long", year: "numeric", timeZone: "UTC"
  }).format(monthDate);
  const firstWeekday = monthDate.getUTCDay();
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const cells = [];
  for (let index = 0; index < firstWeekday; index += 1) {
    cells.push('<span class="calendar-blank" aria-hidden="true"></span>');
  }
  for (let dayNumber = 1; dayNumber <= daysInMonth; dayNumber += 1) {
    const date = isoDate(year, month - 1, dayNumber);
    const forecast = dates.get(date);
    const selected = date === state.selectedDate;
    const label = new Intl.DateTimeFormat(state.language === "ar" ? "ar" : "en", {
      dateStyle: "full", timeZone: "UTC"
    }).format(new Date(`${date}T12:00:00Z`));
    cells.push(`<button type="button" class="calendar-day${forecast ? " available" : ""}${selected ? " selected" : ""}" data-date="${date}"${forecast ? ` aria-label="${label}: ${weatherName(forecast.weather_code)}, ${tr("highLow")} ${temperature(forecast.temperature_2m_max)}° / ${temperature(forecast.temperature_2m_min)}°"` : " disabled"}${selected ? ' aria-pressed="true"' : ""}>${state.language === "ar" ? new Intl.NumberFormat("ar").format(dayNumber) : dayNumber}${forecast ? `<span class="calendar-day-dot" aria-hidden="true"></span>` : ""}</button>`);
  }
  $("calendar-days").innerHTML = cells.join("");
  renderSelectedDay(data);
}

function renderSelectedDay(data) {
  const day = (data.daily || []).find((item) => item.date === state.selectedDate);
  if (!day) {
    $("hourly-kicker").textContent = tr("nextHours");
    renderChart([]);
    $("selected-date").textContent = tr("chooseForecastDate");
    $("selected-icon").innerHTML = "";
    $("selected-condition").textContent = "—";
    $("selected-temperatures").textContent = "—";
    $("selected-rain-chance").textContent = "—";
    $("selected-rain-total").textContent = "—";
    $("selected-wind").textContent = "—";
    $("selected-note").textContent = tr("selectCalendarDay");
    return;
  }
  const date = new Date(`${day.date}T12:00:00Z`);
  $("selected-date").textContent = new Intl.DateTimeFormat(state.language === "ar" ? "ar" : "en", {
    dateStyle: "full", timeZone: "UTC"
  }).format(date);
  $("selected-icon").innerHTML = weatherIcon(day.weather_code);
  $("selected-condition").textContent = weatherName(day.weather_code);
  $("selected-temperatures").textContent = `${temperature(day.temperature_2m_max)}° / ${temperature(day.temperature_2m_min)}°`;
  $("selected-rain-chance").textContent = day.precipitation_probability_max == null ? "—" : `${day.precipitation_probability_max}%`;
  $("selected-rain-total").textContent = day.precipitation_sum == null ? "—" : `${day.precipitation_sum} mm`;
  $("selected-wind").textContent = day.wind_speed_10m_max == null ? "—" : `${Math.round(day.wind_speed_10m_max)} km/h`;
  const comparisons = [];
  if (data.model_version
      && day.provider_temperature_2m_max != null
      && day.provider_temperature_2m_min != null) {
    comparisons.push(
      `${tr("providerBaseline")}: ${temperature(day.provider_temperature_2m_max)}° / ${temperature(day.provider_temperature_2m_min)}°`
      + ` → ${tr("weatherMindAdjusted")}: ${temperature(day.temperature_2m_max)}° / ${temperature(day.temperature_2m_min)}°`
    );
  } else if (!data.model_version) {
    comparisons.push(tr("providerBaselineOnly"));
  }
  if (data.precipitation_model_version
      && day.provider_precipitation_probability_max != null
      && day.precipitation_probability_max != null) {
    comparisons.push(
      `${tr("providerBaseline")} rain: ${day.provider_precipitation_probability_max}%`
      + ` → ${tr("weatherMindAdjusted")} rain: ${day.precipitation_probability_max}%`
    );
  }
  $("selected-note").textContent = comparisons.join(" · ") || tr("providerForecast");
  $("hourly-kicker").textContent = tr("selectedDayHours");
  const selectedHours = (data.hourly || []).filter((row) => row.time.slice(0, 10) === day.date);
  renderChart(selectedHours);
}

function renderChart(rows) {
  const values = rows
    .map((row, index) => ({ index, value: Number(row.temperature_2m), time: row.time }))
    .filter((row) => Number.isFinite(row.value));
  const chart = $("chart-wrap");
  if (!values.length) {
    chart.innerHTML = `<div class="chart-placeholder">${tr("noDataForChart")}</div>`;
    $("chart-times").textContent = "";
    return;
  }
  const width = 640, height = 118, left = 20, right = 12, top = 13, bottom = 17;
  const min = Math.min(...values.map((row) => row.value)) - 1;
  const max = Math.max(...values.map((row) => row.value)) + 1;
  const span = max - min || 1;
  const coords = values.map((row, index) => {
    const x = left + index * (width - left - right) / Math.max(1, values.length - 1);
    const y = top + (max - row.value) * (height - top - bottom) / span;
    return { ...row, x, y };
  });
  const points = coords.map((point) => `${point.x},${point.y}`).join(" ");
  const area = `${left},${height - bottom} ${points} ${width - right},${height - bottom}`;
  const grid = [0, 1, 2].map((line) => {
    const y = top + line * (height - top - bottom) / 2;
    return `<line class="chart-gridline" x1="${left}" y1="${y}" x2="${width - right}" y2="${y}"/>`;
  }).join("");
  const dots = coords.filter((_, index) => index % 6 === 0 || index === coords.length - 1)
    .map((point) => `<circle class="chart-point" cx="${point.x}" cy="${point.y}" r="3.3"><title>${temperature(point.value)}°</title></circle>`).join("");
  chart.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${tr("hourlyTitle")}">
    <defs><linearGradient id="chartFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="#75aef5" stop-opacity=".25"/><stop offset="100%" stop-color="#75aef5" stop-opacity="0"/></linearGradient></defs>
    ${grid}<polygon class="chart-area" points="${area}"/><polyline class="chart-line" points="${points}"/>${dots}</svg>`;
  const labels = coords.filter((_, index) => index % 6 === 0 || index === coords.length - 1);
  $("chart-times").innerHTML = labels.map((point) => `<span>${point.time.slice(11, 16)}</span>`).join("");
}

function updateMap(location) {
  $("map-empty").classList.add("hidden");
  if (!state.map && !initializeMap()) return;
  state.map.flyTo([location.latitude, location.longitude], 9, { duration: .65 });
  const icon = L.divIcon({
    className: "",
    html: '<span class="weather-marker"><svg viewBox="0 0 24 24"><path d="M12 3s7 7.2 7 12a7 7 0 0 1-14 0c0-4.8 7-12 7-12Z"/></svg></span>',
    iconSize: [31, 31],
    iconAnchor: [15, 29]
  });
  if (state.marker) state.marker.remove();
  state.marker = L.marker([location.latitude, location.longitude], { icon }).addTo(state.map);
  state.marker.bindTooltip(location.name, { direction: "top", offset: [0, -23] });
  setTimeout(() => state.map.invalidateSize(), 80);
}

function initializeMap() {
  if (state.map) return true;
  if (!window.L) {
    $("map-empty").querySelector("small").textContent = tr("mapError");
    return false;
  }
  state.map = L.map("map", { zoomControl: true, scrollWheelZoom: true }).setView([22, 8], 2);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(state.map);
  state.map.on("tileerror", () => {
    $("map-empty").classList.remove("hidden");
    $("map-empty").querySelector("small").textContent = tr("mapError");
  });
  state.map.on("click", (event) => {
    fetchWeather({
      latitude: event.latlng.lat.toFixed(5),
      longitude: event.latlng.lng.toFixed(5),
      name: `${event.latlng.lat.toFixed(3)}, ${event.latlng.lng.toFixed(3)}`,
      days: 16
    });
  });
  setTimeout(() => state.map.invalidateSize(), 80);
  return true;
}

function renderChat(messages) {
  const container = $("chat-messages");
  container.replaceChildren();
  if (!messages.length) {
    const welcome = document.createElement("article");
    welcome.className = "chat-message assistant";
    welcome.innerHTML = '<div class="message-avatar" aria-hidden="true">W</div>';
    const body = document.createElement("div");
    body.className = "message-body";
    const meta = document.createElement("div");
    meta.className = "message-meta";
    meta.textContent = `WeatherMind · ${tr("justNow")}`;
    const text = document.createElement("p");
    text.className = "message-text";
    text.textContent = tr("welcome");
    body.append(meta, text);
    welcome.append(body);
    container.append(welcome);
    $("chat-suggestions").classList.remove("hidden");
    return;
  }

  messages.forEach((message) => {
    const article = document.createElement("article");
    article.className = `chat-message ${message.role === "user" ? "user" : "assistant"}`;
    const avatar = document.createElement("div");
    avatar.className = "message-avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = message.role === "user" ? tr("youLabel").slice(0, 1) : "W";
    const body = document.createElement("div");
    body.className = "message-body";
    const meta = document.createElement("div");
    meta.className = "message-meta";
    const author = document.createElement("strong");
    author.textContent = message.role === "user" ? tr("youLabel") : "WeatherMind";
    const time = document.createElement("time");
    time.textContent = formatTime(message.created_at);
    meta.append(author, time);
    const text = document.createElement("p");
    text.className = "message-text";
    text.textContent = message.content;
    body.append(meta, text);
    if (message.role === "assistant") {
      const feedback = document.createElement("div");
      feedback.className = "message-feedback";
      [-1, 1].forEach((rating) => {
        const button = document.createElement("button");
        button.type = "button";
        button.dataset.messageId = message.id;
        button.dataset.rating = rating;
        button.setAttribute("aria-label", rating > 0 ? tr("helpful") : tr("notHelpful"));
        button.title = button.getAttribute("aria-label");
        button.textContent = rating > 0 ? "👍" : "👎";
        if (Number(message.rating) === rating) button.classList.add("selected");
        feedback.append(button);
      });
      body.append(feedback);
    }
    article.append(avatar, body);
    container.append(article);
  });
  $("chat-suggestions").classList.add("hidden");
  container.scrollTop = container.scrollHeight;
}

function updateMemory(memory) {
  if (!memory) return;
  state.memory = memory;
  state.unit = memory.unit === "F" ? "F" : "C";
  $("unit-toggle").querySelectorAll("span").forEach((span) => {
    span.classList.toggle("unit-active", span.textContent.includes(state.unit));
  });
}

function renderLearningStatus(result) {
  if (!result) return;
  const status = result.status || {};
  const evaluation = status.evaluation || {};
  const element = $("learning-state");
  const failed = status.state === "error" || Boolean(status.errors && status.errors.length);
  element.classList.toggle("error", failed);
  $("learning-state-text").textContent = failed
    ? tr("needsNetwork")
    : result.locations.length
      ? tr("learningOn")
      : tr("waiting");
  $("tracked-count").textContent = result.locations.length;
  $("pair-count").textContent = evaluation.evaluated_pairs || 0;
  $("model-status").textContent = result.alexandria_model_active
    ? tr("correction")
    : result.any_model_active
      ? tr("correction")
      : tr("baseline");
  $("learning-updated").textContent = status.checked_at
    ? `${tr("checked")}: ${formatTime(status.checked_at)}${failed ? ` · ${status.errors ? status.errors.length : 1}` : ""}`
    : tr("learningStarting");
}

async function refreshLearning(showError = false) {
  try {
    const response = await fetch("/api/learning", { cache: "no-store" });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not read training status");
    state.learningStatus = result;
    renderLearningStatus(result);
    return result;
  } catch (error) {
    if (showError) toast(error.message, true);
    return null;
  }
}

async function refreshChatState() {
  const response = await fetch("/api/chat/state", { cache: "no-store" });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Could not load chat memory");
  state.chatHistory = Array.isArray(result.history) ? result.history : [];
  updateMemory(result.memory);
  if (result.memory && ["en", "ar"].includes(result.memory.language)) {
    setLanguage(result.memory.language, false);
  }
  renderChat(state.chatHistory);
  return result;
}

async function loadDefaultLocation() {
  try {
    const result = await refreshChatState();
    await refreshLearning(true);
    const location = result.memory && result.memory.preferred_location
      ? result.memory.preferred_location
      : "Alexandria";
    await fetchWeather({ location, days: 16 });
  } catch (error) {
    toast(error.message, true);
  }
}

async function saveChatPreferences(preferences) {
  try {
    const response = await fetch("/api/chat/preferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(preferences)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not save your preference");
    updateMemory(result.memory);
  } catch (error) {
    toast(error.message, true);
  }
}

async function sendChat(message) {
  const text = String(message || "").trim();
  if (!text || state.sending) return;
  state.sending = true;
  $("chat-send").disabled = true;
  $("chat-input").disabled = true;
  $("chat-messages").setAttribute("aria-busy", "true");
  try {
    const response = await fetch("/api/chat/send", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, unit: state.unit })
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || tr("sendError"));
    state.chatHistory = result.history || [];
    updateMemory(result.memory);
    if (result.memory && result.memory.language !== state.language) {
      setLanguage(result.memory.language, false);
    }
    renderChat(state.chatHistory);
    if (result.weather_location) {
      await fetchWeather({ location: result.weather_location, days: 16 });
    }
  } catch (error) {
    toast(error.message || tr("sendError"), true);
    if (!$("chat-input").value) $("chat-input").value = text;
  } finally {
    state.sending = false;
    $("chat-send").disabled = false;
    $("chat-input").disabled = false;
    $("chat-messages").removeAttribute("aria-busy");
    $("chat-input").focus();
  }
}

async function rateReply(messageId, rating) {
  try {
    const response = await fetch("/api/chat/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message_id: Number(messageId), rating })
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || tr("sendError"));
    updateMemory(result.memory);
    const message = state.chatHistory.find((item) => Number(item.id) === Number(messageId));
    if (message) message.rating = rating;
    renderChat(state.chatHistory);
    toast(tr("feedbackSaved"));
  } catch (error) {
    toast(error.message, true);
  }
}

async function clearChat() {
  if (!window.confirm(tr("clearConfirm"))) return;
  try {
    const response = await fetch("/api/chat/clear", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}"
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || tr("sendError"));
    state.chatHistory = result.history || [];
    updateMemory(result.memory);
    renderChat(state.chatHistory);
  } catch (error) {
    toast(error.message, true);
  }
}

function formatTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(state.language === "ar" ? "ar" : "en", {
    hour: "2-digit", minute: "2-digit"
  }).format(date);
}

function updateClock() {
  const timezone = state.forecast && state.forecast.timezone;
  const options = { hour: "2-digit", minute: "2-digit" };
  if (timezone) options.timeZone = timezone;
  $("clock").textContent = new Intl.DateTimeFormat(state.language === "ar" ? "ar" : "en", options).format(new Date());
}

function currentLocation() {
  if (!navigator.geolocation) {
    toast(state.language === "ar" ? "المتصفح لا يدعم تحديد الموقع." : "Location access is not available in this browser.", true);
    return;
  }
  $("locate-button").disabled = true;
  navigator.geolocation.getCurrentPosition(
    (position) => {
      $("locate-button").disabled = false;
      fetchWeather({
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        name: state.language === "ar" ? "موقعي الحالي" : "My location",
        days: 16
      });
    },
    (error) => {
      $("locate-button").disabled = false;
      toast(error.message || (state.language === "ar" ? "تعذر تحديد موقعك." : "Could not determine your location."), true);
    },
    { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 }
  );
}

document.addEventListener("DOMContentLoaded", () => {
  renderCalendarWeekdays();
  $("calendar-days").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-date]");
    if (!button || !state.forecast) return;
    state.selectedDate = button.dataset.date;
    state.calendarMonth = state.selectedDate.slice(0, 7);
    renderCalendar(state.forecast);
  });
  ["calendar-prev", "calendar-next"].forEach((id) => {
    $(id).addEventListener("click", () => {
      if (!state.calendarMonth) return;
      const [year, month] = state.calendarMonth.split("-").map(Number);
      const offset = id === "calendar-next" ? 1 : -1;
      const date = new Date(Date.UTC(year, month - 1 + offset, 1, 12));
      state.calendarMonth = isoDate(date.getUTCFullYear(), date.getUTCMonth(), 1).slice(0, 7);
      if (state.forecast) renderCalendar(state.forecast);
      else {
        $("calendar-month").textContent = new Intl.DateTimeFormat(state.language === "ar" ? "ar" : "en", {
          month: "long", year: "numeric", timeZone: "UTC"
        }).format(date);
      }
    });
  });
  $("locate-button").addEventListener("click", currentLocation);
  $("unit-toggle").addEventListener("click", () => {
    state.unit = state.unit === "C" ? "F" : "C";
    $("unit-toggle").querySelectorAll("span").forEach((span) => {
      span.classList.toggle("unit-active", span.textContent.includes(state.unit));
    });
    if (state.forecast) renderForecast(state.forecast);
    saveChatPreferences({ unit: state.unit });
  });
  $("language-toggle").addEventListener("click", () => setLanguage(state.language === "en" ? "ar" : "en"));
  $("notice-close").addEventListener("click", () => { $("notice").style.display = "none"; });
  $("chat-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = $("chat-input");
    const message = input.value;
    input.value = "";
    sendChat(message);
  });
  $("chat-input").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      $("chat-form").requestSubmit();
    }
  });
  $("chat-clear").addEventListener("click", clearChat);
  $("sync-button").addEventListener("click", async () => {
    const button = $("sync-button");
    button.disabled = true;
    button.textContent = tr("training");
    try {
      const response = await fetch("/api/learning/run", { method: "POST" });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Could not start training");
      toast(tr("syncStarted"));
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
      button.textContent = tr("trainNow");
      refreshLearning();
    }
  });
  $("chat-suggestions").addEventListener("click", (event) => {
    const button = event.target.closest("[data-prompt-key]");
    if (button) sendChat(tr(button.dataset.promptKey));
  });
  $("chat-messages").addEventListener("click", (event) => {
    const button = event.target.closest("[data-message-id][data-rating]");
    if (button) rateReply(button.dataset.messageId, Number(button.dataset.rating));
  });
  $("quit-button").addEventListener("click", async () => {
    if (!window.confirm(tr("exitConfirm"))) return;
    $("quit-button").disabled = true;
    try {
      const response = await fetch("/api/quit", { method: "POST" });
      if (!response.ok) throw new Error("Could not stop the local server.");
      setNotice(tr("exiting"));
    } catch (error) {
      $("quit-button").disabled = false;
      toast(error.message, true);
    }
  });
  document.querySelectorAll(".nav-link").forEach((link) => {
    link.addEventListener("click", () => {
      document.querySelectorAll(".nav-link").forEach((item) => item.classList.remove("active"));
      link.classList.add("active");
    });
  });
  setInterval(updateClock, 15000);
  setInterval(refreshLearning, 60000);
  initializeMap();
  updateClock();
  loadDefaultLocation();
  if (!window.L) {
    setTimeout(() => {
      if (!window.L) {
        $("map-empty").querySelector("small").textContent = tr("mapError");
      }
    }, 3500);
  }
});
