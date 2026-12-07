import { useEffect, useState } from "react";
import { getBoundary, updateField, type Field, type Language } from "../../api/client";
import { InteractiveFieldMap } from "./InteractiveFieldMap";

// Draw or edit a field outline on the approximate area map. Geometry is kept in AgriWise session memory;
// it is rendered locally and never sent to Earth Engine, OpenStreetMap, or another provider.

const T = {
  en: { title: "Field boundary", hint: "Tap the corners of your field on the map, in order. Drag a point to adjust it, then confirm and save.",
        undo: "Undo point", clear: "Clear", save: "Save boundary", remove: "Remove boundary", confirm: "I confirm this outline is approximately my field",
        none: "No boundary yet", saved: "Boundary saved", status: "Status", area: "Area (from your outline)",
        noImage: "An approximate real-area map is unavailable in this mode. Demo mode has no real coordinates.",
        imageNote: "The map shows the approximate Padhāna area, not an official boundary. Your field outline stays in this AgriWise session." },
  hi: { title: "खेत की सीमा", hint: "नक्शे पर खेत के कोनों को क्रम से छुएँ। बिंदु खींचकर ठीक करें, फिर पुष्टि करके सहेजें।",
        undo: "पिछला बिंदु हटाएँ", clear: "साफ़ करें", save: "सीमा सहेजें", remove: "सीमा हटाएँ", confirm: "मैं पुष्टि करता/करती हूँ कि यह लगभग मेरा खेत है",
        none: "अभी कोई सीमा नहीं", saved: "सीमा सहेजी गई", status: "स्थिति", area: "क्षेत्रफल (आपकी रेखा से)",
        noImage: "इस मोड में अनुमानित असली इलाके का नक्शा उपलब्ध नहीं है। डेमो में असली निर्देशांक नहीं हैं।",
        imageNote: "नक्शा अनुमानित Padhāna इलाके का है, आधिकारिक सीमा नहीं। आपके खेत की रेखा इसी AgriWise सत्र में रहती है।" },
} as const;

type Props = { lang: Language; field: Field; bounds: [number, number, number, number] | null; imageAvailable: boolean;
  getToken: () => Promise<string>; onSaved: (f: Field) => void; readOnly?: boolean };

const ATTRIB = "Village location: GeoNames, CC BY 4.0. Approximate square, not an official boundary.";

export function BoundaryEditor({ lang, field, bounds, imageAvailable, getToken, onSaved, readOnly = false }: Props) {
  const s = T[lang];
  const [points, setPoints] = useState<number[][]>([]);       // [lon, lat]
  const [saved, setSaved] = useState<number[][] | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    setPoints([]); setConfirm(false); setMsg("");
    void getToken().then((t) => getBoundary(t, field.field_id)).then((b) => setSaved(b.boundary ? b.boundary.coordinates[0].slice(0, -1) : null))
      .catch(() => setSaved(null));
  }, [field.field_id, getToken]);

  if (!bounds) return readOnly ? <p className="farm-muted">{s.noImage}</p>
    : <div className="farm-card"><h3>{s.title}</h3><p className="farm-muted">{s.noImage}</p></div>;
  const addPoint = (point: number[]) => { if (!readOnly && points.length < 60) setPoints((old) => [...old, point]); };
  const movePoint = (index: number, point: number[]) => setPoints((old) => old.map((q, i) => i === index ? point : q));
  const save = async () => {
    setMsg("");
    try {
      const ring = [...points, points[0]];
      const f = await updateField(await getToken(), field.field_id, { boundary: { type: "Polygon", coordinates: [ring] }, boundary_confirmed: true });
      setSaved(points); setPoints([]); setConfirm(false); setMsg(s.saved); onSaved(f);
    } catch (err) { setMsg((err as Error).message); }
  };
  const remove = async () => {
    const f = await updateField(await getToken(), field.field_id, { boundary: null });
    setSaved(null); onSaved(f);
  };
  const draft = points.length ? points : null;

  return (
    <div className={readOnly ? "be be-readonly" : "farm-card be"}>
      {!readOnly && <h3>{s.title}</h3>}
      <p className="farm-muted">{s.status}: <strong>{field.has_boundary ? `${s.saved} · ${s.area}: ${field.area_ha} ha` : s.none}</strong></p>
      <InteractiveFieldMap lang={lang} bounds={bounds} imageAvailable={imageAvailable} saved={saved} points={draft ?? []}
        editable={!readOnly && (!saved || points.length > 0)} getToken={getToken} onAddPoint={addPoint} onMovePoint={movePoint} />
      <p className="be-attrib">{ATTRIB}</p>
      {!readOnly && <p className="farm-muted fm-hint">{s.hint}</p>}
      {!readOnly && <div className="be-actions">
        {saved && !points.length && <button className="farm-small" onClick={() => setPoints(saved)}>{lang === "hi" ? "सीमा बदलें" : "Edit boundary"}</button>}
        <button className="farm-small" disabled={!points.length} onClick={() => setPoints(points.slice(0, -1))}>{s.undo}</button>
        <button className="farm-small" disabled={!points.length} onClick={() => setPoints([])}>{s.clear}</button>
        {field.has_boundary && <button className="farm-small" onClick={() => void remove()}>{s.remove}</button>}
      </div>}
      {!readOnly && points.length >= 3 && (
        <div className="be-confirm">
          <label className="be-check"><input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} /> {s.confirm}</label>
          <button className="farm-btn" disabled={!confirm} onClick={() => void save()}>{s.save}</button>
        </div>
      )}
      {msg && <p role="status" className="farm-muted"><strong>{msg}</strong></p>}
      {!readOnly && <p className="farm-muted ad-small">{s.imageNote}</p>}
    </div>
  );
}
