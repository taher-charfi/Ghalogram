// Satellite map for the grower pages: Leaflet (loaded on demand) + Esri World Imagery.
//   loadLeaflet()            loads Leaflet 1.9.4 from cdnjs once
//   satelliteMap(el, opts)   a map with the satellite layer and place names on top
//   OutlineTool              place the orchard pin, then tap the corners; corners can be dragged
//   areaHa(points), crosses(points)   same checks as the server (app/geo/plane.py), for live feedback

const LEAFLET = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4";
const IMAGERY = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const LABELS = "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}";
const ATTRIB = "Imagerie © Esri, Maxar, Earthstar Geographics";

let loading = null;
export function loadLeaflet() {
  if (window.L) return Promise.resolve(window.L);
  if (loading) return loading;
  loading = new Promise((resolve, reject) => {
    const css = Object.assign(document.createElement("link"), { rel: "stylesheet", href: `${LEAFLET}/leaflet.min.css` });
    const js = Object.assign(document.createElement("script"), { src: `${LEAFLET}/leaflet.min.js` });
    js.onload = () => resolve(window.L);
    js.onerror = () => { loading = null; reject(new Error("map")); };
    document.head.append(css, js);
  });
  return loading;
}

export async function satelliteMap(el, { center = [36.62, 10.6], zoom = 11, interactive = true } = {}) {
  const L = await loadLeaflet();
  const map = L.map(el, { zoomControl: interactive, dragging: interactive, scrollWheelZoom: interactive, doubleClickZoom: false,
                          touchZoom: interactive, attributionControl: true, maxZoom: 20 }).setView(center, zoom);
  L.tileLayer(IMAGERY, { maxZoom: 20, maxNativeZoom: 19, attribution: ATTRIB }).addTo(map);
  L.tileLayer(LABELS, { maxZoom: 20, maxNativeZoom: 19, opacity: 0.85 }).addTo(map);
  return map;
}

// ---------------------------------------------------------------- geometry (metres on a local plane)
const R = 6371008.8;
function toXY(points) {
  const lat0 = points.reduce((s, p) => s + p.lat, 0) / points.length * Math.PI / 180;
  return points.map((p) => [p.lon * Math.PI / 180 * R * Math.cos(lat0), p.lat * Math.PI / 180 * R]);
}
export function areaHa(points) {
  if (points.length < 3) return 0;
  const q = toXY(points);
  let s = 0;
  for (let i = 0; i < q.length; i++) { const [x1, y1] = q[i], [x2, y2] = q[(i + 1) % q.length]; s += x1 * y2 - x2 * y1; }
  return Math.abs(s) / 2 / 10000;
}
const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
export function crosses(points) {
  const q = toXY(points), n = q.length;
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
    if (j === i + 1 || (i === 0 && j === n - 1)) continue;
    const [p1, p2, p3, p4] = [q[i], q[(i + 1) % n], q[j], q[(j + 1) % n]];
    if (cross(p3, p4, p1) * cross(p3, p4, p2) < 0 && cross(p1, p2, p3) * cross(p1, p2, p4) < 0) return true;
  }
  return false;
}

// ---------------------------------------------------------------- pin + outline tool
// mode "pin": a tap moves the orchard pin.  mode "outline": a tap adds a corner.  Corners are draggable.
export class OutlineTool {
  constructor(map, { pin = null, outline = [], onChange = () => {} } = {}) {
    this.L = window.L; this.map = map; this.onChange = onChange; this.mode = "pin";
    this.points = outline.map((p) => ({ lat: p.lat, lon: p.lon }));
    this.pin = pin; this.corners = [];
    this.poly = this.L.polygon([], { color: "#FFB054", weight: 3, fillColor: "#8CC63F", fillOpacity: 0.25 }).addTo(map);
    this.line = this.L.polyline([], { color: "#FFB054", weight: 3, dashArray: "6 6" }).addTo(map);
    map.on("click", (e) => this.tap(e.latlng));
    this.redraw(false);
  }
  setMode(m) { this.mode = m; this.map.getContainer().classList.toggle("is-drawing", m === "outline"); }
  tap(ll) {
    if (this.mode === "pin") this.pin = { lat: ll.lat, lon: ll.lng };
    else this.points.push({ lat: ll.lat, lon: ll.lng });
    this.redraw();
  }
  undo() { this.points.pop(); this.redraw(); }
  clear() { this.points = []; this.redraw(); }
  redraw(notify = true) {
    const L = this.L;
    if (this.pin) {
      if (!this.pinMarker) {
        this.pinMarker = L.marker([this.pin.lat, this.pin.lon], { draggable: true, icon: L.divIcon({ className: "gh-pin", html: "<i></i>", iconSize: [30, 40], iconAnchor: [15, 38] }) }).addTo(this.map);
        this.pinMarker.on("dragend", (e) => { const p = e.target.getLatLng(); this.pin = { lat: p.lat, lon: p.lng }; this.emit(); });
      } else this.pinMarker.setLatLng([this.pin.lat, this.pin.lon]);
    }
    this.corners.forEach((m) => m.remove());
    this.corners = this.points.map((p, i) => {
      const m = L.marker([p.lat, p.lon], { draggable: true, icon: L.divIcon({ className: "gh-corner", html: `<b>${i + 1}</b>`, iconSize: [24, 24], iconAnchor: [12, 12] }) }).addTo(this.map);
      m.on("drag", (e) => { const q = e.target.getLatLng(); this.points[i] = { lat: q.lat, lon: q.lng }; this.shape(); });
      m.on("dragend", () => this.emit());
      return m;
    });
    this.shape();
    if (notify) this.emit();
  }
  shape() {
    const ll = this.points.map((p) => [p.lat, p.lon]);
    this.poly.setLatLngs(ll.length >= 3 ? ll : []);
    this.line.setLatLngs(ll.length < 3 ? ll : []);
    const bad = this.points.length >= 4 && crosses(this.points);
    this.poly.setStyle({ color: bad ? "#F07070" : "#FFB054" });
  }
  emit() { this.onChange({ pin: this.pin, outline: this.points.slice() }); }
  fit() {
    const pts = this.points.length ? this.points : this.pin ? [this.pin] : [];
    if (pts.length === 1) this.map.setView([pts[0].lat, pts[0].lon], 18);
    else if (pts.length) this.map.fitBounds(pts.map((p) => [p.lat, p.lon]), { padding: [30, 30], maxZoom: 19 });
  }
}

// read-only drawing of an orchard (tracking and consent pages)
export function drawOrchard(map, o) {
  const L = window.L;
  if (o.outline && o.outline.length >= 3) {
    const poly = L.polygon(o.outline.map((p) => [p.lat, p.lon]), { color: "#FFB054", weight: 3, fillColor: "#8CC63F", fillOpacity: 0.25 }).addTo(map);
    return poly.getBounds();
  }
  if (o.lat != null) {
    L.marker([o.lat, o.lon], { icon: L.divIcon({ className: "gh-pin", html: "<i></i>", iconSize: [30, 40], iconAnchor: [15, 38] }) }).addTo(map);
    return L.latLngBounds([[o.lat, o.lon], [o.lat, o.lon]]);
  }
  return null;
}
