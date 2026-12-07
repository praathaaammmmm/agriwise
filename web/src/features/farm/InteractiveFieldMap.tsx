import { useEffect, useRef, useState } from "react";
import L, { type FeatureGroup, type Map as LeafletMap, type TileLayer } from "leaflet";
import "leaflet/dist/leaflet.css";
import { C6, C6_NOTICE_VERSION, getConsents, grantConsent, type Language } from "../../api/client";
import { c6MapNotice } from "../../i18n/strings";
import { Notice } from "../../components/Notice";

type Bounds = [west: number, south: number, east: number, north: number];
type Props = {
  lang: Language; bounds: Bounds; imageAvailable: boolean; saved: number[][] | null; points: number[][];
  editable: boolean; getToken: () => Promise<string>; onAddPoint: (point: number[]) => void;
  onMovePoint: (index: number, point: number[]) => void;
};

/** Leaflet street/satellite map. User geometry is rendered locally and never sent to the tile server. */
export function InteractiveFieldMap({ lang, bounds, imageAvailable, saved, points, editable, getToken, onAddPoint, onMovePoint }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const geometry = useRef<FeatureGroup | null>(null);
  const tileLayer = useRef<TileLayer | null>(null);
  const imageLayer = useRef<L.ImageOverlay | null>(null);
  const latest = useRef({ editable, onAddPoint, onMovePoint });
  const [streetConsent, setStreetConsent] = useState(false);
  const [streetOn, setStreetOn] = useState(false);
  const [askStreetConsent, setAskStreetConsent] = useState(false);
  const [consentBusy, setConsentBusy] = useState(false);
  const [mapError, setMapError] = useState("");
  const [uiError, setUiError] = useState("");

  latest.current = { editable, onAddPoint, onMovePoint };

  useEffect(() => {
    let alive = true;
    void getToken().then(getConsents).then((records) => {
      if (alive && records[C6]?.notice_version === C6_NOTICE_VERSION && records[C6].current) {
        setStreetConsent(true);
        setStreetOn(true);
      }
    }).catch(() => { /* map remains on the local satellite image until the user elects street tiles */ });
    return () => { alive = false; };
  }, [getToken]);

  useEffect(() => {
    if (!host.current) return;
    const instance = L.map(host.current, { zoomControl: true, preferCanvas: true });
    instance.fitBounds([[bounds[1], bounds[0]], [bounds[3], bounds[2]]], { padding: [8, 8] });
    instance.on("click", (event) => {
      if (latest.current.editable) latest.current.onAddPoint([event.latlng.lng, event.latlng.lat]);
    });
    map.current = instance;
    geometry.current = L.featureGroup().addTo(instance);
    const onResize = () => instance.invalidateSize({ pan: false });
    const observer = new ResizeObserver(onResize);
    observer.observe(host.current);
    requestAnimationFrame(onResize);
    return () => {
      observer.disconnect();
      instance.remove();
      map.current = null; geometry.current = null; tileLayer.current = null; imageLayer.current = null;
    };
  }, [bounds[0], bounds[1], bounds[2], bounds[3]]);

  useEffect(() => {
    const instance = map.current;
    if (!instance) return;
    tileLayer.current?.remove(); tileLayer.current = null;
    imageLayer.current?.remove(); imageLayer.current = null;
    setMapError("");
    if (streetOn && streetConsent) {
      const layer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
        updateWhenIdle: true,
        keepBuffer: 2,
      });
      layer.on("tileerror", () => setMapError(lang === "hi" ? "सड़क का नक्शा अभी लोड नहीं हुआ। तस्वीर वाली परत चुनें या फिर कोशिश करें।" : "Street map tiles did not load. Switch to the satellite image or try again."));
      layer.addTo(instance);
      tileLayer.current = layer;
    } else if (imageAvailable) {
      imageLayer.current = L.imageOverlay("/api/satellite-image", [[bounds[1], bounds[0]], [bounds[3], bounds[2]]], { opacity: 1 }).addTo(instance);
    }
  }, [streetOn, streetConsent, imageAvailable, bounds, lang]);

  useEffect(() => {
    const group = geometry.current;
    const instance = map.current;
    if (!group || !instance) return;
    group.clearLayers();
    const active = points.length ? points : (saved ?? []);
    const latLngs = active.map(([lon, lat]) => L.latLng(lat, lon));
    if (latLngs.length >= 3) {
      L.polygon(latLngs, { color: points.length ? "#183d28" : "#176b3a", weight: 3, dashArray: points.length ? "8 6" : undefined,
        fillColor: "#8fda2f", fillOpacity: 0.22 }).addTo(group);
    } else if (latLngs.length > 1) {
      L.polyline(latLngs, { color: "#183d28", weight: 3, dashArray: "8 6" }).addTo(group);
    }
    if (editable && points.length) {
      points.forEach(([lon, lat], index) => {
        const marker = L.marker([lat, lon], { draggable: true, icon: L.divIcon({ className: "field-vertex-icon", html: "", iconSize: [22, 22], iconAnchor: [11, 11] }) });
        marker.on("dragend", () => {
          const position = marker.getLatLng();
          latest.current.onMovePoint(index, [position.lng, position.lat]);
        });
        marker.addTo(group);
      });
    }
  }, [editable, saved, points]);

  const enableStreetMap = async () => {
    setConsentBusy(true); setUiError("");
    try {
      await grantConsent(await getToken(), C6, C6_NOTICE_VERSION);
      setStreetConsent(true); setStreetOn(true); setAskStreetConsent(false);
    } catch (err) { setUiError((err as Error).message || "Could not save map choice."); }
    finally { setConsentBusy(false); }
  };

  const labels = lang === "hi"
    ? { satellite: "उपग्रह तस्वीर", street: "सड़क का नक्शा", mapAlt: "खेत की सीमा वाला इंटरैक्टिव नक्शा", osmCredit: "OpenStreetMap contributors", imageCredit: "Sentinel-2 via Google Earth Engine · Copernicus" }
    : { satellite: "Satellite image", street: "Street map", mapAlt: "Interactive map with the field boundary", osmCredit: "OpenStreetMap contributors", imageCredit: "Sentinel-2 via Google Earth Engine · Copernicus" };

  return (
    <div className="ifm-wrap">
      <div className="ifm-controls" role="group" aria-label={lang === "hi" ? "नक्शा परत" : "Map layer"}>
        {imageAvailable && <button type="button" className={streetOn ? "farm-small" : "farm-btn"} aria-pressed={!streetOn} onClick={() => setStreetOn(false)}>{labels.satellite}</button>}
        <button type="button" className={streetOn ? "farm-btn" : "farm-small"} aria-pressed={streetOn}
          onClick={() => streetConsent ? setStreetOn(true) : setAskStreetConsent(true)}>{labels.street}</button>
      </div>
      <div ref={host} className="ifm-map" role="application" aria-label={labels.mapAlt} />
      <div className="ifm-credit">
        {streetOn && streetConsent
          ? <><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© {labels.osmCredit}</a> · <a href="https://www.openstreetmap.org/fixthemap" target="_blank" rel="noreferrer">{lang === "hi" ? "नक्शे की गलती बताएँ" : "Report a map issue"}</a></>
          : labels.imageCredit}
      </div>
      {mapError && <p role="status" className="farm-muted">{mapError}</p>}
      {uiError && <p role="alert" className="conversation-alert">{uiError}</p>}
      {askStreetConsent && <div className="map-consent-backdrop">
        <Notice notice={c6MapNotice[lang]} agree={lang === "hi" ? "सड़क का नक्शा लोड करें" : "Load street map"}
          decline={lang === "hi" ? "अभी नहीं" : "Not now"} busy={consentBusy} onAgree={() => void enableStreetMap()}
          onDecline={() => setAskStreetConsent(false)} />
      </div>}
    </div>
  );
}
