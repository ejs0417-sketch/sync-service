const DIR = {
  incoming: "수신",
  outgoing: "발신",
  missed: "부재중",
  rejected: "거절",
  answered: "연결",
  ended: "종료",
  voicemail: "음성사서함",
};

const dateInput = document.getElementById("date");
const qInput = document.getElementById("q");
const appSelect = document.getElementById("app");
const callQ = document.getElementById("call-q");
const callType = document.getElementById("call-type");

const SEGMENT_COLORS = ["#1b4332", "#2d6a4f", "#40916c", "#1d4e89", "#2a6f97", "#7a4e2d", "#9b2226", "#6a4c93"];
const STAY_RADIUS_M = 80;

let zone = "Asia/Seoul";
let map = null;
let layers = [];
let segmentLayers = [];
let lastFit = "";
let routeSignature = "";
let selectedSegment = -1;
let refreshTimer = null;

function formatTime(iso) {
  if (!iso) return "";
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: zone,
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(iso));
}

function formatClock(iso) {
  if (!iso) return "";
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: zone,
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(iso));
}

function esc(value) {
  return String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function placeLabel(point) {
  if (point.address) {
    const parts = point.address.split(",").map((part) => part.trim()).filter(Boolean);
    return parts.slice(0, 2).join(", ");
  }
  return point.lat.toFixed(5) + ", " + point.lng.toFixed(5);
}

function distanceMeters(from, to) {
  const radius = 6371000;
  const rad = (deg) => deg * Math.PI / 180;
  const dLat = rad(to.lat - from.lat);
  const dLng = rad(to.lng - from.lng);
  const a = Math.sin(dLat / 2) ** 2
    + Math.cos(rad(from.lat)) * Math.cos(rad(to.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * radius * Math.asin(Math.min(1, Math.sqrt(a)));
}

function formatDistance(meters) {
  if (meters < 1000) return Math.round(meters) + "m";
  return (meters / 1000).toFixed(1) + "km";
}

function bearingDegrees(from, to) {
  const rad = (deg) => deg * Math.PI / 180;
  const y = Math.sin(rad(to.lng - from.lng)) * Math.cos(rad(to.lat));
  const x = Math.cos(rad(from.lat)) * Math.sin(rad(to.lat))
    - Math.sin(rad(from.lat)) * Math.cos(rad(to.lat)) * Math.cos(rad(to.lng - from.lng));
  return Math.atan2(y, x) * 180 / Math.PI;
}

function orderedTrack(rows) {
  return (rows || []).slice().sort((a, b) => {
    const delta = new Date(a.recorded_at) - new Date(b.recorded_at);
    if (delta !== 0) return delta;
    return a.id - b.id;
  });
}

function ago(iso) {
  if (!iso) return "아직 없음";
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "방금";
  if (minutes < 60) return minutes + "분 전";
  const hours = Math.round(minutes / 60);
  if (hours < 24) return hours + "시간 전";
  return Math.round(hours / 24) + "일 전";
}

function formatBattery(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  const rounded = Math.round(Number(value) * 10) / 10;
  const text = Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
  return text + "%";
}

function formatDuration(seconds) {
  if (seconds == null) return "시간 없음";
  const total = Number(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const remain = total % 60;
  if (hours > 0) return hours + "시간 " + minutes + "분";
  if (minutes > 0) return minutes + "분 " + remain + "초";
  return remain + "초";
}

function showTab(name) {
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.hidden = panel.dataset.panel !== name;
  });
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.setAttribute("aria-selected", tab.dataset.tab === name ? "true" : "false");
  });
  if (name === "place" && map) {
    setTimeout(() => map.invalidateSize(), 40);
  }
}

function ensureMap() {
  const empty = document.getElementById("map-empty");
  if (typeof L === "undefined") {
    empty.hidden = false;
    empty.textContent = "지도를 불러오지 못했습니다. 네트워크를 확인하세요.";
    return null;
  }
  if (map) return map;
  map = L.map("map", { zoomControl: true, attributionControl: true });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap",
  }).addTo(map);
  map.setView([36.5, 127.8], 6);
  return map;
}

function formatStayLength(seconds) {
  const total = Math.max(0, Math.round(Number(seconds) || 0));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (hours > 0) return hours + "시간 " + minutes + "분";
  if (minutes > 0) return minutes + "분";
  return "1분 미만";
}

function staySeconds(stay) {
  if (!stay) return 0;
  if (stay.ongoing && stay.since) {
    return Math.max(0, (Date.now() - new Date(stay.since).getTime()) / 1000);
  }
  return stay.duration_seconds || stay.seconds || 0;
}

function stayPhrase(stay) {
  if (!stay) return "";
  const length = formatStayLength(staySeconds(stay));
  if (!stay.ongoing) return "이 위치에서 " + length + " 머물렀습니다";
  if (length === "1분 미만") return "이 위치에서 1분 미만 머물는 중";
  return "이 위치에서 " + length + "째 머물는 중";
}

function segmentInfo(from, to, index) {
  const meters = distanceMeters(from, to);
  return {
    index,
    meters,
    from,
    to,
    title: (index + 1) + " → " + (index + 2),
    when: formatClock(from.recorded_at) + " → " + formatClock(to.recorded_at),
    where: placeLabel(from) + " → " + placeLabel(to),
    distance: formatDistance(meters),
  };
}

function segmentHtml(info) {
  return "<strong>" + esc(info.title) + "</strong><br>"
    + esc(info.when) + " · " + esc(info.distance) + "<br>"
    + esc(info.where);
}

function paintSegment(layer, index, active) {
  layer.setStyle({
    color: active ? "#ef6f4d" : SEGMENT_COLORS[index % SEGMENT_COLORS.length],
    weight: active ? 8 : 5,
    opacity: 0.95,
  });
  if (active) layer.bringToFront();
}

function selectSegment(index, fit) {
  selectedSegment = index;
  segmentLayers.forEach((layer, layerIndex) => {
    if (layer && layer.setStyle) paintSegment(layer, layerIndex, layerIndex === index);
  });
  document.querySelectorAll("#route-list li").forEach((item) => {
    item.classList.toggle("active", Number(item.dataset.index) === index);
  });
  const layer = segmentLayers[index];
  if (layer && map) {
    if (layer.openTooltip) layer.openTooltip();
    if (fit && layer.getBounds) map.fitBounds(layer.getBounds(), { padding: [36, 36], maxZoom: 16 });
    else if (fit && layer.getLatLng) map.setView(layer.getLatLng(), 16);
  }
  const row = document.querySelector('#route-list li[data-index="' + index + '"]');
  if (row) row.scrollIntoView({ block: "nearest" });
}

function clusterStops(track) {
  const stops = [];
  track.forEach((point) => {
    const last = stops[stops.length - 1];
    if (last && distanceMeters(last.anchor, point) <= STAY_RADIUS_M) {
      last.points.push(point);
    } else {
      stops.push({ anchor: point, points: [point] });
    }
  });
  return stops;
}

function buildRoute(track, currentStay) {
  const stops = clusterStops(track).map((stop, index, all) => {
    const first = stop.points[0];
    const last = stop.points[stop.points.length - 1];
    const stay = stop.points.length >= 2;
    let since = first.recorded_at;
    let until = last.recorded_at;
    let ongoing = false;
    let seconds = Math.max(0, (new Date(until) - new Date(since)) / 1000);
    const isLatest = index === all.length - 1;
    if (stay && currentStay && isLatest && distanceMeters(last, currentStay) <= STAY_RADIUS_M) {
      since = currentStay.since || since;
      until = currentStay.until || until;
      ongoing = Boolean(currentStay.ongoing);
      seconds = staySeconds(currentStay);
    }
    return { stay, points: stop.points, place: last, since, until, ongoing, seconds };
  });
  const entries = [];
  stops.forEach((stop, index) => {
    if (stop.stay) entries.push({ kind: "stay", stop, index });
    if (index < stops.length - 1) {
      const next = stops[index + 1];
      entries.push({
        kind: "move",
        from: stop.place,
        to: next.place,
        departed: stop.until,
        arrived: next.stay ? next.since : next.place.recorded_at,
        fromNumber: index + 1,
        toNumber: index + 2,
      });
    }
  });
  if (stops.length === 1 && !stops[0].stay) {
    entries.push({ kind: "point", stop: stops[0] });
  }
  return { stops, entries };
}

function renderRouteList(entries) {
  const list = document.getElementById("route-list");
  list.replaceChildren();
  if (!entries.length) {
    const item = document.createElement("li");
    item.textContent = "이 날짜의 이동이 없습니다.";
    list.appendChild(item);
    return;
  }
  entries.forEach((entry, index) => {
    const item = document.createElement("li");
    item.dataset.index = String(index);
    if (entry.kind === "stay") item.classList.add("stay");
    if (index === selectedSegment) item.classList.add("active");
    const button = document.createElement("button");
    button.type = "button";
    const step = document.createElement("span");
    step.className = "route-step";
    const meta = document.createElement("span");
    meta.className = "route-meta";
    const where = document.createElement("span");
    where.className = "route-places";
    if (entry.kind === "stay") {
      const phrase = entry.stop.ongoing
        ? stayPhrase(entry.stop)
        : formatStayLength(entry.stop.seconds) + " 머무름";
      step.textContent = "머무름 · " + placeLabel(entry.stop.place);
      meta.textContent = "도착 " + formatClock(entry.stop.since) + " · " + phrase;
      where.textContent = placeLabel(entry.stop.place);
    } else if (entry.kind === "point") {
      step.textContent = "1 · 시작";
      meta.textContent = formatTime(entry.stop.place.recorded_at);
      where.textContent = placeLabel(entry.stop.place);
    } else {
      const info = segmentInfo(entry.from, entry.to, index);
      info.title = entry.fromNumber + " → " + entry.toNumber;
      info.when = formatClock(entry.departed) + " → " + formatClock(entry.arrived);
      step.textContent = info.title;
      meta.textContent = info.when + " · " + info.distance;
      where.textContent = info.where;
    }
    button.append(step, meta, where);
    button.addEventListener("click", () => selectSegment(index, true));
    item.appendChild(button);
    list.appendChild(item);
  });
}

function markerTooltip(stop, number, start, end, dwell) {
  const lines = [(start ? "시작 " : end ? "끝 " : "") + number, formatTime(stop.place.recorded_at), placeLabel(stop.place)];
  if (stop.stay) lines.push(dwell || (formatStayLength(stop.seconds) + " 머무름"));
  return lines.map(esc).join("<br>");
}

function drawMap(data) {
  const board = ensureMap();
  const empty = document.getElementById("map-empty");
  const count = document.getElementById("track-count");
  const track = orderedTrack(data.track);
  const latest = data.latest_location;
  const signature = track.map((row) => row.id).join(",");
  if (signature !== routeSignature) {
    routeSignature = signature;
    selectedSegment = -1;
    lastFit = "";
  }
  const route = buildRoute(track, data.current_stay);
  const moveMeters = route.entries
    .filter((entry) => entry.kind === "move")
    .reduce((sum, entry) => sum + distanceMeters(entry.from, entry.to), 0);
  const stays = route.stops.filter((stop) => stop.stay).length;
  count.textContent = track.length
    ? "이른 시각부터 " + route.stops.length + "구간"
      + (stays ? " · 머무름 " + stays + "번" : "")
      + (route.stops.length > 1 ? " · 이동 " + formatDistance(moveMeters) : "")
    : "이 날짜의 위치 0곳";
  renderRouteList(route.entries);
  if (!board) return;
  layers.forEach((layer) => board.removeLayer(layer));
  layers = [];
  segmentLayers = [];
  const points = route.stops.map((stop) => [stop.place.lat, stop.place.lng]);
  route.entries.forEach((entry, index) => {
    if (entry.kind !== "move") {
      segmentLayers.push(null);
      return;
    }
    const info = segmentInfo(entry.from, entry.to, index);
    info.title = entry.fromNumber + " → " + entry.toNumber;
    info.when = formatClock(entry.departed) + " → " + formatClock(entry.arrived);
    const line = L.polyline([[entry.from.lat, entry.from.lng], [entry.to.lat, entry.to.lng]], {
      color: SEGMENT_COLORS[index % SEGMENT_COLORS.length],
      weight: 5,
      opacity: 0.95,
    }).addTo(board);
    line.bindTooltip(segmentHtml(info), { sticky: true, opacity: 0.96 });
    line.on("click", () => selectSegment(index, false));
    segmentLayers.push(line);
    layers.push(line);
    if (info.meters > 15) {
      const arrow = L.marker([(entry.from.lat + entry.to.lat) / 2, (entry.from.lng + entry.to.lng) / 2], {
        icon: L.divIcon({
          className: "route-arrow",
          html: '<span class="chevron" style="transform: rotate(' + bearingDegrees(entry.from, entry.to) + 'deg)"></span>',
          iconSize: [16, 16],
          iconAnchor: [8, 8],
        }),
        interactive: false,
        keyboard: false,
      }).addTo(board);
      layers.push(arrow);
    }
  });
  route.stops.forEach((stop, index) => {
    const start = index === 0;
    const end = index === route.stops.length - 1;
    const classes = "route-num" + (start ? " start" : "") + (end ? " end" : "");
    const tag = start && end ? "시작" : start ? "시작" : end ? "끝" : "";
    const icon = L.divIcon({
      className: classes,
      html: (tag ? '<span class="tag">' + tag + "</span>" : "") + '<span class="n">' + (index + 1) + "</span>",
      iconSize: tag ? [36, 42] : [26, 26],
      iconAnchor: tag ? [18, 36] : [13, 13],
    });
    const marker = L.marker([stop.place.lat, stop.place.lng], { icon, zIndexOffset: 400 }).addTo(board);
    const dwell = stop.stay ? stayPhrase(stop.ongoing ? stop : { ongoing: false, duration_seconds: stop.seconds }) : "";
    marker.bindTooltip(markerTooltip(stop, index + 1, start, end, dwell), { direction: "top" });
    layers.push(marker);
    if (stop.stay) {
      const ring = L.circle([stop.place.lat, stop.place.lng], {
        radius: STAY_RADIUS_M,
        color: end ? "#f0a202" : "#c4a574",
        weight: 1,
        fillOpacity: 0.08,
      }).addTo(board);
      layers.push(ring);
      const entryIndex = route.entries.findIndex((entry) => entry.kind === "stay" && entry.stop === stop);
      if (entryIndex >= 0) segmentLayers[entryIndex] = marker;
    }
  });
  const latestOnTrack = latest && track.some((row) => row.id === latest.id);
  if (latest && !latestOnTrack) {
    const marker = L.marker([latest.lat, latest.lng], {
      icon: L.divIcon({
        className: "pin",
        html: '<span style="background:#ef6f4d"></span>',
        iconSize: [16, 16],
        iconAnchor: [8, 8],
      }),
      zIndexOffset: 500,
    }).addTo(board);
    const dwell = data.current_stay ? stayPhrase(data.current_stay) : "";
    marker.bindTooltip(
      "최근 위치<br>" + esc(formatTime(latest.recorded_at)) + (dwell ? "<br>" + esc(dwell) : ""),
      { direction: "top" }
    );
    layers.push(marker);
    points.push([latest.lat, latest.lng]);
  }
  empty.hidden = points.length > 0;
  if (selectedSegment >= 0 && segmentLayers[selectedSegment] && segmentLayers[selectedSegment].setStyle) {
    paintSegment(segmentLayers[selectedSegment], selectedSegment, true);
  }
  if (points.length && signature !== lastFit) {
    if (points.length === 1) board.setView(points[0], 15);
    else board.fitBounds(points, { padding: [32, 32] });
    lastFit = signature;
  } else if (!points.length && signature !== lastFit) {
    board.setView([36.5, 127.8], 6);
    lastFit = signature;
  }
  setTimeout(() => board.invalidateSize(), 40);
}

function fillApps(apps) {
  const current = appSelect.value;
  const values = [""].concat(apps || []);
  const now = [...appSelect.options].map((option) => option.value);
  if (now.join("\0") === values.join("\0")) return;
  appSelect.replaceChildren();
  const all = document.createElement("option");
  all.value = "";
  all.textContent = "모든 앱";
  appSelect.appendChild(all);
  (apps || []).forEach((name) => {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    appSelect.appendChild(option);
  });
  if (values.includes(current)) appSelect.value = current;
}

function renderUsage(usage) {
  const data = usage || {
    used_seconds: 0, idle_seconds: 0, unknown_seconds: 0, intervals: [], sleep: null, week: [],
  };
  const sleep = data.sleep;
  const empty = document.getElementById("sleep-empty");
  const night = document.getElementById("night-bar");
  night.replaceChildren();
  if (sleep) {
    const asleep = sleep.asleep_seconds != null ? sleep.asleep_seconds : sleep.duration_seconds;
    document.getElementById("sleep-duration").textContent = formatStayLength(asleep);
    document.getElementById("bedtime").textContent = formatClock(sleep.start);
    document.getElementById("waketime").textContent = formatClock(sleep.end);
    document.getElementById("night-start").textContent = formatClock(sleep.start);
    document.getElementById("night-end").textContent = formatClock(sleep.end);
    empty.hidden = true;
    const span = new Date(sleep.end) - new Date(sleep.start) || 1;
    const block = document.createElement("span");
    block.className = "asleep";
    block.style.left = "0%";
    block.style.width = "100%";
    night.appendChild(block);
    (sleep.interruptions || []).forEach((item) => {
      const mark = document.createElement("span");
      mark.className = "awake";
      const left = (new Date(item.start) - new Date(sleep.start)) / span * 100;
      const width = Math.max(1.5, (item.duration_seconds * 1000) / span * 100);
      mark.style.left = Math.max(0, left) + "%";
      mark.style.width = width + "%";
      mark.title = "중간에 폰을 씀 · " + formatClock(item.start) + "–" + formatClock(item.end);
      night.appendChild(mark);
    });
  } else {
    document.getElementById("sleep-duration").textContent = "기록 없음";
    document.getElementById("bedtime").textContent = "—";
    document.getElementById("waketime").textContent = "—";
    document.getElementById("night-start").textContent = "";
    document.getElementById("night-end").textContent = "";
    empty.hidden = false;
  }
  const days = data.week || [];
  const longest = Math.max(8 * 3600, ...days.map((day) => day.duration_seconds || 0));
  document.getElementById("week-average").textContent = data.week_average_seconds
    ? "평균 " + formatStayLength(data.week_average_seconds)
    : "평균 —";
  const chart = document.getElementById("week-chart");
  chart.replaceChildren();
  days.forEach((day) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "week-col" + (dateInput.value === day.date ? " selected" : "");
    const bar = document.createElement("span");
    bar.className = "bar";
    bar.style.height = Math.max(4, ((day.duration_seconds || 0) / longest) * 128) + "px";
    bar.title = day.duration_seconds
      ? formatStayLength(day.duration_seconds) + " · " + formatClock(day.start) + "–" + formatClock(day.end)
      : "기록 없음";
    const label = document.createElement("span");
    label.className = "dow";
    label.textContent = day.weekday;
    button.append(bar, label);
    button.addEventListener("click", () => {
      dateInput.value = day.date;
      dateInput.dispatchEvent(new Event("change"));
    });
    chart.appendChild(button);
  });
  document.getElementById("used-total").textContent = "사용 " + formatStayLength(data.used_seconds);
  document.getElementById("idle-total").textContent = "미사용 " + formatStayLength(data.idle_seconds);
  const bar = document.getElementById("usage-bar");
  bar.replaceChildren();
  const spans = data.intervals || [];
  const total = spans.reduce((sum, item) => sum + item.duration_seconds, 0) || 1;
  spans.forEach((item) => {
    const piece = document.createElement("span");
    piece.className = item.state;
    piece.style.width = (item.duration_seconds / total * 100) + "%";
    piece.title = (item.state === "used" ? "사용" : item.state === "idle" ? "미사용" : "기록 없음")
      + " " + formatClock(item.start) + "–" + formatClock(item.end);
    bar.appendChild(piece);
  });
  const list = document.getElementById("usage-list");
  list.replaceChildren();
  if (!spans.length) {
    const item = document.createElement("li");
    item.className = "empty";
    item.textContent = "이 날짜의 화면 기록이 없습니다.";
    list.appendChild(item);
    return;
  }
  spans.forEach((item) => {
    const row = document.createElement("li");
    const title = document.createElement("p");
    title.className = "title";
    title.textContent = item.state === "used" ? "사용" : item.state === "idle" ? "폰을 안 만짐" : "기록 없음";
    const meta = document.createElement("p");
    meta.className = "sub";
    meta.textContent = formatClock(item.start) + " – " + formatClock(item.end) + " · " + formatStayLength(item.duration_seconds);
    row.append(title, meta);
    list.appendChild(row);
  });
}

function renderNotes(rows, truncated) {
  const list = document.getElementById("notif-list");
  const count = document.getElementById("note-count");
  count.textContent = "알림 " + rows.length + "건" + (truncated ? " (일부만 표시)" : "");
  list.replaceChildren();
  if (!rows.length) {
    const item = document.createElement("li");
    item.className = "empty";
    item.textContent = "이 조건의 알림이 없습니다.";
    list.appendChild(item);
    return;
  }
  rows.forEach((row) => {
    const item = document.createElement("li");
    const top = document.createElement("div");
    top.className = "row-top";
    const app = document.createElement("span");
    app.className = "app-name";
    app.textContent = row.app_name || "알 수 없는 앱";
    const when = document.createElement("span");
    when.className = "when";
    when.textContent = formatTime(row.received_at);
    top.append(app, when);
    const title = document.createElement("p");
    title.className = "title";
    title.textContent = row.title || "(제목 없음)";
    const body = document.createElement("p");
    body.className = "body";
    body.textContent = row.body || "";
    item.append(top, title);
    if (row.body) item.append(body);
    if (row.package) {
      const pkg = document.createElement("p");
      pkg.className = "package";
      pkg.textContent = row.package;
      item.append(pkg);
    }
    list.appendChild(item);
  });
}

function renderCalls(rows, truncated) {
  const list = document.getElementById("call-list");
  const count = document.getElementById("call-count");
  count.textContent = "통화 " + rows.length + "건" + (truncated ? " (일부만 표시)" : "");
  list.replaceChildren();
  if (!rows.length) {
    const item = document.createElement("li");
    item.className = "empty";
    item.textContent = "이 조건의 통화 기록이 없습니다.";
    list.appendChild(item);
    return;
  }
  rows.forEach((row) => {
    const item = document.createElement("li");
    const top = document.createElement("div");
    top.className = "row-top";
    const chip = document.createElement("span");
    chip.className = "chip " + (row.direction || "unknown");
    chip.textContent = DIR[row.direction] || row.direction || "기타";
    const when = document.createElement("span");
    when.className = "when";
    when.textContent = formatTime(row.occurred_at);
    top.append(chip, when);
    const who = document.createElement("p");
    who.className = "who";
    who.textContent = row.contact_name || "이름 없음";
    const number = document.createElement("p");
    number.className = "number";
    number.textContent = row.number || "번호 없음";
    const meta = document.createElement("p");
    meta.className = "sub";
    meta.textContent = formatDuration(row.duration_seconds);
    item.append(top, who, number, meta);
    list.appendChild(item);
  });
}

function render(data) {
  zone = data.timezone || zone;
  if (!dateInput.value) dateInput.value = data.date;
  const seen = document.getElementById("last-seen");
  const abs = document.getElementById("last-abs");
  seen.textContent = ago(data.last_seen);
  abs.textContent = data.last_seen ? formatTime(data.last_seen) : "아직 받은 기록이 없습니다.";

  const minutes = data.last_seen ? (Date.now() - new Date(data.last_seen).getTime()) / 60000 : Infinity;
  const link = document.getElementById("link-state");
  const label = document.getElementById("link-label");
  link.classList.remove("ok", "warn", "bad");
  if (!data.last_seen) {
    link.classList.add("bad");
    label.textContent = "수신 없음";
  } else if (minutes <= 8) {
    link.classList.add("ok");
    label.textContent = "연결됨";
  } else if (minutes <= 30) {
    link.classList.add("warn");
    label.textContent = "지연";
  } else {
    link.classList.add("bad");
    label.textContent = "끊김";
  }

  const battery = document.getElementById("battery");
  const meter = document.getElementById("meter");
  battery.textContent = formatBattery(data.battery);
  const level = data.battery == null ? 0 : Math.max(0, Math.min(100, Number(data.battery)));
  meter.style.width = level + "%";
  meter.classList.toggle("low", data.battery != null && level <= 20);
  meter.classList.toggle("mid", data.battery != null && level > 20 && level <= 50);

  const coords = document.getElementById("coords");
  const address = document.getElementById("address");
  const latest = data.latest_location;
  if (latest) {
    const bits = [latest.lat.toFixed(5) + ", " + latest.lng.toFixed(5)];
    if (latest.accuracy) bits.push("±" + Math.round(latest.accuracy) + "m");
    coords.textContent = bits.join("  ");
    address.textContent = [latest.address, formatTime(latest.recorded_at)].filter(Boolean).join(" · ");
  } else {
    coords.textContent = "아직 없음";
    address.textContent = "";
  }
  const dwell = document.getElementById("dwell");
  const phrase = stayPhrase(data.current_stay);
  dwell.hidden = !phrase;
  dwell.textContent = phrase;

  fillApps(data.apps);
  renderNotes(data.notifications || [], data.notifications_truncated);
  renderCalls(data.calls || [], data.calls_truncated);
  renderUsage(data.usage);
  drawMap(data);

  const retention = document.getElementById("retention");
  retention.textContent = data.retention_days
    ? data.retention_days + "일이 지난 알림, 위치, 통화는 자동으로 지웁니다."
    : "기록을 자동으로 지우지 않습니다.";
  document.getElementById("updated").textContent =
    "최근 갱신 " + new Intl.DateTimeFormat("ko-KR", {
      timeZone: zone, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    }).format(new Date()) + " · 30초마다 자동 새로고침";
}

async function refresh() {
  const params = new URLSearchParams({
    date: dateInput.value || "",
    q: qInput.value || "",
    app: appSelect.value || "",
    call_q: callQ.value || "",
    call_type: callType.value || "",
  });
  const response = await fetch("/api/summary?" + params.toString(), {
    headers: { Accept: "application/json" },
  });
  if (response.status === 401) {
    window.location.href = "/login";
    return;
  }
  if (!response.ok) return;
  render(await response.json());
}

function arm() {
  clearInterval(refreshTimer);
  refreshTimer = setInterval(() => {
    if (document.visibilityState === "visible") refresh();
  }, 30000);
}

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => showTab(tab.dataset.tab));
});

let searchTimer = null;
function debounced() {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(refresh, 250);
}

qInput.addEventListener("input", debounced);
callQ.addEventListener("input", debounced);
appSelect.addEventListener("change", refresh);
callType.addEventListener("change", refresh);
dateInput.addEventListener("change", () => {
  lastFit = "";
  refresh();
});
document.getElementById("refresh").addEventListener("click", refresh);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") refresh();
});

refresh();
arm();
